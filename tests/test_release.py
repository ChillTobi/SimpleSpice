"""The files and the text of a release."""

import hashlib
import importlib.util
import re
from pathlib import Path

import pytest

import simplespice
from simplespice.library import library

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def release():
    spec = importlib.util.spec_from_file_location("release", ROOT / "tools" / "release.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_one_version_everywhere(release):
    assert release.VERSION == simplespice.__version__


def test_numbers_in_the_text(release):
    text = release.changes("0.1.0")
    assert int(re.search(r"(\d+) parts", text)[1]) <= len(library().parts)


def test_files_and_notes(release, tmp_path):
    with pytest.raises(SystemExit, match="Missing"):
        release.main(tmp_path, tmp_path / "out")
    for i, (built, *_) in enumerate(release.FILES):
        path = tmp_path / "built" / f"part{i}" / built
        path.parent.mkdir(parents=True)
        path.write_bytes(built.encode())
    release.main(tmp_path / "built", tmp_path / "out")
    names = {name for _, name, _ in release.FILES}
    assert {p.name for p in (tmp_path / "out").iterdir()} == names | {"SHA256SUMS.txt", "notes.md"}
    sums = dict(reversed(line.split("  ")) for line in
                (tmp_path / "out" / "SHA256SUMS.txt").read_text().splitlines())
    assert sums[release.FILES[2][1]] == hashlib.sha256(b"SimpleSpice.exe").hexdigest()
    notes = (tmp_path / "out" / "notes.md").read_text("utf-8")
    assert all(name in notes for name in names)


def test_version_without_a_text(release):
    with pytest.raises(SystemExit, match="no text for version 9"):
        release.changes("9.9.9")
