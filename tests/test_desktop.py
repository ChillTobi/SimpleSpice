"""Starting the app: icon, errors without a console, and the check for built programs."""

import os
import subprocess
import sys

import pytest
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QApplication, QMessageBox

from simplespice import desktop
from simplespice.theme import icon


def test_icon_has_a_drawing_for_every_size(qapp):
    sizes = {size.width() for size in icon("app").availableSizes()}
    assert {16, 24, 32, 48, 256} <= sizes


@pytest.mark.parametrize("stderr", [True, False])
def test_errors_are_shown(qapp, monkeypatch, capsys, stderr):
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    if not stderr:
        monkeypatch.setattr(sys, "stderr", None)        # as in a program without a console
    desktop.show_errors()
    seen = []

    def close():
        box = QApplication.activeModalWidget()
        assert isinstance(box, QMessageBox)
        seen.append(box.informativeText())
        box.accept()
    QTimer.singleShot(100, close)
    try:
        raise ValueError("a test")
    except ValueError:
        sys.excepthook(*sys.exc_info())
    assert seen == ["ValueError: a test"]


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
