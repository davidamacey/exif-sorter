"""Tests for the layer that moves, copies and deletes files."""

from __future__ import annotations

import errno
import os
from pathlib import Path

import pytest

from exif_sorter.utils import fileops
from exif_sorter.utils.fileops import (
    Outcome,
    files_identical,
    iter_files,
    place_file,
    remove_duplicate,
)

from .media import tree


@pytest.fixture
def cross_device(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make a move between source and dest fail as between two drives."""
    real_replace = os.replace

    def replace(src, dst):
        if Path(src).parent != Path(dst).parent:
            raise OSError(errno.EXDEV, "Invalid cross-device link")
        real_replace(src, dst)

    monkeypatch.setattr(fileops.os, "replace", replace)


def test_place_never_overwrites(temp_source_dir: Path, temp_dest_dir: Path):
    (temp_source_dir / "a.jpg").write_text("new")
    (temp_dest_dir / "a.jpg").write_text("old")
    (temp_dest_dir / "a_1.jpg").write_text("older")

    placed = place_file(str(temp_source_dir / "a.jpg"), str(temp_dest_dir))

    assert placed.outcome is Outcome.PLACED
    assert tree(temp_dest_dir) == {
        "a.jpg": b"old",
        "a_1.jpg": b"older",
        "a_2.jpg": b"new",
    }


def test_place_keeps_a_file_that_appears_at_the_last_moment(
    temp_source_dir: Path, temp_dest_dir: Path, monkeypatch
):
    """Another program may take the name between the check and the move."""
    (temp_source_dir / "a.jpg").write_text("mine")
    rival = temp_dest_dir / "a.jpg"
    real_open = os.open

    def open_after_rival(file, *args, **kwargs):
        if file == str(rival) and not rival.exists():
            rival.write_text("theirs")
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(fileops.os, "open", open_after_rival)
    place_file(str(temp_source_dir / "a.jpg"), str(temp_dest_dir))

    assert tree(temp_dest_dir) == {"a.jpg": b"theirs", "a_1.jpg": b"mine"}


def test_cross_device_move(
    temp_source_dir: Path, temp_dest_dir: Path, cross_device
):
    src = temp_source_dir / "a.jpg"
    src.write_text("photo")
    os.utime(src, (1_600_000_000, 1_600_000_000))

    place_file(str(src), str(temp_dest_dir))

    assert not src.exists()
    assert tree(temp_dest_dir) == {"a.jpg": b"photo"}
    assert (temp_dest_dir / "a.jpg").stat().st_mtime == 1_600_000_000


@pytest.mark.parametrize("failure", ["corrupt", "disk full"])
def test_failed_cross_device_move_keeps_the_original(
    temp_source_dir: Path,
    temp_dest_dir: Path,
    cross_device,
    monkeypatch,
    failure: str,
):
    src = temp_source_dir / "a.jpg"
    src.write_text("photo")

    def bad_copy(fsrc, fdst, length=0):
        fdst.write(b"ph")
        if failure == "disk full":
            raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(fileops.shutil, "copyfileobj", bad_copy)
    with pytest.raises(OSError):
        place_file(str(src), str(temp_dest_dir))

    assert src.read_text() == "photo"
    assert tree(temp_dest_dir) == {}


def test_remove_duplicate_needs_a_real_second_copy(temp_source_dir: Path):
    photo = temp_source_dir / "a.jpg"
    photo.write_text("photo")
    link = temp_source_dir / "link.jpg"
    link.symlink_to(photo)
    other = temp_source_dir / "b.jpg"
    other.write_text("PHOTO")
    respelled = f"{temp_source_dir}/./a.jpg"

    for keeper in (link, other, respelled):
        assert remove_duplicate(str(photo), str(keeper)) is False
    gone = str(temp_source_dir / "gone.jpg")
    assert remove_duplicate(str(photo), gone) is False
    assert photo.read_text() == "photo"

    other.write_text("photo")
    assert remove_duplicate(str(photo), str(other)) is True
    assert other.exists() and not photo.exists()


def test_files_identical_reads_everything(temp_source_dir: Path):
    a, b = temp_source_dir / "a", temp_source_dir / "b"
    data = bytearray(5_000_000)
    a.write_bytes(data)
    data[1_500_000] = 1
    b.write_bytes(data)
    assert not files_identical(str(a), str(b))
    assert files_identical(str(a), str(a))


def test_iter_files_skips_hidden_and_links(temp_source_dir: Path):
    (temp_source_dir / ".git").mkdir()
    (temp_source_dir / ".git" / "config").write_text("x")
    (temp_source_dir / ".hidden").write_text("x")
    (temp_source_dir / "a.jpg").write_text("x")
    (temp_source_dir / "link.jpg").symlink_to(temp_source_dir / "a.jpg")
    assert list(iter_files(str(temp_source_dir))) == [
        str(temp_source_dir / "a.jpg")
    ]


def test_share_that_refuses_timestamps_still_works(
    temp_source_dir: Path, temp_dest_dir: Path, cross_device, monkeypatch
):
    def refuse(*args, **kwargs):
        raise PermissionError(errno.EPERM, "Operation not permitted")

    monkeypatch.setattr(fileops.shutil, "copystat", refuse)
    (temp_source_dir / "a.jpg").write_text("photo")
    place_file(str(temp_source_dir / "a.jpg"), str(temp_dest_dir))
    assert tree(temp_dest_dir) == {"a.jpg": b"photo"}


def test_rename_error_is_not_hidden(
    temp_source_dir: Path, temp_dest_dir: Path, monkeypatch
):
    def refuse(src, dst):
        raise PermissionError(errno.EACCES, "Permission denied")

    monkeypatch.setattr(fileops.os, "replace", refuse)
    (temp_source_dir / "a.jpg").write_text("photo")
    with pytest.raises(PermissionError):
        place_file(str(temp_source_dir / "a.jpg"), str(temp_dest_dir))
    assert tree(temp_source_dir) == {"a.jpg": b"photo"}
    assert tree(temp_dest_dir) == {}


def test_hard_link_in_destination_is_the_same_file(
    temp_source_dir: Path, temp_dest_dir: Path
):
    photo = temp_source_dir / "a.jpg"
    photo.write_text("photo")
    os.link(photo, temp_dest_dir / "a.jpg")
    placed = place_file(str(photo), str(temp_dest_dir))
    assert placed.outcome is Outcome.ALREADY_THERE
    assert photo.exists()
