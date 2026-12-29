"""Regression tests for the independent data-loss review of 2.0.0."""

from __future__ import annotations

import errno
import os
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path

import pytest

from exif_sorter import undo as undo_module
from exif_sorter.audit import LibraryAuditor, _is_in_folder, write_report
from exif_sorter.sorter import MediaFileSorter
from exif_sorter.undo import Change, undo
from exif_sorter.utils import fileops
from exif_sorter.utils.duplicates import remove_duplicates_in_directory
from exif_sorter.utils.exif import read_media_dates
from exif_sorter.utils.fileops import (
    fingerprint,
    place_file,
    remove_duplicate,
)
from exif_sorter.utils.folders import folder_for

from .media import make_jpeg, tree


def write(file: Path, text: str | bytes, when: datetime | None = None) -> Path:
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(text.encode() if isinstance(text, str) else text)
    if when:
        os.utime(file, (when.timestamp(), when.timestamp()))
    return file


def test_two_copies_never_delete_each_other(tmp_path: Path):
    """Each file is the duplicate of the other, in two threads at once."""
    for round_ in range(15):
        a = write(tmp_path / f"{round_}a", bytes(3_000_000))
        b = write(tmp_path / f"{round_}b", bytes(3_000_000))
        start = threading.Barrier(2)

        def remove(file: Path, keeper: Path, start=start) -> None:
            start.wait()
            remove_duplicate(str(file), str(keeper))

        threads = [
            threading.Thread(target=remove, args=pair)
            for pair in ((a, b), (b, a))
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert a.exists() + b.exists() == 1


def test_two_processes_never_delete_each_other(tmp_path: Path, monkeypatch):
    """The other process has set the keeper aside: put the file back."""
    a, b = write(tmp_path / "a", "photo"), write(tmp_path / "b", "photo")
    real = fileops.files_identical

    def other_process_acts(x: str, y: str) -> bool:
        b.rename(tmp_path / "b.exif-sorter-removing")
        return real(x, y)

    monkeypatch.setattr(fileops, "files_identical", other_process_acts)
    assert remove_duplicate(str(a), str(b)) is False
    assert a.read_text() == "photo"


def test_read_error_during_removal_puts_the_file_back(
    tmp_path: Path, monkeypatch
):
    a, b = write(tmp_path / "a", "photo"), write(tmp_path / "b", "photo")

    def fail(x: str, y: str) -> bool:
        raise OSError(errno.EIO, "Input/output error")

    monkeypatch.setattr(fileops, "files_identical", fail)
    with pytest.raises(OSError):
        remove_duplicate(str(a), str(b))
    assert set(tree(tmp_path)) == {"a", "b"}


def test_sort_into_itself_with_deletion_keeps_one_copy(tmp_path: Path):
    """v2 candidate: both copies were deleted, each for the other."""
    clip = bytes(20_000_000)
    first = write(tmp_path / "2023-05-01/c.bin", clip, datetime(2023, 5, 2))
    second = write(tmp_path / "2023-05-02/c.bin", clip, datetime(2023, 5, 1))
    sorter = MediaFileSorter(str(tmp_path), str(tmp_path))
    sorter.delete_duplicates = True
    sorter.sort()
    assert sorter.failed_files == []
    assert first.exists() + second.exists() >= 1
    assert set(tree(tmp_path).values()) == {clip}


class TestUndo:
    def test_refuses_a_different_file_with_the_same_name(self, tmp_path):
        dest = write(tmp_path / "lib/a.jpg", "camera 1")
        mark = fingerprint(str(dest))
        dest.write_text("camera 2")
        change = Change("MOVED", str(tmp_path / "in/a.jpg"), str(dest), mark)
        assert undo([change]) == (0, [change.src])
        assert dest.read_text() == "camera 2"

    def test_files_that_swapped_places(self, tmp_path: Path):
        """The log order of different folders is not certain."""
        x = write(tmp_path / "2/a", "one")
        y = write(tmp_path / "3/a", "two")
        changes = [
            Change(
                "MOVED", str(tmp_path / "2/a"), str(y), fingerprint(str(y))
            ),
            Change(
                "MOVED", str(tmp_path / "1/a"), str(x), fingerprint(str(x))
            ),
        ]
        assert undo(changes) == (2, [])
        assert tree(tmp_path) == {"1/a": b"one", "2/a": b"two"}

    def test_refuses_an_unmounted_folder(self, tmp_path: Path, monkeypatch):
        dest = write(tmp_path / "lib/a.jpg", "photo")

        def refuse(folder: str) -> None:
            raise ValueError("inside the container")

        monkeypatch.setattr(undo_module, "check_persistent", refuse)
        with pytest.raises(ValueError):
            undo([Change("MOVED", str(tmp_path / "in/a.jpg"), str(dest))])
        assert dest.exists()

    def test_dry_run_tells_when_a_file_is_gone(self, tmp_path: Path):
        change = Change("MOVED", str(tmp_path / "a"), str(tmp_path / "gone"))
        assert undo([change], dry_run=True) == (0, [change.src])


def test_app_libraries_are_left_whole(tmp_path: Path, capsys):
    source, dest = tmp_path / "in", tmp_path / "out"
    when = datetime(2023, 5, 1, 12)
    write(source / "Photos Library.photoslibrary/db/Photos.sqlite", "d", when)
    write(source / "Photos Library.photoslibrary/originals/1.jpg", "p", when)
    write(source / "Lightroom.lrcat", "catalog", when)
    write(source / "Lightroom Previews.lrdata/x/1.jpg", "p", when)
    before = tree(source)
    write(source / "a.jpg", "photo", when)

    MediaFileSorter(str(source), str(dest)).sort()

    assert tree(source) == before
    assert set(tree(dest)) == {"2023-05-01/a.jpg"}
    assert "Photos Library.photoslibrary" in capsys.readouterr().out


@pytest.fixture
def two_drives(monkeypatch: pytest.MonkeyPatch) -> None:
    real = os.replace

    def replace(src, dst):
        if Path(src).parent != Path(dst).parent:
            raise OSError(errno.EXDEV, "Invalid cross-device link")
        real(src, dst)

    monkeypatch.setattr(fileops.os, "replace", replace)


def test_file_still_being_written_is_not_moved(
    tmp_path: Path, two_drives, monkeypatch
):
    source = write(tmp_path / "in/a.mov", "first part")
    real = fileops._sync_folder

    def upload_continues(folder: str) -> None:
        with open(source, "a") as f:
            f.write(" and the rest")
        real(folder)

    monkeypatch.setattr(fileops, "_sync_folder", upload_continues)
    with pytest.raises(OSError, match="changed"):
        place_file(str(source), str(tmp_path / "out"))
    assert tree(tmp_path) == {"in/a.mov": b"first part and the rest"}


def test_vanished_source_leaves_no_empty_file(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        place_file(str(tmp_path / "gone.jpg"), str(tmp_path / "out"))
    assert tree(tmp_path) == {}


def test_report_and_log_never_replace_a_photo(tmp_path: Path):
    photo = write(tmp_path / "a.jpg", "photo")
    with pytest.raises(FileExistsError):
        write_report([], str(photo))
    for args in (
        ["audit", tmp_path, "--report", photo],
        ["dedup", tmp_path, "-y", "--log-file", photo],
    ):
        result = subprocess.run(
            [sys.executable, "-m", "exif_sorter.cli", *map(str, args)],
            capture_output=True,
            timeout=60,
        )
        assert result.returncode == 1
        assert photo.read_text() == "photo"


def test_piped_word_does_not_delete(tmp_path: Path):
    write(tmp_path / "a.jpg", "photo")
    write(tmp_path / "a (1).jpg", "photo")
    result = subprocess.run(
        [sys.executable, "-m", "exif_sorter.cli", "dedup", str(tmp_path)]
        + ["--delete", "--yes"],
        input=b"delete\n",
        capture_output=True,
        timeout=60,
    )
    assert result.returncode == 1
    assert set(tree(tmp_path)) == {"a.jpg", "a (1).jpg"}


def test_day_begins_needs_a_known_time():
    """A file name with only a date is not a photo from midnight."""
    assert folder_for(datetime(2023, 12, 25), "%Y-%m-%d", 4) == "2023-12-25"
    late = datetime(2023, 12, 25, 0, 30)
    assert folder_for(late, "%Y-%m-%d", 4) == "2023-12-24"


class TestSidecars:
    def test_dedup_keeps_the_photo_that_has_an_edit(self, tmp_path: Path):
        library = tmp_path / "lib"
        write(library / "2023/IMG_1.jpg", "photo")
        write(library / "2023/b/IMG_1.jpg", "photo")
        write(library / "2023/b/IMG_1.AAE", "edit")
        remove_duplicates_in_directory(str(library), delete=True)
        assert set(tree(library)) == {"2023/b/IMG_1.jpg", "2023/b/IMG_1.AAE"}

    def test_dedup_keeps_both_edits(self, tmp_path: Path):
        library = tmp_path / "lib"
        for folder in "ab":
            write(library / "x" / folder / "IMG_1.jpg", "photo")
            write(library / "x" / folder / "IMG_1.AAE", f"edit {folder}")
        before = tree(library)
        remove_duplicates_in_directory(str(library), delete=True)
        assert tree(library) == before

    def test_dedup_removes_a_full_copy(self, tmp_path: Path):
        library = tmp_path / "lib"
        for folder in "ab":
            write(library / "x" / folder / "IMG_1.jpg", "photo")
            write(library / "x" / folder / "IMG_1.AAE", "edit")
        remove_duplicates_in_directory(str(library), delete=True)
        assert set(tree(library)) == {"x/a/IMG_1.jpg", "x/a/IMG_1.AAE"}

    @pytest.mark.parametrize("command", ["sort", "audit"])
    def test_edit_follows_a_renamed_photo(self, tmp_path: Path, command: str):
        library, day = tmp_path / "lib", "2023:05:01 10:00:00"
        source = library / "wrong" if command == "audit" else tmp_path / "in"
        make_jpeg(library / "2023-05-01/IMG_1.jpg", day, "first")
        write(library / "2023-05-01/IMG_1.AAE", "first edit")
        make_jpeg(source / "IMG_1.jpg", day, "second")
        write(source / "IMG_1.AAE", "second edit")
        write(source / "IMG_1.jpg.xmp", "second xmp")

        if command == "sort":
            MediaFileSorter(str(source), str(library)).sort()
        else:
            auditor = LibraryAuditor(str(library))
            auditor.fix(auditor.audit())

        result = tree(library / "2023-05-01")
        assert result["IMG_1.AAE"] == b"first edit"
        assert result["IMG_1_1.AAE"] == b"second edit"
        assert result["IMG_1_1.jpg.xmp"] == b"second xmp"
        assert len(result) == 5


@pytest.mark.parametrize(
    "folder,expected",
    [
        ("2023-05-01", True),
        ("2023-05-01圣诞", True),
        ("2023-05-01b", True),
        ("2023-05-01 Beach/raw", True),
        ("2023-05-011", False),
        ("2023-05-02", False),
        ("Wedding/raw", False),
    ],
)
def test_labels_in_folder_names(folder: str, expected: bool):
    assert _is_in_folder(folder, "2023-05-01") is expected


def test_unusual_dates_and_names(tmp_path: Path):
    early = make_jpeg(tmp_path / "early.jpg", "0001:01:01 01:00:00")
    odd = os.fsencode(tmp_path) + b"/caf\xe9.jpg"
    photo = make_jpeg(tmp_path / "x.jpg", "2023:05:01 10:00:00")
    try:
        os.rename(photo, odd)
    except OSError:
        pytest.skip("This filesystem only takes UTF-8 names")
    files = [str(early), os.fsdecode(odd)]
    dates = read_media_dates(files)
    assert not dates[files[0]].reliable
    assert dates[files[1]].dt == datetime(2023, 5, 1, 10)
    assert dates[files[1]].reliable
    LibraryAuditor(str(tmp_path), day_begins=4).audit()
