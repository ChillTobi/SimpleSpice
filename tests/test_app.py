"""The window, driven without a screen."""

import subprocess
import sys
import time

import numpy as np
import pytest
from PyQt5.QtCore import QPoint, QPointF, QSettings, Qt
from PyQt5.QtGui import QShowEvent, QWheelEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QDialog

from simplespice import app as app_module
from simplespice.theme import _DarkTitleBarFilter


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    settings = str(tmp_path / "settings.ini")
    monkeypatch.setattr(app_module, "QSettings",
                        lambda *_: QSettings(settings, QSettings.IniFormat))
    window = app_module.MainWindow()
    window.resize(1200, 800)
    window.show()
    yield window
    window.editor.document().setModified(False)
    window.close()


def finish(window, seconds=30):
    end = time.time() + seconds
    while window.process is not None:
        assert time.time() < end, "the simulation did not finish"
        QApplication.processEvents()
        time.sleep(0.005)
    QApplication.processEvents()


def example(window, name):
    window.open_example(app_module.EXAMPLES / f"{name}.net")
    finish(window)
    assert window.log.toPlainText().startswith("Done")


def tick(window, name, on):
    item = next(i for i in window.list.items() if i.text(0) == name)
    item.setCheckState(0, Qt.Checked if on else Qt.Unchecked)
    return item


def test_run_shows_analog_and_logic_signals(logic_sim, window):
    example(window, "comparator_gate_rc")
    names = [t.signal.name for t in window.scope.traces]
    assert {"V(in)", "V(out)", "cmp"} <= set(names)
    panes, lanes = window.scope.layout_panes()
    assert [p.unit for p in panes] == ["V"] and len(lanes) == 1
    tick(window, "V(in)", False)
    tick(window, "I(V1)", True)
    assert [p.unit for p in window.scope.layout_panes()[0]] == ["V", "A"]
    # the choice stays for the next run
    window.run()
    finish(window)
    assert "V(in)" not in window.shown and "I(V1)" in window.shown


def test_trace_is_drawn_where_the_signal_is(logic_sim, window):
    example(window, "comparator_gate_rc")
    for item in window.list.items():
        item.setCheckState(0, Qt.Checked if item.text(0) == "V(in)" else Qt.Unchecked)
    trace, = window.scope.traces
    pane = window.scope.layout_panes()[0][0]
    image = window.scope.grab().toImage()
    ratio = image.devicePixelRatio()
    color = app_module.QColor(trace.color)
    for t in (1.25e-3, 3.4e-3, 7.7e-3):
        x = window.scope.x(t) * ratio
        y = pane.y(np.interp(t, trace.signal.t, trace.signal.y)) * ratio
        near = [app_module.QColor(image.pixel(int(x) + i, int(y) + k))
                for i in range(-2, 3) for k in range(-2, 3)]
        assert min(abs(c.red() - color.red()) + abs(c.green() - color.green())
                   + abs(c.blue() - color.blue()) for c in near) < 120, t


def test_zoom_keeps_the_time_at_the_mouse(logic_sim, window):
    example(window, "divider")
    scope = window.scope
    pos = QPointF(scope.x(100e-6), 100)
    scope.wheelEvent(QWheelEvent(pos, pos, QPoint(), QPoint(0, 120), Qt.NoButton, Qt.NoModifier,
                                 Qt.NoScrollPhase, False))
    assert scope.t1 - scope.t0 == pytest.approx(0.7 * 300e-6)
    assert scope.time(pos.x()) == pytest.approx(100e-6)
    # right-drag zooms to the range, a double-click shows everything
    a, b = (QPoint(round(scope.x(t)), 100) for t in (90e-6, 110e-6))
    QTest.mousePress(scope, Qt.RightButton, pos=a)
    QTest.mouseMove(scope, b)
    QTest.mouseRelease(scope, Qt.RightButton, pos=b)
    assert (scope.t0, scope.t1) == pytest.approx((90e-6, 110e-6), abs=1e-6)
    QTest.mouseDClick(scope, Qt.LeftButton, pos=a)
    assert (scope.t0, scope.t1) == pytest.approx((0, 300e-6))


def test_properties_measure_between_the_cursors(logic_sim, window):
    example(window, "divider")
    window.list.setCurrentItem(tick(window, "q1", True))
    assert window.properties.values["freq"].text() == "25 kHz"
    duty = window.properties.values["duty"].text()
    assert duty.endswith(" %") and float(duty[:-2]) == pytest.approx(50, abs=0.1)
    window.a_cursors.setChecked(True)
    window.scope.cursors[:] = [20e-6, 30e-6]
    window.scope.view_changed.emit()
    assert window.properties.where.text() == "between T1 and T2"
    assert window.properties.values["t1"].text() == "1"


def test_error_marks_the_line(logic_sim, window):
    window.set_text("title\nV1 a 0 1\nA1 a 0 0 0 0 0 q 0 NAND\n.tran 1m\n.end", None)
    window.run()
    finish(window)
    assert "Line 3" in window.log.toPlainText()
    mark, = window.editor.extraSelections()
    assert mark.cursor.blockNumber() == 2


def test_stop(logic_sim, window):
    window.set_text("long\nV1 a 0 SIN(0 1 1k)\nR1 a 0 1\n.tran 1u 100\n.end", None)
    window.run()
    QApplication.processEvents()
    window.a_stop.trigger()
    assert window.process is None and window.log.toPlainText() == "Stopped."
    assert not window.a_stop.isEnabled()


def test_files(logic_sim, window, tmp_path):
    path = tmp_path / "a.net"
    path.write_bytes("title\nV1 a 0 1\nC1 a 0 1µ\n.tran 1u\n.end\n".encode("cp1252"))
    window.open(str(path))
    assert "1µ" in window.editor.toPlainText() and window.windowTitle().endswith("a.net")
    window.run()
    finish(window)
    assert window.log.toPlainText().startswith("Done")
    window.editor.appendPlainText("* more")
    assert window.windowTitle().endswith("*")
    assert window.save() and path.read_text(encoding="utf-8").endswith("* more")


def test_csv(logic_sim, window, tmp_path):
    example(window, "divider")
    window.write_csv(str(tmp_path / "out.csv"))
    header, first, *rows = (tmp_path / "out.csv").read_text(encoding="utf-8").splitlines()
    names = [t.signal.name for t in window.scope.traces]
    assert header.startswith("time (s),V(all) (V)") and header.count(",") == len(names)
    column = names.index("q0") + 1
    at = {float(r.split(",")[0]): r.split(",")[column] for r in rows}
    assert at[min(at, key=lambda t: abs(t - 10e-6))] == "1"
    assert at[min(at, key=lambda t: abs(t - 20e-6))] == "0"


START = """
import sys
from PyQt5.QtCore import QSettings, QTimer
from PyQt5.QtWidgets import QApplication, QMainWindow
from simplespice import app
if __name__ == "__main__":
    app.QSettings = lambda *_: QSettings(sys.argv[1] + ".ini", QSettings.IniFormat)
    def shown():
        print("shown", any(w.isVisible() for w in QApplication.topLevelWidgets()
                           if isinstance(w, QMainWindow)))
        QApplication.quit()
    run = QApplication.exec_
    QApplication.exec_ = staticmethod(lambda: (QTimer.singleShot(300, shown), run())[1])
    sys.exit(app.main())
"""


def test_app_starts(tmp_path):
    """As the user starts it, in a process of its own, with a drawing."""
    script, drawing = tmp_path / "start.py", app_module.EXAMPLES / "mixed_signal.asc"
    script.write_text(START, encoding="utf-8")
    copy = tmp_path / "circuit.asc"
    copy.write_bytes(drawing.read_bytes())
    done = subprocess.run([sys.executable, str(script), str(copy)], capture_output=True,
                          text=True, timeout=60)
    assert done.returncode == 0 and "shown True" in done.stdout, done.stderr


def test_dark_title_bar(qapp):
    """Used on Windows only, but it must not fail anywhere."""
    dialog = QDialog()
    assert _DarkTitleBarFilter(qapp).eventFilter(dialog, QShowEvent()) is False
