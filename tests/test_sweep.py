"""Parameter sweeps: .step in netlists, and the dialog of the drawing."""

import math

import numpy as np
import pytest
from test_app import finish
from test_canvas import PARTS, place, window  # noqa: F401

from simplespice.app import EXAMPLES
from simplespice.logic import NetlistError
from simplespice.panels import TextDialog
from simplespice.schematic import Schematic
from simplespice.simulate import base_name, simulate
from simplespice.sweep import evenly, evenness, parse, short, step_line, variants
from simplespice.sweepdialog import SweepDialog, current, set_sweep, targets

RC = "t\nV1 a 0 PULSE(0 5 0 1u 1u 1 2)\nR1 a b {R}\nC1 b 0 1u\n.tran 5m\n"


# -- the command -----------------------------------------------------------------------
@pytest.mark.parametrize("line, values", [
    (".step param R 1k 3k 1k", [1e3, 2e3, 3e3]),
    (".step lin param R 1k 3.5k 1k", [1e3, 2e3, 3e3]),
    (".step param R 3 1 -1", [3, 2, 1]),
    (".step param R 0 0.3 0.1", [0, 0.1, 0.2, 0.3]),
    (".step dec param R 1 100 1", [1, 10, 100]),
    (".step oct param R 1k 8k 1", [1e3, 2e3, 4e3, 8e3]),
    (".step param R list 1k, 4.7k 2k ; text", [1e3, 4.7e3, 2e3]),
    (".step V1 5 15 5", [5, 10, 15]),
])
def test_values(line, values):
    assert parse(line).values == pytest.approx(values)


@pytest.mark.parametrize("line, problem", [
    (".step", "needs a parameter"), (".step param", "name of the parameter"),
    (".step param R 1 2", "step are needed"), (".step param R 5 1 1", "does not lead"),
    (".step param R 1 5 0", "does not lead"), (".step dec param R 0 10 1", "above zero"),
    (".step param R list", "no values"), (".step param R list 1 x", "not a number"),
    (".step param R 1 1000 1", "too many"), (".step param R 0 1 1n", "too many"),
    (".step R1 1 2 1", "{R}"), (".step NPN BC547(VAF) 1 2 1", "cannot be stepped")])
def test_wrong_commands(line, problem):
    with pytest.raises(ValueError, match=problem):
        parse(line)
    with pytest.raises(NetlistError, match="Line 7"):
        variants(RC + ".param R=1k\n" + line + "\n.end")


def test_numbers():
    assert [short(v) for v in (0, 4700, 2.2e6, -5, 1e-9, 999.9999999999999, 1e-18, 3.3e14)] == [
        "0", "4.7k", "2.2Meg", "-5", "1n", "1k", "0.001f", "330T"]
    assert evenly(1e3, 1e5, 5, True) == [1e3, 3162, 1e4, 31620, 1e5]
    for values, kind in ((evenly(1, 4, 7), "lin"), (evenly(1e-9, 1e-6, 7, True), "log"),
                         ([1, 5, 6], "list")):
        assert evenness(values) == kind
        assert parse(step_line("R", values)).values == pytest.approx(values, rel=1e-9)


# -- simulations -----------------------------------------------------------------------
def last(result, name):
    return float(result[name].y[-1])


def test_resistor(logic_sim):
    result = simulate(RC + ".param R=77k\n.step param R list 1k 2k 5k\n.end")
    assert list(result.runs) == ["R=1k", "R=2k", "R=5k"] and not result.warnings
    for run, r in (("R=1k", 1e3), ("R=2k", 2e3), ("R=5k", 5e3)):
        end = 5 * (1 - math.exp(-5e-3 / r / 1e-6))
        assert last(result, f"V(b) {run}") == pytest.approx(end, abs=5e-3)
    assert all(base_name(s.name) == s.base for s in result.signals)


def test_every_combination(logic_sim):
    text = "t\nV1 a 0 5\nR1 a b 1k\nR2 b 0 {x}\n.param z=3 x={2*y} y=1k\n.tran 1m\n"
    result = simulate(text + ".step V1 list 1 2\n.step param y 1k 2k 1k\n.end")
    assert list(result.runs) == ["V1=1 y=1k", "V1=2 y=1k", "V1=1 y=2k", "V1=2 y=2k"]
    assert last(result, "V(b) V1=2 y=1k") == pytest.approx(4 / 3, rel=1e-4)
    assert last(result, "V(b) V1=1 y=2k") == pytest.approx(0.8, rel=1e-4)


def test_with_temperatures(logic_sim):
    divider = RC.replace("C1 b 0 1u", "R2 b 0 1k tc=0.01")
    result = simulate(divider + ".step param R 1k 2k 1k\n.temp 27 127\n.end")
    assert list(result.runs) == ["R=1k 27°C", "R=1k 127°C", "R=2k 27°C", "R=2k 127°C"]
    assert last(result, "V(b) R=1k 27°C") == pytest.approx(2.5, rel=1e-3)
    assert last(result, "V(b) R=2k 127°C") == pytest.approx(2.5, rel=1e-3)
    assert base_name("V(b) R=2k 127°C") == "V(b)"


def test_ac_analysis_and_source_with_ac(logic_sim):
    result = simulate("t\nV1 a 0 5 AC 1\nR1 a b {R}\nC1 b 0 1u\n.ac dec 5 10 1k\n"
                      ".step oct param R 1k 4k 1\n.end")
    for r in (1e3, 2e3, 4e3):
        w = 2 * math.pi * 1e3 * r * 1e-6
        assert abs(result[f"V(b) R={short(r)}"].y[-1]) == pytest.approx(1 / math.hypot(1, w), rel=1e-3)
    text = variants("t\nV1 a 0 DC 5 AC 1\nR1 a 0 1\n.step V1 1 2 1\n.end").runs[1][1]
    assert "V1 a 0 2 AC 1" in text


def test_threshold_of_a_logic_part(logic_sim):
    result = simulate("t\nV1 a 0 PWL(0 0 1m 1)\nA1 a 0 0 0 0 0 q 0 SCHMITT Vt={level} Vh=0\n"
                      ".param level=0.1\n.step param level list 0.25 0.75\n.tran 1m\n.end")
    for level in (0.25, 0.75):
        signal = result[f"q level={short(level)}"]
        rises = signal.t[np.argmax(signal.y > 0.5)]
        assert rises == pytest.approx(level * 1e-3, rel=2e-2)


def test_one_that_fails_does_not_spoil_the_others(logic_sim, monkeypatch):
    from simplespice import simulate as module
    real = module._run

    def run(netlist, *args):
        if "R=2000" in netlist:
            raise module.NgSpiceError("doAnalyses: TRAN:  Timestep too small; time = 1e-05")
        return real(netlist, *args)
    monkeypatch.setattr(module, "_run", run)
    result = simulate(RC + ".step param R 1k 3k 1k\n.end")
    assert list(result.runs) == ["R=1k", "R=3k"]
    assert "With R=2k" in result.warnings[0] and "too small" in result.warnings[0]


@pytest.mark.parametrize("more, problem", [
    (".step V1 1 5 1", "constant value"), (".step V9 1 5 1", "no source V9"),
    (".step param R 1 3 1\n.step param r 1 3 1", "stepped twice"),
    (".step param R 1 10 1\n.step param x 1 10 1", "100 simulations"),
    (".step param R 1 30 1\n.temp 0 50", "60 simulations")])
def test_what_is_refused(logic_sim, more, problem):
    with pytest.raises(NetlistError, match=problem):
        simulate(RC + more + "\n.end")


def test_unused_parameter(logic_sim):
    result = simulate(RC + ".param R=1k\n.step param Z 1 2 1\n.end")
    assert "Nothing in the circuit uses the parameter Z" in result.warnings[0]


def test_progress_only_grows(logic_sim):
    seen = []
    simulate(RC + ".step param R 1k 3k 1k\n.end", seen.append)
    assert seen == sorted(seen) and seen[-1] == 1.0


# -- in the drawing ----------------------------------------------------------------------
def target(document, parameter):
    return next(t for t in targets(document) if t.parameter == parameter)


@pytest.mark.parametrize("name, parameter, value", [
    ("active_filter", "C1_value", "{C1_value}"), ("active_filter", "C1_Rser", "Rser={C1_Rser}"),
    ("motor_driver", "T1_Tmax", "Tmax={T1_Tmax}"), ("motor_driver", "V2_period", "{V2_period})"),
    ("motor_driver", "V1_value", "{V1_value}")])
def test_set_and_remove(name, parameter, value):
    document = Schematic.parse((EXAMPLES / f"{name}.asc").read_text("utf-8"))
    before = document.to_text()
    chosen = target(document, parameter)
    usual = chosen.value
    set_sweep(document, chosen, [1.0, 2.0, 5.0])
    assert value in " ".join(chosen.comp.attributes.values())
    assert document.parameters()[parameter] == usual
    assert current(document)[0].parameter == parameter and current(document)[1] == [1, 2, 5]
    assert len(variants(document.netlist().text).runs) == 3
    again = Schematic.parse(document.to_text())
    set_sweep(again, target(again, parameter), [1.0, 2.0, 3.0, 4.0])
    assert again.sweeps() == [f".step param {parameter} 1 4 1"]
    set_sweep(again, None, [])
    assert again.to_text() == before


def test_another_part_instead():
    document = Schematic.parse((EXAMPLES / "active_filter.asc").read_text("utf-8"))
    before = document.to_text()
    set_sweep(document, target(document, "R1_value"), [1.0, 2.0])
    set_sweep(document, target(document, "R2_value"), [3.0, 4.0])
    assert document.sweeps() == [".step param R2_value list 3 4"]
    assert "R1_value" not in document.to_text()
    set_sweep(document, None, [])
    assert document.to_text() == before


def test_parameter_of_the_user_stays():
    document = Schematic.parse((EXAMPLES / "active_filter.asc").read_text("utf-8"))
    next(c for c in document.components if c.name == "R1").attributes["Value"] = "{R}"
    document.add_lines([".param R=10k Q=2"])
    assert {t.parameter for t in targets(document) if t.comp is None} == {"R", "Q"}
    set_sweep(document, target(document, "R"), [1e3, 2e3])
    assert len(variants(document.netlist().text).runs) == 2
    set_sweep(document, None, [])
    assert not document.sweeps() and document.parameters() == {"R": "10k", "Q": "2"}


def test_renamed_and_deleted_parts(window):  # noqa: F811
    window.open_example(EXAMPLES / "parameter_sweep.asc")
    finish(window)
    document = window.view.document
    part = next(c for c in document.components if c.name == "R1")
    window.component._rename(part, "R7")
    assert part.get("Value") == "{R7_value}"
    assert document.sweeps()[0].startswith(".step param R7_value")
    document.remove({part.id})
    assert not document.sweeps() and not document.parameters()


# -- the window --------------------------------------------------------------------------
def run(window):  # noqa: F811
    window.run()
    finish(window)
    assert "Done" in window.log.toPlainText(), window.log.toPlainText()


def test_example(logic_sim, window):  # noqa: F811
    window.open_example(EXAMPLES / "parameter_sweep.asc")
    finish(window)
    names = [f"V(out) R1={r}" for r in (20, 50, 100, 200, 500)]
    assert set(names) <= window.shown
    assert not any(name.startswith("V(in)") for name in window.shown)       # always the same
    assert len({window.colors[n] for n in names}) == 5
    home = next(v for v in window.scope.views if names[0] in v)
    assert set(names) <= set(home)
    texts = [text for _, _, text in window.scope.tags(*window.scope.layout_panes())]
    assert texts[:2] == ["V(out) R1=20", "R1=50"]


def test_signals_follow_the_values(logic_sim, window):  # noqa: F811
    """Also names with a dot, such as R1=1.5k, and what was shown before comes back."""
    window.open_example(EXAMPLES / "active_filter.asc")
    finish(window)
    window.shown = {"V(in)", "V(out)"}
    document = window.view.document
    set_sweep(document, target(document, "R1_value"), [1.5e3, 2.2e3])
    run(window)
    assert window.shown == {"V(out) R1=1.5k", "V(out) R1=2.2k"}
    set_sweep(document, target(document, "R1_value"), [1.5e3, 3.3e3, 5e3])
    run(window)
    assert window.shown == {"V(out) R1=1.5k", "V(out) R1=3.3k", "V(out) R1=5k"}
    set_sweep(document, None, [])
    run(window)
    assert window.shown == {"V(in)", "V(out)"}


def test_dialog(window):  # noqa: F811
    window.open_example(EXAMPLES / "active_filter.asc")
    finish(window)
    document = window.view.document
    part = next(c for c in document.components if c.name == "R2")
    dialog = SweepDialog(window, document, part)
    assert dialog.part.currentText() == "R2" and dialog.remove.parentWidget() is None
    assert dialog.target.parameter == "R2_value" and dialog.values() == [5e3, 1e4, 1.5e4, 2e4]
    dialog.spacing.setCurrentIndex(dialog.spacing.findData("log"))
    dialog.first.setText("1k")
    dialog.last.setText("100k")
    dialog.count.setValue(3)
    assert dialog.values() == [1e3, 1e4, 1e5] and "3 simulations: 1k, 10k, 100k" in dialog.preview.text()
    dialog.first.setText("0")
    assert not dialog.ok.isEnabled() and "above zero" in dialog.preview.text()
    dialog.spacing.setCurrentIndex(dialog.spacing.findData("list"))
    dialog.list.setText("4k7; 10k, 22k")
    assert dialog.ok.isEnabled() and dialog.values() == [4.7e3, 1e4, 2.2e4]
    dialog.list.setText("4k7 many")
    assert not dialog.ok.isEnabled() and "'many' is not a number" in dialog.preview.text()
    set_sweep(document, dialog.target, [4.7e3, 1e4])
    again = SweepDialog(window, document)
    assert again.part.currentText() == "R2" and again.remove.parentWidget() is not None
    assert again.values() == [4.7e3, 1e4]


def test_command_dialog(window):  # noqa: F811
    dialog = TextDialog(window, True)
    for text, problem in ((".step param R 1 2", "step are needed"), (".step R1 1 2 1", "{R}"),
                          (".step param R 1k 5k 1k", ""), (".step temp 0 50 25", "")):
        dialog.edit.setPlainText(text)
        found = dialog._wrong_command()
        assert problem in found if problem else found == ""


def test_button_and_undo(window, monkeypatch):  # noqa: F811
    place(window.view, "resistor", 0, 0)
    part = window.view.document.components[-1]
    window.view.select({part.id})
    before = part.get("Value")
    monkeypatch.setattr(SweepDialog, "exec_", lambda self: 1)
    window.component.fields["Sweep"].click()
    assert part.get("Value") == "{R1_value}" and len(window.view.document.sweeps()) == 1
    assert "Change" in window.component.fields["Sweep"].text()
    window.view.undo()
    assert not window.view.document.sweeps()
    assert window.view.document.components[-1].get("Value") == before
