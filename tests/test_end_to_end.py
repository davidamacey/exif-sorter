"""Run the real command line on real media files with real exiftool."""

from __future__ import annotations

import csv
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from exiftool import ExifToolHelper

from exif_sorter import sorter
from exif_sorter.cli import main
from exif_sorter.utils.exif import _resolve, read_media_dates

from .media import make_jpeg, make_video, tree


@pytest.fixture(autouse=True)
def work_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Run in an empty folder, on a machine set to UTC."""
    folder = tmp_path / "cwd"
    folder.mkdir()
    monkeypatch.chdir(folder)
    monkeypatch.setenv("TZ", "UTC")
    monkeypatch.setattr("builtins.input", lambda _: "delete")
    monkeypatch.setattr("exif_sorter.cli.is_terminal", lambda: True)
    if sys.platform != "win32":
        time.tzset()
    yield folder
    monkeypatch.undo()
    if sys.platform != "win32":
        time.tzset()


def run(monkeypatch: pytest.MonkeyPatch, *args: object) -> int:
    """Run exif-sorter and return its exit code."""
    monkeypatch.setattr(sys, "argv", ["exif-sorter", *map(str, args)])
    try:
        main()
    except SystemExit as e:
        return int(e.code or 0)
    return 0


def names(directory: Path) -> set[str]:
    return set(tree(directory))


class TestSort:
    def test_dry_run_changes_nothing(
        self, temp_source_dir: Path, temp_dest_dir: Path, monkeypatch
    ):
        """v1.1.1 deleted the source file when a copy was already sorted."""
        photo = make_jpeg(temp_source_dir / "a.jpg", "2023:05:01 10:00:00")
        done = temp_dest_dir / "2023-05-01" / "a.jpg"
        done.parent.mkdir()
        done.write_bytes(photo.read_bytes())
        make_jpeg(temp_source_dir / "b.jpg", "2023:05:02 10:00:00")
        (temp_source_dir / ".DS_Store").write_text("x")
        before = tree(temp_source_dir), tree(temp_dest_dir)

        code = run(
            monkeypatch, "sort", temp_source_dir, temp_dest_dir, "--dry-run"
        )

        assert code == 0
        assert (tree(temp_source_dir), tree(temp_dest_dir)) == before

    @pytest.mark.parametrize("spelling", ["{0}", "{0}/", "{0}/../library"])
    def test_sort_library_into_itself(
        self, tmp_path: Path, monkeypatch, spelling: str
    ):
        """v1.1.1 deleted the only copy when the paths were spelled apart."""
        library = tmp_path / "library"
        make_jpeg(library / "2023-05-01" / "ok.jpg", "2023:05:01 10:00:00")
        make_jpeg(library / "2023-05-01" / "bad.jpg", "2023:06:09 10:00:00")
        note = library / "00_no_date_found" / "nodate.jpg"
        make_jpeg(note, modified=datetime(2020, 1, 2, 12))

        for _ in range(2):
            code = run(
                monkeypatch,
                *("sort", library, spelling.format(library), "--yes"),
            )
            assert code == 0
            assert names(library) == {
                "2023-05-01/ok.jpg",
                "2023-06-09/bad.jpg",
                "2020-01-02/nodate.jpg",
            }

    def test_symlinked_destination(self, tmp_path: Path, monkeypatch):
        library = tmp_path / "library"
        make_jpeg(library / "2023-05-01" / "a.jpg", "2023:05:01 10:00:00")
        (tmp_path / "link").symlink_to(library)
        run(monkeypatch, "sort", library, tmp_path / "link", "--yes")
        assert names(library) == {"2023-05-01/a.jpg"}

    def test_name_collisions_keep_every_photo(
        self, temp_source_dir: Path, temp_dest_dir: Path, monkeypatch
    ):
        contents = set()
        for i in range(12):
            photo = make_jpeg(
                temp_source_dir / f"card{i}" / "IMG_1.jpg",
                "2023:05:01 10:00:00",
                content=f"shot {i % 6}",
            )
            contents.add(photo.read_bytes())

        assert (
            run(
                monkeypatch,
                *("sort", temp_source_dir, temp_dest_dir, "-y"),
                "--delete-duplicates",
            )
            == 0
        )

        result = tree(temp_dest_dir)
        assert set(result.values()) == contents
        assert len(result) == len(contents) == 6
        assert not temp_source_dir.joinpath("card0").exists()

    def test_copy_leaves_source_untouched(
        self, temp_source_dir: Path, temp_dest_dir: Path, monkeypatch
    ):
        make_jpeg(temp_source_dir / "a.jpg", "2023:05:01 10:00:00")
        (temp_source_dir / ".DS_Store").write_text("x")
        before = tree(temp_source_dir)
        run(monkeypatch, "sort", temp_source_dir, temp_dest_dir, "--copy")
        assert tree(temp_source_dir) == before
        assert names(temp_dest_dir) == {"2023-05-01/a.jpg"}

    def test_date_sources(
        self, temp_source_dir: Path, temp_dest_dir: Path, monkeypatch
    ):
        src, old = temp_source_dir, datetime(2024, 9, 9, 12)
        make_jpeg(src / "IMG-20191225-WA0001.jpg", modified=old)
        make_jpeg(src / "FB_1703512345678.jpg", modified=old)
        make_jpeg(src / "IMG_1.jpg", "2023:05:01 10:00:00")
        aae = src / "IMG_1.AAE"
        aae.write_text("<plist/>")
        os.utime(aae, (old.timestamp(), old.timestamp()))
        utc = datetime(2023, 7, 5, 2, 30)
        make_video(src / "utc.mov", utc)
        make_video(src / "iphone.mov", utc, "2023:07:04 22:30:00-04:00")

        run(
            monkeypatch,
            *("sort", src, temp_dest_dir, "-y", "-z", "America/New_York"),
        )

        assert names(temp_dest_dir) == {
            "2019-12-25/IMG-20191225-WA0001.jpg",
            "2024-09-09/FB_1703512345678.jpg",
            "2023-05-01/IMG_1.jpg",
            "2023-05-01/IMG_1.AAE",
            "2023-07-04/utc.mov",
            "2023-07-04/iphone.mov",
        }

    def test_format_day_begins_and_range(
        self, temp_source_dir: Path, temp_dest_dir: Path, monkeypatch
    ):
        make_jpeg(temp_source_dir / "party.jpg", "2024:01:01 02:00:00")
        make_jpeg(temp_source_dir / "later.jpg", "2024:01:01 12:00:00")
        run(
            monkeypatch,
            *("sort", temp_source_dir, temp_dest_dir, "-y"),
            *("--format", "%Y/%m", "--day-begins", 4),
            *("--to-date", "2023-12-31"),
        )
        assert names(temp_dest_dir) == {"2023/12/party.jpg"}
        assert names(temp_source_dir) == {"later.jpg"}

    def test_failure_leaves_file_and_is_reported(
        self, temp_source_dir: Path, temp_dest_dir: Path, monkeypatch
    ):
        make_jpeg(temp_source_dir / "a.jpg", "2023:05:01 10:00:00")
        make_jpeg(temp_source_dir / "b.jpg", "2023:05:02 10:00:00")
        (temp_dest_dir / "2023-05-01").write_text("a file, not a folder")

        # A separate process: logging is set up once per process
        result = subprocess.run(
            [sys.executable, "-m", "exif_sorter.cli", "sort"]
            + [str(temp_source_dir), str(temp_dest_dir), "-y", "-l", "x.log"],
            timeout=60,
        )

        assert result.returncode == 1
        assert names(temp_source_dir) == {"a.jpg"}
        log = Path("x.log").read_text()
        assert "Left in place" in log
        assert "MOVED" in log and "b.jpg" in log
        assert "Failed and left in place: 1" in log

    @pytest.mark.skipif(
        sys.platform == "win32", reason="Windows refuses such file names"
    )
    def test_line_break_in_name_is_not_an_exiftool_option(
        self, temp_source_dir: Path, temp_dest_dir: Path, monkeypatch
    ):
        victim = make_jpeg(temp_source_dir / "a.jpg", "2023:05:01 10:00:00")
        original = victim.read_bytes()
        evil = temp_source_dir / "x\n-EXIF:all=\n-overwrite_original\ny.jpg"
        evil.write_bytes(original)
        run(monkeypatch, "sort", temp_source_dir, temp_dest_dir, "-y")
        assert set(tree(temp_dest_dir).values()) == {original}
        assert len(tree(temp_dest_dir)) == 2

    @pytest.mark.parametrize("bad", ["/%Y", "../%Y", "", "."])
    def test_format_must_stay_inside_destination(
        self, temp_source_dir: Path, temp_dest_dir: Path, monkeypatch, bad
    ):
        code = run(
            monkeypatch,
            *("sort", temp_source_dir, temp_dest_dir, "-y", "-f", bad),
        )
        assert code == 2

    def test_missing_source_is_a_clear_error(
        self, tmp_path: Path, monkeypatch, capsys
    ):
        code = run(monkeypatch, "sort", tmp_path / "nope", tmp_path, "-y")
        assert code == 1
        assert "does not exist" in capsys.readouterr().err


class TestDedup:
    def test_sampled_hash_is_not_enough(self, tmp_path: Path, monkeypatch):
        """v1.1.1 deleted a file that differed between the samples."""
        folder = tmp_path / "lib" / "2023"
        folder.mkdir(parents=True)
        data = bytearray(5_000_000)
        (folder / "a.mov").write_bytes(data)
        (folder / "a copy.mov").write_bytes(data)
        data[1_000_000] = 1
        (folder / "other.mov").write_bytes(data)

        assert (
            run(monkeypatch, "dedup", tmp_path / "lib", "-y", "--delete") == 0
        )
        assert names(folder) == {"a.mov", "other.mov"}

    def test_links_empty_files_and_sidecars_are_kept(
        self, tmp_path: Path, monkeypatch
    ):
        folder = tmp_path / "lib" / "2023"
        make_jpeg(folder / "a_long_name.jpg")
        (folder / "l.jpg").symlink_to("a_long_name.jpg")
        os.link(folder / "a_long_name.jpg", folder / "hard.jpg")
        for name in ("e1.jpg", "e2.jpg"):
            (folder / name).touch()
        for name in ("IMG_1.AAE", "IMG_2.AAE"):
            (folder / name).write_text("same edit")
        before = names(folder)
        run(monkeypatch, "dedup", tmp_path / "lib", "-y", "--delete")
        assert names(folder) == before
        assert len(before) == 7

    def test_scope(self, tmp_path: Path, monkeypatch):
        library = tmp_path / "lib"
        for name in ("a.jpg", "a (1).jpg", "x/a.jpg", "y/a.jpg"):
            make_jpeg(library / name)
        run(monkeypatch, "dedup", library, "-y")
        aside = {"00_duplicates/a (1).jpg"}
        assert names(library) == {"a.jpg", "x/a.jpg", "y/a.jpg"} | aside
        run(monkeypatch, "dedup", library, "-y", "--across-folders")
        aside |= {"00_duplicates/x/a.jpg", "00_duplicates/y/a.jpg"}
        assert names(library) == {"a.jpg"} | aside
        # Nothing more to do, and set-aside files are not looked at again
        run(monkeypatch, "dedup", library, "-y", "--across-folders")
        assert names(library) == {"a.jpg"} | aside

    def test_quarantine(self, tmp_path: Path, monkeypatch):
        library, trash = tmp_path / "lib", tmp_path / "trash"
        make_jpeg(library / "x" / "a.jpg")
        make_jpeg(library / "x" / "a copy.jpg")
        inside = library / "trash"
        assert run(monkeypatch, "dedup", library, "-y", "-q", inside) == 1
        assert len(tree(library)) == 2
        assert run(monkeypatch, "dedup", library, "-y", "-q", trash) == 0
        assert names(library) == {"x/a.jpg"}
        assert names(trash) == {"x/a copy.jpg"}


class TestAudit:
    @pytest.fixture
    def library(self, tmp_path: Path) -> Path:
        lib = tmp_path / "library"
        day = "2023:05:01 10:00:00"
        make_jpeg(lib / "2023-05-01" / "ok.jpg", day)
        make_jpeg(lib / "2023-05-01 Beach" / "label.jpg", day)
        make_jpeg(lib / "2023-05-01" / "raw" / "below.jpg", day)
        make_jpeg(lib / "2023-06-09" / "wrong.jpg", day)
        make_jpeg(lib / "2023-06-09" / "ok.jpg", day)  # same as ok.jpg
        make_jpeg(lib / "2010-01-01" / "scan.jpg")  # only a file date
        make_video(lib / "2023-07-04" / "v.mov", datetime(2023, 7, 5, 2, 30))
        make_video(lib / "2023-07-05" / "w.mov", datetime(2023, 7, 5, 2, 31))
        (lib / "2023-06-09" / "notes.txt").write_text("not media")
        return lib

    def test_report_only(self, library: Path, monkeypatch, work_dir: Path):
        before = tree(library)
        assert run(monkeypatch, "audit", library, "--report", "r.csv") == 0
        assert tree(library) == before

        with open(work_dir / "r.csv", newline="") as f:
            rows = {
                Path(r["file"]).relative_to(library).as_posix(): r["status"]
                for r in csv.DictReader(f)
            }
        assert rows == {
            "2023-05-01/ok.jpg": "ok",
            "2023-05-01 Beach/label.jpg": "ok",
            "2023-05-01/raw/below.jpg": "ok",
            "2023-06-09/wrong.jpg": "misplaced",
            "2023-06-09/ok.jpg": "misplaced",
            "2010-01-01/scan.jpg": "uncertain",
            # The UTC day matches one folder; without a zone neither moves
            "2023-07-04/v.mov": "uncertain",
            "2023-07-05/w.mov": "ok",
        }

    def test_fix(self, library: Path, monkeypatch):
        before = tree(library)
        args = ("audit", library, "--fix", "-y", "-z", "America/New_York")
        assert run(monkeypatch, *args) == 0

        after = tree(library)
        assert sorted(after.values()) == sorted(before.values())
        assert names(library) - set(before) == {
            "2023-05-01/wrong.jpg",
            "2023-07-04/w.mov",
        }
        # The identical copy is reported, never deleted
        assert "2023-06-09/ok.jpg" in after

    @pytest.mark.parametrize("fmt", ["%Y/%m/", "./%Y//%m", "%Y/%m/."])
    def test_fix_keeps_albums_however_the_format_is_written(
        self, tmp_path: Path, monkeypatch, fmt: str
    ):
        """#12: a trailing slash moved photos out of labeled albums."""
        lib = tmp_path / "library"
        make_jpeg(lib / "2023/05 Beach/20230501.jpg")
        make_jpeg(lib / "2023/05/01/20230501_raw.jpg")
        make_jpeg(lib / "2023/06/20230501_other.jpg")

        args = ("audit", lib, "--format", fmt, "--fix", "-y")
        assert run(monkeypatch, *args) == 0
        assert names(lib) == {
            "2023/05 Beach/20230501.jpg",
            "2023/05/01/20230501_raw.jpg",
            "2023/05/20230501_other.jpg",
        }

    @pytest.mark.parametrize("pattern", ["./Wedding", "Trips//Wedding/"])
    def test_fix_keeps_excluded_albums_however_they_are_written(
        self, tmp_path: Path, monkeypatch, pattern: str
    ):
        lib = tmp_path / "library"
        album = os.path.normpath(pattern)
        make_jpeg(lib / album / "20230501.jpg")
        before = tree(lib)
        args = ("audit", lib, "--exclude", pattern, "--fix", "-y")
        assert run(monkeypatch, *args) == 0
        assert names(lib) == set(before)

    def test_fix_needs_confirmation(self, library: Path, monkeypatch):
        def no_terminal(_):
            raise EOFError

        monkeypatch.setattr("builtins.input", no_terminal)
        before = tree(library)
        assert run(monkeypatch, "audit", library, "--fix") == 1
        assert tree(library) == before


def test_clean_dry_run(tmp_path: Path, monkeypatch):
    (tmp_path / "x").mkdir()
    store = tmp_path / "x" / ".DS_Store"
    store.write_text("x")
    run(monkeypatch, "clean", tmp_path, "--dry-run")
    assert store.exists()
    assert run(monkeypatch, "clean", tmp_path) == 1
    assert store.exists()
    run(monkeypatch, "clean", tmp_path, "-y")
    assert not store.exists()


class TestUndo:
    def cli(self, *args: object) -> int:
        """Run in a separate process at a terminal, typing "delete"."""
        if sys.platform == "win32":  # It has no pty
            code = (
                "from exif_sorter import cli; "
                "cli.is_terminal = lambda: True; cli.main()"
            )
            return subprocess.run(
                [sys.executable, "-c", code, *map(str, args)],
                input=b"delete\n",
                timeout=60,
            ).returncode
        import pty

        keyboard, terminal = pty.openpty()
        os.write(keyboard, b"delete\n")
        try:
            return subprocess.run(
                [sys.executable, "-m", "exif_sorter.cli", *map(str, args)],
                stdin=terminal,
                timeout=60,
            ).returncode
        finally:
            os.close(keyboard)
            os.close(terminal)

    def test_undo_sort(self, temp_source_dir: Path, temp_dest_dir: Path):
        src = temp_source_dir
        make_jpeg(src / "a" / "IMG_1.jpg", "2023:05:01 10:00:00", "one")
        make_jpeg(src / "b" / "IMG_1.jpg", "2023:05:01 10:00:00", "two")
        make_jpeg(src / "c" / "IMG_1.jpg", "2023:05:01 10:00:00", "two")
        odd = "é.jpg" if sys.platform == "win32" else "é -> \n.jpg"
        make_jpeg(src / odd, "2023:05:02 10:00:00")
        before = tree(src)

        delete = "--delete-duplicates"
        assert self.cli("sort", src, temp_dest_dir, "-y", delete) == 0
        assert len(tree(temp_dest_dir)) == 3 and not tree(src)
        (log,) = (temp_dest_dir / "00_logs").iterdir()
        assert self.cli("undo", log, "--dry-run") == 0
        assert not tree(src)
        assert self.cli("undo", log, "-y") == 0
        assert tree(src) == before
        assert not tree(temp_dest_dir)

    @pytest.mark.parametrize("mode", ["default", "quarantine", "delete"])
    def test_undo_dedup(self, tmp_path: Path, mode: str):
        library = tmp_path / "lib"
        for name in ("a.jpg", "a (1).jpg", "a (2).jpg"):
            make_jpeg(library / name)
        before = tree(library)
        extra = {
            "default": [],
            "quarantine": ["-q", tmp_path / "trash"],
            "delete": ["--delete"],
        }[mode]
        assert self.cli("dedup", library, "-y", "-l", "d.log", *extra) == 0
        left = {n for n in names(library) if "00_dup" not in n}
        assert left == {"a.jpg"}
        assert self.cli("undo", "d.log", "-y") == 0
        assert tree(library) == before

    def test_undo_never_overwrites(
        self, temp_source_dir: Path, temp_dest_dir: Path
    ):
        photo = make_jpeg(temp_source_dir / "a.jpg", "2023:05:01 10:00:00")
        self.cli("sort", temp_source_dir, temp_dest_dir, "-y", "-l", "s.log")
        photo.write_text("new file")
        assert self.cli("undo", "s.log", "-y") == 1
        assert photo.read_text() == "new file"
        assert names(temp_dest_dir) == {"2023-05-01/a.jpg"}


def test_clean_reports_failure(tmp_path: Path, monkeypatch):
    store = tmp_path / ".DS_Store"
    store.write_text("x")

    def refuse(_):
        raise PermissionError("read-only share")

    monkeypatch.setattr("exif_sorter.utils.dsstore.remove", refuse)
    assert run(monkeypatch, "clean", tmp_path, "-y") == 1
    assert store.exists()


@pytest.mark.skipif(
    sys.platform in ("darwin", "win32"),
    reason="macOS and Windows refuse such file names",
)
def test_sort_finishes_with_an_extension_that_is_not_text(
    temp_source_dir: Path, temp_dest_dir: Path, monkeypatch
):
    """The summary could not be written to the log, so sort failed."""
    folder = temp_source_dir / "sub"
    folder.mkdir()
    (folder / os.fsdecode(b"IMG_20230501.\xff")).write_bytes(b"x")
    assert run(monkeypatch, "sort", temp_source_dir, temp_dest_dir, "-y") == 0
    (log,) = (temp_dest_dir / "00_logs").iterdir()
    assert "Files found: 1" in log.read_text("utf-8")
    assert not folder.exists()


def test_exclude_and_system_folders(
    temp_source_dir: Path, temp_dest_dir: Path, monkeypatch
):
    skipped = {
        "@eaDir/a.jpg/SYNOPHOTO_THUMB_M.jpg",
        "#recycle/old.jpg",
        "Albums/x.jpg",
        "sub/raw/y.jpg",
        "z.JPEG",
    }
    for name in (*skipped, "a.jpg", "sub/b.jpg"):
        make_jpeg(temp_source_dir / name, content=name)
    run(
        monkeypatch,
        *("sort", temp_source_dir, temp_dest_dir, "-y"),
        *("-x", "albums/", "-x", "sub/raw", "-x", "*.jpeg"),
    )
    assert names(temp_source_dir) == skipped
    assert {Path(n).name for n in names(temp_dest_dir)} == {"a.jpg", "b.jpg"}


class TestFailures:
    """A problem with one file is reported and never costs a file."""

    def test_audit_fix_blocked_folder(self, tmp_path: Path, monkeypatch):
        library = tmp_path / "library"
        make_jpeg(library / "2023-06-09" / "a.jpg", "2023:05:01 10:00:00")
        (library / "2023-05-01").write_text("a file, not a folder")
        before = tree(library)
        assert run(monkeypatch, "audit", library, "--fix", "-y") == 1
        assert tree(library) == before

    def test_dedup_unreadable_file(self, tmp_path: Path, monkeypatch):
        library = tmp_path / "library"
        make_jpeg(library / "a.jpg")
        locked = make_jpeg(library / "a (1).jpg")

        def refuse(file, **kwargs):
            raise PermissionError(f"Permission denied: {file}")

        monkeypatch.setattr("exif_sorter.utils.duplicates.hashfile", refuse)
        assert run(monkeypatch, "dedup", library, "-y") == 1
        assert locked.exists()

    def test_dedup_blocked_quarantine(self, tmp_path: Path, monkeypatch):
        library, trash = tmp_path / "library", tmp_path / "trash"
        make_jpeg(library / "a.jpg")
        make_jpeg(library / "a (1).jpg")
        trash.write_text("a file, not a folder")
        before = tree(library)
        assert run(monkeypatch, "dedup", library, "-y", "-q", trash) == 1
        assert tree(library) == before

    def test_quarantine_that_has_the_file_already(
        self, tmp_path: Path, monkeypatch
    ):
        library, trash = tmp_path / "library", tmp_path / "trash"
        make_jpeg(library / "a.jpg")
        make_jpeg(library / "a (1).jpg")
        make_jpeg(trash / "a (1).jpg")
        run(monkeypatch, "dedup", library, "-y", "-q", trash)
        assert names(library) == {"a.jpg", "a (1).jpg"}

    @pytest.mark.parametrize(
        "args",
        [
            ["dedup", "missing", "-y"],
            ["audit", "missing"],
            ["undo", "missing.log"],
            ["clean", "missing", "-y"],
            ["sort", ".", "out", "-z", "Mars/Base"],
            ["sort", ".", "out", "--from-date=2024-01-02"]
            + ["--to-date=2024-01-01"],
            ["dedup", ".", "--delete", "--quarantine", "x"],
        ],
    )
    def test_bad_arguments(self, monkeypatch, capsys, args: list[str]):
        assert run(monkeypatch, *args) in (1, 2)
        assert "error" in capsys.readouterr().err

    def test_undo_log_without_changes(self, monkeypatch, work_dir: Path):
        log = work_dir / "x.log"
        log.write_text('t - INFO - MOVED: "broken\nFiles found: 0\n')
        assert run(monkeypatch, "undo", log, "-y") == 0

    def test_undo_declined_and_missing(self, monkeypatch, work_dir: Path):
        log = work_dir / "x.log"
        log.write_text('t - INFO - MOVED: "/no/a.jpg" -> "/no/b.jpg"\n')
        monkeypatch.setattr("builtins.input", lambda _: "n")
        assert run(monkeypatch, "undo", log) == 1
        assert run(monkeypatch, "undo", log, "-y") == 1


def test_dates_of_gopro_and_unset_clock(tmp_path: Path):
    """GoPro stores local time; 1970 means the clock was never set."""
    new_york = ZoneInfo("America/New_York")
    video = {"QuickTime:CreateDate": "2023:07:05 02:30:00"}
    gopro = {**video, "QuickTime:HandlerDescription": "GoPro AVC"}
    assert _resolve("v.mp4", video, new_york).dt == datetime(
        2023, 7, 4, 22, 30
    )
    assert not _resolve("v.mp4", video, None).reliable
    result = _resolve("v.mp4", gopro, new_york)
    assert result.dt == datetime(2023, 7, 5, 2, 30) and result.reliable
    unset = {"QuickTime:CreateDate": "1970:01:01 00:00:00"}
    assert _resolve("v.mp4", unset, None).dt is None


def test_file_date_follows_timezone(tmp_path: Path):
    tags = {"File:FileModifyDate": "2023:07:05 02:30:00+00:00"}
    result = _resolve("a.jpg", tags, ZoneInfo("America/New_York"))
    assert result.dt == datetime(2023, 7, 4, 22, 30)
    assert not result.reliable


def test_exiftool_crash_on_a_batch_reads_files_one_by_one(
    tmp_path: Path, monkeypatch
):
    good = str(make_jpeg(tmp_path / "a.jpg", "2023:05:01 10:00:00"))
    bad = str(make_jpeg(tmp_path / "bad_20230502.jpg", "2020:01:01 10:00:00"))
    real = ExifToolHelper.get_metadata

    def crash(self, files, params=None):
        if any("bad" in f for f in files):
            raise RuntimeError("exiftool died")
        return real(self, files, params=params)

    monkeypatch.setattr(ExifToolHelper, "get_metadata", crash)
    dates = read_media_dates([good, bad])
    assert dates[good].dt == datetime(2023, 5, 1, 10)
    assert dates[bad].dt == datetime(2023, 5, 2)


def test_ctrl_c_in_the_middle_keeps_every_file(
    temp_source_dir: Path, temp_dest_dir: Path, monkeypatch, capsys
):
    for i in range(20):
        (temp_source_dir / f"IMG_202301{i + 1:02}.jpg").write_text(str(i))
    before = sorted(tree(temp_source_dir).values())
    real = sorter.place_file

    def interrupted(file, *args, **kwargs):
        if file.endswith("10.jpg"):
            raise KeyboardInterrupt
        return real(file, *args, **kwargs)

    monkeypatch.setattr(sorter, "place_file", interrupted)
    assert run(monkeypatch, "sort", temp_source_dir, temp_dest_dir, "-y") == (
        130
    )
    assert "Stopped" in capsys.readouterr().err
    left = tree(temp_source_dir)
    assert "IMG_20230110.jpg" in left
    assert sorted([*left.values(), *tree(temp_dest_dir).values()]) == before
