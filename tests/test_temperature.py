"""The plot over the temperature."""

import csv

import numpy as np
import pytest
from PyQt5.QtCore import Qt
from test_app import finish
from test_canvas import window  # noqa: F401

from simplespice.app import EXAMPLES
from simplespice.simulate import Result, Signal, simulate
from simplespice.temperature import over_temperature, run_temperature, temperature_curves

NTC = EXAMPLES / "ntc_thermometer.asc"
DIVIDER = """* resistor with a temperature coefficient
V1 in 0 SINE(5 1 1k)
R1 in out 1k
R2 out 0 {R} tc=0.01
.param R=1k
.tran 2m
"""


def curve(result, name, value="end", span=None):
    curves = temperature_curves(result, value, *(span or (result.tstart, result.tstop)))
    return next(s for s in curves if s.name == name)


def test_names_of_runs():
    assert run_temperature("-50°C") == -50 and run_temperature("R=1k 12.5°C") == 12.5
    assert run_temperature("R=1k") is None and run_temperature("") is None


def test_values(logic_sim):
    result = simulate(DIVIDER + ".temp 127 -23 27\n.end")
    assert over_temperature(result)
    mean = curve(result, "V(out)", "mean")
    r2 = np.array([0.5, 1, 2])                          # 1 % per degree, in the order of the axis
    assert list(mean.t) == [-23, 27, 127] and mean.unit == "V"
    assert mean.y == pytest.approx(5 * r2 / (1 + r2), rel=2e-3)
    assert curve(result, "V(out)", "pkpk").y == pytest.approx(2 * r2 / (1 + r2), rel=1e-2)
    top = curve(result, "V(out)", "end", (0, 0.25e-3))              # there the sine is highest
    assert top.y == pytest.approx(6 * r2 / (1 + r2), rel=5e-3)


def test_with_a_sweep(logic_sim):
    result = simulate(DIVIDER + ".step param R list 1k 3k\n.step temp -50 150 100\n.end")
    curves = {s.name for s in temperature_curves(result, "mean", 0, 2e-3) if s.base == "V(out)"}
    assert curves == {"V(out) R=1k", "V(out) R=3k"}
    assert not over_temperature(simulate(DIVIDER + ".step param R list 1k 3k\n.end"))
    ac = DIVIDER.replace("SINE(5 1 1k)", "AC 1").replace(".tran 2m", ".ac dec 5 1 1k")
    assert not over_temperature(simulate(ac + ".temp 0 50\n.end"))


def test_logic_has_its_last_level():
    t = np.array([0.0, 1.0])
    signals = [Signal(f"q {n}°C", "logic", t, np.array([0.0, level]), "q", f"{n}°C")
               for n, level in ((0, 0.0), (50, 1.0))]
    result = Result(signals, 0.0, 2.0, runs={"0°C": 0, "50°C": 50})
    assert list(curve(result, "q", "mean").y) == [0, 1]


@pytest.fixture
def warm(logic_sim, window):  # noqa: F811
    window.open_example(NTC)
    finish(window)
    return window


def test_opens_with_the_temperature_axis(warm, tmp_path):
    plots, scope = warm.plots, warm.plots.temperature.scope
    assert plots.current is scope and [t.signal.name for t in scope.traces] == ["V(out)"]
    assert (scope.t0, scope.t1) == (-50, 150) and scope.shows_everything
    assert {label for _, label in scope._time_ticks()[0]} >= {"-50 °C", "0 °C", "100 °C"}
    signal = scope.traces[0].signal
    assert len(signal.t) == 9 and (np.diff(signal.y) < 0).all()
    assert signal.y[3] == pytest.approx(2.5, rel=1e-3)                  # 25 °C
    warm.grab()
    # the panel with the axes, and the measurements
    assert warm.axes.rows[-1, ""][0].text() == "-50"
    warm.axes.rows[-1, ""][1].setText("100")
    warm.axes.rows[-1, ""][1].setModified(True)
    warm.axes.rows[-1, ""][1].editingFinished.emit()
    assert scope.t1 == 100
    warm._picked("V(out) 25°C")
    assert "at -50 °C" in warm.properties.values["max"].text()
    warm.write_csv(str(tmp_path / "t.csv"))
    rows = list(csv.reader(open(tmp_path / "t.csv", encoding="utf-8")))
    assert rows[0] == ["temperature (°C)", "V(out) (V)"] and len(rows) == 10


def test_ticks_decide_what_is_shown(warm):
    scope = warm.plots.temperature.scope
    for item in warm.list.items():
        if item.data(0, Qt.UserRole + 2) == "V(vcc)":
            item.setCheckState(0, Qt.Checked)
    assert {t.signal.name for t in scope.traces} == {"V(out)", "V(vcc)"}
    scope.hide_requested.emit("V(out)")
    assert {t.signal.name for t in scope.traces} == {"V(vcc)"}
    assert not any("V(out)" in name for name in warm.shown)
    scope.dropped.emit("V(out) 25°C", ("new", 1))
    assert {t.signal.name for t in scope.traces} == {"V(out)", "V(vcc)"} and len(scope.views) == 2


def test_the_tab_stays_as_chosen(warm):
    warm.plots.setCurrentIndex(0)
    warm.run()
    finish(warm)
    assert warm.plots.currentIndex() == 0 and warm.plots.isTabEnabled(2)
    warm.plots.setCurrentIndex(2)
    warm.open_example(EXAMPLES / "lm358_amplifier.asc")
    finish(warm)
    assert warm.plots.currentIndex() == 0 and not warm.plots.isTabEnabled(2)


def test_kept_with_the_circuit(warm, tmp_path):
    path = tmp_path / "ntc.asc"
    page = warm.plots.temperature
    page.value.setCurrentIndex(1)
    page.y.setCurrentIndex(1)
    page._scaled()
    page.scope.set_time(0, 100)
    assert warm._write(str(path))
    warm.new()
    assert page.value.currentIndex() == 0 and page.scope.scale == "linear"
    warm.open(str(path))
    warm.run()
    finish(warm)
    assert page.value.currentIndex() == 1 and page.scope.scale == "log"
    assert (page.scope.t0, page.scope.t1) == (0, 100)
