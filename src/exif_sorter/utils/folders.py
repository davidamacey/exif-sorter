"""Rules that map a date to a folder name, shared by sort and audit."""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from functools import cache
from os import path

NO_DATE_FOLDER = "00_no_date_found"
ERROR_FOLDER = "00_media_error"

# 2023, 2023-05, 2023_05_01, 20230501, and the 05 of 2023/05
_PLAIN_DATE = re.compile(r"(?:19|20)\d\d(?:[-_. ]?\d\d?){0,2}|\d\d?")
_SEPARATOR = r"[-_. ]{0,2}"
_FIRST_DAY = re.compile(
    rf"((?:19|20)\d\d){_SEPARATOR}(\d\d?){_SEPARATOR}(\d\d?)(?!\d)"
)
# -05, -07-05, -2023-07-05 and " to 2023-07-05"
_LAST_DAY = re.compile(
    r"(?:[-_–—]|\s+(?:to|-|–|—)\s+)"
    r"(?:((?:19|20)\d\d)[-_.])?(?:(\d\d?)[-_.])?(\d\d?)(?![0-9A-Za-z])"
)
_LONGEST_ALBUM = timedelta(days=31)
_STARTS_WITH_DATE = re.compile(r"(?:19|20)\d\d(?!\d*[A-Za-z])")


def validate_date_format(date_format: str) -> str:
    """Return the format if it gives a folder inside the destination.

    Raises:
        ValueError: If the folder would be empty or outside the destination.
    """
    folder = datetime(2023, 12, 25).strftime(date_format)
    parts = folder.replace("\\", "/").split("/")
    if (
        not folder.strip()
        or path.isabs(folder)
        or parts[0] == ""
        or ".." in parts
        or path.normpath(folder) == "."
    ):
        raise ValueError(
            f"Invalid folder format: '{date_format}'. It must name a folder "
            "inside the destination, such as %Y-%m-%d or %Y/%m."
        )
    return date_format


def apply_day_begins(dt: datetime, day_begins: int) -> datetime:
    """Give hours before day_begins to the previous day.

    Exactly midnight means that only the day is known, so it stays.
    """
    if dt.hour < day_begins and dt.time() != time(0):
        return dt - timedelta(days=1)
    return dt


def folder_for(dt: datetime, date_format: str, day_begins: int = 0) -> str:
    """Return the folder name, relative to the destination, for a date.

    ``%Y/%m/`` and ``./%Y//%m`` give the same name as ``%Y/%m``, so that it
    can be compared with a path on disk. It has "/" on every system.
    """
    folder = apply_day_begins(dt, day_begins).strftime(date_format)
    return path.normpath(folder).replace(path.sep, "/")


@cache
def _date_folder_pattern(date_format: str) -> re.Pattern[str]:
    """Return a pattern for the folders that a format can give.

    strptime cannot do this: it refuses %Y/%Y-%m-%d and %-d.
    """
    days = [datetime(2024, 1, 1) + timedelta(days=n) for n in range(366)]
    date_format = path.normpath(date_format).replace(path.sep, "/")
    pattern = ""
    for part in re.split(r"(%[-#_0^]?[A-Za-z%])", date_format):
        texts = {re.escape(day.strftime(part)) for day in days if part}
        shapes = {re.sub(r"\d", r"\\d", text) for text in texts}
        pattern += f"(?:{'|'.join(sorted(shapes))})"
    return re.compile(f"{pattern}(?=/|$)", re.IGNORECASE)


def _named_parts(folder: str, date_format: str) -> list[tuple[str, str]]:
    """Return the parts of a path that are not a date, and what is above.

    Every name that this package would not give counts as named by a person:
    to leave a folder alone by mistake is harmless, to empty it is not.
    """
    folder = folder.replace("\\", "/")
    if date_format:
        folder = _date_folder_pattern(date_format).sub("", folder, count=1)
    parts = [part for part in folder.split("/") if part not in ("", ".")]
    if parts and parts[0] in (NO_DATE_FOLDER, ERROR_FOLDER):
        return []
    return [
        (part, above)
        for above, part in zip(["", *parts], parts, strict=False)
        if not _PLAIN_DATE.fullmatch(part)
    ]


def is_album(folder: str, date_format: str = "") -> bool:
    """Tell whether a person named this folder, or one above it.

    Args:
        folder: Path relative to the library
        date_format: Format of the library, whose folders are not albums
    """
    return bool(_named_parts(folder, date_format))


def is_dated_album(folder: str, date_format: str = "") -> bool:
    """Tell whether a folder is an album with a date, whatever its style.

    ``2023-05-01 Beach``, ``2023-05-01-07 Trip``, ``2023_05 Summer`` and
    ``2023/05 Beach`` are. ``Wedding`` and ``2023-05-01/raw`` are not.
    """
    return any(
        _STARTS_WITH_DATE.match(part)
        or (_PLAIN_DATE.fullmatch(above) and re.match(r"\d\d?(?!\d)", part))
        for part, above in _named_parts(folder, date_format)
    )


def album_days(name: str) -> tuple[date, date] | None:
    """Read the first and last day of an album from its name.

    ``2023-07-01 Party`` is one day, ``2023-07-01-05 Beach`` is five, and
    ``2023-07-30-08-02 Trip`` ends in August.

    Returns:
        None if the name has no full date, or could mean something else
    """
    match = _FIRST_DAY.match(name)
    if not match:
        return None
    rest = name[match.end() :]
    end = _LAST_DAY.match(rest)
    if end and not end[2] and rest[0].isspace():
        end = None  # "2023-07-01 - 10 Year Reunion"
    if not end and re.match(r"[-_]\d", rest):
        return None
    try:
        first = date(int(match[1]), int(match[2]), int(match[3]))
        if not end:
            return first, first
        year, month = int(end[1] or first.year), int(end[2] or first.month)
        if not end[2] and int(end[3]) < first.day:
            year, month = (year, month + 1) if month < 12 else (year + 1, 1)
        last = date(year, month, int(end[3]))
    except ValueError:
        return None
    return (first, last) if first <= last <= first + _LONGEST_ALBUM else None
