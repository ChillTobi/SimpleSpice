"""Installs, starts and removes what build.py made, on a machine that may be thrown away (CI).

    python tools/check_installers.py

It changes the start menu and the programs of the user, so it only runs with CI=true.
"""

import os
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = os.name == "nt"
HOME = Path.home()


def report(folder: Path, seconds: float = 120) -> str:
    """The start scripts do not wait for the program, so wait for its report."""
    path, end = folder / "report.txt", time.time() + seconds
    while not path.exists() and time.time() < end:
        time.sleep(0.5)
    time.sleep(1)
    text = path.read_text(encoding="utf-8") if path.exists() else "no report"
    print("    " + text.replace("\n", "\n    "))
    assert ": OK\n" in text, f"{folder}: does not work"
    assert "console: False" in text, "it has a console"
    return text


def start(command: list, name: str) -> str:
    folder = ROOT / "build" / "check" / name
    print(f"== {name}: {command}", flush=True)
    subprocess.run([str(c) for c in command] + ["--check", str(folder)], check=True, timeout=200,
                   stdout=subprocess.DEVNULL)
    return report(folder)


def windows() -> None:
    start([ROOT / "run.bat"], "run.bat")
    start(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ROOT / "run.ps1"],
          "run.ps1")
    menu = Path(os.environ["APPDATA"], "Microsoft/Windows/Start Menu/Programs/SimpleSpice.lnk")
    assert menu.exists(), "no shortcut of the .venv"
    menu.unlink()
    app = Path(os.environ["LOCALAPPDATA"], "Programs", "SimpleSpice")
    for setup in sorted((ROOT / "dist").glob("*-setup.exe")):
        kind = setup.name.split("-")[-2]
        print(f"== {setup.name}", flush=True)
        subprocess.run([str(setup), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
                        "/CURRENTUSER"], check=True, timeout=300)
        assert (app / "_internal").exists() == (kind == "dynamic")
        assert menu.exists(), "no entry in the start menu"
        start([app / "SimpleSpice.exe"], f"installed-{kind}")
        if kind == "static":            # the last one: installed over the other, now removed
            subprocess.run([str(app / "unins000.exe"), "/VERYSILENT", "/SUPPRESSMSGBOXES"],
                           check=True, timeout=120)
            end = time.time() + 30
            while (app / "SimpleSpice.exe").exists() and time.time() < end:
                time.sleep(0.5)
            assert not (app / "SimpleSpice.exe").exists() and not menu.exists()


def linux() -> None:
    for shell in ("sh", "bash"):
        start([shell, ROOT / "run.sh"], f"run.sh-{shell}")
    data = HOME / ".local/share"
    places = [HOME / ".local/bin/simplespice", data / "applications/simplespice.desktop",
              data / "icons/hicolor/256x256/apps/simplespice.png"]
    for archive in sorted((ROOT / "dist").glob("*.tar.gz")):
        print(f"== {archive.name}", flush=True)
        with tempfile.TemporaryDirectory() as temp:
            with tarfile.open(archive) as packed:
                packed.extractall(temp, filter="data")
            subprocess.run(["sh", str(next(Path(temp).glob("*/install.sh")))], check=True)
        assert all(p.exists() for p in places)
        start([places[0]], f"installed-{archive.name.split('-')[-1].split('.')[0]}")
        subprocess.run(["sh", str(data / "simplespice/install.sh"), "--uninstall"], check=True)
        assert not any(p.exists() for p in places) and not (data / "simplespice").exists()


if __name__ == "__main__":
    if os.environ.get("CI") != "true":
        sys.exit("This installs and removes programs. It is only for CI machines.")
    windows() if WINDOWS else linux()
    print("Everything works.")
