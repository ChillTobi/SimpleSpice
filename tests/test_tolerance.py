"""Worst case and Monte Carlo analysis with the tolerances of the parts."""

import math
import random

import numpy as np
import pytest
from PyQt5.QtWidgets import QApplication
from test_app import finish
from test_canvas import place, window  # noqa: F401

from simplespice.app import EXAMPLES, swept
from simplespice.library import library
from simplespice.logic import NetlistError
from simplespice.schematic import Schematic
from simplespice.simulate import base_name, simulate
from simplespice.sweepdialog import set_sweep, targets
from simplespice.tolerance import CASES, parse_plan, parse_spec, settled
from simplespice.tolerancedialog import ExtremesDialog, ToleranceDialog, label_of

DIVIDER = "t\nV1 in 0 5\nR1 in out 10k\nR2 out 0 20k\n.tran 1m\n"


def analysis(text, *models):
    return simulate(text + library().models_for(models) + "\n.end")


# -- what the user writes --------------------------------------------------------------
@pytest.mark.parametrize("text, limits", [
    ("1%", (99, 101)), ("1", (99, 101)), ("0", (100, 100)), ("-20%/+80%", (80, 180)),
    ("±5 %", (95, 105)),
    ("-5%", (95, 100)), ("+80%", (100, 180)), ("90..130", (90, 130)), ("50m..1k", (0.05, 1000))])
def test_spec(text, limits):
    assert parse_spec(text).limits(100) == pytest.approx(limits)
    assert parse_spec(str(parse_spec(text))) == parse_spec(text)


@pytest.mark.parametrize("text", ["", "x", "5..1", "-", "1%%", "-20%/-5%"])
def test_no_spec(text):
    with pytest.raises(ValueError):
        parse_spec(text)


@pytest.mark.parametrize("line", [
    "*@worstcase V(out) max", "*@worstcase I(R1) mean temp=-50,25,150 from=1m to=2m",
    "*@montecarlo V(out) end runs=200 spread=normal low=3.2 high=3.4"])
def test_plan_and_back(line):
    assert parse_plan(line).line() == line


@pytest.mark.parametrize("lines, problem", [
    ("*@worstcase V(out) end", "No part has a tolerance"),
    ("*@worstcase V(x) end\n*@tolerance R1 1%", "no signal"),
    ("*@worstcase V(out) foo\n*@tolerance R1 1%", "Line 6"),
    ("*@worstcase V(out) end\n*@tolerance R1 x", "not a tolerance"),
    ("*@worstcase V(out) upper\n*@tolerance R1 1%", "over time"),
    ("*@worstcase V(out) end\n*@tolerance R1 1%\n.step param x 1 3 1", "not possible together")])
def test_problems(lines, problem):
    with pytest.raises(NetlistError, match=problem):
        analysis(DIVIDER + lines + "\n")


# -- the worst case --------------------------------------------------------------------
def test_divider():
    result = analysis(DIVIDER + "*@tolerance resistors 1%\n*@worstcase V(out) end\n")
    report = result.tolerance
    assert report.nominal == pytest.approx(10 / 3, rel=1e-5)
    assert report.lowest == pytest.approx(5 * 19.8 / (19.8 + 10.1), rel=1e-5)
    assert report.highest == pytest.approx(5 * 20.2 / (20.2 + 9.9), rel=1e-5)
    assert report.every and report.runs == 5
    assert list(result.runs) == list(CASES)
    for case in CASES:
        curve = next(s for s in result.signals if s.name == f"V(out) {case}")
        assert curve.base == "V(out)" and curve.y[-1] == pytest.approx(getattr(report, case))
    rows = {row.name: row for row in report.rows}
    assert rows["R1"].effect < 0 < rows["R2"].effect
    assert rows["R1"].at_lowest == pytest.approx(10.1e3)
    assert rows["R2"].at_lowest == pytest.approx(19.8e3)


def test_own_tolerance_wins():
    text = DIVIDER + "*@tolerance resistors 1%\n*@tolerance R1 0\n*@worstcase V(out) end\n"
    assert [row.name for row in analysis(text).tolerance.rows] == ["R2"]
    text = DIVIDER.replace("10k", "10k tol=2") + "*@worstcase V(out) end\n"         # LTspice's way
    assert analysis(text).tolerance.lowest == pytest.approx(5 * 20 / 30.2, rel=1e-5)


def test_points_have_no_tolerance():
    result = analysis("t\nV1 in 0 PWL(0 0 1u 5)\nR1 in out 10k\nR2 out 0 20k\n.tran 1m\n"
                      "*@tolerance sources 5%\n*@tolerance R1 1%\n*@worstcase V(out) end\n")
    assert len(result.warnings) == 1 and "V1" in result.warnings[0]
    assert len(result.tolerance.rows) == 1


def test_many_parts():
    """More than five: one after the other, and then all bad ones together."""
    chain = "".join(f"R{i} {'abcdefg'[i]} {'bcdefg0'[i]} 1k\n" for i in range(7))
    result = analysis(f"t\nV1 a 0 7\n{chain}.tran 1m\n*@tolerance resistors 10%\n"
                      "*@worstcase V(d) end\n")
    report = result.tolerance
    assert not report.every and report.runs == 1 + 2 * 7 + 3
    assert report.lowest == pytest.approx(7 * 4 * 0.9 / (4 * 0.9 + 3 * 1.1), rel=1e-5)
    assert report.highest == pytest.approx(7 * 4 * 1.1 / (4 * 1.1 + 3 * 0.9), rel=1e-5)


def test_cut_off():
    report = analysis("t\nV1 in 0 AC 1\nR1 in out 1k\nC1 out 0 1u\n.ac dec 100 1 100k\n"
                      "*@tolerance R1 1%\n*@tolerance capacitors 10%\n"
                      "*@worstcase V(out) upper\n").tolerance
    for found, scale in ((report.nominal, 1), (report.lowest, 1.01 * 1.1),
                         (report.highest, 0.99 * 0.9)):
        assert found == pytest.approx(1 / (2 * math.pi * 1e-3) / scale, rel=2e-3)
    assert report.unit == "Hz"


def test_gain_of_one_transistor():
    """The other one with the same model keeps its gain, and both keep their heat."""
    result = analysis("t\nV1 vcc 0 12\nR1 vcc b 1Meg\nR2 vcc c 1k\nQ1 c b 0 BC547B\nR3 vcc d 1Meg\n"
                      "R4 vcc e 1k\nQ2 e d 0 BC547B\n.tran 1m\n*@tolerance Q1 Bf=200..450\n"
                      "*@worstcase V(c) end\n", "BC547B")
    report = result.tolerance
    assert report.lowest < report.nominal - 0.5 and report.highest > report.nominal + 0.5
    others = [next(s for s in result.signals if s.name == f"V(e) {case}").y[-1] for case in CASES]
    assert np.ptp(others) < 1e-6
    assert set(result.thermal) == {"Q1", "Q2"} and not result.warnings


def test_real_capacitor_is_in_the_group():
    result = analysis("t\nV1 a 0 PULSE(0 5 0 1u 1u 1 2)\nR1 a b 1k\nX1 b 0 EC_1000u_25V\n.tran 1\n"
                      "*@tolerance capacitors 20%\n*@worstcase V(b) end\n", "EC_1000u_25V")
    assert [row.name for row in result.tolerance.rows] == ["X1 C"]
    assert result.tolerance.lowest == pytest.approx(5 * (1 - math.exp(-1 / 1.2)), rel=0.02)


def test_temperatures():
    result = analysis("t\nV1 a 0 5\nR1 a b 1k\nR2 b 0 1k tc=0.01\n.tran 1m\n*@tolerance R1 1%\n"
                      "*@worstcase V(b) end temp=-50,25,150\n")
    report = result.tolerance
    assert report.temperatures[0] == -50 and report.temperatures[2] == 150
    assert report.rows[0].name == "Temperature" and report.rows[0].effect > 0
    assert report.runs == 1 + 3 * 2


# -- random values ---------------------------------------------------------------------
def test_monte_carlo():
    text = DIVIDER + "*@tolerance resistors 1%\n*@montecarlo V(out) end runs=60 low=3.32 high=3.345\n"
    report = analysis(text).tolerance
    assert len(report.values) == 60 and report.runs == 61
    assert 3.311 <= report.lowest < 3.33 < 3.336 < report.highest <= 3.3556
    inside = np.mean((report.values >= 3.32) & (report.values <= 3.345))
    assert report.good == pytest.approx(inside)
    again = analysis(text).tolerance
    assert np.array_equal(report.values, again.values)
    normal = analysis(text.replace("runs=60", "runs=60 spread=normal")).tolerance
    assert normal.values.std() < report.values.std()


def test_mc_of_ltspice():
    result = simulate(DIVIDER.replace("10k", "{mc(10k,0.01)}") + ".step param run 1 60 1\n.end")
    ends = [s.y[-1] for s in result.signals if s.base == "V(out)"]
    assert len(ends) == 60 and len(set(ends)) > 50 and not result.warnings
    assert min(ends) >= 5 * 20 / 30.1 - 1e-5 and max(ends) <= 5 * 20 / 29.9 + 1e-5
    assert "mc(" not in settled("t\nR1 a 0 {mc(1k, 0.1)*2}", random.Random(1))
    report = simulate(DIVIDER.replace("10k", "{mc(10k,0.01)}")
                      + "*@montecarlo V(out) end runs=20\n.end").tolerance
    assert report.nominal == pytest.approx(10 / 3, rel=1e-5) and np.ptp(report.values) > 0


# -- the drawing -----------------------------------------------------------------------
def part(view, name):
    return next(c for c in view.document.components if c.name == name)


def test_names():
    assert base_name("V(out) lowest") == "V(out)" and swept(list(CASES))


def test_property(window):  # noqa: F811
    view = window.view
    r1 = place(view, "resistor", 0, 0)
    view.select({r1.id})
    field = window.component.fields["Tolerance"]
    field.setText("5")
    field.editingFinished.emit()
    assert view.document.tolerances(r1) == {"": "5%"}
    assert f"*@tolerance {r1.name} 5%" in view.document.to_text()
    view.undo()
    assert not view.document.tolerances(part(view, r1.name))


def test_bad_property_changes_nothing(window):  # noqa: F811
    view = window.view
    r1 = place(view, "resistor", 0, 0)
    view.select({r1.id})
    field = window.component.fields["Tolerance"]
    field.setText("much")
    field.editingFinished.emit()
    assert view.document.tolerances(r1) == {}


def test_renamed_and_deleted(window):  # noqa: F811
    view = window.view
    r1 = place(view, "resistor", 0, 0)
    view.document.set_tolerances(r1, {"": "5%"})
    view.commit()
    view.select({r1.id})
    field = window.component.fields["Name"]
    field.setText("R77")
    field.editingFinished.emit()
    assert view.document.part_lines("tolerance") == {"r77": "5%"}
    view.delete()
    assert view.document.part_lines("tolerance") == {}


def test_dialog_of_a_part(window):  # noqa: F811
    view = window.view
    q1 = place(view, "BC547B", 0, 0)
    dialog = ToleranceDialog(window, view.document, q1)
    row = dialog.keys.index("bf")
    assert row < 3 and dialog.table.item(row, 0).text().startswith("Current gain")
    dialog.table.item(row, 2).setText("200..450")
    assert dialog.ok.isEnabled()
    view.document.set_tolerances(q1, dialog.chosen())
    assert view.document.tolerances(q1) == {"bf": "200..450"}
    dialog.table.item(row, 2).setText("1..2")           # the usual gain is not in between
    assert not dialog.ok.isEnabled() and "between" in dialog.problem.text()
    dialog.deleteLater()


def test_label_of_a_reference(window):  # noqa: F811
    assert label_of(place(window.view, "TL431", 0, 0), "Vr") == "Reference voltage (V)"


def test_dialog_and_result(window):  # noqa: F811
    window.open_example(EXAMPLES / "worst_case.asc")
    finish(window)
    page, report = window.plots.tolerance, window.result.tolerance
    assert window.plots.currentWidget() is page
    assert report.runs == 33 and page.table.topLevelItemCount() == 5
    assert page.table.topLevelItem(0).text(0) == "U1 Vr"
    assert window.shown == {f"V(out) {case}" for case in CASES}
    assert 4.8 < report.lowest < 4.9 < 5.1 < report.highest < 5.25
    page.copy.click()
    assert QApplication.clipboard().text().count("\n") == 5

    document = window.view.document
    dialog = ExtremesDialog(window, document, [])
    assert dialog.signal.currentText() == "V(out)" and dialog.groups["resistors"].text() == "1%"
    assert "33 simulations" in dialog.preview.text()
    dialog.kind.setCurrentIndex(1)
    dialog.runs.setValue(20)
    dialog.low.setText("4.9")
    dialog.groups["resistors"].setText("5")
    dialog.apply(False)
    assert document.extremes() == "*@montecarlo V(out) end runs=20 low=4.9"
    assert document.part_lines("tolerance")["resistors"] == "5%"
    window.view.commit()
    window.run()
    finish(window)
    assert window.plots.tabText(4) == "Monte Carlo" and window.plots.currentWidget() is page
    assert page.histogram.isVisibleTo(page) and page.histogram.bins()[0].sum() == 20

    dialog.groups["resistors"].setText("lots")
    assert not dialog.ok.isEnabled()
    dialog.apply(True)
    assert document.extremes() == "" and "resistors" in document.part_lines("tolerance")
    window.view.commit()
    window.run()
    finish(window)
    assert window.result.tolerance is None and not window.plots.isTabEnabled(4)
    assert window.plots.currentIndex() == 0 and window.shown == {"V(out)"}
    dialog.deleteLater()


def test_not_with_a_sweep(window):  # noqa: F811
    window.open_example(EXAMPLES / "worst_case.asc")
    finish(window)
    document = window.view.document
    r1 = part(window.view, "R1")
    set_sweep(document, next(t for t in targets(document) if t.comp is r1), [1e3, 2e3])
    dialog = ExtremesDialog(window, document, [])
    assert not dialog.ok.isEnabled() and "sweep" in dialog.preview.text()
    dialog.deleteLater()


def test_the_settings_survive_the_file():
    text = (EXAMPLES / "worst_case.asc").read_text(encoding="utf-8")
    document = Schematic.parse(text)
    assert document.extremes() == "*@worstcase V(out) end"
    assert "*@worstcase V(out) end" in document.netlist().text
