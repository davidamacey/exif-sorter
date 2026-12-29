"""Build small, real media files so tests run against real exiftool."""

from __future__ import annotations

import base64
import os
import struct
import subprocess
from datetime import datetime
from pathlib import Path

# A valid 1x1 JPEG
_JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRof"
    "Hh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/wAALCAABAAEBAREA/8QAFAAB"
    "AAAAAAAAAAAAAAAAAAAACf/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEAAD8AVN//2Q=="
)
_QUICKTIME_EPOCH = datetime(1904, 1, 1)


def _exiftool(file: Path, *tags: str) -> None:
    subprocess.run(
        ["exiftool", "-q", "-overwrite_original", *tags, str(file)],
        check=True,
        timeout=30,
    )


def make_jpeg(
    file: Path,
    taken: str | None = None,
    content: str = "",
    modified: datetime | None = None,
) -> Path:
    """Write a JPEG. ``content`` makes it differ from other JPEGs."""
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(_JPEG)
    tags = [f"-Comment={content}"] if content else []
    if taken:
        tags.append(f"-EXIF:DateTimeOriginal={taken}")
    if tags:
        _exiftool(file, *tags)
    if modified:
        os.utime(file, (modified.timestamp(), modified.timestamp()))
    return file


def _atom(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I4s", len(data) + 8, kind) + data


def make_video(
    file: Path, created_utc: datetime | None = None, local: str | None = None
) -> Path:
    """Write a QuickTime movie with a UTC time and, optionally, a local one."""
    file.parent.mkdir(parents=True, exist_ok=True)
    seconds = (
        int((created_utc - _QUICKTIME_EPOCH).total_seconds())
        if created_utc
        else 0
    )
    matrix = struct.pack(">9I", 65536, 0, 0, 0, 65536, 0, 0, 0, 0x40000000)
    mvhd = (
        struct.pack(">5I", 0, seconds, seconds, 1000, 1000)
        + struct.pack(">IH10x", 65536, 256)
        + matrix
        + bytes(24)
        + struct.pack(">I", 2)
    )
    file.write_bytes(
        _atom(b"ftyp", b"qt  \0\0\0\0qt  ")
        + _atom(b"moov", _atom(b"mvhd", mvhd))
        + _atom(b"mdat", b"frames")
    )
    if local:
        _exiftool(file, f"-Keys:CreationDate={local}")
    return file


def tree(directory: Path) -> dict[str, bytes]:
    """Return every file below a directory with its content."""
    return {
        p.relative_to(directory).as_posix(): p.read_bytes()
        for p in sorted(directory.rglob("*"))
        if p.is_file() and "00_logs" not in p.parts
    }
