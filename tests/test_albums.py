"""Folders that a person named stay whole, whichever command runs."""

from __future__ import annotations

import csv
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

import pytest

from exif_sorter.cli import main
from exif_sorter.utils.folders import album_days, is_album, is_dated_album

from .media import make_jpeg, tree

# Windows spells it differently
UNPADDED_DAY = "%#d" if sys.platform == "win32" else "%-d"
DAY1, DAY3 = "2018:07:01 10:00:00", "2018:07:03 10:00:00"

ALBUMS = [
    "2018-07-01 Reunion",
    "2018-07-01-05 Beach Week",
    "2018-07-01-5-12 Road Trip",
    "2018-07- 01 Typo",
    "2018-07-01_05 Lake",
    "2018-07-01-05",
    "2018_07_01 Party",
    "2018-07 Summer",
    "2018/07 Summer",
]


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


@pytest.mark.parametrize(
    "album",
    [
        *ALBUMS,
        "Wedding",
        "Wedding/raw",
        "00_Best",
        "DCIM/100APPLE",
        "2018/July",
    ],
)
def test_audit_fix_keeps_albums(tmp_path: Path, monkeypatch, album: str):
    lib = tmp_path / "lib"
    make_jpeg(lib / album / "a.jpg", DAY3)
    make_jpeg(lib / "2018-07-02" / "wrong.jpg", DAY3, "wrong")
    report = tmp_path / "r.csv"
    args = ("audit", lib, "--fix", "-y", "--report", report)
    assert run(monkeypatch, *args) == 0
    assert names(lib) == {f"{album}/a.jpg", "2018-07-03/wrong.jpg"}
    with open(report, newline="") as f:
        assert {r["status"] for r in csv.DictReader(f)} == {
            "album",
            "misplaced",
        }


def test_audit_split_albums(tmp_path: Path, monkeypatch):
    lib = tmp_path / "lib"
    make_jpeg(lib / "2018-07-01-05 Beach" / "a.jpg", DAY1)
    make_jpeg(lib / "2018-07-01-05 Beach" / "b.jpg", DAY3)
    args = ("audit", lib, "--fix", "-y", "--split-albums")
    assert run(monkeypatch, *args) == 0
    assert names(lib) == {"2018-07-01-05 Beach/a.jpg", "2018-07-03/b.jpg"}


@pytest.mark.parametrize(
    "folder",
    ["2018-07-02", "2018/07/02", "20180702", "2018", "", "00_no_date_found"],
)
def test_audit_fix_moves_from_plain_date_folders(
    tmp_path: Path, monkeypatch, folder: str
):
    lib = tmp_path / "lib"
    make_jpeg(lib / folder / "a.jpg", DAY3)
    assert run(monkeypatch, "audit", lib, "--fix", "-y") == 0
    assert names(lib) == {"2018-07-03/a.jpg"}


@pytest.mark.parametrize(
    ("folder", "date_format", "expected"),
    [
        ("2018/July", "%Y/%B", False),
        ("2018/july", "%Y/%B", False),
        ("2018/July Beach", "%Y/%B", True),
        ("2018/2018-07-01", "%Y/%Y-%m-%d", False),
        ("1 July 2018", f"{UNPADDED_DAY} %B %Y", False),
        ("Photos/2018", "Photos/%Y", False),
        ("Photos/2018 Beach", "Photos/%Y", True),
        ("2018-07-01 Sunday", "%Y-%m-%d %A", False),
        ("2018-07-01 Beach", "%Y-%m-%d %A", True),
        ("2018-07-01/Beach", "%Y-%m-%d", True),
        (".", "%Y-%m-%d", False),
        ("00_no_date_found", "%Y-%m-%d", False),
    ],
)
def test_is_album(folder: str, date_format: str, expected: bool):
    assert is_album(folder, date_format) is expected


@pytest.mark.parametrize("folder", ALBUMS)
def test_is_dated_album(folder: str):
    assert is_dated_album(folder, "%Y-%m-%d")


@pytest.mark.parametrize("folder", ["2018-07-01/raw", "Wedding", "2018-07-01"])
def test_is_not_dated_album(folder: str):
    assert not is_dated_album(folder, "%Y-%m-%d")


@pytest.mark.parametrize("album", [*ALBUMS, "Wedding"])
@pytest.mark.parametrize("mode", ["", "--copy", "--dry-run"])
def test_sort_finds_a_copy_in_an_album(
    tmp_path: Path, monkeypatch, album: str, mode: str
):
    lib, card = tmp_path / "lib", tmp_path / "card"
    done = make_jpeg(lib / album / "IMG_1.JPG", DAY3)
    card.mkdir()
    (card / "IMG_1.JPG").write_bytes(done.read_bytes())
    make_jpeg(card / "x" / "IMG_1.JPG", DAY3, "another photo, same name")
    args = ["sort", card, lib, "-y", *([mode] if mode else [])]
    assert run(monkeypatch, *args) == 0
    new = set() if mode == "--dry-run" else {"2018-07-03/IMG_1.JPG"}
    assert names(lib) == {f"{album}/IMG_1.JPG"} | new
    assert "IMG_1.JPG" in names(card)


@pytest.mark.parametrize("album", [*ALBUMS, "Wedding", "Wedding/raw"])
def test_sort_in_place_keeps_albums(tmp_path: Path, monkeypatch, album: str):
    lib = tmp_path / "media" / "lib"
    make_jpeg(lib / album / "a.jpg", DAY1)
    make_jpeg(lib / album / "b.jpg", DAY3)
    make_jpeg(lib / "c.jpg", DAY3)
    wanted = {f"{album}/a.jpg", f"{album}/b.jpg", "2018-07-03/c.jpg"}
    for source in (lib, lib.parent):
        assert run(monkeypatch, "sort", source, lib, "-y") == 0
        assert names(lib) == wanted


def test_sort_in_place_can_split_albums(tmp_path: Path, monkeypatch):
    lib = tmp_path / "lib"
    make_jpeg(lib / "Unsorted" / "a.jpg", DAY3)
    assert run(monkeypatch, "sort", lib, lib, "-y", "--split-albums") == 0
    assert names(lib) == {"2018-07-03/a.jpg"}


def test_sort_takes_photos_from_an_album_given_as_source(
    tmp_path: Path, monkeypatch
):
    lib = tmp_path / "lib"
    album = lib / "2018-07-01 Phone"
    make_jpeg(album / "a.jpg", DAY3)
    assert run(monkeypatch, "sort", album, lib, "-y") == 0
    assert names(lib) == {"2018-07-03/a.jpg"}


@pytest.mark.parametrize("album", [*ALBUMS, "Wedding of the Year"])
def test_dedup_keeps_the_copy_in_the_album(
    tmp_path: Path, monkeypatch, album: str
):
    lib = tmp_path / "lib"
    for folder in (album, "2018-07-03", "00_no_date_found"):
        make_jpeg(lib / folder / "a.jpg", DAY3)
    args = ("dedup", lib, "-y", "--across-folders")
    assert run(monkeypatch, *args) == 0
    kept = {n for n in names(lib) if not n.startswith("00_duplicates")}
    assert kept == {f"{album}/a.jpg"}
    assert len(names(lib)) == 3


def test_copies_in_the_source_do_not_block_each_other(
    tmp_path: Path, monkeypatch
):
    """The import folder is inside the library, but it is not an album."""
    lib = tmp_path / "lib"
    for folder in ("00_import/a", "00_import/b", "Phone/a", "Phone/b"):
        make_jpeg(lib / folder / "IMG_1.JPG", DAY3)
    for source, left in (("Phone", 1), ("00_import", 2)):
        assert run(monkeypatch, "sort", lib / source, lib, "-y") == 0
        assert (lib / "2018-07-03" / "IMG_1.JPG").exists()
        assert len(names(lib / source)) == left


def test_dedup_keeps_the_copy_in_a_named_subfolder(
    tmp_path: Path, monkeypatch
):
    lib = tmp_path / "lib"
    for folder in ("2018-07-01/From my sister", "2018-07-03"):
        make_jpeg(lib / folder / "a.jpg", DAY3)
    args = ("dedup", lib, "-y", "--across-folders", "-q", tmp_path / "q")
    assert run(monkeypatch, *args) == 0
    assert names(lib) == {"2018-07-01/From my sister/a.jpg"}


def test_sort_finds_a_lone_thumbnail_in_an_album(tmp_path: Path, monkeypatch):
    lib, card = tmp_path / "lib", tmp_path / "card"
    for folder in (lib / "Wedding", card):
        make_jpeg(folder / "GX01.THM", DAY3)
    assert run(monkeypatch, "sort", card, lib, "-y") == 0
    assert names(lib) == {"Wedding/GX01.THM"}


def test_an_edit_never_leaves_its_photo_for_an_album(
    tmp_path: Path, monkeypatch
):
    """Two photos of the same name can have the same edit."""
    lib, card = tmp_path / "lib", tmp_path / "card"
    for folder in (lib / "Wedding", card):
        make_jpeg(folder / "IMG_1.JPG", DAY3, folder.name)
        (folder / "IMG_1.AAE").write_text("same edit")
    assert run(monkeypatch, "sort", card, lib, "-y") == 0
    assert not names(card)
    assert {"IMG_1.JPG", "IMG_1.AAE"} == names(lib / "2018-07-03")


@pytest.mark.parametrize(
    ("name", "first", "last"),
    [
        ("2018-07-01 Party", "2018-07-01", "2018-07-01"),
        ("2018_07_01 Party", "2018-07-01", "2018-07-01"),
        ("20180701 Party", "2018-07-01", "2018-07-01"),
        ("2018-07- 01 Party", "2018-07-01", "2018-07-01"),
        ("2018-07-01-05 Beach", "2018-07-01", "2018-07-05"),
        ("2018-07-01_05 Beach", "2018-07-01", "2018-07-05"),
        ("2018-07-1-5 Beach", "2018-07-01", "2018-07-05"),
        ("2018-07 01-05 Beach", "2018-07-01", "2018-07-05"),
        ("2018-07-27-8-21 Trip", "2018-07-27", "2018-08-21"),
        ("2018-07-30-02 Trip", "2018-07-30", "2018-08-02"),
        ("2018-12-30-02 Skiing", "2018-12-30", "2019-01-02"),
        ("2018-07-01 to 2018-07-05 Trip", "2018-07-01", "2018-07-05"),
        ("2018-07-01 - 2018-07-05 Trip", "2018-07-01", "2018-07-05"),
        ("2018-07-01 - 10 Year Reunion", "2018-07-01", "2018-07-01"),
        ("2018-07-01-5K Run", None, None),
        ("2018-07-19-20-21 Fair", None, None),
        ("2018-07-01-12-31 Work", None, None),
        ("2018-02-28-31 Typo", None, None),
        ("2018-13-01 Typo", None, None),
        ("2018-07 Summer", None, None),
        ("Wedding", None, None),
    ],
)
def test_album_days(name: str, first: str | None, last: str | None):
    expected = first and last and tuple(map(date.fromisoformat, (first, last)))
    assert album_days(name) == expected


class TestIntoAlbums:
    WEEK = "2018-07-01-05 Beach Week"

    def test_puts_a_photo_and_its_edit_in_the_album(
        self, tmp_path: Path, monkeypatch
    ):
        lib, card = tmp_path / "lib", tmp_path / "card"
        make_jpeg(lib / self.WEEK / "IMG_1.JPG", DAY1, "same name")
        make_jpeg(card / "IMG_1.JPG", DAY3, "new")
        (card / "IMG_1.AAE").write_text("edit")
        make_jpeg(card / "later.JPG", "2018:07:06 10:00:00")
        before = names(lib) | names(card), tree(card)
        args = ("sort", card, lib, "-y", "--into-albums")
        assert run(monkeypatch, *args, "--dry-run") == 0
        assert (names(lib) | names(card), tree(card)) == before
        # A separate process: pytest takes over the log that undo needs
        cli = [sys.executable, "-m", "exif_sorter.cli"]
        subprocess.run([*cli, *map(str, args)], check=True, timeout=60)
        assert names(lib) == {
            f"{self.WEEK}/IMG_1.JPG",
            f"{self.WEEK}/IMG_1_1.JPG",
            f"{self.WEEK}/IMG_1_1.AAE",
            "2018-07-06/later.JPG",
        }
        (log,) = (lib / "00_logs").iterdir()
        subprocess.run([*cli, "undo", str(log), "-y"], check=True, timeout=60)
        assert tree(card) == before[1]
        assert (lib / self.WEEK / "IMG_1.JPG").exists()

    def test_does_not_guess(self, tmp_path: Path, monkeypatch, capsys):
        lib, card = tmp_path / "lib", tmp_path / "card"
        for album in (self.WEEK, "2018-07-03 Reunion", "2018-07 Summer"):
            make_jpeg(lib / album / "x.jpg", DAY1, album)
        make_jpeg(card / "a.jpg", DAY3)
        assert run(monkeypatch, "sort", card, lib, "-y", "--into-albums") == 0
        assert (lib / "2018-07-03" / "a.jpg").exists()
        assert "so in the date folder: 1" in capsys.readouterr().out

    @pytest.mark.parametrize(
        ("folder", "date_format"),
        [
            ("2018-07-03/raw", "%Y-%m-%d"),
            ("2018/07/03/raw", "%Y/%m/%d"),
            ("2018-07-01-05 Beach/2018-07-03 Hike", "%Y-%m-%d"),
        ],
    )
    def test_a_subfolder_is_not_the_album_of_the_day(
        self, tmp_path: Path, monkeypatch, folder: str, date_format: str
    ):
        lib, card = tmp_path / "lib", tmp_path / "card"
        (lib / folder).mkdir(parents=True)
        make_jpeg(card / "a.jpg", DAY3)
        args = ("sort", card, lib, "-y", "--into-albums", "-f", date_format)
        assert run(monkeypatch, *args) == 0
        assert (lib / folder).parent / "a.jpg" in lib.rglob("a.jpg")

    def test_only_when_asked(self, tmp_path: Path, monkeypatch):
        lib, card = tmp_path / "lib", tmp_path / "card"
        make_jpeg(lib / self.WEEK / "x.jpg", DAY1)
        make_jpeg(card / "a.jpg", DAY3)
        assert run(monkeypatch, "sort", card, lib, "-y") == 0
        assert (lib / "2018-07-03" / "a.jpg").exists()

    def test_finds_a_copy_in_the_date_folder(
        self, tmp_path: Path, monkeypatch
    ):
        lib, card = tmp_path / "lib", tmp_path / "card"
        (lib / self.WEEK).mkdir(parents=True)
        done = make_jpeg(lib / "2018-07-03" / "a.jpg", DAY3)
        card.mkdir()
        (card / "a.jpg").write_bytes(done.read_bytes())
        before = tree(tmp_path)
        assert run(monkeypatch, "sort", card, lib, "-y", "--into-albums") == 0
        assert tree(tmp_path) == before

    def test_nested_format(self, tmp_path: Path, monkeypatch):
        lib, card = tmp_path / "lib", tmp_path / "card"
        (lib / "2018" / "07" / "01-05 Beach" / "raw").mkdir(parents=True)
        make_jpeg(card / "a.jpg", DAY3)
        args = ("sort", card, lib, "-y", "--into-albums", "-f", "%Y/%m/%d")
        assert run(monkeypatch, *args) == 0
        assert names(lib) == {"2018/07/01-05 Beach/a.jpg"}


class TestOriginalEdits:
    """iPhones write IMG_O1234.AAE beside IMG_1234 and IMG_E1234."""

    @pytest.mark.parametrize("photo", ["IMG_1234.JPG", "IMG_E1234.JPG"])
    @pytest.mark.parametrize("taken", [False, True])
    def test_goes_with_its_photo(
        self, tmp_path: Path, monkeypatch, photo: str, taken: bool
    ):
        card, lib = tmp_path / "card", tmp_path / "lib"
        make_jpeg(card / photo, DAY3, modified=datetime(2020, 1, 2))
        (card / "IMG_O1234.AAE").write_text("edit")
        stem, edit = photo.removesuffix(".JPG"), "IMG_O1234"
        if taken:
            make_jpeg(lib / "2018-07-03" / photo, DAY3, "another")
        before = names(lib) if taken else set()
        assert run(monkeypatch, "sort", card, lib, "-y") == 0
        end = "_1" if taken else ""
        assert names(lib) - before == {
            f"2018-07-03/{stem}{end}.JPG",
            f"2018-07-03/{edit}{end}.AAE",
        }

    def test_dedup_keeps_a_photo_with_its_edit(
        self, tmp_path: Path, monkeypatch
    ):
        day = tmp_path / "lib" / "2018-07-03"
        make_jpeg(day / "a.jpg", DAY3)
        make_jpeg(day / "IMG_1234.JPG", DAY3)
        (day / "IMG_O1234.AAE").write_text("edit")
        assert run(monkeypatch, "dedup", tmp_path / "lib", "-y") == 0
        assert {"IMG_1234.JPG", "IMG_O1234.AAE"} <= names(day)
        assert "a.jpg" not in names(day)
