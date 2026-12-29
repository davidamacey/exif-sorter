"""Rules that map a date to a folder name, shared by sort and audit."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from os import path

NO_DATE_FOLDER = "00_no_date_found"
ERROR_FOLDER = "00_media_error"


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
    can be compared with a path on disk.
    """
    return path.normpath(
        apply_day_begins(dt, day_begins).strftime(date_format)
    )
