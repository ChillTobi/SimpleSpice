"""Power loss, temperatures and math signals in the window."""

import numpy as np
import pytest
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication
from test_app import finish
from test_canvas import PARTS, place, window  # noqa: F401

from simplespice.app import EXAMPLES
from simplespice.formula import Formula
from simplespice.heat import Settings, thermal
from simplespice.heatdialog import HeatSinkDialog
from simplespice.heatsink import parse
from simplespice.mathdialog import MathDialog
from simplespice.panels import AnalysisDialog
from simplespice.schematic import Flag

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
    assert dialog.result() != dialog.Accepted and "-50 to 150 step 25" in dialog.problem.text()
    dialog.temperature.setText("-40, 85")
    dialog._check()
    assert dialog.result() == dialog.Accepted
    amp.set_analysis(dialog.line(), dialog.temperature.text(), True)
    assert amp.view.document.temperature() == "-40 85" and amp.view.document.heating
    amp.set_analysis(dialog.line(), None, False)
    assert amp.view.document.temperature() == "-40 85" and not amp.view.document.heating


def test_temperature_and_power_are_shown_separately(logic_sim, window):  # noqa: F811
    window.open_example(EXAMPLES / "mosfet_heating.asc")
    finish(window)
    both = window.view.losses["m1"][0]
    assert " W · " in both and both.endswith("°C") and "°C" not in window.view.losses["r1"][0]
    window.a_losses.trigger()
    assert window.view.losses["m1"][0] == both.split(" · ")[1]
    assert "r1" not in window.view.losses
    window.a_heat.trigger()
    assert not window.view.losses
    window.a_losses.trigger()
    assert window.view.losses["m1"][0] == both.split(" · ")[0]
    settings = window.settings
    assert settings.value("losses", type=bool) and not settings.value("temperatures", type=bool)
    window.a_heat.trigger()


def test_heat_sink_of_a_part(window):  # noqa: F811
    window.new()
    part = place(window.view, "IRF540N", 208, 208)
    window.view.select({part.id})
    QApplication.processEvents()
    panel, name = window.component, part.name
    assert panel.fields["Heat sink"].text() == "None"
    assert panel.fields["Package"].currentText() == "TO-220 (datasheet)"
    assert "62" in panel.fields["Thermal"].text() and "1.15" in panel.fields["Thermal"].text()

    def answer():
        dialog = QApplication.activeModalWidget()
        assert isinstance(dialog, HeatSinkDialog)
        for field, value in zip(dialog.size, (60, 80, 4), strict=True):
            field.setText(str(value))
        dialog.accept()

    QTimer.singleShot(0, answer)
    panel.fields["Heat sink"].click()
    document = window.view.document
    line = f"*@heatsink {name} material=aluminium size=60x80x4 layer=grease"
    assert line in [t.text for t in document.texts]
    assert "60 x 80 mm" in panel.fields["Heat sink"].text()
    panel._package(document.components[0], "TO-247")
    assert window.view.document.part_lines("package") == {name.lower(): "TO-247"}
    QApplication.processEvents()
    assert "Air 40" in panel.fields["Thermal"].text()
    panel._rename(document.components[0], "M7")
    document = window.view.document
    assert list(document.part_lines("heatsink")) == ["m7"]
    assert document.part_lines("package") == {"m7": "TO-247"}
    assert "@package M7 TO-247" in document.to_text()
    window.view.select({document.components[0].id})
    window.view.delete()
    document = window.view.document
    assert not document.part_lines("heatsink") and not document.part_lines("package")
    assert "IRF540N" in PARTS


def test_heat_sink_dialog(window):  # noqa: F811
    data = thermal("M1", "IRF540N", Settings())
    dialog = HeatSinkDialog(window, "M1", data, None, 10.0)
    text = dialog.estimate.text()
    assert "Volume 7.5 cm³, mass 20.2 g, heat capacity 18.2 J/K, surface 56 cm²" in text
    assert "min" in text and dialog.ok.isEnabled()
    dialog.fins[0].setText("60")
    assert "do not fit" in dialog.problem.text() and not dialog.ok.isEnabled()
    dialog.fins[0].setText("8")
    assert dialog.sink().fins == (8, 20, 1.5) and dialog.ok.isEnabled()
    dialog.area.setText("300")
    dialog.thickness.setText("0.3")
    assert dialog.sink().surface == 300 and dialog.sink().thickness == 0.3
    dialog.layer.setCurrentIndex(dialog.layer.findData("mica"))
    assert dialog.sink().thickness is None and dialog.sink().layer == "mica"
    dialog.size[0].setText("wide")
    assert "not a number" in dialog.problem.text()
    dialog.kind.setCurrentIndex(0)
    assert dialog.sink() is None and "62 K/W" in dialog.estimate.text()
    assert "#ff4d4d" in dialog.estimate.text()          # 10 W without a heat sink
    again = HeatSinkDialog(window, "M1", data, parse("4.5"))
    assert again.sink() == parse("4.5")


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


def test_temperature_of_one_part(logic_sim, window):  # noqa: F811
    window.new()
    part = place(window.view, "NTC", 208, 208)
    window.view.select({part.id})
    QApplication.processEvents()
    panel = window.component
    assert "Temperature (°C)" in panel.fields and "β value" in panel.fields and "dT" not in panel.fields
    panel._own_temperature(part, "0 to 100 step 50")
    name = window.view.document.components[0].name
    assert window.view.document.part_lines("temperature") == {name.lower(): "0 to 100 step 50"}
    panel._own_temperature(window.view.document.components[0], "warm")
    assert "numbers" in window.statusBar().currentMessage()
    panel._own_temperature(window.view.document.components[0], "")
    assert not window.view.document.part_lines("temperature")


def test_net_names(amp, monkeypatch):
    view = amp.view
    painted = []            # not the picture: without a screen, Windows has no letters

    def names():
        painted.extend(name for name, _ in found())
        return found()
    found = view.net_labels
    monkeypatch.setattr(view, "net_labels", names)
    amp.view.document.flags[:] = [f for f in view.document.flags if f.name == "0"]
    view.commit()
    assert not view.net_names
    view.grab()
    assert not painted
    amp.a_net_names.trigger()
    assert [name for name, _ in view.net_labels()] == ["N001"]
    painted.clear()
    view.grab()
    assert painted == ["N001"] and amp.settings.value("net_names", type=bool)
    wire = view.document.wires[1]
    view.document.flags.append(Flag(*wire.a, "out"))
    view.commit()
    assert view.net_labels() == []                      # it has a name of its own now
    amp.a_net_names.trigger()
    assert not view.net_names
