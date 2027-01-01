"""The export dialog and sources with files, in the window."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from PyQt5.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox
from test_app import example, finish, impedance, window  # noqa: F401 - fixtures

from simplespice import exportdialog, sources
from simplespice.app import EXAMPLES
from simplespice.exportdialog import CURSORS, FORMATS, VISIBLE, Choice, ExportDialog
from simplespice.library import symbols
from simplespice.schematic import Schematic


@pytest.fixture(autouse=True)
def no_question(monkeypatch):
    """A message that no test expects would wait for a click for ever."""
    def fail(*a):
        raise AssertionError(a[2])
    for kind in ("warning", "question"):
        monkeypatch.setattr(QMessageBox, kind, fail)


def visible(dialog):
    labels = [dialog.form.labelForField(w) for w, _ in dialog.rows if not w.isHidden()]
    return [label.text() for label in labels if label is not None and label.text()]


def test_dialog_shows_what_fits_the_format(logic_sim, window):  # noqa: F811
    example(window, "divider")
    dialog = ExportDialog(window, window.plots, window.result)
    assert [dialog.format.itemData(k) for k in range(dialog.format.count())] == list(FORMATS)
    wanted = {"csv": ["Format:", "Signals:", "Range:", "Time step:"],
              "german": ["Format:", "Signals:", "Range:", "Time step:"],
              "points": ["Format:", "Signal:", "Range:"],
              "wav": ["Format:", "Signal:", "Right channel:", "Range:", "Sample rate:", "Loudest at:"],
              "raw": ["Format:", "Signals:", "Range:"]}
    for k, key in enumerate(FORMATS):
        dialog.format.setCurrentIndex(k)
        assert visible(dialog) == wanted[key] and dialog.note.text() == FORMATS[key][3]
    dialog.format.setCurrentIndex(0)
    dialog.step.setText("-1u")
    dialog._check()
    assert dialog.problem.text() and not dialog.result()
    dialog.step.setText("2,5u")
    dialog._check()
    assert dialog.result() == QDialog.Accepted and dialog.choice().step == pytest.approx(2.5e-6)
    assert dialog.range.findText(CURSORS) < 0
    window.a_cursors.setChecked(True)
    again = ExportDialog(window, window.plots, window.result, dialog.choice())
    assert again.range.findText(CURSORS) > 0
    assert (again.choice().format, again.choice().step) == ("csv", pytest.approx(2.5e-6))


def test_every_format_from_the_menu(logic_sim, window, tmp_path, monkeypatch):  # noqa: F811
    example(window, "divider")
    for key, (_, ending, _, _) in FORMATS.items():
        window.exported = Choice(key, left="V(all)")
        monkeypatch.setattr(ExportDialog, "exec_", lambda self: 1)
        monkeypatch.setattr(QFileDialog, "getSaveFileName",
                            lambda *a, key=key: (str(tmp_path / key), ""))
        window.export_signals()
        assert (tmp_path / (key + ending)).stat().st_size > 50
        told = window.log.toPlainText()             # behind what the simulation said
        assert told.startswith("Done") and f"{key}{ending}." in told
    assert ";" in (tmp_path / "german.csv").read_text(encoding="utf-8-sig").splitlines()[0]


def test_range_and_problems(logic_sim, window, tmp_path, monkeypatch):  # noqa: F811
    example(window, "divider")
    path = tmp_path / "a.csv"
    scope = window.scope
    first, last = scope.t0, scope.t1
    scope.set_time(last / 4, last / 2)
    window.write_signals(str(path), Choice(range=VISIBLE, every=True))
    rows = path.read_text().splitlines()
    assert float(rows[1].split(",")[0]) == pytest.approx(last / 4) and first == 0
    assert float(rows[-1].split(",")[0]) == pytest.approx(last / 2)
    assert rows[0].count(",") == len(window.result.signals)
    window.a_cursors.setChecked(True)
    window.write_signals(str(path), Choice(range=CURSORS, step=last / 1e4))
    times = [float(r.split(",")[0]) for r in path.read_text().splitlines()[1:]]
    assert times[0] == pytest.approx(min(scope.cursors)) and np.diff(times) == pytest.approx(last / 1e4)
    told = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: told.append(a[2]))
    window.write_signals(str(path), Choice(step=last / 1e9))
    window.write_signals(str(tmp_path / "no" / "a.csv"), Choice())
    assert "rows" in told[0] and len(told) == 2


def test_other_tabs(impedance, tmp_path):  # noqa: F811
    window = impedance  # noqa: F811
    assert exportdialog.formats(window.plots, window.result) == ["csv", "german", "raw"]
    window.write_signals(str(tmp_path / "a.raw"), Choice("raw", every=True))
    assert (tmp_path / "a.raw").stat().st_size > 1000
    window.plots.setCurrentWidget(window.plots.smith)
    dialog = ExportDialog(window, window.plots, window.result)
    assert visible(dialog) == ["Format:"] and dialog.format.count() == 2
    window.write_signals(str(tmp_path / "s.csv"), Choice("german"))
    assert (tmp_path / "s.csv").read_text(encoding="utf-8-sig").startswith("frequency (Hz);R (ohm)")


DRAWING = """Version 4
SHEET 1 880 680
WIRE 0 96 0 64
WIRE 160 64 0 64
WIRE 160 96 160 64
FLAG 0 176 0
FLAG 160 176 0
FLAG 160 64 out
SYMBOL voltage 0 80 R0
SYMATTR InstName V1
SYMATTR Value PULSE(0 5 0 10u 10u 0.5m 1m)
SYMBOL res 144 80 R0
SYMATTR InstName R1
SYMATTR Value 1k
TEXT 0 240 Left 2 !.tran 2m
"""


def test_exported_signal_drives_a_source(window, tmp_path, monkeypatch):  # noqa: F811
    """The panel offers the shape, a file beside the drawing is found by its name alone."""
    path = tmp_path / "circuit.asc"
    path.write_text(DRAWING)
    window.open(str(path))
    window.run()
    finish(window)
    (tmp_path / "data").mkdir()
    window.write_signals(str(tmp_path / "data" / "out wave.txt"), Choice("points", left="V(out)"))
    before = window.result["V(out)"]
    source = next(c for c in window.view.document.components if c.name == "V1")
    panel = window.component
    window.view.select({source.id})
    QApplication.processEvents()
    shape = panel.fields["Shape"]
    shape.setCurrentIndex(shape.findData("FILE"))
    shape.activated.emit(shape.currentIndex())
    assert source.get("Value") == 'PWL file=""'
    QApplication.processEvents()
    assert symbols().drawing_folder == tmp_path
    monkeypatch.setattr(QFileDialog, "getOpenFileName",
                        lambda *a: (str(tmp_path / "data" / "out wave.txt"), ""))
    panel.fields["File"].actions()[0].trigger()
    assert source.get("Value") == 'PWL file="data/out wave.txt"'
    assert window.save()
    window.open(str(path))
    window.run()
    finish(window)
    assert window.log.toPlainText().startswith("Done"), window.log.toPlainText()
    after = window.result["V(out)"]
    times = np.linspace(0, 2e-3, 999)
    assert np.interp(times, after.t, after.y) == \
        pytest.approx(np.interp(times, before.t, before.y), abs=.02)
    Path(tmp_path / "data" / "out wave.txt").unlink()
    window.run()
    finish(window)
    assert "missing" in window.log.toPlainText() and window.editor.extraSelections()


def test_step_of_another_tab_stays_there(logic_sim, window, tmp_path):  # noqa: F811
    window.open_example(EXAMPLES / "ntc_thermometer.asc")
    finish(window)
    step = Choice(step=1e-3, every=False)
    window.plots.setCurrentWidget(window.plots.temperature)
    dialog = ExportDialog(window, window.plots, window.result, step)
    assert visible(dialog) == ["Format:"] and dialog.choice() == step
    window.write_signals(str(tmp_path / "t.csv"), dialog.choice())
    rows = (tmp_path / "t.csv").read_text(encoding="utf-8").splitlines()
    assert rows[0].startswith("temperature") and len(rows) == len(window.result.runs) + 1


def test_a_part_of_a_sweep_as_raw(logic_sim, window, tmp_path):  # noqa: F811
    window.open_example(EXAMPLES / "ntc_thermometer.asc")
    finish(window)
    scope, result = window.scope, window.result
    voltages = [s for s in result.signals if s.kind == "voltage"]
    one = voltages[0]
    other = next(s for s in voltages if s.base != one.base and s.run != one.run)
    window.plots.setCurrentIndex(0)
    assert window.plots.current is scope
    window.shown = {one.name, other.name}
    window._update_traces()
    assert {t.signal.name for t in scope.traces} == {one.name, other.name}
    window.write_signals(str(tmp_path / "a.raw"), Choice("raw"))
    assert "left out" not in window.log.toPlainText()
    head = (tmp_path / "a.raw").read_bytes()[:3000].decode("utf-16-le", "ignore")
    assert "No. Variables: 3" in head and "stepped" in head


def test_names_that_exist_and_a_new_result(logic_sim, window, tmp_path, monkeypatch):  # noqa: F811
    example(window, "divider")
    path = tmp_path / "keep.csv"
    path.write_text("precious")
    monkeypatch.setattr(ExportDialog, "exec_", lambda self: 1)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(tmp_path / "keep"), ""))
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.No)
    window.export_signals()
    assert path.read_text() == "precious"
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Yes)
    window.export_signals()
    assert path.read_text().startswith("time")
    told = []

    def later(*a):
        window.result = replace(window.result)
        return str(tmp_path / "new.csv"), ""
    monkeypatch.setattr(QFileDialog, "getSaveFileName", later)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: told.append(a[2]))
    window.export_signals()
    assert "in the meantime" in told[0] and not (tmp_path / "new.csv").exists()


def test_micro_in_the_name_of_a_file(tmp_path):
    (tmp_path / "10µs.txt").write_text("0 1\n1m 1\n")
    for value in ('PWL file="10µs.txt"', "PWL file=10µs.txt"):
        text = DRAWING.replace("PULSE(0 5 0 10u 10u 0.5m 1m)", value)
        line = next(x for x in Schematic.parse(text).netlist().text.splitlines() if x.startswith("V1"))
        assert "10µs.txt" in line
    (tmp_path / "m.csv").write_text("time (s),C_10µF\n0,1\n1m,1\n", encoding="utf-8")
    for value in (sources.build("FILE", ["m.csv", "C_10µF"]), "PWL file=m.csv col=C_10µF"):
        line = Schematic.parse(DRAWING.replace("PULSE(0 5 0 10u 10u 0.5m 1m)", value)).netlist().text
        assert "C_10µF" in line
    text = DRAWING.replace("0.5m 1m)", "500µ 1m)")
    assert "500u" in Schematic.parse(text).netlist().text


def test_nothing_shown_and_names_with_a_dot(logic_sim, window, tmp_path, monkeypatch):  # noqa: F811
    window.open_example(EXAMPLES / "ntc_thermometer.asc")
    finish(window)
    path = tmp_path / "good.csv"
    path.write_text("good")
    assert window.plots.current is window.plots.temperature.scope
    window.shown = set()
    window._update_traces()
    told = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: told.append(a[2]))
    window.write_signals(str(path), Choice())
    assert "no signal" in told[0] and path.read_text() == "good"
    window.plots.setCurrentIndex(0)
    monkeypatch.setattr(ExportDialog, "exec_", lambda self: 1)
    for name, file in (("run 3.3V", "run 3.3V.csv"), ("a.TXT", "a.TXT")):
        monkeypatch.setattr(QFileDialog, "getSaveFileName",
                            lambda *a, name=name: (str(tmp_path / name), ""))
        window.export_signals()
        assert (tmp_path / file).exists()
