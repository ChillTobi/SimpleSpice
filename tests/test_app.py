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
                   + abs(c.blue() - color.blue()) for c in near) < 250, t        # a thin smooth line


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


RLC = "t\nI1 0 a AC 1\nR1 a b 5\nL1 b c 1m\nC1 c 0 1u\n.ac dec 50 100 100k\n.end"


@pytest.fixture
def impedance(logic_sim, window):
    window.set_text(RLC, None)
    window.run()
    finish(window)
    return window


def test_ac_analysis(impedance, tmp_path):
    window, scope = impedance, impedance.scope
    assert window.log.toPlainText().startswith("Done")
    assert (scope.log_x, scope.scale, scope.frequency) == (True, "dB", True)
    assert [p.unit for p in scope.layout_panes()[0]] == ["V", "°"]
    assert not window.plots.isTabEnabled(1) and not window.a_fft.isEnabled()
    assert scope.x(1000) - scope.x(100) == pytest.approx(scope.x(1e5) - scope.x(1e4))
    assert scope.time(scope.x(1234)) == pytest.approx(1234)
    scope.zoom(0.5, 1000)
    assert np.log10(scope.t1 / scope.t0) == pytest.approx(1.5)
    assert scope.x(1000) == pytest.approx(scope.plot_rect().left() + scope.plot_rect().width() / 3)
    scope.fit()
    assert (scope.t0, scope.t1) == pytest.approx((100, 1e5))
    window.write_csv(str(tmp_path / "ac.csv"))
    rows = (tmp_path / "ac.csv").read_text().splitlines()
    assert rows[0].startswith("frequency (Hz),V(a) (V),V(a) phase (deg)")
    assert len(rows) == 1 + 151


def test_an_impedance_can_be_negative(impedance):
    """The imaginary part below the resonance at 5 kHz; the real part is the resistor."""
    window, scope = impedance, impedance.scope
    window.shown = {"V(a)"}
    window._update_traces()
    for view, low, high in ((3, -1600, 600), (2, 5, 5)):
        window.plots.bar.view.setCurrentIndex(view)
        window.plots.bar.set_choice(True, "linear")
        pane, = scope.layout_panes()[0]
        y = scope._values(pane.traces[0], "V")
        assert (y.min(), y.max()) == pytest.approx((low, high), rel=0.06)
        assert pane.low < y.min() and pane.high > y.max()
        assert not scope.grab().isNull()
    window.plots.bar.set_choice(True, "log")
    assert not scope.grab().isNull()


@pytest.mark.parametrize("log_x", [False, True])
@pytest.mark.parametrize("scale", ["linear", "log"])
def test_axes_of_signals_over_time(logic_sim, window, log_x, scale):
    example(window, "buck_hysteretic")
    window.plots.bar.set_choice(log_x, scale)
    scope = window.scope
    assert (scope.t0 > 0) == log_x and scope.t1 == scope.tstop
    scope.set_cursors(True)
    scope._hover = QPointF(300, 60)
    assert not scope.grab().isNull()
    scope.zoom(0.3)
    scope._shift(5, scope.t0, scope.t1)
    assert scope.t1 == pytest.approx(scope.tstop)
    scope.fit()
    assert (scope.t0 > 0) == log_x and scope.t1 == pytest.approx(scope.tstop)


def test_the_fft_controls_do_not_widen_the_window(window):
    window.plots.show()
    window.show()
    QApplication.processEvents()
    before = window.width()
    window.plots.setCurrentIndex(1)
    QApplication.processEvents()
    assert window.width() == before
    assert window.plots.minimumSizeHint().width() < 700


def test_fft(logic_sim, window, tmp_path):
    window.set_text("t\nV1 a 0 SINE(1 2 10k)\nR1 a b 1k\nC1 b 0 1n\n.tran 2m\n.end", None)
    window.run()
    finish(window)
    window.list.setCurrentItem(next(i for i in window.list.items() if i.text(0) == "V(b)"))
    window.a_fft.trigger()
    page = window.plots.fft
    assert window.plots.current is page.scope and page.shown.name == "V(b)"
    peak = 1 + np.argmax(abs(page.shown.y[20:])) + 19
    assert page.shown.t[peak] == pytest.approx(10e3)
    assert abs(page.shown.y[peak]) == pytest.approx(2, rel=0.01)
    page.choose("I(R1)")
    page.refresh()
    assert page.shown.unit == "A"
    window.scope.set_time(0.5e-3, 1e-3)
    page.range.setCurrentIndex(1)
    page.refresh()
    assert page.shown.t[1] == pytest.approx(2000) and page.scope.t0 == pytest.approx(2000)
    for scale in ("linear", "log", "dB"):
        page.bar.set_choice(scale != "dB", scale)
        page.scope._hover = QPointF(300, 60)
        assert not page.scope.grab().isNull()
    window.a_cursors.setChecked(True)
    assert page.scope.cursors and window.scope.cursors is None
    window.write_csv(str(tmp_path / "fft.csv"))
    assert (tmp_path / "fft.csv").read_text().startswith("frequency (Hz),I(R1) (A)")
    window.plots.setCurrentIndex(0)
    assert not window.a_cursors.isChecked()
