"""Reverse an earlier run from its log file."""

from __future__ import annotations

import json
import logging
import os
from contextlib import suppress
from dataclasses import dataclass
from os import path

from .utils.fileops import check_persistent, fingerprint, transfer_file


@dataclass(frozen=True)
class Change:
    """A logged change: a file that was moved, or removed as a duplicate."""

    action: str
    src: str
    dest: str
    fingerprint: str = ""


def read_journal(log_file: str) -> list[Change]:
    """Read the moved and removed files from a log, oldest first."""
    changes: list[Change] = []
    decoder = json.JSONDecoder()
    with open(log_file, encoding="utf-8") as f:
        for line in f:
            for action in ("MOVED", "REMOVED"):
                _, found, rest = line.partition(f" - INFO - {action}: ")
                if not found:
                    continue
                try:
                    src, end = decoder.raw_decode(rest)
                    rest = rest[end:].removeprefix(" -> ")
                    dest, end = decoder.raw_decode(rest)
                except json.JSONDecodeError:
                    logging.warning(f"Unreadable log line: {line.strip()}")
                    continue
                mark = rest[end:].strip().removeprefix("#")
                changes.append(Change(action, src, dest, mark))
    return changes


def _restore(change: Change, simulated: dict[str, str | None] | None) -> None:
    """Put one file back.

    Args:
        change: The change to reverse
        simulated: In a dry run, the real file behind each path that would be
            different by now (None: nothing would be there)

    Raises:
        OSError: If that is not possible without risk.
    """

    def real(file: str) -> str | None:
        if simulated is not None and file in simulated:
            return simulated[file]
        return file if path.lexists(file) else None

    current = real(change.dest)
    if real(change.src):
        raise FileExistsError("another file is there now")
    if current is None or not path.isfile(current):
        raise FileNotFoundError(f"{change.dest} is gone")
    if change.fingerprint and fingerprint(current) != change.fingerprint:
        raise OSError(f"{change.dest} is a different or edited file now")

    moved = change.action == "MOVED"
    if simulated is not None:
        print(f"Would restore: {change.src} (from {change.dest})")
        simulated[change.src] = current
        if moved:
            simulated[change.dest] = None
        return
    os.makedirs(path.dirname(change.src), exist_ok=True)
    transfer_file(change.dest, change.src, move=moved)
    with suppress(OSError):
        os.rmdir(path.dirname(change.dest))  # Only if empty


def undo(
    changes: list[Change], dry_run: bool = False
) -> tuple[int, list[str]]:
    """Put files back, newest change first.

    Moved files are moved back. Removed duplicates are copied back from the
    identical file that was kept. Nothing is overwritten, and a file that is
    not the one from the log is left alone.

    Returns:
        Count of restored files, and the files that could not be restored
    """
    if not dry_run:
        for folder in {path.dirname(change.src) for change in changes}:
            check_persistent(folder)

    simulated: dict[str, str | None] | None = {} if dry_run else None
    restored = 0
    pending = list(reversed(changes))
    while True:
        blocked: list[tuple[Change, OSError]] = []
        for change in pending:
            try:
                _restore(change, simulated)
                restored += 1
            except OSError as e:
                blocked.append((change, e))
        # Files that swapped places wait for each other: try again as long as
        # that helps
        if not blocked or len(blocked) == len(pending):
            break
        pending = [change for change, _ in blocked]

    for change, error in blocked:
        logging.error(f"Not restored, {change.src}: {error}")
    return restored, [change.src for change, _ in blocked]
