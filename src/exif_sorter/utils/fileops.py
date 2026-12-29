"""File operations that never overwrite and never lose the last copy.

Every move, copy and delete in the package goes through this module.
"""

from __future__ import annotations

import errno
import json
import logging
import os
import shutil
import tempfile
import threading
from collections.abc import Iterator, Sequence
from contextlib import suppress
from dataclasses import dataclass
from enum import Enum
from fnmatch import fnmatch
from os import path

from imohash import hashfile

_CHUNK = 1024 * 1024

# Thumbnails, recycle bins and other folders that belong to a NAS or an OS
SYSTEM_FOLDERS: frozenset[str] = frozenset(
    {
        "@eadir",
        "#recycle",
        "#snapshot",
        "@recycle",
        "$recycle.bin",
        "lost+found",
        "system volume information",
    }
)

# Libraries of other programs. They look like folders (or are one file), but
# taking photos out of them breaks the library.
APP_LIBRARIES: tuple[str, ...] = (
    ".photoslibrary",
    ".photolibrary",
    ".migratedphotolibrary",
    ".aplibrary",
    ".lrlibrary",
    ".lrdata",
    ".lrcat",
    ".lrcat-data",
    ".app",
)

# Marks a duplicate for the moment before it is deleted
ASIDE_ENDING = ".exif-sorter-removing"

# Folders this package creates inside a library
DUPLICATES_FOLDER = "00_duplicates"
LOG_FOLDER = "00_logs"


class Outcome(Enum):
    """What happened (or, in a dry run, would happen) to a file."""

    PLACED = "placed"
    ALREADY_THERE = "already there"
    DUPLICATE = "duplicate"


@dataclass(frozen=True)
class Placement:
    """Result of :func:`place_file`: the outcome and the path it concerns."""

    outcome: Outcome
    dest: str


def is_skipped_folder(name: str) -> bool:
    """Tell whether a folder is hidden, a system folder or our own."""
    return (
        name.startswith(".")
        or name.lower() in SYSTEM_FOLDERS
        or name in (DUPLICATES_FOLDER, LOG_FOLDER)
        or name.lower().endswith(APP_LIBRARIES)
    )


def check_not_app_library(folder: str) -> None:
    """Refuse to change a library that belongs to another program.

    Raises:
        ValueError: If the folder is such a library or is inside one.
    """
    for part in path.realpath(folder).split(os.sep):
        if part.lower().endswith(APP_LIBRARIES):
            raise ValueError(
                f"'{part}' belongs to another program, which would lose its "
                "photos. Use sort --copy to take copies out of it."
            )


def check_persistent(folder: str) -> None:
    """Refuse a folder that disappears together with its container.

    Moving photos to a path that is not a mounted volume destroys them when
    ``docker run --rm`` ends. The image sets EXIF_SORTER_CONTAINER.

    Raises:
        ValueError: If the folder is on the container's own filesystem.
    """
    if not os.environ.get("EXIF_SORTER_CONTAINER"):
        return
    existing = path.realpath(folder)
    while not path.exists(existing):
        existing = path.dirname(existing)
    if os.stat(existing).st_dev == os.stat("/").st_dev:
        raise ValueError(
            f"'{folder}' is inside the container and would be lost when it "
            f"stops. Mount a folder there: -v /your/photos:{folder}"
        )


def journal(action: str, src: str, dest: str) -> None:
    """Log a change in the form that ``exif-sorter undo`` reads back.

    The fingerprint lets undo notice that dest is a different file by then.
    """
    logging.info(
        f"{action}: {json.dumps(path.abspath(src))} -> "
        f"{json.dumps(path.abspath(dest))} #{fingerprint(dest)}"
    )


def fingerprint(file: str) -> str:
    """Return a fast hash of the size and samples of a file, "" if gone.

    Good enough to notice a changed file, never to call two files the same.
    """
    try:
        result: str = hashfile(file, hexdigest=True)
    except OSError:
        return ""
    return result


def iter_files(
    directory: str,
    exclude: Sequence[str] = (),
    skipped: list[str] | None = None,
) -> Iterator[str]:
    """Yield regular files below a directory in a stable order.

    ``exclude`` holds glob patterns, compared without case to the name and to
    the path below the directory of every file and folder.

    ``skipped`` collects the app libraries and our own folders passed over.

    Hidden files, hidden and system folders, and symlinks are skipped. A symlink has the
    same content as its target, so treating it as a file of its own could
    delete the real photo and keep the link.
    """

    # "./Albums/" and "Albums" are the same folder
    patterns = [
        path.normpath(pattern).replace(os.sep, "/").lower()
        for pattern in exclude
    ]

    def excluded(root: str, name: str) -> bool:
        below = path.relpath(path.join(root, name), directory)
        candidates = (name.lower(), below.replace(os.sep, "/").lower())
        return any(
            fnmatch(candidate, pattern)
            for pattern in patterns
            for candidate in candidates
        )

    for root, dirs, files in os.walk(directory):
        if skipped is not None:
            skipped += [
                path.join(root, name)
                for name in (*dirs, *files)
                if name in (DUPLICATES_FOLDER, LOG_FOLDER)
                or name.lower().endswith(APP_LIBRARIES)
            ]
        dirs[:] = sorted(
            d
            for d in dirs
            if not is_skipped_folder(d) and not excluded(root, d)
        )
        for name in sorted(files):
            file = path.join(root, name)
            if name.endswith(ASIDE_ENDING):
                logging.warning(
                    f"Left by an interrupted run: {file}. "
                    f"Remove the ending {ASIDE_ENDING} to get it back."
                )
                continue
            if (
                not name.startswith(".")
                and not name.lower().endswith(APP_LIBRARIES)
                and not path.islink(file)
                and not excluded(root, name)
            ):
                yield file


def same_file(a: str, b: str) -> bool:
    """Tell whether two paths lead to one file or folder on disk."""
    try:
        return path.samefile(a, b)
    except FileNotFoundError:
        return False


def files_identical(a: str, b: str) -> bool:
    """Compare two files byte for byte."""
    if path.getsize(a) != path.getsize(b):
        return False
    with open(a, "rb") as fa, open(b, "rb") as fb:
        while True:
            chunk_a, chunk_b = fa.read(_CHUNK), fb.read(_CHUNK)
            if chunk_a != chunk_b:
                return False
            if not chunk_a:
                return True


_removal_lock = threading.Lock()


def remove_duplicate(file: str, keeper: str) -> bool:
    """Delete a file only if a separate, identical copy exists right now.

    The file is first renamed. If keeper is the same file under another name
    or mount, or another process is removing keeper as a duplicate of this
    file, then keeper is gone at that moment and the file is put back.

    Returns:
        True if deleted, False if there is no separate identical copy.
    """
    # One at a time: two threads could each delete the other's keeper
    with _removal_lock:
        if same_file(file, keeper):
            return False
        aside = file + ASIDE_ENDING
        transfer_file(file, aside)
        try:
            identical = files_identical(aside, keeper)
            if identical:
                os.remove(aside)
        except FileNotFoundError:
            identical = False
        except BaseException:
            _put_back(aside, file)
            raise
        if not identical:
            _put_back(aside, file)
        return identical


def _put_back(aside: str, file: str) -> None:
    """Give a file its name back, or a numbered one if that is taken."""
    stem, ext = path.splitext(file)
    for candidate in (file, *(f"{stem}_{n}{ext}" for n in range(1, 1000))):
        try:
            transfer_file(aside, candidate)
        except FileExistsError:
            continue
        if candidate != file:
            logging.warning(f"{file} is now named {candidate}")
        return
    raise FileExistsError(f"Could not rename {aside} back to {file}")


def _sync_folder(folder: str) -> None:
    """Flush a folder entry to disk where the platform supports it."""
    with suppress(OSError):
        fd = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _state(file: str) -> tuple[int, int, int]:
    """Return values that change when a file is written to or replaced."""
    info = os.stat(file)
    return info.st_ino, info.st_size, info.st_mtime_ns


def _verified_copy(src: str, dest: str) -> None:
    """Copy to a temporary file, verify it, then rename it onto dest."""
    folder = path.dirname(dest)
    fd, temp = tempfile.mkstemp(
        prefix=".exif-sorter-", suffix=".part", dir=folder
    )
    try:
        with open(src, "rb") as fsrc, os.fdopen(fd, "wb") as fdst:
            shutil.copyfileobj(fsrc, fdst, _CHUNK)
            fdst.flush()
            os.fsync(fdst.fileno())
        if not files_identical(src, temp):
            raise OSError(errno.EIO, "Copy does not match the original", src)
        try:
            shutil.copystat(src, temp)
        except OSError as e:
            # Some network shares refuse chmod or utime
            logging.warning(f"Could not keep timestamps of {src}: {e}")
        os.replace(temp, dest)
    except BaseException:
        with suppress(FileNotFoundError):
            os.remove(temp)
        raise
    _sync_folder(folder)


def _transfer(src: str, dest: str, move: bool) -> None:
    """Move or copy onto dest, which this process has just reserved."""
    if move:
        try:
            os.replace(src, dest)
            return
        except OSError as e:
            if e.errno != errno.EXDEV:
                raise
    before = _state(src)
    _verified_copy(src, dest)
    if not move:
        return
    try:
        if _state(src) != before:
            raise OSError(errno.EBUSY, "File changed while it was moved", src)
        os.remove(src)
    except OSError:
        if path.exists(src):
            os.remove(dest)  # Our own copy: the original stays the only one
        raise


def transfer_file(src: str, dest: str, move: bool = True) -> None:
    """Move or copy a file to an exact path.

    Raises:
        FileExistsError: If anything is already there. It is left untouched.
    """
    # Reserve the name: fails if anything has it, even on a network share
    fd = os.open(dest, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    reserved = os.fstat(fd).st_ino
    os.close(fd)
    try:
        _transfer(src, dest, move)
    except BaseException:
        # Drop only our own empty reservation, never real content
        with suppress(OSError):
            info = os.stat(dest)
            if info.st_ino == reserved and info.st_size == 0:
                os.remove(dest)
        raise


def place_file(
    src: str,
    folder: str,
    move: bool = True,
    dry_run: bool = False,
    name: str | None = None,
) -> Placement:
    """Put a file into a folder without ever overwriting another file.

    A name already taken by different content gets a ``_1``, ``_2`` suffix. If
    an identical file is already there nothing is changed, and the caller
    decides what to do with the source. ``name`` gives the file a new name.
    """
    name = name or path.basename(src)
    if same_file(path.dirname(src) or ".", folder):
        return Placement(Outcome.ALREADY_THERE, src)

    stem, ext = path.splitext(name)
    counter = 0
    while True:
        suffix = f"_{counter}" if counter else ""
        dest = path.join(folder, f"{stem}{suffix}{ext}")
        counter += 1

        if path.lexists(dest):
            try:
                if same_file(src, dest):
                    return Placement(Outcome.ALREADY_THERE, dest)
                if path.isfile(dest) and files_identical(src, dest):
                    return Placement(Outcome.DUPLICATE, dest)
            except FileNotFoundError:
                if not path.exists(src):
                    raise
                counter -= 1  # dest has just moved on: its name is free
            continue
        if dry_run:
            return Placement(Outcome.PLACED, dest)

        os.makedirs(folder, exist_ok=True)
        try:
            transfer_file(src, dest, move)
        except FileExistsError:
            counter -= 1  # Taken a moment ago: compare with it
            continue
        return Placement(Outcome.PLACED, dest)
