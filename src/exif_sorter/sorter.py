"""Main media file sorter module."""

from __future__ import annotations

import logging
import os
import subprocess
import threading
from collections import defaultdict
from datetime import date, datetime, tzinfo
from os import W_OK, access, makedirs, path, rmdir, walk
from pathlib import Path

from tqdm.contrib.concurrent import thread_map

from .utils.dsstore import remove_ds_store_files
from .utils.duplicates import would_orphan
from .utils.exif import (
    MediaDate,
    get_media_date,
    read_media_dates,
    sidecar_name,
)
from .utils.fileops import (
    Outcome,
    Placement,
    check_not_app_library,
    check_persistent,
    files_identical,
    is_skipped_folder,
    iter_files,
    journal,
    place_file,
    remove_duplicate,
    same_file,
)
from .utils.folders import (
    ERROR_FOLDER,
    NO_DATE_FOLDER,
    album_days,
    apply_day_begins,
    folder_for,
    is_album,
    validate_date_format,
)


def check_exiftool() -> str:
    """Verify exiftool is installed and accessible."""
    try:
        result = subprocess.run(
            ["exiftool", "-ver"], capture_output=True, text=True, timeout=5
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    raise RuntimeError(
        "exiftool is required but not found. Install with:\n"
        "  Ubuntu/Debian: sudo apt install exiftool\n"
        "  macOS: brew install exiftool\n"
        "  Windows: https://exiftool.org"
    )


class MediaFileSorter:
    """Sort media files into date-based folders using EXIF metadata."""

    source_dir: str
    dest_dir: str
    log_file: str | None
    total_files_processed: int
    files_by_type: dict[str, int]
    skipped_by_date_range: int
    already_in_place: int
    duplicates: int
    failed_files: list[str]
    exclude: list[str]
    delete_duplicates: bool
    move_files: bool
    dry_run: bool
    date_format: str
    day_begins: int
    from_date: date | None
    to_date: date | None
    timezone: tzinfo | None
    no_date_folder: str | None
    error_folder: str | None

    def __init__(
        self, source_dir: str, dest_dir: str, log_file: str | None = None
    ) -> None:
        # Validate source directory
        if not path.exists(source_dir):
            raise FileNotFoundError(
                f"Source directory does not exist: {source_dir}"
            )
        if not path.isdir(source_dir):
            raise NotADirectoryError(
                f"Source is not a directory: {source_dir}"
            )

        # Validate destination is writable (create if needed)
        if path.exists(dest_dir) and not access(dest_dir, W_OK):
            raise PermissionError(
                f"Destination directory is not writable: {dest_dir}"
            )

        self.source_dir = source_dir
        self.dest_dir = dest_dir
        self.log_file = log_file

        self.total_files_processed = 0
        self.files_by_type = {}
        self.skipped_by_date_range = 0
        self.already_in_place = 0
        self.duplicates = 0
        self.failed_files = []

        # Where each file went, for the sidecars that follow it
        self._destinations: dict[str, str] = {}
        self._left_as_duplicate: set[str] = set()
        self._in_albums: defaultdict[str, list[str]] = defaultdict(list)
        self.kept_in_albums = 0
        self.split_albums = False  # Also empty folders a person named
        self.into_albums = False  # Put files in the album for their day
        self._albums: list[tuple[date, date, str]] = []
        self.into_albums_count = 0
        self.several_albums = 0

        # One lock per destination folder: files for different days can be
        # copied at the same time, files for the same day cannot collide.
        self._folder_locks: defaultdict[str, threading.Lock] = defaultdict(
            threading.Lock
        )
        self._counter_lock = threading.Lock()

        # Options
        self.move_files = True  # Move instead of copy (removes source)
        self.dry_run = False
        self.date_format = "%Y-%m-%d"  # Folder naming format
        self.day_begins = 0  # Hour when "day" starts (0-23), e.g., 4 = 4am
        self.from_date = None  # Only process files from this date
        self.to_date = None  # Only process files up to this date
        self.timezone = None  # Convert UTC video times to this zone

        # Remove a source file if an identical copy is already sorted
        self.delete_duplicates = False
        self.exclude = []  # Glob patterns of files and folders to skip

        self.no_date_folder = None
        self.error_folder = None

    def create_destination_folders(self) -> None:
        """Create destination and special folders for edge cases."""
        self.no_date_folder = path.join(self.dest_dir, NO_DATE_FOLDER)
        self.error_folder = path.join(self.dest_dir, ERROR_FOLDER)

        # Don't create folders in dry-run mode
        if not self.dry_run:
            makedirs(self.dest_dir, exist_ok=True)
            makedirs(self.no_date_folder, exist_ok=True)
            makedirs(self.error_folder, exist_ok=True)

    def _apply_day_begins(self, dt: datetime) -> datetime:
        """Adjust datetime based on day_begins hour.

        If day_begins=4, a photo taken at 2am belongs to the previous day.
        """
        return apply_day_begins(dt, self.day_begins)

    def _is_in_date_range(self, dt: datetime) -> bool:
        """Check if datetime is within the configured date range."""
        if self.from_date and dt.date() < self.from_date:
            return False
        return not (self.to_date and dt.date() > self.to_date)

    def _get_folder_name(self, dt: datetime) -> str:
        """Generate folder name from datetime using configured format."""
        return folder_for(dt, self.date_format, self.day_begins)

    def process_file(
        self, file: str, media_date: MediaDate | None = None
    ) -> None:
        """Process a single media file - extract date and move/copy.

        Args:
            file: Path to the file
            media_date: Date if already known, else it is read from the file
        """
        try:
            if media_date is None:
                dt = get_media_date(file, timezone=self.timezone)
            else:
                dt = media_date.dt
            folder_name = self._get_folder_name(dt) if dt else None
        except Exception as e:
            logging.error(f"Error processing {file}: {e!s}")
            folder_name = ERROR_FOLDER
            dt = None

        # Same day as the folder: with day_begins=4, 2am on the 1st is not
        # part of a range that starts on the 1st.
        if dt and not self._is_in_date_range(self._apply_day_begins(dt)):
            with self._counter_lock:
                self.skipped_by_date_range += 1
            return

        if media_date and media_date.owner in self._left_as_duplicate:
            logging.info(f"SKIPPED, stays with its photo: {file}")
            with self._counter_lock:
                self.duplicates += 1
            return

        ext = path.splitext(file)[1]
        if folder_name is None:
            logging.info(f"NO DATE: {file}")
            folder_name, ext = NO_DATE_FOLDER, "no_date"
        elif folder_name == ERROR_FOLDER:
            ext = "error"

        try:
            plain = path.join(self.dest_dir, folder_name)
            folder = self._album_for(dt) or plain if dt else plain
            self._place(
                file,
                folder,
                ext,
                self._sidecar_name(file, media_date),
                None
                if media_date and media_date.owner  # Goes with its photo
                else self._copy_elsewhere(file, folder, plain),
            )
        except (OSError, OverflowError) as e:
            # A full disk or a missing permission is not the file's fault:
            # leave it where it is.
            logging.error(f"Left in place, {file}: {e!s}")
            with self._counter_lock:
                self.failed_files.append(file)

    def _index_albums(self, files: list[str]) -> None:
        """Find files in albums that have the name of a file to sort.

        The files to sort themselves, and folders such as 00_import that hold
        files still to be sorted, are not in an album yet.
        """
        wanted = {path.basename(file).lower() for file in files}
        to_sort = {path.realpath(file) for file in files}
        if not wanted or not path.isdir(self.dest_dir):
            return
        for file in iter_files(self.dest_dir):
            name = path.basename(file).lower()
            folder = path.dirname(path.relpath(file, self.dest_dir))
            if (
                name in wanted
                and not folder.startswith("00_")
                and is_album(folder, self.date_format)
                and path.realpath(file) not in to_sort
            ):
                self._in_albums[name].append(file)

    def _find_albums(self) -> None:
        """Read the days of every album in the destination from its name."""
        source = path.realpath(self.source_dir)
        for root, dirs, _ in walk(self.dest_dir):
            below = path.relpath(root, self.dest_dir)
            for name in sorted(dirs):
                folder = path.normpath(path.join(below, name))
                full = path.join(self.dest_dir, folder)
                if (
                    is_skipped_folder(name)
                    or folder.startswith("00_")
                    or path.islink(full)
                    or path.realpath(full) == source
                ):
                    dirs.remove(name)
                elif is_album(folder, self.date_format):
                    dirs.remove(name)  # Its subfolders are part of it
                    days = album_days(name)
                    if not days and not album_days(below.replace(os.sep, "-")):
                        # "01 Beach" in 2023/07, but not "raw" in 2023/07/01
                        days = album_days(folder.replace(os.sep, "-"))
                    if days:
                        self._albums.append((*days, full))

    def _album_for(self, dt: datetime) -> str | None:
        """Return the one album for a day, if photos go into albums."""
        day = self._apply_day_begins(dt).date()
        found = [
            folder
            for first, last, folder in self._albums
            if first <= day <= last
        ]
        with self._counter_lock:
            self.into_albums_count += len(found) == 1
            self.several_albums += len(found) > 1
        return found[0] if len(found) == 1 else None

    def _copy_elsewhere(
        self, file: str, folder: str, plain: str
    ) -> str | None:
        """Return an identical file in an album or in the date folder.

        The folder that the file goes to is left to place_file.
        """
        if same_file(path.dirname(file) or ".", folder):
            return None
        name = path.basename(file)
        candidates = list(self._in_albums.get(name.lower(), ()))
        if folder != plain:
            candidates.append(path.join(plain, name))
        for other in candidates:
            try:
                if (
                    path.isfile(other)
                    and not same_file(file, other)
                    and files_identical(file, other)
                ):
                    return other
            except FileNotFoundError:
                continue  # Moved on since the search
        return None

    def _without_albums(self, files: list[str]) -> list[str]:
        """Leave out files in albums when a library is sorted in place.

        A source inside the library was chosen by the user, so it is sorted
        whatever its name.
        """
        source, dest = (
            path.realpath(self.source_dir),
            path.realpath(self.dest_dir),
        )
        if self.split_albums or not Path(dest).is_relative_to(source):
            return files
        kept = []
        for file in files:
            folder = path.relpath(path.dirname(path.realpath(file)), dest)
            if folder.startswith("..") or not is_album(
                folder, self.date_format
            ):
                kept.append(file)
        self.kept_in_albums = len(files) - len(kept)
        return kept

    def _sidecar_name(self, file: str, media_date: MediaDate | None) -> str:
        """Name a sidecar after its photo, which may have been renamed."""
        if media_date is None or not media_date.owner:
            return path.basename(file)
        owner = media_date.owner
        if owner not in self._destinations:
            raise OSError(f"{owner} stayed, so its sidecar stays too")
        return sidecar_name(file, owner, self._destinations[owner])

    def _place(
        self,
        file: str,
        folder: str,
        kind: str,
        name: str,
        copy: str | None = None,
    ) -> None:
        """Move or copy a file into a folder and record what happened.

        ``copy`` is an identical file elsewhere in the library, if any.
        """
        with self._counter_lock:
            lock = self._folder_locks[folder]
        # Log inside the lock: undo needs the order in which things happened
        with lock:
            placed: Placement = (
                Placement(Outcome.DUPLICATE, copy)
                if copy
                else place_file(
                    file,
                    folder,
                    move=self.move_files,
                    dry_run=self.dry_run,
                    name=name,
                )
            )
            if placed.outcome is Outcome.PLACED:
                action = "MOVED" if self.move_files else "COPIED"
            elif placed.outcome is Outcome.DUPLICATE:
                # A photo whose edit is not in the library yet is kept
                delete = (
                    self.move_files
                    and self.delete_duplicates
                    and not would_orphan(file, placed.dest)
                )
                if not delete:
                    self._left_as_duplicate.add(file)
                action = "REMOVED" if delete else "SKIPPED"
                if (
                    delete
                    and not self.dry_run
                    and not remove_duplicate(file, placed.dest)
                ):
                    # The other copy has just moved on: this one is needed
                    placed = place_file(file, folder, name=name)
                    if placed.outcome is not Outcome.PLACED:
                        raise OSError(f"{placed.dest} keeps changing")
                    action = "MOVED"
            else:
                self._destinations[file] = placed.dest
                with self._counter_lock:
                    self.already_in_place += 1
                return
            if file not in self._left_as_duplicate:
                self._destinations[file] = placed.dest
            journal(
                f"DRY RUN {action}" if self.dry_run else action,
                file,
                placed.dest,
            )

        if placed.outcome is Outcome.DUPLICATE:
            with self._counter_lock:
                self.duplicates += 1
        else:
            self._track_file(kind)

    def _track_file(self, ext: str) -> None:
        """Track processed file counts by extension (thread-safe)."""
        with self._counter_lock:
            self.total_files_processed += 1
            self.files_by_type[ext] = self.files_by_type.get(ext, 0) + 1

    def remove_empty_folders(self, directory: str) -> None:
        """Remove empty directories below a directory.

        Hidden folders and the destination are left alone.
        """
        print(f"Checking for empty folders in: {directory}")

        for dir_path, _, _ in walk(directory, topdown=False):
            parts = path.relpath(dir_path, directory).split(os.sep)
            if parts == ["."] or any(map(is_skipped_folder, parts)):
                continue
            if same_file(dir_path, self.dest_dir):
                continue
            try:
                rmdir(dir_path)  # Fails unless the folder is empty
                print(f"Removed empty directory: {dir_path}")
            except OSError:
                pass

    def _summary(self, found: int) -> list[str]:
        """Account for every file that was found."""
        verb = "moved" if self.move_files else "copied"
        lines = [f"Files found: {found}"]
        lines.append(
            f"Files {'to be ' if self.dry_run else ''}{verb}: "
            f"{self.total_files_processed}"
        )
        for kind, count in sorted(self.files_by_type.items()):
            lines.append(f"  {kind or '(no extension)'}: {count}")
        if self.into_albums:
            lines += [
                f"Files that belong in an album: {self.into_albums_count}",
                "Several albums for the day, so in the date folder: "
                f"{self.several_albums}",
            ]
        lines.append(f"Already in the right folder: {self.already_in_place}")
        fate = (
            "deleted"
            if self.move_files and self.delete_duplicates
            else "left in source"
        )
        lines.append(
            f"Identical copy already sorted, {fate}: {self.duplicates}"
        )
        lines.append(
            f"Skipped (outside date range): {self.skipped_by_date_range}"
        )
        lines.append(f"Failed and left in place: {len(self.failed_files)}")
        return lines

    def sort(self) -> None:
        """Sort all media files from source to destination."""
        validate_date_format(self.date_format)
        if not self.dry_run:
            check_persistent(self.dest_dir)
            check_not_app_library(self.dest_dir)
            if self.move_files:
                check_not_app_library(self.source_dir)
        self.create_destination_folders()

        # Copy mode promises to leave the source as it was
        if self.move_files and not self.dry_run:
            print("Cleaning .DS_Store files from source...")
            remove_ds_store_files(self.source_dir, verbose=False)

        log_path = path.realpath(self.log_file) if self.log_file else None
        skipped: list[str] = []
        media_files = [
            file
            for file in iter_files(self.source_dir, self.exclude, skipped)
            if path.realpath(file) != log_path
        ]

        media_files = self._without_albums(media_files)
        self._index_albums(media_files)
        if self.into_albums:
            self._find_albums()
            print(f"Albums with a date in their name: {len(self._albums)}")

        print(f"Found {len(media_files)} files to process")
        if self.kept_in_albums:
            print(
                f"Left in folders that you named: {self.kept_in_albums}. "
                "To sort one of them, give it as the source."
            )

        if skipped:
            print("Skipped: " + ", ".join(skipped))

        if self.dry_run:
            print("[DRY RUN] No files will be moved")

        if self.from_date or self.to_date:
            date_range = []
            if self.from_date:
                date_range.append(f"from {self.from_date}")
            if self.to_date:
                date_range.append(f"to {self.to_date}")
            print(f"Date filter: {' '.join(date_range)}")

        if self.day_begins > 0:
            print(
                f"Day begins at: {self.day_begins}:00 (earlier hours count as previous day)"
            )

        dates = read_media_dates(
            media_files, self.timezone, show_progress=True
        )
        # Sidecars last: they take the name that their photo ended up with
        for desc, group in (
            ("Sorting", [f for f in media_files if not dates[f].owner]),
            ("Sidecars", [f for f in media_files if dates[f].owner]),
        ):
            if group:
                thread_map(
                    lambda file: self.process_file(file, dates[file]),
                    group,
                    desc=desc,
                )

        summary = self._summary(len(media_files))
        print("\n".join(summary))
        if self.log_file:
            # Append: the application log goes to the same file
            with open(
                self.log_file,
                "a",
                encoding="utf-8",
                errors="backslashreplace",
            ) as log:
                log.write("\n".join(summary) + "\n")
            print(f"Log written to '{self.log_file}'")

        # Clean up empty source folders
        if self.move_files and not self.dry_run:
            self.remove_empty_folders(self.source_dir)
