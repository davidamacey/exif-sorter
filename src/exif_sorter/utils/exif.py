"""Utility for extracting dates from media file metadata."""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
from collections import defaultdict
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import UTC, datetime, tzinfo
from os import path
from typing import Any

from exiftool import ExifToolHelper
from tqdm import tqdm

QUICKTIME_UTC_TAG = "QuickTime:CreateDate"
FILE_DATE_TAG = "File:FileModifyDate"
FILENAME_SOURCE = "Filename"

# Capture dates in priority order. All are local time except QuickTime's
# CreateDate, which the specification defines as UTC.
DATE_TAGS: list[str] = [
    "QuickTime:CreationDate",  # Has timezone - gives correct local date
    "EXIF:DateTimeOriginal",
    "EXIF:CreateDate",
    "QuickTime:DateTimeOriginal",
    "H264:DateTimeOriginal",  # AVCHD camcorders (MTS)
    QUICKTIME_UTC_TAG,
    "XMP:DateTimeOriginal",
    "XMP:CreateDate",
    "PNG:CreationTime",
    "ID3:RecordingTime",
    "RIFF:DateTimeOriginal",  # IDIT chunk
    "RIFF:DateCreated",  # ICRD chunk
]

# GoPro cameras store local time in the QuickTime field meant for UTC
_CAMERA_TAGS: list[str] = [
    "QuickTime:HandlerDescription",
    "QuickTime:CompressorName",
    "QuickTime:Make",
]

# Edit instructions and thumbnails that belong to a photo of the same name
SIDECAR_EXTENSIONS: frozenset[str] = frozenset({".aae", ".xmp", ".thm"})

# Digits on either side mean an ID or a timestamp, not a date
FILENAME_DATE_PATTERNS: list[str] = [
    # 20231225_143022, optionally with milliseconds
    r"(?<!\d)(\d{4})(\d{2})(\d{2})[_-]?(\d{2})(\d{2})(\d{2})(?:\d{3})?(?!\d)",
    # 2023-12-25_14:30:22, 2023-12-25 at 14.30.22
    r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?: at |[_T -])?"
    r"(\d{2})[:.-]?(\d{2})[:.-]?(\d{2})(?!\d)",
    r"(?<!\d)(\d{4})(\d{2})(\d{2})(?!\d)",  # 20231225 (no time)
    r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)",  # 2023-12-25 (no time)
]

# iPhones keep the first edit of IMG_1234 (or IMG_E1234) in IMG_O1234.AAE
_ORIGINAL_EDIT = re.compile(r"(IMG_)(O)(\d+)", re.IGNORECASE)
_BATCH_SIZE = 100
_MAX_EXIFTOOL_PROCESSES = 8


@dataclass(frozen=True)
class MediaDate:
    """A date for a file and how far it can be trusted.

    Attributes:
        dt: Local date and time, or None if nothing was found.
        source: The tag or rule the date came from.
        reliable: False for a file modification time, or a video time that
            may be UTC while no timezone was given.
        is_media: Whether exiftool sees an image, video or audio file.
        owner: For a sidecar, the photo or video that it belongs to.
    """

    dt: datetime | None = None
    source: str = ""
    reliable: bool = False
    is_media: bool = False
    owner: str = ""


def parse_datetime_from_string(date_str: Any) -> datetime | None:
    """Parse datetime from EXIF date string.

    Args:
        date_str: Date string like '2023:12:25 14:30:22'

    Returns:
        datetime object or None
    """
    # exiftool returns a bare year (ID3) as an int; it cannot name a day
    date_str = str(date_str or "")
    if len(date_str) < 10:
        return None

    # Extract date portion (first 10 chars): '2023:12:25' -> '2023-12-25'
    date_part = date_str[:10].replace(":", "-")

    # Skip invalid dates
    # No camera is that old, and strftime folders break on early years
    if date_part[:4] < "1800":
        return None

    # Try to extract time portion
    time_part = "00:00:00"
    if len(date_str) >= 19:
        # '2023:12:25 14:30:22' -> '14:30:22'
        time_part = date_str[11:19]

    try:
        return datetime.strptime(
            f"{date_part} {time_part}", "%Y-%m-%d %H:%M:%S"
        )
    except ValueError:
        try:
            return datetime.strptime(date_part, "%Y-%m-%d")
        except ValueError:
            return None


def extract_date_from_filename(file_path: str) -> datetime | None:
    """Extract date from filename patterns.

    Supports patterns like:
    - IMG_20231225_143022.jpg
    - PXL_20231225_143022123.jpg
    - 2023-12-25_photo.jpg
    - 20231225.jpg

    Args:
        file_path: Path to file

    Returns:
        datetime object or None
    """
    filename = path.basename(file_path)

    for pattern in FILENAME_DATE_PATTERNS:
        for match in re.finditer(pattern, filename):
            numbers = [int(group) for group in match.groups()]
            if not 1990 <= numbers[0] <= 2100:
                continue
            for parts in (numbers, numbers[:3]):
                try:
                    return datetime(*parts)  # type: ignore[arg-type]
                except ValueError:
                    continue

    return None


def _file_date(value: Any, timezone: tzinfo | None) -> datetime | None:
    """Parse a file modification date, shifting it to a timezone if given."""
    if timezone is not None:
        try:
            aware = datetime.strptime(str(value), "%Y:%m:%d %H:%M:%S%z")
            return aware.astimezone(timezone).replace(tzinfo=None)
        except ValueError:
            pass
    return parse_datetime_from_string(value)


def _resolve(
    file: str,
    tags: dict[str, Any],
    timezone: tzinfo | None,
    use_filename: bool = True,
) -> MediaDate:
    """Pick the best date from the tags of one file."""
    mime = str(tags.get("File:MIMEType", ""))
    is_media = mime.startswith(("image/", "video/", "audio/"))

    for tag in DATE_TAGS:
        dt = parse_datetime_from_string(tags.get(tag))
        if dt is None:
            continue
        reliable = True
        if tag == QUICKTIME_UTC_TAG:
            if (dt.year, dt.month, dt.day) in ((1904, 1, 1), (1970, 1, 1)):
                continue  # Clock never set
            is_local = any(
                "gopro" in str(tags.get(t, "")).lower() for t in _CAMERA_TAGS
            )
            if timezone is not None and not is_local:
                dt = dt.replace(tzinfo=UTC).astimezone(timezone)
                dt = dt.replace(tzinfo=None)
            reliable = is_local or timezone is not None
        return MediaDate(dt, tag, reliable, is_media)

    if use_filename and (dt := extract_date_from_filename(file)):
        return MediaDate(dt, FILENAME_SOURCE, True, is_media)

    dt = _file_date(tags.get(FILE_DATE_TAG), timezone)
    if dt:
        return MediaDate(dt, FILE_DATE_TAG, False, is_media)
    return MediaDate(is_media=is_media)


def _tag_options() -> list[str]:
    tags = (*DATE_TAGS, *_CAMERA_TAGS, FILE_DATE_TAG, "File:MIMEType")
    return [f"-{tag}" for tag in tags]


def _read_tags_from_content(file: str) -> dict[str, Any]:
    """Read tags without giving exiftool the file name."""
    try:
        with open(file, "rb") as f:
            result = subprocess.run(
                ["exiftool", "-j", "-G", "-n", *_tag_options(), "-"],
                stdin=f,
                capture_output=True,
                timeout=120,
            )
        tags: dict[str, Any] = json.loads(result.stdout)[0]
        modified = datetime.fromtimestamp(path.getmtime(file)).astimezone()
    except (OSError, ValueError, IndexError, subprocess.SubprocessError) as e:
        logging.warning(f"Error reading metadata for {file}: {e}")
        return {}
    tags[FILE_DATE_TAG] = modified.strftime("%Y:%m:%d %H:%M:%S%z")
    return tags


def _is_safe_name(file: str) -> bool:
    """Tell whether a path can be one line of exiftool's argument list."""
    try:
        file.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return "\n" not in file and "\r" not in file


def _read_tags(files: Sequence[str]) -> dict[str, dict[str, Any]]:
    """Read the needed tags of many files with one exiftool process."""
    # exiftool gets one argument per line, so a line break in a file name
    # would be read as another option.
    readable = {
        path.abspath(f).replace(os.sep, "/"): f
        for f in files
        if _is_safe_name(path.abspath(f))
    }
    result = {
        f: _read_tags_from_content(f)
        for f in files
        if not _is_safe_name(path.abspath(f))
    }
    if not readable:
        return result

    try:
        # One unreadable file sets a non-zero status for the whole batch
        with ExifToolHelper(check_execute=False) as et:
            rows = et.get_metadata(list(readable), params=_tag_options())
    except Exception as e:
        if len(files) > 1:
            for file in readable.values():
                result.update(_read_tags([file]))
            return result
        logging.warning(f"Error reading metadata for {files[0]}: {e}")
        return {}

    for row in rows:
        if row.get("SourceFile") in readable:
            result[readable[row["SourceFile"]]] = row
    return result


def owner_stems(sidecar_stem: str) -> list[str]:
    """Return the names, without ending, that the photo can have."""
    match = _ORIGINAL_EDIT.fullmatch(sidecar_stem)
    if not match:
        return [sidecar_stem]
    start, _, number = match.groups()
    return [sidecar_stem, start + number, f"{start}E{number}"]


def _match_sidecars(dates: dict[str, MediaDate]) -> None:
    """Give each sidecar the date of its photo so the two stay together."""
    owners: defaultdict[tuple[str, str], list[str]] = defaultdict(list)
    sidecars: list[str] = []
    for file in dates:
        stem, ext = path.splitext(path.basename(file))
        if ext.lower() in SIDECAR_EXTENSIONS:
            sidecars.append(file)
        elif dates[file].is_media:
            folder = path.dirname(file)
            # Both IMG_1.xmp and IMG_1.jpg.xmp are in use
            owners[folder, stem.lower()].append(file)
            owners[folder, path.basename(file).lower()].append(file)

    for file in sidecars:
        stem = path.splitext(path.basename(file))[0]
        candidates = next(
            (
                found
                for name in owner_stems(stem)
                if (found := owners.get((path.dirname(file), name.lower())))
            ),
            [],
        )
        if candidates:
            # A photo before the video of a Live Photo
            best = max(candidates, key=lambda f: dates[f].reliable)
            dates[file] = replace(
                dates[best],
                source=f"Sidecar of {path.basename(best)}",
                owner=best,
            )


def sidecar_name(sidecar: str, owner: str, owner_dest: str) -> str:
    """Return the name a sidecar needs after its photo moved to owner_dest."""
    name, ext = path.basename(sidecar), path.splitext(sidecar)[1]
    old, new = path.basename(owner), path.basename(owner_dest)
    if old == new:
        return name
    if path.splitext(name)[0].lower() == old.lower():
        return new + ext  # IMG_1.jpg.xmp
    old_stem, new_stem = path.splitext(old)[0], path.splitext(new)[0]
    stem = path.splitext(name)[0]
    if stem.lower() != old_stem.lower():
        # IMG_O1234.AAE keeps its O: only the number at the end is new
        return stem + new_stem.removeprefix(old_stem) + ext
    return new_stem + ext


def read_media_dates(
    files: Sequence[str],
    timezone: tzinfo | None = None,
    show_progress: bool = False,
) -> dict[str, MediaDate]:
    """Find the capture date of many files.

    Args:
        files: Paths to read
        timezone: Zone to convert UTC video times to
        show_progress: Show a progress bar

    Returns:
        A MediaDate for every path
    """
    batches = [
        files[i : i + _BATCH_SIZE] for i in range(0, len(files), _BATCH_SIZE)
    ]
    dates: dict[str, MediaDate] = {}
    with (
        ThreadPoolExecutor(
            min(_MAX_EXIFTOOL_PROCESSES, os.cpu_count() or 1)
        ) as executor,
        tqdm(
            total=len(files), desc="Reading dates", disable=not show_progress
        ) as progress,
    ):
        for batch, tags in zip(
            batches, executor.map(_read_tags, batches), strict=True
        ):
            for file in batch:
                dates[file] = _resolve(file, tags.get(file, {}), timezone)
            progress.update(len(batch))
    _match_sidecars(dates)
    return dates


def get_media_date(
    file_path: str,
    use_filename_fallback: bool = True,
    timezone: tzinfo | None = None,
) -> datetime | None:
    """Extract the creation date of one file.

    Checks metadata tags in priority order, then the filename, then the file
    modification date. Use read_media_dates for many files.

    Args:
        file_path: Path to media file
        use_filename_fallback: Try the filename if metadata has no date
        timezone: Zone to convert UTC video times to

    Returns:
        datetime object, or None if no date found
    """
    tags = _read_tags([file_path]).get(file_path, {})
    return _resolve(file_path, tags, timezone, use_filename_fallback).dt
