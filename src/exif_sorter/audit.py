"""Check that files in a sorted library are in the folder for their date."""

from __future__ import annotations

import csv
import logging
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import tzinfo
from enum import Enum
from os import path

from .utils.exif import MediaDate, read_media_dates, sidecar_name
from .utils.fileops import (
    Outcome,
    check_not_app_library,
    iter_files,
    journal,
    place_file,
)
from .utils.folders import folder_for, is_album, validate_date_format


class Status(Enum):
    """Audit result for one file."""

    OK = "ok"
    MISPLACED = "misplaced"
    UNCERTAIN = "uncertain"
    ALBUM = "album"  # Another date, but in a folder that a person named


@dataclass(frozen=True)
class AuditEntry:
    """Where a file is, where it belongs, and why."""

    file: str
    status: Status
    expected_folder: str
    date: MediaDate


def _is_in_folder(folder: str, expected: str) -> bool:
    """Accept the expected folder, one below it, or one with a label.

    ``2023-12-25 Christmas`` and ``2023/12/Beach`` were named by a person and
    hold the right day, so they are correct for ``2023-12-25`` and
    ``2023/12``.
    """
    folder, expected = folder.replace("\\", "/"), expected.replace("\\", "/")
    rest = folder.removeprefix(expected)
    if folder == expected:
        return True
    return rest != folder and rest[0] not in "0123456789"


class LibraryAuditor:
    """Find, and optionally move, files that are in the wrong date folder.

    Nothing is ever deleted. Only files with a trustworthy date are moved.
    """

    def __init__(
        self,
        library: str,
        date_format: str = "%Y-%m-%d",
        day_begins: int = 0,
        timezone: tzinfo | None = None,
        exclude: Sequence[str] = (),
        split_albums: bool = False,
    ) -> None:
        """Set up an audit of a library folder.

        Args:
            library: Folder that contains the date folders
            date_format: strftime pattern the date folders follow
            day_begins: Hour when a day starts
            timezone: Zone to convert UTC video times to
            exclude: Glob patterns of files and folders to skip
            split_albums: Judge folders that a person named like all others
        """
        if not path.isdir(library):
            raise NotADirectoryError(f"Not a directory: {library}")
        self.library = library
        self.date_format = validate_date_format(date_format)
        self.day_begins = day_begins
        self.timezone = timezone
        self.exclude = exclude
        self.split_albums = split_albums
        self.failed_files: list[str] = []

    def audit(self, show_progress: bool = False) -> list[AuditEntry]:
        """Check every media file in the library. Changes nothing."""
        files = list(iter_files(self.library, self.exclude))
        dates = read_media_dates(files, self.timezone, show_progress)
        return [
            self._check(file, dates[file])
            for file in files
            if dates[file].is_media
        ]

    def _check(self, file: str, media_date: MediaDate) -> AuditEntry:
        """Compare the folder of one file with its date."""
        if media_date.dt is None:
            return AuditEntry(file, Status.UNCERTAIN, "", media_date)
        expected = folder_for(media_date.dt, self.date_format, self.day_begins)
        folder = path.relpath(path.dirname(file), self.library)
        if _is_in_folder(folder, expected):
            status = Status.OK
        elif not media_date.reliable:
            status = Status.UNCERTAIN
        elif not self.split_albums and is_album(folder, self.date_format):
            status = Status.ALBUM
        else:
            status = Status.MISPLACED
        return AuditEntry(file, status, expected, media_date)

    def fix(self, entries: list[AuditEntry]) -> Counter[Outcome]:
        """Move misplaced files to the folder for their date.

        If an identical file is already there, both are kept.
        """
        check_not_app_library(self.library)
        outcomes: Counter[Outcome] = Counter()
        destinations: dict[str, str] = {}
        # Sidecars last: they take the name that their photo ended up with
        for entry in sorted(entries, key=lambda e: bool(e.date.owner)):
            if entry.status is not Status.MISPLACED:
                continue
            name, owner = None, entry.date.owner
            if owner:
                if owner not in destinations:
                    continue  # Its photo stayed
                name = sidecar_name(entry.file, owner, destinations[owner])
            try:
                placed = place_file(
                    entry.file,
                    path.join(self.library, entry.expected_folder),
                    name=name,
                )
            except OSError as e:
                logging.error(f"Left in place, {entry.file}: {e!s}")
                self.failed_files.append(entry.file)
                continue
            outcomes[placed.outcome] += 1
            if placed.outcome is Outcome.PLACED:
                destinations[entry.file] = placed.dest
                journal("MOVED", entry.file, placed.dest)
            else:
                logging.info(
                    f"DUPLICATE, left in place: {entry.file} "
                    f"(same as {placed.dest})"
                )
        return outcomes


def write_report(entries: list[AuditEntry], report: str) -> None:
    """Write audit results to a new CSV file. Never replaces a file."""
    with open(report, "x", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["file", "status", "date", "date_source", "expected_folder"]
        )
        for entry in entries:
            writer.writerow(
                [
                    entry.file.encode("utf-8", "replace").decode(),
                    entry.status.value,
                    entry.date.dt.isoformat(" ") if entry.date.dt else "",
                    entry.date.source,
                    entry.expected_folder,
                ]
            )
