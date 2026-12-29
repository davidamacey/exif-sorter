"""Utility for finding and removing duplicate files.

imohash (a fast sampling hash) finds candidates. It does not read whole files,
so every candidate is compared byte for byte before anything is removed.
"""

from __future__ import annotations

import logging
import re
from collections import defaultdict
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from os import listdir, path, sep

from imohash import hashfile
from tqdm import tqdm

from .exif import SIDECAR_EXTENSIONS, owner_stems
from .fileops import (
    DUPLICATES_FOLDER,
    Outcome,
    check_not_app_library,
    check_persistent,
    files_identical,
    iter_files,
    journal,
    place_file,
    remove_duplicate,
    same_file,
)
from .folders import is_album, is_dated_album


def is_sidecar(file: str) -> bool:
    """Tell whether a file holds the edit or thumbnail of another file."""
    return path.splitext(file)[1].lower() in SIDECAR_EXTENSIONS


def find_sidecars(file: str) -> list[str]:
    """Find the sidecars of a photo or video."""
    if is_sidecar(file):
        return []
    folder, name = path.split(path.splitext(file)[0])
    bases = [path.join(folder, name), file]
    if match := re.fullmatch(r"(IMG_)E?(\d+)", name, re.IGNORECASE):
        bases.append(path.join(folder, "O".join(match.groups())))
    endings = [e for x in SIDECAR_EXTENSIONS for e in (x, x.upper())]
    return [b + e for b in bases for e in endings if path.isfile(b + e)]


def would_orphan(file: str, keeper: str) -> bool:
    """Tell whether a file has an edit that keeper does not have."""
    folder = path.dirname(keeper)
    for sidecar in find_sidecars(file):
        twin = path.join(folder, path.basename(sidecar))
        if not (
            path.basename(file) == path.basename(keeper)
            and path.isfile(twin)
            and files_identical(sidecar, twin)
        ):
            return True
    return False


class DuplicateFileRemover:
    """Find and remove files whose content is exactly the same."""

    file_hashes: defaultdict[str, list[str]]
    dry_run: bool
    quarantine: str | None
    failed_files: list[str]

    def __init__(
        self,
        dry_run: bool = False,
        quarantine: str | None = None,
        root: str | None = None,
        delete: bool = False,
    ) -> None:
        """Set up a remover.

        Args:
            dry_run: Only report what would be removed
            quarantine: Move duplicates to this folder instead of deleting
            root: Folder that paths inside the quarantine are relative to
            delete: Delete duplicates for good
        """
        self.file_hashes = defaultdict(list)
        self.dry_run = dry_run
        self.quarantine = quarantine
        self.delete = delete
        self.root = root
        self.failed_files = []
        self._removed: int | None = None
        self._gone: set[str] = set()

    def hash_file(self, file_path: str) -> str:
        """Calculate the imohash of a file (fast, samples file content)."""
        result: str = hashfile(file_path, hexdigest=True)
        return result

    def _key(self, file_path: str) -> str | None:
        """Return the grouping key, or None if the file must be left alone."""
        try:
            if path.getsize(file_path) == 0:
                return None  # Empty files are damaged, not duplicates
            key = self.hash_file(file_path)
        except Exception as e:
            logging.error(f"Error hashing {file_path}: {e}")
            self.failed_files.append(file_path)
            return None
        name = path.basename(file_path).lower()
        # Two photos with the same edit have identical sidecars and need both
        if path.splitext(name)[1] in SIDECAR_EXTENSIONS:
            return f"{key}:{name}"
        return key

    def add_files(self, files: list[str]) -> None:
        """Hash files and group the ones that may be identical."""
        with ThreadPoolExecutor() as executor:
            for file, key in zip(
                files, executor.map(self._key, files), strict=True
            ):
                if key is not None:
                    self.file_hashes[key].append(file)

    def find_duplicates(self, directory: str) -> None:
        """Find duplicate files in the specified directory."""
        self.add_files(list(iter_files(directory)))

    def remove_file(self, filepath: str, keeper: str) -> bool:
        """Remove a file that is identical to keeper.

        Returns:
            True if it was (or in a dry run would be) removed
        """
        if not (self.dry_run or self.quarantine or self.delete):
            raise ValueError("Give a quarantine folder, or delete=True")
        try:
            if would_orphan(filepath, keeper):
                logging.info(f"Kept, it has its own edit file: {filepath}")
                return False
            if self.delete and not self.dry_run:
                removed = remove_duplicate(filepath, keeper)
                if removed:
                    journal("REMOVED", filepath, keeper)
                return removed
            # Hard links are one file: there is nothing to gain
            if same_file(filepath, keeper) or not files_identical(
                filepath, keeper
            ):
                return False
            if self.dry_run:
                journal("DRY RUN REMOVED", filepath, keeper)
                print(f"Would remove: {filepath} (keeping {keeper})")
                return True
            return self._quarantine_file(filepath, keeper)
        except OSError as e:
            logging.error(f"Error removing {filepath}: {e}")
            self.failed_files.append(filepath)
        return False

    def _quarantine_file(self, filepath: str, keeper: str) -> bool:
        """Move a duplicate to the quarantine, keeping its folder name."""
        assert self.quarantine is not None
        root = self.root or path.dirname(filepath)
        folder = path.dirname(path.relpath(filepath, root))
        placed = place_file(filepath, path.join(self.quarantine, folder))
        if placed.outcome is not Outcome.PLACED:
            logging.info(f"Already in quarantine, left in place: {filepath}")
            return False
        journal("MOVED", filepath, placed.dest)
        return True

    def _has_owner(self, sidecar: str) -> bool:
        """Tell whether the photo of a sidecar is (still) beside it."""
        folder, name = path.split(sidecar)
        stems = {s.lower() for s in owner_stems(path.splitext(name)[0])}
        for other in listdir(folder or "."):
            base, ext = path.splitext(other.lower())
            if (
                ext not in SIDECAR_EXTENSIONS
                and stems & {base, other.lower()}
                and path.join(folder, other) not in self._gone
            ):
                return True
        return False

    def _folder_rank(self, file: str) -> int:
        """Rank a folder: lower is a better place to keep the only copy.

        An album would miss its photo, a plain date folder would not.
        """
        if self.root is None:
            return 0
        folder = path.dirname(path.relpath(file, self.root))
        if folder.startswith("00_"):
            return 3
        if is_dated_album(folder):
            return 0
        return 1 if not folder or is_album(folder) else 2

    def remove_duplicates(self) -> None:
        """Remove duplicate files, keeping the one in the best place.

        A photo with an edit file is kept first, so that the edit still has
        its photo afterwards. Then one in an album, then the shortest path.
        """
        self._removed = 0
        # Sidecars last: one goes only after its photo has gone
        groups = sorted(
            self.file_hashes.values(), key=lambda p: is_sidecar(p[0])
        )
        for paths in groups:
            keepers: list[str] = []
            for file in sorted(
                paths,
                key=lambda p: (
                    not find_sidecars(p),
                    self._folder_rank(p),
                    len(p),
                    p,
                ),
            ):
                if not (is_sidecar(file) and self._has_owner(file)) and any(
                    self.remove_file(file, k) for k in keepers
                ):
                    self._removed += 1
                    self._gone.add(file)
                else:
                    keepers.append(file)

    def get_removed_count(self) -> int:
        """Get the count of files that were removed.

        Before remove_duplicates has run this is the number of candidates.
        """
        if self._removed is not None:
            return self._removed
        return sum(len(paths) - 1 for paths in self.file_hashes.values())


def remove_duplicates_in_directory(
    directory: str,
    dry_run: bool = False,
    verbose: bool = True,
    across_folders: bool = False,
    quarantine: str | None = None,
    exclude: Sequence[str] = (),
    delete: bool = False,
) -> tuple[int, list[str]]:
    """Move duplicates out of the way, or delete them.

    By default each top-level subfolder is checked on its own, and so are the
    files directly in the directory.

    Args:
        directory: Root directory to process
        dry_run: If True, only report what would be removed
        verbose: Print progress
        across_folders: Compare all files with each other
        quarantine: Where duplicates go (default: 00_duplicates inside the
            directory)
        exclude: Glob patterns of files and folders to skip
        delete: Delete duplicates for good instead of moving them

    Returns:
        Count of removed (or would-be-removed) files, and the files that
        could not be read or removed
    """
    if not path.isdir(directory):
        raise NotADirectoryError(f"Not a directory: {directory}")
    if not dry_run:
        check_not_app_library(directory)
    if quarantine:
        root, target = path.realpath(directory), path.realpath(quarantine)
        if path.commonpath([root, target]) == root:
            raise ValueError(
                "The quarantine folder must be outside the directory"
            )
    else:
        quarantine = path.join(directory, DUPLICATES_FOLDER)
    if not dry_run and not delete:
        check_persistent(quarantine)

    # Group by the first folder below the directory; "" holds its own files
    grouped: defaultdict[str, list[str]] = defaultdict(list)
    for file in iter_files(directory, exclude):
        top, below, _ = path.relpath(file, directory).partition(sep)
        grouped[top if below and not across_folders else ""].append(file)
    groups = list(grouped.values())

    total_removed = 0
    failed: list[str] = []
    for files in tqdm(
        groups, disable=not verbose, desc="Processing directories"
    ):
        remover = DuplicateFileRemover(dry_run, quarantine, directory, delete)
        remover.add_files(files)
        remover.remove_duplicates()
        total_removed += remover.get_removed_count()
        failed += remover.failed_files

    logging.info(f"Finished checking for duplicate files in: {directory}")
    return total_removed, failed
