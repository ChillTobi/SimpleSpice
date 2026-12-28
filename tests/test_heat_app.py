"""Power loss, temperatures and math signals in the window."""

import numpy as np
import pytest
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication
from test_app import finish
from test_canvas import PARTS, place, window  # noqa: F401

from simplespice.app import EXAMPLES
from simplespice.formula import Formula
from simplespice.mathdialog import MathDialog
from simplespice.panels import AnalysisDialog

AMP = """Version 4
SHEET 1 880 680
WIRE 0 96 0 112
WIRE 0 96 96 96
WIRE 96 96 96 112
FLAG 0 192 0
FLAG 96 192 0
FLAG 96 96 out
SYMBOL voltage 0 96 R0
SYMATTR InstName V1
SYMATTR Value SINE(0 10 1k)
SYMBOL res 80 96 R0
SYMATTR InstName R1
SYMATTR Value 50
TEXT 0 240 Left 2 !.tran 10m
"""


@pytest.fixture
def amp(logic_sim, window, tmp_path):  # noqa: F811
    path = tmp_path / "amp.asc"
    path.write_text(AMP)
    window.open(str(path))
    run(window)
    return window


def run(window):  # noqa: F811
    window.run()
    finish(window)
    assert "Done" in window.log.toPlainText(), window.log.toPlainText()


def shown(window):  # noqa: F811
    return {t.signal.name for t in window.scope.traces}


def item(window, name):  # noqa: F811
    return next(i for i in window.list.items() if i.data(0, Qt.UserRole) == name)


def test_losses_in_the_drawing(amp):
    text, hot = amp.view.losses["r1"]
    assert text == "1 W" and not hot
    assert amp.view.losses["v1"][0] == "supplies 1 W"
    assert not amp.view.grab().isNull()
    amp.a_losses.trigger()
    assert not amp.view.losses and not amp.settings.value("losses", True, type=bool)
    amp.a_losses.trigger()
    assert amp.view.losses
    # another value: the result does not belong to the drawing any more
    amp.view.document.components[1].attributes["Value"] = "100"
    amp.view.commit()
    assert not amp.view.losses
    amp.view.undo()
    assert amp.view.losses["r1"][0] == "1 W"


def test_losses_between_the_cursors(amp):
    amp.a_cursors.setChecked(True)
    amp.scope.cursors[:] = [0.23e-3, 0.27e-3]           # at the top of the sine
    amp.scope.view_changed.emit()
    amp.plots.changed.emit()
    assert amp.view.losses["r1"][0].startswith("1.9")


def test_probe_the_power(amp):
    amp._probed("power", "R1")
    assert "P(R1)" in shown(amp)
    assert {p.unit for p in amp.scope.layout_panes()[0]} == {"V", "W"}
    assert any("Power" in t or "View" in t for t in amp.axes._titles)
    amp._probed("power", "R1")
    assert "P(R1)" not in shown(amp)


def test_a_view_has_two_axes(amp):
    for name in ("I(R1)", "P(R1)"):
        item(amp, name).setCheckState(0, Qt.Checked)
    scope = amp.scope
    where = next(i for i, v in enumerate(scope.views) if "V(out)" in v)
    scope.move("I(R1)", ("into", where))
    where = next(i for i, v in enumerate(scope.views) if "V(out)" in v)
    assert "I(R1)" in scope.views[where]
    scope.move("P(R1)", ("into", where))
    where = next(i for i, v in enumerate(scope.views) if "V(out)" in v)
    assert "P(R1)" not in scope.views[where] and any("P(R1)" in v for v in scope.views)
    scope.grab()


def test_several_temperatures(amp):
    amp.set_analysis(".tran 2m", "0 to 50 step 25", False)
    assert amp.view.document.temperature() == "0 to 50 step 25"
    run(amp)
    assert {"V(out) 0°C", "V(out) 25°C", "V(out) 50°C"} <= shown(amp)
    home = item(amp, "V(out) 25°C").parent()
    assert home.text(0) == "V(out)" and home.childCount() == 3
    home.setCheckState(0, Qt.Unchecked)
    assert not any(name.startswith("V(out)") for name in shown(amp))
    amp._probed("net", "out")
    assert "V(out) 50°C" in shown(amp)
    amp.set_analysis(".tran 2m", "", False)
    run(amp)
    assert not amp.view.document.temperature() and "V(out)" in shown(amp)


def test_settings_dialog(amp):
    dialog = AnalysisDialog(amp, ".tran 5m", "25 85", True)
    assert dialog.temperature.text() == "25 85" and dialog.heating.isChecked()
    dialog.temperature.setText("hot")
    dialog._check()
    assert dialog.result() != dialog.Accepted and "0 to 100 step 25" in dialog.problem.text()
    dialog.temperature.setText("-40, 85")
    dialog._check()
    assert dialog.result() == dialog.Accepted
    amp.set_analysis(dialog.line(), dialog.temperature.text(), True)
    assert amp.view.document.temperature() == "-40 85" and amp.view.document.heating
    amp.set_analysis(dialog.line(), None, False)
    assert amp.view.document.temperature() == "-40 85" and not amp.view.document.heating


def test_heat_sink_of_a_part(window):  # noqa: F811
    window.new()
    document = window.view.document
    part = place(window.view, "IRF540N", 208, 208)
    window.view.select({part.id})
    QApplication.processEvents()
    window.component._sink(part, "5 K/W")
    document = window.view.document
    assert document.heat_sinks() == {part.name.lower(): "5"}
    assert f"*@heatsink {part.name} 5" in [t.text for t in document.texts]
    window.component._rename(document.components[0], "M7")
    assert window.view.document.heat_sinks() == {"m7": "5"}
    window.view.select({window.view.document.components[0].id})
    window.view.delete()
    assert not window.view.document.heat_sinks()
    assert "IRF540N" in PARTS


def test_math_signal(amp):
    amp.set_math(None, Formula("loss", "V(out)*I(R1)"))
    signal = amp.result["loss"]
    assert "loss" in shown(amp) and signal.unit == "W"
    assert signal.y == pytest.approx(amp.result["P(R1)"].y, abs=1e-6)
    amp.set_math(amp.formulas[0], Formula("size", "abs(V(out))"))
    assert "size" in shown(amp) and "loss" not in shown(amp)
    color = amp.colors["size"]
    run(amp)                                            # calculated again
    assert "size" in shown(amp) and amp.colors["size"] == color
    amp.plots.fft.choose("size")
    amp.set_math(amp.formulas[0], None)
    assert not amp.formulas and "size" not in shown(amp)
    assert not any(i.data(0, Qt.UserRole) == "size" for i in amp.list.items())


def test_math_is_saved_with_the_plot(amp):
    amp.set_math(None, Formula("V(out)/2", "V(out)/2"))
    path = amp.path
    amp.new()
    assert not amp.formulas
    amp.open(path)
    assert amp.formulas == [Formula("V(out)/2", "V(out)/2")]
    run(amp)
    assert "V(out)/2" in shown(amp)
    assert np.ptp(amp.result["V(out)/2"].y) == pytest.approx(10, rel=1e-2)


def test_formula_without_its_signal(amp):
    amp.set_math(None, Formula("x", "I(R1)*2"))
    amp.view.document.components[1].attributes["InstName"] = "R9"
    amp.view.commit()
    run(amp)
    assert "x: There is no signal I(R1)" in amp.log.toPlainText()


def test_math_dialog(amp):
    dialog = MathDialog(amp, amp.result, None, {"v(out)"})
    assert not dialog.ok.isEnabled()
    dialog.signals.itemActivated.emit(dialog.signals.findItems("V(out)", Qt.MatchExactly)[0])
    assert dialog.text.text() == "V(out)" and not dialog.ok.isEnabled()     # taken
    dialog.text.selectAll()
    row = next(i for i in range(dialog.functions.count())
               if dialog.functions.item(i).data(Qt.UserRole) == "rms")
    dialog.functions.itemActivated.emit(dialog.functions.item(row))
    assert dialog.formula() == Formula("rms(V(out))", "rms(V(out))")
    assert dialog.ok.isEnabled() and "in V" in dialog.state.text()
    dialog.name.setText("effective")
    assert dialog.formula().name == "effective"
    QTest.keyClicks(dialog.text, "+")
    assert not dialog.ok.isEnabled() and "too early" in dialog.state.text()


def test_heating_example(logic_sim, window):  # noqa: F811
    window.open_example(EXAMPLES / "mosfet_heating.asc")
    finish(window)
    text, hot = window.view.losses["m1"]
    assert " W · " in text and "°C" in text and not hot
    window.open_example(EXAMPLES / "reference_temperature.asc")
    finish(window)
    assert {"V(zener) 85°C", "V(tl431) 85°C"} <= shown(window)
    end = {name: window.result[name].y[-1] for name in
           ("V(tl431) -40°C", "V(tl431) 85°C", "V(zener) -40°C", "V(zener) 85°C")}
    assert end["V(tl431) 85°C"] == pytest.approx(12, abs=0.15)
    assert abs(end["V(tl431) 85°C"] - end["V(tl431) -40°C"]) < 0.1
    assert end["V(zener) 85°C"] - end["V(zener) -40°C"] == pytest.approx(1.05, abs=0.15)
