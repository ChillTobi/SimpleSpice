"""Starting the app: icon, errors without a console, and the check for built programs."""

import os
import subprocess
import sys

import pytest

from simplespice.theme import icon


def test_icon_has_a_drawing_for_every_size(qapp):
    sizes = {size.width() for size in icon("app").availableSizes()}
    assert {16, 24, 32, 48, 256} <= sizes


ERROR = """
import sys
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QApplication, QMessageBox
from simplespice import desktop

app = QApplication(sys.argv)
if sys.argv[1] == "no console":
    sys.stderr = None
desktop.show_errors()

def close():
    box = QApplication.activeModalWidget()
    print(type(box).__name__, box.informativeText(), "Traceback" in box.detailedText())
    box.accept()

def fail():
    QTimer.singleShot(200, close)
    raise ValueError("a test")

QTimer.singleShot(0, fail)
QTimer.singleShot(1000, app.quit)
sys.exit(app.exec_())
"""


@pytest.mark.parametrize("console", ["console", "no console"])
def test_errors_are_shown(tmp_path, console):
    """With a real screen on Windows: Qt cannot show a message box there without one."""
    script = tmp_path / "error.py"
    script.write_text(ERROR, encoding="utf-8")
    env = dict(os.environ, QT_QPA_PLATFORM="windows" if sys.platform == "win32" else "offscreen")
    done = subprocess.run([sys.executable, str(script), console], env=env, capture_output=True,
                          text=True, timeout=60)
    assert done.stdout.strip() == "QMessageBox ValueError: a test True", done.stderr
    assert done.returncode == 0 and ("ValueError: a test" in done.stderr) == (console == "console")


@pytest.mark.parametrize("ngspice, code", [(None, 0), ("nothing_here", 1)])
def test_check(logic_sim, tmp_path, ngspice, code):
    env = dict(os.environ, XDG_CONFIG_HOME=str(tmp_path))
    if ngspice:
        env["SIMPLESPICE_NGSPICE"] = str(tmp_path / ngspice)
    done = subprocess.run([sys.executable, "-m", "simplespice", "--check", str(tmp_path / "out")],
                          env=env, timeout=90)
    report = (tmp_path / "out" / "report.txt").read_text(encoding="utf-8")
    assert done.returncode == code and ("OK" in report) == (code == 0), report
    assert (tmp_path / "out" / "window.png").stat().st_size > 10000
