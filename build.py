#!/usr/bin/env python3
"""
build.py - Set up or build SimpleSpice for Windows or Linux (same flags as SimpleCAD's build.py).

Usage:
    python build.py [--venv] [--exe [dynamic|static|both]] [--installer] [--shortcut]

Flags:
    --venv        Create .venv and install SimpleSpice with ngspice into it
    --exe KIND    Build a program that needs no Python, with PyInstaller:
                    dynamic   dist/dynamic/SimpleSpice/   a folder: the program and its libraries.
                                                          Starts faster
                    static    dist/static/SimpleSpice     one file with everything inside. It
                                                          unpacks itself for every start
                    both      (also without KIND)
    --installer   Make an installer of every program that was built, in dist/:
                  Windows: ...-setup.exe (needs Inno Setup 6), Linux: ....tar.gz with install.sh
    --shortcut    Put SimpleSpice of the .venv into the start menu (Windows: also on the desktop)
    (no flags)    --venv

A program can only be built for the system on which this runs. It opens no console.
"""

import argparse
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
BUILD = ROOT / "build"
DIST = ROOT / "dist"
PACKAGE = ROOT / "src" / "simplespice"
ICONS = PACKAGE / "icons"
NAME = "SimpleSpice"
WINDOWS = os.name == "nt"
EXE = ".exe" if WINDOWS else ""
DATA = ["examples", "icons", "library", "_ngspice"]     # folders of the package
KINDS = {"dynamic": "--onedir", "static": "--onefile"}
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def venv_file(name: str) -> Path:
    return VENV / ("Scripts" if WINDOWS else "bin") / (name + EXE)


def run(*args: object, **kwargs) -> None:
    result = subprocess.run([str(a) for a in args], **kwargs)
    if result.returncode:
        sys.exit(f"[error] {Path(str(args[0])).name} failed (exit code {result.returncode}).")


# -- .venv -------------------------------------------------------------------
def create_venv() -> None:
    print("[venv] Creating .venv ...")
    run(sys.executable, "-m", "venv", VENV)
    python = venv_file("python")
    run(python, "-m", "pip", "install", "--quiet", "--upgrade", "pip")
    run(python, "-m", "pip", "install", "--editable", f"{ROOT}[build]")
    print("[venv] Adding ngspice ...")
    run(python, ROOT / "tools" / "bundle_ngspice.py")
    check(venv_file("simplespice"), "venv")
    print("[venv] Done.")


def check(program: Path, name: str) -> None:
    """Start it, let it simulate an example, and look at the result."""
    folder = BUILD / "check" / name
    shutil.rmtree(folder, ignore_errors=True)
    env = dict(os.environ)
    if not WINDOWS and not (env.get("DISPLAY") or env.get("WAYLAND_DISPLAY")):
        env["QT_QPA_PLATFORM"] = "offscreen"
    try:
        code = subprocess.run([str(program), "--check", str(folder)], env=env,
                              timeout=180).returncode
    except subprocess.TimeoutExpired:
        code = "no end after 3 minutes"
    except OSError as error:
        code = str(error)
    report = folder / "report.txt"
    text = report.read_text(encoding="utf-8") if report.exists() else "It wrote no report."
    print(f"[check] {program}\n" + "".join(f"    {line}\n" for line in text.splitlines()))
    if code:
        sys.exit(f"[check] {program.name} does not work (exit code {code}).")


# -- programs ----------------------------------------------------------------
def gather_licenses() -> Path:
    """The license texts of all that is in a built program."""
    target = BUILD / "licenses"
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    shutil.copy2(ROOT / "LICENSE", target / "SimpleSpice-GPL-3.0.txt")
    shutil.copy2(ROOT / "THIRD_PARTY.md", target)
    if WINDOWS:
        for path in (ROOT / "packaging" / "licenses").iterdir():
            shutil.copy2(path, target)
    for path in (PACKAGE / "_ngspice").glob("*"):
        if path.name.startswith(("COPYING", "LICENSE")):
            shutil.copy2(path, target / f"ngspice-{path.name}")
    code = ("import importlib.metadata as md, sys, pathlib\n"
            "for name in ('PyQt5', 'PyQt5-Qt5', 'PyQt5-sip', 'numpy', 'qt-modern-style',"
            " 'pyinstaller'):\n"
            "    for file in md.files(name) or ():\n"
            "        if file.name.upper().startswith(('LICENSE', 'LICENCE', 'COPYING')):\n"
            "            print(name, file.locate(), sep='\\t')\n"
            "for base in (sys.base_prefix, pathlib.Path(sys.base_prefix, 'lib',"
            " f'python{sys.version_info[0]}.{sys.version_info[1]}')):\n"
            "    path = pathlib.Path(base, 'LICENSE.txt')\n"
            "    if path.exists(): print('Python', path, sep='\\t')\n")
    found = subprocess.run([str(venv_file("python")), "-c", code], check=True,
                           capture_output=True, text=True).stdout
    for number, line in enumerate(found.splitlines()):
        name, path = line.split("\t")
        shutil.copy2(path, target / f"{name}-{number}-{Path(path).name}")
    return target


def version_file() -> Path:
    """What Windows shows in the properties of the file, the taskbar and the task manager."""
    numbers = tuple(int(n) for n in (VERSION + ".0.0.0").split(".")[:4])
    texts = {"FileDescription": NAME, "ProductName": NAME, "FileVersion": VERSION,
             "ProductVersion": VERSION, "OriginalFilename": f"{NAME}.exe",
             "LegalCopyright": "The SimpleSpice authors, GPL-3.0"}
    path = BUILD / "version.txt"
    path.write_text(
        f"VSVersionInfo(ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}), kids=[\n"
        "StringFileInfo([StringTable('040904B0', ["
        + ", ".join(f"StringStruct({k!r}, {v!r})" for k, v in texts.items())
        + "])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])])\n", encoding="utf-8")
    return path


def build_exe(kind: str) -> None:
    if not venv_file("pyinstaller").exists():
        sys.exit("[exe] There is no .venv with PyInstaller. First run: python build.py --venv")
    if not any((PACKAGE / "_ngspice").glob("*ngspice*")):
        sys.exit("[exe] ngspice is missing. First run: python build.py --venv")
    print(f"[exe] Building the {kind} program ...")
    licenses = gather_licenses()
    shutil.rmtree(DIST / kind, ignore_errors=True)
    command = [venv_file("pyinstaller"), KINDS[kind], "--windowed", "--name", NAME, "--noconfirm",
               "--clean", "--log-level", "WARN", "--icon", ICONS / "app.ico",
               "--distpath", DIST / kind, "--workpath", BUILD / f"pyinstaller-{kind}",
               "--specpath", BUILD / f"pyinstaller-{kind}", "--paths", ROOT / "src",
               "--collect-data", "qt_modern_style", "--copy-metadata", "qt-modern-style",
               "--copy-metadata", "numpy", "--exclude-module", "tkinter",
               "--add-data", f"{licenses}{os.pathsep}licenses"]
    for folder in DATA:
        command += ["--add-data", f"{PACKAGE / folder}{os.pathsep}simplespice/{folder}"]
    if WINDOWS:
        command += ["--version-file", version_file()]
    run(*command, ROOT / "packaging" / f"{NAME}.py")
    program = built(kind)
    if WINDOWS:
        check_no_console(program)
    check(program, kind)
    print(f"[exe] Output: {program}")


def built(kind: str) -> Path:
    folder = DIST / kind / NAME if kind == "dynamic" else DIST / kind
    return folder / (NAME + EXE)


def check_no_console(program: Path) -> None:
    data = program.read_bytes()
    header = int.from_bytes(data[0x3C:0x40], "little")
    if int.from_bytes(data[header + 0x5C:header + 0x5E], "little") != 2:    # 2: window, 3: console
        sys.exit(f"[exe] {program} would open a console.")


# -- installers --------------------------------------------------------------
def make_installers() -> None:
    kinds = [kind for kind in KINDS if built(kind).is_file()]
    if not kinds:
        sys.exit("[installer] There is no program yet. Add --exe")
    for kind in kinds:
        path = installer_windows(kind) if WINDOWS else installer_linux(kind)
        print(f"[installer] Output: {path}  ({path.stat().st_size / 1e6:.0f} MB)")


def installer_windows(kind: str) -> Path:
    places = [shutil.which("iscc")] + [
        Path(os.environ[base], *sub, "Inno Setup 6", "ISCC.exe") for base, sub in
        (("ProgramFiles(x86)", ()), ("ProgramFiles", ()), ("LOCALAPPDATA", ("Programs",)))
        if base in os.environ]
    compiler = next((p for p in places if p and Path(p).exists()), None)
    if compiler is None:
        sys.exit("[installer] Inno Setup 6 is missing: https://jrsoftware.org/isdl.php or "
                 "winget install JRSoftware.InnoSetup")
    run(compiler, "/Qp", f"/DVersion={VERSION}", f"/DKind={kind}", f"/DRoot={ROOT}",
        ROOT / "packaging" / "windows" / "setup.iss")
    return DIST / f"{NAME}-{VERSION}-windows-{kind}-setup.exe"


def installer_linux(kind: str) -> Path:
    folder = f"{NAME}-{VERSION}-linux-{platform.machine()}-{kind}"
    path = DIST / f"{folder}.tar.gz"

    def plain(info: tarfile.TarInfo) -> tarfile.TarInfo:
        info.uid = info.gid = 0                 # not the user who built it
        info.uname = info.gname = "root"
        return info
    with tarfile.open(path, "w:gz", compresslevel=6) as archive:
        for source, name in ((DIST / kind / NAME, NAME), (BUILD / "licenses", "licenses"),
                             (ROOT / "packaging" / "linux" / "install.sh", "install.sh"),
                             (ICONS / "app.png", "simplespice.png")):
            archive.add(source, f"{folder}/{name}", filter=plain)
    return path


# -- shortcuts to the .venv --------------------------------------------------
def create_shortcut() -> None:
    program = venv_file("simplespice")
    if not program.exists():
        sys.exit("[shortcut] There is no .venv yet. First run: python build.py --venv")
    shortcut_windows(program) if WINDOWS else shortcut_linux(program)


def shortcut_windows(program: Path) -> None:
    # simplespice.exe of the .venv is a program without a console, like pythonw.exe
    script = ("$ErrorActionPreference = 'Stop'; $ws = New-Object -ComObject WScript.Shell; "
              "foreach ($place in 'Programs', 'Desktop') { "
              "$s = $ws.CreateShortcut((Join-Path ([Environment]::GetFolderPath($place)) "
              "'SimpleSpice.lnk')); $s.TargetPath = $env:SPICE_EXE; "
              "$s.IconLocation = $env:SPICE_ICON; $s.WorkingDirectory = $env:USERPROFILE; "
              "$s.Description = 'Draw and simulate circuits'; $s.Save(); $s.FullName }")
    print("[shortcut] Created:", flush=True)
    run("powershell", "-NoProfile", "-Command", script,
        env={**os.environ, "SPICE_EXE": str(program), "SPICE_ICON": str(ICONS / "app.ico")})


def shortcut_linux(program: Path) -> None:
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    icon = data / "icons" / "hicolor" / "256x256" / "apps" / "simplespice.png"
    entry = data / "applications" / "simplespice.desktop"
    for path in (icon, entry):
        path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ICONS / "app.png", icon)
    entry.write_text(
        "[Desktop Entry]\nType=Application\nName=SimpleSpice\n"
        "Comment=Draw and simulate circuits\n"
        f'Exec="{program}" %f\nIcon=simplespice\nTerminal=false\n'
        "Categories=Science;Electronics;Engineering;\nStartupWMClass=SimpleSpice\n",
        encoding="utf-8")
    print(f"[shortcut] Created: {entry}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Set up or build SimpleSpice")
    parser.add_argument("--venv", action="store_true", help="create .venv and install into it")
    parser.add_argument("--exe", nargs="?", const="both", choices=[*KINDS, "both"],
                        help="build a program that needs no Python")
    parser.add_argument("--installer", action="store_true", help="make installers of the programs")
    parser.add_argument("--shortcut", action="store_true", help="add the .venv to the start menu")
    args = parser.parse_args()
    if args.venv or not (args.exe or args.installer or args.shortcut):
        create_venv()
    for kind in KINDS if args.exe == "both" else [args.exe] if args.exe else []:
        build_exe(kind)
    if args.installer:
        make_installers()
    if args.shortcut:
        create_shortcut()


if __name__ == "__main__":
    if sys.version_info < (3, 11):
        sys.exit("SimpleSpice needs Python 3.11 or newer.")
    main()
