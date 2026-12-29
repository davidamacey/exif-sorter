"""Guarantee: no command loses a file unless deletion is asked for by name."""

from __future__ import annotations

import ast
import random
import sys
from collections import Counter
from pathlib import Path

import pytest

import exif_sorter
from exif_sorter.cli import main
from exif_sorter.utils import fileops

from .media import tree

SOURCE = Path(exif_sorter.__file__).parent
DESTRUCTIVE = {"remove", "unlink", "rmtree", "move", "rename", "replace"}
ALLOWED = {
    "utils/fileops.py": {"remove", "replace"},
    "utils/dsstore.py": {"remove"},
}


def run(monkeypatch: pytest.MonkeyPatch, *args: object) -> None:
    monkeypatch.setattr(sys, "argv", ["exif-sorter", *map(str, args)])
    try:
        main()
    except SystemExit as e:
        assert not e.code, f"{args} failed"


def random_library(root: Path, rng: random.Random) -> None:
    """Fill a folder with clashing names, copies, sidecars and odd files."""
    names = ["IMG_20230501_101010.jpg", "IMG_20230502.jpg", "a.jpg", "b.mov"]
    names += [
        "IMG_20230501_101010.AAE",
        "a (1).jpg",
        "é.jpg",
        "noext",
        "a.xmp",
        "IMG_1.jpg",
        "IMG_O1.AAE",
    ]
    folders = ["", "2023-05-01", "2023-05-02", "2023-05-01 Trip", "x/y"]
    folders += ["2023-05-01-03 Week", "Wedding"]
    folders += ["00_no_date_found", "00_media_error", "@eaDir", ".hidden"]
    large = bytes(200_000)  # Above the size from which imohash only samples
    contents = [b"", b"one", b"two", large, large[:50_000] + b"1" + large[1:]]
    contents.append(large[:50_000] + b"2" + large[1:])
    for _ in range(40):
        file = root / rng.choice(folders) / rng.choice(names)
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(rng.choice(contents))


@pytest.mark.parametrize("seed", range(12))
def test_every_file_survives_any_sequence(tmp_path: Path, monkeypatch, seed):
    """Run random commands with --yes; the set of files must stay equal."""
    monkeypatch.chdir(tmp_path)
    rng = random.Random(seed)
    inbox, library = tmp_path / "work" / "inbox", tmp_path / "work" / "library"
    random_library(inbox, rng)
    random_library(library, rng)
    respelled = f"{library}/../library/"

    def contents() -> Counter[bytes]:
        return Counter(tree(tmp_path / "work").values())

    before = contents()
    commands = [
        ("sort", inbox, library, "-y"),
        ("sort", library, respelled, "-y"),
        ("sort", library, library, "-y", "-f", "%Y/%m"),
        ("sort", library, library / "2023", "-y"),
        ("sort", inbox, library, "-y", "--into-albums"),
        ("sort", library, library, "-y", "--into-albums", "--split-albums"),
        ("audit", library, "-y", "--fix", "--split-albums"),
        ("dedup", library, "-y"),
        ("dedup", respelled, "-y", "--across-folders"),
        ("dedup", library, "-y", "-q", tmp_path / "work" / "aside"),
        ("audit", library, "-y", "--fix"),
        ("audit", respelled, "-y", "--fix", "-f", "%Y/%m"),
    ]
    for command in rng.sample(commands, 5):
        run(monkeypatch, *command)
        assert contents() == before, f"Files changed after {command}"


@pytest.mark.parametrize("seed", range(4))
def test_deletion_keeps_one_of_each(tmp_path: Path, monkeypatch, seed):
    """Even with the delete flags, every distinct content survives."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("builtins.input", lambda _: "delete")
    monkeypatch.setattr("exif_sorter.cli.is_terminal", lambda: True)
    rng = random.Random(seed)
    inbox, library = tmp_path / "work" / "inbox", tmp_path / "work" / "library"
    random_library(inbox, rng)
    random_library(library, rng)
    before = set(tree(tmp_path / "work").values())
    for command in [
        ("sort", inbox, library, "-y", "--delete-duplicates", "--into-albums"),
        ("sort", library, f"{library}/.", "-y", "--delete-duplicates"),
        ("dedup", library, "-y", "--delete", "--across-folders"),
    ]:
        run(monkeypatch, *command)
        assert set(tree(tmp_path / "work").values()) == before


def test_only_the_safety_layer_can_delete_or_rename():
    """New code must use utils/fileops.py instead of calling os directly."""
    found = {}
    for file in SOURCE.rglob("*.py"):
        used = set()
        for node in ast.walk(ast.parse(file.read_text())):
            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id in ("os", "shutil")
            ):
                used.add(node.attr)
            elif isinstance(node, ast.ImportFrom) and node.module in (
                *("os", "shutil"),
            ):
                used.update(alias.name for alias in node.names)
        if used & DESTRUCTIVE:
            name = file.relative_to(SOURCE).as_posix()
            found[name] = used & DESTRUCTIVE
    assert found == ALLOWED


@pytest.mark.parametrize("command", ["sort", "dedup"])
def test_container_refuses_unmounted_folder(
    tmp_path: Path, monkeypatch, command: str
):
    """Photos moved to an unmounted path vanish with the container."""
    inbox = tmp_path / "in"
    random_library(inbox, random.Random(1))
    before = tree(inbox)
    monkeypatch.setenv("EXIF_SORTER_CONTAINER", "1")
    real_stat = fileops.os.stat
    root_device = real_stat(tmp_path).st_dev
    monkeypatch.setattr(
        fileops.os,
        "stat",
        lambda p, *a, **k: (
            type("Stat", (), {"st_dev": root_device})
            if p == "/"
            else real_stat(p, *a, **k)
        ),
    )
    args = {
        "sort": ["sort", inbox, tmp_path / "out", "-y"],
        "dedup": ["dedup", inbox, "-y"],
    }[command]
    with pytest.raises(AssertionError, match="failed"):
        run(monkeypatch, *args)
    assert tree(inbox) == before
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("answer", ["y", "yes", "", "DELETE ALL", None])
@pytest.mark.parametrize("command", ["sort", "dedup"])
def test_yes_flag_never_approves_deletion(
    tmp_path: Path, monkeypatch, command: str, answer: str | None
):
    """Only the typed word deletes; a script with no terminal cannot."""

    def reply(_):
        if answer is None:
            raise EOFError
        return answer

    monkeypatch.setattr("builtins.input", reply)
    monkeypatch.setattr(
        "exif_sorter.cli.is_terminal", lambda: answer is not None
    )
    monkeypatch.chdir(tmp_path)
    inbox, library = tmp_path / "in", tmp_path / "lib"
    for folder in (inbox, library / "2023-05-01"):
        folder.mkdir(parents=True)
        for name in ("IMG_20230501.jpg", "IMG_20230501 (1).jpg"):
            (folder / name).write_text("photo")
    before = tree(tmp_path)
    args = {
        "sort": ["sort", inbox, library, "--delete-duplicates", "-y"],
        "dedup": ["dedup", library, "--delete", "-y"],
    }[command]
    with pytest.raises(AssertionError, match="failed"):
        run(monkeypatch, *args)
    assert tree(tmp_path) == before
