"""The Smith chart."""

import csv
import math

import numpy as np
import pytest
from PyQt5.QtCore import QPoint, QPointF, Qt
from PyQt5.QtTest import QTest
from test_app import finish
from test_canvas import window  # noqa: F401

from simplespice.app import EXAMPLES
from simplespice.simulate import simulate
from simplespice.smith import SmithChart, curves, describe, impedance, reflection, suggestion, swr


def test_known_points():
    z = np.array([50, 0, 100, 50j, -50j, 1e15])
    assert reflection(z, 50) == pytest.approx([0, -1, 1 / 3, 1j, -1j, 1])
    for value in (20 + 30j, 100 - 5j, -10 + 2j):
        assert impedance(complex(reflection(np.array([value]), 50)[0]), 50) == pytest.approx(value)
    assert swr(1 / 3) == pytest.approx(2) and swr(1j) == math.inf == swr(1.2)
    text = "\n".join(describe(1e6, 50 + 2j * math.pi * 1e6 * 1e-6, 50))
    assert "50 Ω in series with 1 uH" in text and "VSWR = 1.134" in text
    assert "in series with 1 nF" in "\n".join(describe(1e6, 10 - 1j / (2 * math.pi * 1e-3), 50))
    assert "∞ dB" in "\n".join(describe(1e6, 50 + 0j, 50))


@pytest.mark.parametrize("lines, found", [
    ("V1 in 0 AC 1\nR1 in 0 50\nC1 in 0 1p", ("V(in)", "-I(V1)")),
    ("V1 g 0 0 AC 1\nR1 g in 50\nC1 in 0 1p", ("V(in)", "-I(V1)")),       # behind the generator
    ("V1 g 0 AC 1\nR1 in g 50\nC1 in 0 1p", ("V(in)", "-I(V1)")),
    ("V1 g 0 AC 1\nR1 g in 20\nC1 in 0 1p", ("V(g)", "-I(V1)")),            # a part of the load
    ("V1 g 0 AC 1\nL1 g in 1n\nC1 in 0 1p", ("V(g)", "-I(V1)")),
    ("V2 vcc 0 5\nI1 0 b 0 AC 1\nR1 b 0 5", ("V(b)", "I(I1)")),
    ("I1 b 0 AC 1\nR1 b 0 5", ("V(b)", "-I(I1)")),
    ("V2 vcc 0 5\nV3 a 0 AC 0\nR1 b 0 5", None)])
def test_suggestion(lines, found):
    assert suggestion(f"* title\n{lines}\n.ac dec 5 1 10\n.end", 50) == found


@pytest.mark.parametrize("source", ["V1 in 0 AC 1", "V1 g 0 AC 1\nR9 g in 50", "I1 0 in AC 2"])
def test_impedance_of_a_circuit(logic_sim, source):
    net = f"* t\n{source}\nR1 in a 20\nL1 a 0 10n\n.ac dec 10 1Meg 1G\n.end"
    curve, = curves(simulate(net), *suggestion(net, 50), 50)
    assert curve.z == pytest.approx(20 + 2j * np.pi * curve.f * 10e-9, rel=1e-4)


def test_open_end(logic_sim):
    net = "* t\nV1 in 0 AC 1\nR1 b 0 1\n.ac dec 5 1 10\n.end"
    curve, = curves(simulate(net), "V(in)", "-I(V1)", 50)
    assert curve.gamma == pytest.approx(1, abs=1e-6)


@pytest.fixture
def matching(logic_sim, window):  # noqa: F811
    window.open_example(EXAMPLES / "smith_matching.asc")
    finish(window)
    window.a_smith.trigger()
    return window


def test_window(matching, tmp_path):
    page, chart = matching.plots.smith, matching.plots.smith.chart
    assert matching.plots.current is page and not matching.a_fft.isEnabled()
    assert (page.voltage.currentText(), page.current.currentText()) == ("V(in)", "-I(V1)")
    assert [c.name for c in chart.curves] == ["L1=15n", "L1=22.5n", "L1=30n"]
    assert chart.at(chart.curves[1], 433e6) == pytest.approx(50, abs=1.5)
    for grid in range(3):
        page.grid.setCurrentIndex(grid)
        page.refresh()
        matching.grab()
    matching.write_csv(str(tmp_path / "s.csv"))
    rows = list(csv.reader(open(tmp_path / "s.csv", encoding="utf-8")))
    assert rows[0][:2] == ["frequency (Hz)", "R (ohm) L1=15n"] and len(rows[1]) == 16
    page.z0.setText("75")
    page.z0.editingFinished.emit()
    at = np.argmin(abs(chart.curves[1].f - 433e6))
    assert abs(chart.curves[1].gamma[at]) == pytest.approx(0.2, abs=0.02)       # 25 / 125
    page.z0.setText("-3")
    page.z0.editingFinished.emit()
    assert chart.z0 == 75 and page.z0.text() == "75"


def test_cursors_are_shared(matching):
    page, chart = matching.plots.smith, matching.plots.smith.chart
    matching.a_cursors.setChecked(True)
    matching.scope.cursors[:] = [300e6, 600e6]
    page.refresh()
    assert chart.cursors == [300e6, 600e6]
    curve = chart.curves[2]
    place = chart.point(complex(curve.gamma[len(curve.f) // 2])).toPoint()
    QTest.mouseClick(chart, Qt.LeftButton, Qt.NoModifier, place)
    assert chart.chosen == "L1=30n"
    start = chart.point(complex(reflection(np.array([chart.at(curve, 300e6)]), 50)[0])).toPoint()
    end = chart.point(complex(curve.gamma[-1])).toPoint()
    QTest.mousePress(chart, Qt.LeftButton, Qt.NoModifier, start)
    QTest.mouseMove(chart, end)
    chart.moved.emit(0, 500e6)
    QTest.mouseRelease(chart, Qt.LeftButton, Qt.NoModifier, end)
    assert matching.scope.cursors[0] >= 500e6
    page.range.setCurrentIndex(1)
    matching.scope.set_time(400e6, 500e6)
    assert 395e6 < chart.curves[0].f[0] and chart.curves[0].f[-1] < 505e6
    matching.grab()


def test_zoom():
    chart = SmithChart()
    chart.resize(400, 400)
    at = QPointF(120, 300)
    before = chart.gamma(at)
    chart.zoom(0.5, at)
    assert chart.gamma(at) == pytest.approx(before) and chart.scale == 2
    assert chart.gamma(chart.point(0.3 - 0.2j)) == pytest.approx(0.3 - 0.2j)
    chart.mouseDoubleClickEvent(None)
    assert chart.scale == 1 and chart.nearest(QPointF(QPoint(5, 5))) is None


def test_s11_as_a_curve(matching):
    matching.plots.smith.trace.click()
    assert matching.plots.currentIndex() == 0
    signal = matching.result["S11 L1=22.5n"]
    at = int(np.argmin(np.abs(signal.y)))
    assert signal.t[at] == pytest.approx(433e6, rel=0.01) and abs(signal.y[at]) < 0.02
    assert "S11 L1=22.5n" in {t.signal.name for t in matching.scope.traces}
    matching.plots.smith.chart.z0 = 75.0
    matching.plots.smith.trace.click()                  # the same signal, not another one
    assert [f.name for f in matching.formulas] == ["S11"] and "75" in matching.formulas[0].text


def test_kept_with_the_circuit(matching, tmp_path):
    page, path = matching.plots.smith, tmp_path / "m.asc"
    page.voltage.setCurrentText("V(antenna)")
    page.current.setCurrentText("I(L1)")
    page.limit.setCurrentIndex(2)
    page.z0.setText("75")
    page.z0.editingFinished.emit()
    assert matching._write(str(path))
    matching.open_example(EXAMPLES / "lm358_amplifier.asc")
    finish(matching)
    assert matching.plots.currentIndex() == 0 and not matching.a_smith.isEnabled()
    assert page.chart.z0 == 50 and not page.chart.curves
    matching.open(str(path))
    matching.run()
    finish(matching)
    assert (page.voltage.currentText(), page.current.currentText()) == ("V(antenna)", "I(L1)")
    assert page.chart.z0 == 75 and page.chart.limit == 2
