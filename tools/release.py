"""Puts together what a release on GitHub needs, from the files that build.py has made.

    python tools/release.py FOLDER_WITH_THE_FILES TARGET

TARGET gets the files under their final names, SHA256SUMS.txt, and notes.md: the text for the page
with the part of CHANGELOG.md for this version. The workflow "Build" makes a draft from it.
"""

import hashlib
import re
import shutil
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
NAME = f"SimpleSpice-{VERSION}"
# (name in the build, name on the page, what it is). All of them have to be there.
FILES = [
    (f"{NAME}-windows-dynamic-setup.exe", f"{NAME}-windows-dynamic-setup.exe",
     "**Windows installer** (recommended)"),
    (f"{NAME}-windows-static-setup.exe", f"{NAME}-windows-static-setup.exe",
     "Windows installer, the program is one file. It starts more slowly"),
    ("SimpleSpice.exe", f"{NAME}-windows-portable.exe", "Windows, one file without an installer"),
    (f"{NAME}-linux-x86_64-dynamic.tar.gz", f"{NAME}-linux-x86_64-dynamic.tar.gz",
     "**Linux** (recommended): unpack it and run `sh install.sh` in it"),
    (f"{NAME}-linux-x86_64-static.tar.gz", f"{NAME}-linux-x86_64-static.tar.gz",
     "Linux, the program is one file. It starts more slowly"),
]


def changes(version: str) -> str:
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    match = re.search(rf"^## {re.escape(version)}[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not match or not match[1].strip():
        sys.exit(f"CHANGELOG.md has no text for version {version}.")
    # GitHub keeps line breaks in the text of a release, so every paragraph becomes one line
    return re.sub(r"(?<=\S)\n[ ]*(?=[^\s#|-])", " ", match[1].strip())


def notes() -> str:
    rows = "\n".join(f"| `{name}` | {info} |" for _, name, info in FILES)
    return f"""{changes(VERSION)}

## Download
| File | |
|---|---|
{rows}

- They need 64 bit: Windows 10 or newer, or Linux with glibc 2.39, such as Ubuntu 24.04, or newer.
- The programs are not signed, so Windows may show a warning at the first start.
- `SHA256SUMS.txt` has the checksums of the files.
"""


def main(source: Path, target: Path) -> None:
    found = {path.name: path for path in source.rglob("*") if path.is_file()}
    if missing := [name for name, *_ in FILES if name not in found]:
        sys.exit(f"Missing in {source}: {', '.join(missing)}")
    target.mkdir(parents=True, exist_ok=True)
    sums = []
    for built, name, _ in FILES:
        shutil.copy2(found[built], target / name)
        with open(target / name, "rb") as file:
            sums.append(f"{hashlib.file_digest(file, 'sha256').hexdigest()}  {name}\n")
    (target / "SHA256SUMS.txt").write_text("".join(sums), encoding="utf-8", newline="\n")
    (target / "notes.md").write_text(notes(), encoding="utf-8", newline="\n")
    print(f"Release {VERSION}:\n" + "".join(sums))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
