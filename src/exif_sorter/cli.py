"""Command-line interface for exif-sorter."""

from __future__ import annotations

import argparse
import logging
import sys
from collections import Counter
from datetime import date, datetime
from io import TextIOWrapper
from os import makedirs, path
from zoneinfo import ZoneInfo

from . import __version__
from .utils.fileops import DUPLICATES_FOLDER, LOG_FOLDER, check_persistent
from .utils.folders import validate_date_format


def setup_logging(log_file: str | None = None, dry_run: bool = False) -> None:
    """Configure logging once for the application."""
    # Every change goes to the log file. The terminal gets only problems,
    # and in a dry run what would happen.
    console = logging.StreamHandler(sys.stderr)
    console.setLevel(logging.INFO if dry_run else logging.WARNING)
    handlers: list[logging.Handler] = [console]
    if log_file:
        check_log_file(log_file)
        makedirs(path.dirname(path.abspath(log_file)), exist_ok=True)
        handlers.append(
            logging.FileHandler(
                log_file, encoding="utf-8", errors="backslashreplace"
            )
        )

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
        handlers=handlers,
    )


def check_log_file(log_file: str) -> None:
    """Refuse to write a log into something that is not a log."""
    if (
        path.exists(log_file)
        and path.getsize(log_file)
        and not log_file.lower().endswith(".log")
    ):
        raise ValueError(f"'{log_file}' exists and is not a .log file")


def parse_date(date_str: str) -> date:
    """Parse date string in YYYY-MM-DD format."""
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError as err:
        raise argparse.ArgumentTypeError(
            f"Invalid date: {date_str}. Use YYYY-MM-DD format."
        ) from err


def parse_timezone(name: str) -> ZoneInfo:
    """Parse an IANA timezone name such as America/New_York."""
    try:
        return ZoneInfo(name)
    except (ValueError, OSError, KeyError) as err:
        raise argparse.ArgumentTypeError(
            f"Unknown timezone: {name}. Use a name like America/New_York."
        ) from err


def parse_format(date_format: str) -> str:
    """Check a folder format."""
    try:
        return validate_date_format(date_format)
    except ValueError as err:
        raise argparse.ArgumentTypeError(str(err)) from err


def confirm_action(message: str, skip_confirm: bool = False) -> bool:
    """Prompt user for confirmation. Returns True if confirmed."""
    if skip_confirm:
        return True
    try:
        response = input(f"{message} [y/N]: ").strip().lower()
        return response in ("y", "yes")
    except EOFError:
        print(
            "\nNo terminal to answer from. Use --yes, or 'docker run -it'.",
            file=sys.stderr,
        )
        return False
    except KeyboardInterrupt:
        return False


def is_terminal() -> bool:
    """Tell whether a person can type an answer."""
    return sys.stdin is not None and sys.stdin.isatty()


def confirm_deletion(message: str) -> None:
    """Exit unless the user types the word delete.

    There is no way to skip this, --yes included: a script can set files
    aside, but only a person can delete them.
    """
    print(f"{message}\nThis cannot be approved with --yes.")
    if not is_terminal():
        print("Only a person at a terminal can approve it.", file=sys.stderr)
        sys.exit(1)
    try:
        answer = input("Type 'delete' to continue: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer != "delete":
        print("Aborted. Nothing was changed.")
        sys.exit(1)


def cmd_sort(args: argparse.Namespace) -> None:
    """Sort media files by EXIF date."""
    from .sorter import MediaFileSorter, check_exiftool

    if args.from_date and args.to_date and args.from_date > args.to_date:
        raise ValueError("--from-date is after --to-date")

    # Verify exiftool is available
    check_exiftool()

    # Confirm destructive move operation
    if (
        not args.copy
        and not args.dry_run
        and not confirm_action(
            f"This will MOVE files from '{args.source}' to '{args.dest}' "
            "and remove .DS_Store files from the source. Continue?",
            skip_confirm=args.yes,
        )
    ):
        print("Aborted. Nothing was changed.")
        sys.exit(1)

    if args.delete_duplicates and not (args.copy or args.dry_run):
        confirm_deletion(
            f"Files in '{args.source}' that already have an identical copy "
            f"in '{args.dest}' will be permanently DELETED."
        )

    sorter = MediaFileSorter(args.source, args.dest)
    if not args.dry_run:
        check_persistent(args.dest)
        if args.log_file is None:
            args.log_file = default_log(args.dest, "sort")
    setup_logging(args.log_file, args.dry_run)
    sorter.log_file = args.log_file
    sorter.delete_duplicates = args.delete_duplicates
    sorter.move_files = not args.copy
    sorter.dry_run = args.dry_run
    sorter.date_format = args.format
    sorter.day_begins = args.day_begins
    sorter.from_date = args.from_date
    sorter.to_date = args.to_date
    sorter.timezone = args.timezone
    sorter.exclude = args.exclude
    sorter.split_albums = args.split_albums
    sorter.into_albums = args.into_albums
    sorter.sort()
    report_failures(sorter.failed_files)


def report_failures(files: list[str]) -> None:
    """Exit with an error if some files could not be processed."""
    if files:
        print(
            f"{len(files)} files had errors and were left in place. "
            "See the log for details.",
            file=sys.stderr,
        )
        sys.exit(1)


def cmd_audit(args: argparse.Namespace) -> None:
    """Report, and with --fix move, files in the wrong date folder."""
    from .audit import LibraryAuditor, Status, write_report
    from .sorter import check_exiftool
    from .utils.fileops import Outcome

    check_exiftool()
    if args.log_file is None and args.fix:
        args.log_file = default_log(args.directory, "audit")
    setup_logging(args.log_file)

    auditor = LibraryAuditor(
        args.directory,
        args.format,
        args.day_begins,
        args.timezone,
        args.exclude,
        args.split_albums,
    )
    if args.report and path.exists(args.report):
        raise FileExistsError(f"The report '{args.report}' already exists")
    entries = auditor.audit(show_progress=True)
    counts = Counter(entry.status for entry in entries)

    for entry in entries:
        if entry.status is Status.MISPLACED:
            print(
                f"MISPLACED: {entry.file} -> {entry.expected_folder} "
                f"({entry.date.dt}, {entry.date.source})"
            )
    print(f"\nMedia files checked: {len(entries)}")
    print(f"In the right folder: {counts[Status.OK]}")
    print(f"In the wrong folder: {counts[Status.MISPLACED]}")
    print(
        f"Another date, but in an album that you named: {counts[Status.ALBUM]}"
    )
    print(f"No certain date, not judged: {counts[Status.UNCERTAIN]}")
    if args.timezone is None and any(
        entry.status is Status.UNCERTAIN
        and entry.date.source == "QuickTime:CreateDate"
        for entry in entries
    ):
        print(
            "Some videos only have a UTC time. Use --timezone to check them."
        )
    if args.report:
        write_report(entries, args.report)
        print(f"Report written to '{args.report}'")

    if not args.fix or not counts[Status.MISPLACED]:
        return
    if not confirm_action(
        f"Move {counts[Status.MISPLACED]} files to the right folders?",
        skip_confirm=args.yes,
    ):
        print("Aborted. Nothing was changed.")
        sys.exit(1)
    outcomes = auditor.fix(entries)
    print(f"Moved {outcomes[Outcome.PLACED]} files")
    if outcomes[Outcome.DUPLICATE]:
        print(
            f"Left {outcomes[Outcome.DUPLICATE]} files whose identical copy "
            "is already in the right folder (see dedup --across-folders)"
        )
    print(f"Log written to '{args.log_file}'")
    report_failures(auditor.failed_files)


def cmd_clean(args: argparse.Namespace) -> None:
    """Remove .DS_Store files."""
    from .utils.dsstore import find_ds_store_files, remove_ds_store_files

    if not args.dry_run and not confirm_action(
        f"This will delete all .DS_Store files in '{args.directory}'. "
        "Continue?",
        skip_confirm=args.yes,
    ):
        print("Aborted. Nothing was changed.")
        sys.exit(1)
    remove_ds_store_files(args.directory, verbose=True, dry_run=args.dry_run)
    if not args.dry_run and (left := find_ds_store_files(args.directory)):
        print(f"{len(left)} files could not be removed.", file=sys.stderr)
        sys.exit(1)


def cmd_dedup(args: argparse.Namespace) -> None:
    """Remove duplicate files."""
    from .utils.duplicates import remove_duplicates_in_directory

    target = args.quarantine or path.join(args.directory, DUPLICATES_FOLDER)
    if args.delete and not args.dry_run:
        confirm_deletion(
            f"Duplicate files in '{args.directory}' will be permanently "
            "DELETED. One copy of each is kept."
        )
    elif not args.dry_run and not confirm_action(
        f"This will move duplicate files in '{args.directory}' to "
        f"'{target}'. Continue?",
        skip_confirm=args.yes,
    ):
        print("Aborted. Nothing was changed.")
        sys.exit(1)

    if args.log_file is None and not args.dry_run:
        args.log_file = default_log(args.directory, "dedup")
    # A dry run prints its own list
    setup_logging(args.log_file)

    total, failed = remove_duplicates_in_directory(
        args.directory,
        dry_run=args.dry_run,
        verbose=True,
        across_folders=args.across_folders,
        quarantine=args.quarantine,
        exclude=args.exclude,
        delete=args.delete,
    )
    print(
        f"\n{'Would set aside' if args.dry_run else 'Deleted' if args.delete else 'Set aside'} {total} duplicate files"
    )
    report_failures(failed)


def cmd_undo(args: argparse.Namespace) -> None:
    """Put files back where they were before a run."""
    from .undo import read_journal, undo

    changes = read_journal(args.log)
    if not changes:
        print("This log has no moved or removed files.")
        return
    if not args.dry_run and not confirm_action(
        f"Put {len(changes)} files back where they were?",
        skip_confirm=args.yes,
    ):
        print("Aborted. Nothing was changed.")
        sys.exit(1)
    setup_logging()
    restored, failed = undo(changes, dry_run=args.dry_run)
    print(
        f"{'Would restore' if args.dry_run else 'Restored'} {restored} files"
    )
    report_failures(failed)


def default_log(library: str, command: str) -> str:
    """Return a new log path inside the library, where undo can find it."""
    if not path.isdir(library) and command != "sort":
        raise NotADirectoryError(f"Not a directory: {library}")
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    return path.join(library, LOG_FOLDER, f"{command}_{stamp}.log")


def add_exclude_option(parser: argparse.ArgumentParser) -> None:
    """Add the option to skip files and folders."""
    parser.add_argument(
        "--exclude",
        "-x",
        action="append",
        default=[],
        metavar="PATTERN",
        help="Skip files and folders that match, such as '*.txt' or 'Albums'. Can be repeated.",
    )


def add_folder_options(parser: argparse.ArgumentParser) -> None:
    """Add the options that decide which folder a date belongs to."""
    parser.add_argument(
        "--format",
        "-f",
        type=parse_format,
        default="%Y-%m-%d",
        help="Folder name format using strftime (default: %%Y-%%m-%%d). Examples: %%Y/%%m/%%d, %%Y-%%m, %%Y/%%B",
    )
    parser.add_argument(
        "--day-begins",
        type=int,
        default=0,
        choices=range(0, 24),
        metavar="HOUR",
        help='Hour when "day" starts (0-23). Photos before this hour belong to previous day. Useful for events.',
    )
    parser.add_argument(
        "--timezone",
        "-z",
        type=parse_timezone,
        metavar="NAME",
        help="Where the media was taken, such as America/New_York. Converts video times that are stored in UTC.",
    )


def main() -> None:
    """Main entry point for exif-sorter CLI."""
    parser = argparse.ArgumentParser(
        prog="exif-sorter",
        description="Organize photos and videos by EXIF creation date",
    )
    parser.add_argument(
        "--version", "-V", action="version", version=f"%(prog)s {__version__}"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # Sort command
    sort_parser = subparsers.add_parser(
        "sort", help="Sort media files into date-based folders"
    )
    sort_parser.add_argument(
        "source", help="Source directory with unsorted media"
    )
    sort_parser.add_argument(
        "dest", help="Destination directory for sorted files"
    )
    sort_parser.add_argument(
        "--log-file",
        "-l",
        help="Log file path (default: DEST/00_logs/sort_YYYY-MM-DD_HHMMSS.log)",
    )
    sort_parser.add_argument(
        "--copy",
        "-c",
        action="store_true",
        help="Copy files instead of moving (keeps source files)",
    )
    sort_parser.add_argument(
        "--dry-run",
        "-n",
        action="store_true",
        help="Show what would be done without making changes",
    )
    sort_parser.add_argument(
        "--delete-duplicates",
        action="store_true",
        help="Delete a source file if an identical copy is already sorted (default: leave it in the source). Always asks, even with --yes",
    )
    sort_parser.add_argument(
        "--into-albums",
        action="store_true",
        help="Put a file in the album for its day, such as '2023-07-01-05 Beach', if DEST has exactly one (default: a date folder)",
    )
    sort_parser.add_argument(
        "--split-albums",
        action="store_true",
        help="When SOURCE is or contains DEST, also take files out of folders that you named (default: leave albums whole)",
    )
    add_folder_options(sort_parser)
    add_exclude_option(sort_parser)
    sort_parser.add_argument(
        "--from-date",
        type=parse_date,
        help="Only process files from this date (YYYY-MM-DD)",
    )
    sort_parser.add_argument(
        "--to-date",
        type=parse_date,
        help="Only process files up to this date (YYYY-MM-DD)",
    )
    sort_parser.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help="Skip the confirmation prompt (deletion still asks)",
    )
    sort_parser.set_defaults(func=cmd_sort)

    # Audit command
    audit_parser = subparsers.add_parser(
        "audit", help="Find files that are in the wrong date folder"
    )
    audit_parser.add_argument("directory", help="Sorted library to check")
    add_folder_options(audit_parser)
    add_exclude_option(audit_parser)
    audit_parser.add_argument(
        "--fix",
        action="store_true",
        help="Move misplaced files to the right folder (never deletes)",
    )
    audit_parser.add_argument(
        "--split-albums",
        action="store_true",
        help="Also judge files in folders that you named, such as '2023-05-01 Beach' or 'Wedding' (default: leave albums whole)",
    )
    audit_parser.add_argument(
        "--report", "-r", metavar="FILE", help="Write all results to a CSV"
    )
    audit_parser.add_argument(
        "--log-file",
        "-l",
        help="Log file path (default with --fix: DIRECTORY/00_logs/audit_YYYY-MM-DD_HHMMSS.log)",
    )
    audit_parser.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help="Skip confirmation prompt for --fix",
    )
    audit_parser.set_defaults(func=cmd_audit)

    # Clean command
    clean_parser = subparsers.add_parser(
        "clean", help="Remove .DS_Store files from a directory"
    )
    clean_parser.add_argument("directory", help="Directory to clean")
    clean_parser.add_argument(
        "--dry-run",
        "-n",
        action="store_true",
        help="Show what would be removed without deleting",
    )
    clean_parser.add_argument(
        "--yes", "-y", action="store_true", help="Skip confirmation prompt"
    )
    clean_parser.set_defaults(func=cmd_clean)

    # Dedup command
    dedup_parser = subparsers.add_parser(
        "dedup", help="Set aside files that are exact copies of another"
    )
    dedup_parser.add_argument("directory", help="Directory to deduplicate")
    dedup_parser.add_argument(
        "--dry-run",
        "-n",
        action="store_true",
        help="Show what would be removed without deleting",
    )
    dedup_parser.add_argument(
        "--across-folders",
        "-a",
        action="store_true",
        help="Compare all files with each other, not only within each top-level folder",
    )
    duplicates_go = dedup_parser.add_mutually_exclusive_group()
    duplicates_go.add_argument(
        "--quarantine",
        "-q",
        metavar="DIR",
        help="Where duplicates are moved (default: DIRECTORY/00_duplicates)",
    )
    duplicates_go.add_argument(
        "--delete",
        action="store_true",
        help="Permanently delete duplicates. Always asks, even with --yes",
    )
    dedup_parser.add_argument(
        "--log-file",
        "-l",
        help="Log file path (default: DIRECTORY/00_logs/dedup_YYYY-MM-DD_HHMMSS.log)",
    )
    dedup_parser.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help="Skip the confirmation prompt (deletion still asks)",
    )
    add_exclude_option(dedup_parser)
    dedup_parser.set_defaults(func=cmd_dedup)

    # Undo command
    undo_parser = subparsers.add_parser(
        "undo", help="Reverse a sort, audit --fix or dedup from its log file"
    )
    undo_parser.add_argument("log", help="Log file of the run to reverse")
    undo_parser.add_argument(
        "--dry-run",
        "-n",
        action="store_true",
        help="Show what would be restored without making changes",
    )
    undo_parser.add_argument(
        "--yes", "-y", action="store_true", help="Skip confirmation prompt"
    )
    undo_parser.set_defaults(func=cmd_undo)

    args = parser.parse_args()
    # File names can hold bytes that are not text
    if isinstance(sys.stdout, TextIOWrapper):
        sys.stdout.reconfigure(errors="backslashreplace")
    try:
        args.func(args)
    except KeyboardInterrupt:
        print(
            "\nStopped. No file was left half done. Run the command again to "
            "continue, or use 'exif-sorter undo' with the log to go back.",
            file=sys.stderr,
        )
        sys.exit(130)
    except (OSError, RuntimeError, ValueError) as err:
        print(f"exif-sorter: error: {err}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
