"""The drawing area, used with mouse and keys."""

import time

import pytest
from PyQt5.QtCore import QEvent, QPoint, QPointF, QRectF, QSettings, Qt
from PyQt5.QtGui import QFont, QFontMetricsF, QImage, QMouseEvent, QPainter, QWheelEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from simplespice import app as app_module
from simplespice.app import EXAMPLES, MainWindow
from simplespice.canvas import pin_name_place
from simplespice.library import library
from simplespice.logic import NetlistError
from simplespice.panels import (
    COMMANDS,
    AnalysisDialog,
    CouplingDialog,
    TextDialog,
    ValuesDialog,
    values,
    with_analysis,
)
from simplespice.schematic import Flag, Text, labels, new_component

PARTS = library().parts


def finish(window, seconds=60):
    end = time.monotonic() + seconds
    while window.process is not None:
        assert time.monotonic() < end, "the simulation did not end"
        QApplication.processEvents()
        time.sleep(0.01)
    QApplication.processEvents()


LEFT, RIGHT, NONE = Qt.LeftButton, Qt.RightButton, Qt.NoModifier


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    settings = str(tmp_path / "settings.ini")
    monkeypatch.setattr(app_module, "QSettings",
                        lambda *_: QSettings(settings, QSettings.IniFormat))
    w = MainWindow()
    monkeypatch.setattr(w, "_may_discard", lambda: True)
    w.resize(1500, 900)
    w.show()
    w.activateWindow()
    w.view.setFocus()
    w.view.scale, w.view.origin = 1.0, QPointF(0, 0)       # drawing units are pixels
    qapp.processEvents()
    yield w
    w.close()


def move(view, x, y, buttons=Qt.NoButton):
    at = QPointF(x, y)
    QApplication.sendEvent(view, QMouseEvent(QEvent.MouseMove, at, Qt.NoButton, buttons, NONE))


def click(view, x, y, button=LEFT, keys=NONE):
    move(view, x, y)
    QTest.mouseClick(view, button, keys, QPoint(x, y))


def drag(view, a, b):
    QTest.mousePress(view, LEFT, NONE, QPoint(*a))
    move(view, (a[0] + b[0]) // 2, (a[1] + b[1]) // 2, LEFT)
    move(view, *b, LEFT)
    QTest.mouseRelease(view, LEFT, NONE, QPoint(*b))


def place(view, name, x, y):
    view.place(PARTS[name])
    click(view, x, y)
    click(view, x, y, RIGHT)
    return view.document.components[-1]


def test_place_several(window):
    view = window.view
    view.place(PARTS["resistor"])
    click(view, 200, 200)
    click(view, 300, 200)
    assert [c.name for c in view.document.components] == ["R1", "R2"]
    click(view, 300, 300, RIGHT)
    assert view.tool == "select" and len(view.document.components) == 2


def test_turn_while_placing(window):
    view = window.view
    view.place(PARTS["BC547"])
    move(view, 200, 200)
    QTest.keyClick(view, Qt.Key_R)
    click(view, 200, 200)
    click(view, 400, 200)
    assert [c.orientation for c in view.document.components] == ["R90", "R90"]


def test_select_move_deselect(window):
    view = window.view
    part = place(view, "resistor", 208, 208)
    view.select(set())
    x, y = part.x, part.y
    drag(view, (208, 208), (304, 256))
    part = view.document.components[0]
    assert (part.x, part.y) == (x + 96, y + 48) and view.selection == {part.id}
    click(view, 600, 100, RIGHT)
    assert not view.selection
    view.undo()
    assert (view.document.components[0].x, view.document.components[0].y) == (x, y)


def test_right_click_cancels_a_move(window):
    view = window.view
    part = place(view, "resistor", 208, 208)
    QTest.mousePress(view, LEFT, NONE, QPoint(208, 208))
    move(view, 320, 320, LEFT)
    QTest.mouseClick(view, RIGHT, NONE, QPoint(320, 320))
    QTest.mouseRelease(view, LEFT, NONE, QPoint(320, 320))
    assert (view.document.components[0].x, view.document.components[0].y) == (part.x, part.y)


def test_keys(window):
    view = window.view
    place(view, "BC547", 208, 208)
    comp = view.document.components[0]
    assert view.selection == {comp.id}
    for key, orientation in ((Qt.Key_R, "R90"), (Qt.Key_R, "R180"), (Qt.Key_Y, "M180"),
                             (Qt.Key_X, "R0")):
        QTest.keyClick(view, key)
        assert comp.orientation == orientation
    QTest.keyClick(view, Qt.Key_Delete)
    assert not view.document.components
    view.undo()
    assert len(view.document.components) == 1


def test_wheel_zooms_at_the_mouse(window):
    view = window.view
    at = QPointF(300, 200)
    before = view.to_drawing(at)
    view.wheelEvent(QWheelEvent(at, at, QPoint(), QPoint(0, 240), Qt.NoButton, NONE,
                                Qt.NoScrollPhase, False))
    assert view.scale > 1.4
    after = view.to_drawing(at)
    assert (after - before).manhattanLength() < 1e-6


def test_draw_and_run(logic_sim, window):
    """A divider, drawn from nothing."""
    view = window.view
    place(view, "voltage", 208, 240)
    place(view, "resistor", 400, 160)
    place(view, "resistor", 400, 320)
    v1, r1, r2 = view.document.components
    QTest.keyClick(view, Qt.Key_W)
    assert view.tool == "wire"
    for a, b in ((v1.pins()[0], r1.pins()[0]), (r1.pins()[1], r2.pins()[0]),
                 (r2.pins()[1], v1.pins()[1])):
        click(view, *a)
        click(view, *b)
    QTest.keyClick(view, Qt.Key_G)
    click(view, *v1.pins()[1])
    click(view, 50, 50, RIGHT)
    for comp, value in ((v1, "10"), (r1, "1k"), (r2, "4k")):
        comp.attributes["Value"] = value
    window.set_analysis(".tran 1m")
    assert not view.document.netlist().warnings
    window.run()
    finish(window)
    assert window.result is not None, window.log.toPlainText()
    signals = {s.name: float(s.y[-1]) for s in window.result.signals}
    assert any(abs(v - 8) < 1e-3 for v in signals.values())
    assert abs(abs(signals["I(R1)"]) - 2e-3) < 1e-6
    view.set_tool("probe")
    QApplication.processEvents()
    at = view.to_screen(400, 160)               # the view was fitted to the smaller area
    click(view, round(at.x()), round(at.y()))
    item = next(i for i in window.list.items() if i.data(0, Qt.UserRole) == "I(R1)")
    assert item.checkState(0) == Qt.Checked


def drawn(view, *points):
    """Click along these points with the wire tool."""
    QTest.keyClick(view, Qt.Key_W)
    for point in points:
        click(view, *point)


@pytest.mark.parametrize("name", ["resistor", "1N4148", "BC547", "BSS138"])
@pytest.mark.parametrize("back", [False, True])
def test_wire_through_a_part(window, name, back):
    view = window.view
    comp = place(view, name, 304, 304)
    (p, q), = [sorted(pair) for pair in view.document._across()]
    start, end = (p[0], p[1] - 96), (q[0], q[1] + 96)
    drawn(view, *((end, start) if back else (start, end)))
    click(view, 50, 50, RIGHT)
    assert ends(view) == [(start, p), (q, end)]
    nets = view.document.nets()
    assert len({nets[pin] for pin in comp.pins()}) == len(comp.pins())
    view.undo()
    assert not view.document.wires and len(view.document.components) == 1


def test_wire_through_two_parts(window):
    view = window.view
    place(view, "resistor", 304, 208)
    place(view, "resistor", 304, 400)
    (a, b), (c, d) = (sorted(comp.pins()) for comp in view.document.components)
    drawn(view, (a[0], a[1] - 48), (d[0], d[1] + 48))
    click(view, 50, 50, RIGHT)
    assert ends(view) == [((a[0], a[1] - 48), a), (b, c), (d, (d[0], d[1] + 48))]


def test_wire_from_pin_to_pin_is_meant(window):
    view = window.view
    comp = place(view, "resistor", 304, 208)
    drawn(view, *comp.pins())
    assert ends(view) == [tuple(sorted(comp.pins()))]


def test_wire_ties_the_inputs_of_a_gate(window):
    view = window.view
    comp = place(view, "74HC00", 304, 208)
    a, b = sorted(comp.pins(), key=lambda p: (p[0], p[1]))[:2]
    drawn(view, (a[0], a[1] - 48), (b[0], b[1] + 48))
    click(view, 50, 50, RIGHT)
    nets = view.document.nets()
    assert nets[a] == nets[b] and len(ends(view)) == 3


@pytest.mark.parametrize("end", ["right-click", "Esc", "other tool"])
def test_end_of_a_wire_keeps_what_was_clicked(window, end):
    view = window.view
    drawn(view, (208, 208), (304, 208), (304, 304))
    move(view, 480, 400)                        # not clicked
    if end == "right-click":
        click(view, 480, 400, RIGHT)
        assert view.tool == "wire" and not view._wire       # ready for the next wire
    elif end == "Esc":
        QTest.keyClick(view, Qt.Key_Escape)
    else:
        QTest.keyClick(view, Qt.Key_G)
    assert ends(view) == [((208, 208), (304, 208)), ((304, 208), (304, 304))]
    view.undo()
    assert not view.document.wires


def test_only_the_start_was_clicked(window):
    view = window.view
    drawn(view, (208, 208))
    click(view, 480, 400, RIGHT)
    assert not view.document.wires and not view.modified


def test_wires_have_right_angles(window):
    view = window.view
    drawn(view, (208, 208), (333, 291), (470, 120), (111, 399))
    move(view, 390, 77)
    assert all(a[0] == b[0] or a[1] == b[1] for a, b in zip(view._route(), view._route()[1:]))
    click(view, 390, 77, RIGHT)
    assert ends(view) and all(a[0] == b[0] or a[1] == b[1] for a, b in ends(view))


def test_no_wire_for_the_next_drawing(window):
    drawn(window.view, (208, 208), (304, 208))
    window.new()
    assert not window.view.document.wires and not window.modified


def test_part_goes_into_a_wire(window):
    view = window.view
    view.document.add_wire((100 // 16 * 16, 208), (480, 208))
    view.commit()
    view.place(PARTS["resistor"])
    QTest.keyClick(view, Qt.Key_R)
    click(view, 304, 208)
    pins = view.document.components[0].pins()
    nets = view.document.nets()
    assert nets[pins[0]] != nets[pins[1]] and len(view.document.wires) == 2


def test_properties(window):
    view, panel = window.view, window.component
    comp = place(view, "BC547", 208, 208)
    panel.fields["Choose Component"].click()
    panel.chooser.chosen.emit("BC557")
    assert comp.symbol == "pnp" and comp.get("Value") == "BC557"
    QApplication.processEvents()
    combo = panel.fields["Type"]
    combo.setCurrentIndex(combo.findText("P-MOSFET"))
    combo.activated.emit(combo.currentIndex())
    assert comp.symbol == "pmos" and comp.part.id == "GPMOS"        # the generic one
    comp = place(view, "voltage", 400, 208)
    combo = panel.fields["Shape"]
    combo.setCurrentIndex(combo.findData("PULSE"))
    combo.activated.emit(combo.currentIndex())
    QApplication.processEvents()
    edit = panel.fields["High level (V)"]
    edit.setText("3.3")
    edit.editingFinished.emit()
    assert comp.get("Value").startswith("PULSE(0 3.3 0 1u")


def test_copy_and_paste(window):
    view = window.view
    place(view, "resistor", 208, 208)
    view.copy()
    view.paste()
    click(view, 400, 208)
    assert [c.name for c in view.document.components] == ["R1", "R2"]


def test_copy_the_selected_part(window):
    view = window.view
    comp = place(view, "resistor", 208, 208)
    comp.attributes["Value"] = "47k"
    view.select({comp.id})
    QTest.keyClick(view, Qt.Key_C, Qt.ControlModifier)
    assert view.tool == "copy" and view.cursor().shape() == Qt.DragCopyCursor
    click(view, 400, 208)
    click(view, 400, 400)                       # and once more
    assert [c.name for c in view.document.components] == ["R1", "R2", "R3"]
    assert {c.get("Value") for c in view.document.components} == {"47k"}
    QTest.keyClick(view, Qt.Key_Escape)
    assert view.tool == "select" and view.cursor().shape() == Qt.ArrowCursor
    click(view, 600, 208)
    assert len(view.document.components) == 3
    view.undo()
    assert len(view.document.components) == 2


def test_copy_without_a_selection(window):
    view = window.view
    place(view, "resistor", 208, 208)
    place(view, "capacitor", 400, 208)
    view.select(set())
    QTest.keyClick(view, Qt.Key_C, Qt.ControlModifier)
    assert view.cursor().shape() == Qt.DragCopyCursor
    click(view, 600, 400)                       # nothing there
    assert view.tool == "copy" and len(view.document.components) == 2
    comp = view.document.components[1]
    left, top, right, bottom = comp.box()
    click(view, (left + right) // 2, (top + bottom) // 2)
    assert len(view.document.components) == 2   # chosen, not placed yet
    click(view, 600, 400)
    assert [c.name for c in view.document.components] == ["R1", "C1", "C2"]
    click(view, 600, 400, Qt.RightButton)
    assert view.tool == "select" and view.cursor().shape() == Qt.ArrowCursor


def middle(comp):
    left, top, right, bottom = comp.box()
    return (left + right) // 2, (top + bottom) // 2


@pytest.fixture
def wired(window):
    """L1 with a wire at each end, coupled with L2."""
    view = window.view
    coil = place(view, "inductor", 304, 208)
    place(view, "inductor", 608, 208)
    for x, y in coil.pins():
        view.document.add_wire((x, y), (x + 96, y))
    view.document.texts.append(Text(16, 400, "K1 L1 L2 0.9", True))
    view.select(set())
    view.commit()
    return view


def ends(view):
    return sorted((w.a, w.b) for w in view.document.wires)


def cut(view):
    QTest.keyClick(view, Qt.Key_X, Qt.ControlModifier)


def test_cut_takes_the_part_off_its_wires(wired):
    view = wired
    coil, wires = view.document.components[0], ends(view)
    pins, steps = coil.pins(), len(view._undo)
    view.select({coil.id})
    cut(view)
    assert view.tool == "cut" and not view.cursor().pixmap().isNull()
    assert [c.name for c in view.document.components] == ["L2"] and ends(view) == wires
    click(view, 304, 448)
    coil = view.document.components[0]
    assert coil.name == "L1" and coil.pins() != pins and ends(view) == wires
    assert not {p for w in wires for p in w} & set(coil.pins())
    assert [k.coils for k in view.document.couplings()]         # still coupled
    assert view.tool == "select" and view.selection == {coil.id}
    assert len(view._undo) == steps + 1                         # one step for undo
    view.undo()
    assert view.document.components[0].pins() == pins


@pytest.mark.parametrize("end", ["Esc", "right-click", "undo"])
def test_cut_puts_it_back(wired, end):
    view = wired
    before = view.document.to_text()
    view.select({view.document.components[0].id})
    cut(view)
    cut(view)                                   # again: nothing is lost
    assert view.document.to_text() != before
    if end == "Esc":
        QTest.keyClick(view, Qt.Key_Escape)
    elif end == "undo":
        view.undo()
    else:
        click(view, 500, 400, RIGHT)
    assert view.tool == "select" and view.document.to_text() == before


def test_cut_without_a_selection(wired):
    view = wired
    wires = ends(view)
    cut(view)
    assert view.tool == "cut" and len(view.document.components) == 2
    for name, y in (("L1", 448), ("L2", 520)):          # one after the other
        comp = next(c for c in view.document.components if c.name == name)
        click(view, *middle(comp))
        assert len(view.document.components) == 1
        QTest.keyClick(view, Qt.Key_R)
        click(view, 304, y)
        comp = next(c for c in view.document.components if c.name == name)
        assert comp.orientation == "R90" and view.tool == "cut" and not view.selection
    assert ends(view) == wires
    QTest.keyClick(view, Qt.Key_Escape)
    assert view.tool == "select" and len(view.document.components) == 2


def test_cut_and_paste_elsewhere(wired, window):
    view = wired
    view.select({view.document.components[0].id})
    cut(view)
    QTest.keyClick(view, Qt.Key_V, Qt.ControlModifier)
    click(view, 304, 448)
    assert sorted(c.name for c in view.document.components) == ["L1", "L2"]
    view.set_saved()
    window.new()
    QTest.keyClick(view, Qt.Key_V, Qt.ControlModifier)
    click(view, 304, 208)
    assert [c.name for c in view.document.components] == ["L1"]


def test_keys_that_place(window):
    view = window.view
    window.new_netlist()
    window.new()
    assert window.focusWidget() is view         # the keys work right away
    for key, x in ((Qt.Key_C, 208), (Qt.Key_L, 400), (Qt.Key_D, 600)):
        QTest.keyClick(view, key)
        assert view.tool == "place"
        click(view, x, 208)
    assert [c.name for c in view.document.components] == ["C1", "L1", "D1"]
    QTest.keyClick(view, Qt.Key_W)
    assert view.tool == "wire"
    QTest.keyClick(view, Qt.Key_G)
    click(view, 208, 400)
    assert [f.name for f in view.document.flags] == ["0"]


def test_save_and_open(window, tmp_path):
    path = str(tmp_path / "a.asc")
    place(window.view, "TL074", 208, 208)
    assert window.modified and window._write(path) and not window.modified
    window.new()
    window.open(path)
    assert window.view.document.components[0].part.id == "TL074"
    assert window.drawing and not window.modified


def test_every_example_opens(logic_sim, window):
    for path in sorted(EXAMPLES.glob("*.asc")):
        window.open_example(path)
        finish(window)
        assert "Done" in window.log.toPlainText() and "Warning" not in window.log.toPlainText()
        assert not window.view.grab().isNull()


@pytest.mark.parametrize("line, result", [
    ("", ".tran 10m"), (".tran 3m", ".tran 3m"), (".tran 0 2m 1m 1u uic", ".tran 0 2m 1m 1u uic"),
    (".ac oct 20 10 1Meg", ".ac oct 20 10 1Meg"), (";.tran 3m\n.ac lin 5 1 9", ".ac lin 5 1 9"),
    (".tran 3m\n;.ac lin 5 1 9", ".tran 3m")])
def test_settings(window, line, result):
    assert AnalysisDialog(window, line).line() == result


def test_part_list_search(window):
    window.parts.search.setText("bc55")
    tree = window.parts.tree
    shown = [tree.topLevelItem(i).child(k).text(0) for i in range(tree.topLevelItemCount())
             for k in range(tree.topLevelItem(i).childCount())
             if not tree.topLevelItem(i).child(k).isHidden()]
    titles = [part.title for part in library().parts.values() if "bc55" in part.title.lower()]
    assert sorted(shown) == sorted(titles) and {"BC550", "BC556", "BC557B"} <= set(shown)


def answer(monkeypatch, values, seen=None):
    """Fill in the dialog of a right-click and press OK."""
    def run_dialog(dialog):
        if seen is not None:
            seen.append(list(dialog.edits))
        for name, value in values.items():
            dialog.edits[name].setText(value)
        dialog._check()
        return dialog.result()
    monkeypatch.setattr(ValuesDialog, "exec_", run_dialog)


def test_right_click_on_a_part(window, monkeypatch):
    view, seen = window.view, []
    comp = place(view, "capacitor", 208, 208)
    comp.attributes["SpiceLine"] = "V=25 Rser=1"
    answer(monkeypatch, {"Rser": "50m", "Lser": "5nH"}, seen)
    click(view, 208, 208, RIGHT)
    QApplication.processEvents()
    assert seen == [["Rser", "Lser", "Rpar"]]
    assert comp.get("SpiceLine") == "V=25 Rser=50m Lser=5nH"
    assert "Rser = 50m" in window.component.fields["Parasitics"].text()
    assert not any("Rser" in label.text for label in labels(comp))     # not in the drawing
    view.undo()
    assert view.document.components[0].get("SpiceLine") == ""
    click(view, 600, 400, RIGHT)
    assert not view.selection and len(seen) == 1


@pytest.mark.parametrize("text", ["-1", "abc"])
def test_wrong_parasitic_values(window, monkeypatch, text):
    comp = place(window.view, "inductor", 208, 208)
    answer(monkeypatch, {"Rser": text})
    window.edit_values(comp)
    assert comp.get("SpiceLine") == ""


def test_right_click_on_other_parts(window):
    comp = place(window.view, "BC547", 208, 208)
    window.view.select(set())
    click(window.view, 208, 208, RIGHT)
    QApplication.processEvents()
    assert window.view.selection == {comp.id}


def test_timer_pins_may_stay_open(window):
    comp = place(window.view, "NE555", 304, 304)
    free = [pin.name for pin in comp.definition.pins if comp.may_stay_open(pin)]
    assert free == ["CV", "DIS"] or free == ["DIS", "CV"]


def write(monkeypatch, text, seen):
    def run_dialog(dialog):
        seen.append((dialog.windowTitle(), dialog.problem.text()))
        dialog.edit.setPlainText(text)
        dialog._check()
        seen[-1] = (dialog.windowTitle(), dialog.problem.text())
        return dialog.result()
    monkeypatch.setattr(TextDialog, "exec_", run_dialog)


@pytest.mark.parametrize("directive, text, title", [
    (False, "Any text\n.tran is only mentioned", "Comment"),
    (True, ".param R=1k\nK1 L1 L2 1", "Netlist Command")])
def test_comment_and_command_buttons(window, monkeypatch, directive, text, title):
    seen = []
    write(monkeypatch, text, seen)
    name = "Netlist C&ommand..." if directive else "&Comment..."
    next(a for a in window.draw_actions if a.text() == name).trigger()
    click(window.view, 208, 208)
    texts = [t for t in window.view.document.texts if t.text == text]
    assert seen == [(title, "")]
    assert [(t.x, t.y, t.directive) for t in texts] == [(208, 208, directive)]


@pytest.mark.parametrize("text, problem", [
    ("hello", "not a command"), (".noise V(out) V1 dec 10 1 1k", "not supported"),
    (".tran 1m\n.ac dec 10 1 1k", "only one simulation")])
def test_wrong_commands(window, monkeypatch, text, problem):
    seen, before = [], len(window.view.document.texts)
    write(monkeypatch, text, seen)
    window.place_text(True)
    assert problem in seen[0][1] and window.view.tool == "select"
    assert len(window.view.document.texts) == before


def test_examples_of_commands_are_valid(window):
    one_simulation = [n for n, c in enumerate(COMMANDS.values(), 1) if not c.startswith(".ac")]
    for chosen in (one_simulation, [len(COMMANDS)]):
        dialog = TextDialog(window, True)
        for index in chosen:
            dialog._insert(index)
        assert dialog._wrong_command() == ""
        assert len(dialog.text.split("\n")) == len(chosen)


def test_values_of_a_pwm_source(window, monkeypatch):
    seen = []
    comp = place(window.view, "pwm", 208, 208)
    answer(monkeypatch, {"F": "20k", "Vhigh": "12"}, seen)
    window.edit_values(comp)
    assert seen == [["F", "Vhigh", "Vlow", "Duty"]]
    assert comp.get("SpiceLine") == "F=20k Vhigh=12"


@pytest.mark.parametrize("part, values", [("pwm", {"Duty": "1.5"}), ("pot", {"R": "0"}),
                                          ("pot", {"Pos": "-0.1"})])
def test_impossible_values(window, monkeypatch, part, values):
    comp = place(window.view, part, 208, 208)
    answer(monkeypatch, values)
    window.edit_values(comp)
    assert comp.get("SpiceLine") == ""


def test_changing_between_time_and_frequency_keeps_both_settings(window):
    text = "K1 L1 L2 1\n.tran 3m"
    text = with_analysis(text, ".ac dec 100 10 1Meg")
    assert text == "K1 L1 L2 1\n.ac dec 100 10 1Meg\n;.tran 3m"
    dialog = AnalysisDialog(window, text)
    assert dialog.kind.currentData() == "ac" and dialog.stop.text() == "3m"
    assert with_analysis(text, ".tran 5m") == "K1 L1 L2 1\n.tran 5m\n;.ac dec 100 10 1Meg"
    assert with_analysis("", ".tran 5m") == ".tran 5m"


@pytest.mark.parametrize("first, last, points, good", [
    ("10", "1Meg", "100", True), ("0", "1k", "10", False), ("1k", "10", "10", False),
    ("10", "1k", "2.5", False), ("10", "x", "10", False)])
def test_frequency_settings_are_checked(window, first, last, points, good):
    dialog = AnalysisDialog(window, ".ac dec 100 10 1Meg")
    for field, text in ((dialog.first, first), (dialog.last, last), (dialog.points, points)):
        field.setText(text)
    dialog._check()
    assert (dialog.result() == dialog.Accepted) == good and bool(dialog.problem.text()) != good


@pytest.mark.parametrize("value, value2, shown, line", [
    ("5", "", ("", ""), "V1 N001 0 5 AC 2"),
    ("SINE(0 1 1k)", "AC 1 90", ("1", "90"), "V1 N001 0 SINE(0 1 1k) AC 2 90"),
    ("5 AC 1", "", ("1", ""), "V1 N001 0 5 AC 2"), ("AC 1", "", ("1", ""), "V1 N001 0 0 AC 2")])
def test_ac_value_of_a_source(window, value, value2, shown, line):
    comp = place(window.view, "voltage", 208, 208)
    comp.attributes |= {"Value": value, "Value2": value2}
    window.view.select({comp.id})
    window.component.refresh()
    fields = window.component.fields
    size = fields["AC amplitude (V)"]
    assert (size.text(), fields["AC phase (°)"].text()) == shown
    size.setText("2")
    size.editingFinished.emit()
    assert line.split(" ", 3)[3] == f"{comp.get('Value')} {comp.get('Value2')}"


def test_values_of_a_line(window):
    comp = place(window.view, "tline_hf", 208, 208)
    names = [name for name, *_ in values(comp)]
    assert names == ["Z0", "Len", "VF", "Loss", "Floss", "TanD"]
    for name, value, problem in (("VF", "1.2", "from 0 to 1"), ("Len", "0", "above zero"),
                                 ("Loss", "-1", "negative"), ("Loss", "0", "")):
        dialog = ValuesDialog(window, comp)
        dialog.edits[name].setText(value)
        dialog._check()
        assert problem in dialog.problem.text() and bool(problem) == bool(dialog.problem.text())
    comp.attributes["SpiceLine"] = "Len=20 Loss=1"
    window.view.document.exchange(comp, library().parts["RG58"])
    assert (comp.get("Value"), comp.get("SpiceLine")) == ("RG58", "Len=20")
    window.view.document.exchange(comp, library().parts["RG174"])
    assert comp.get("SpiceLine") == "Len=20"


def test_ideal_line(window):
    comp = place(window.view, "tline", 208, 208)
    window.view.select({comp.id})
    window.component.refresh()
    window.component.fields["Impedance Z0 (Ω)"].setText("75")
    window.component.fields["Impedance Z0 (Ω)"].editingFinished.emit()
    assert comp.get("Value") == "Td=50n Z0=75"


def test_texts_of_a_part_on_its_side_from_a_file():
    comp = new_component(library().parts["resistor"], 0, 0, "R90")
    comp.attributes["InstName"] = "R1"
    for align in ("Left", "VLeft", "Bottom"):
        comp.windows = {0: (36, 40, align, "2")}
        assert {label.text for label in labels(comp)} == {"R1", "1k"}


def coils(window, count=3):
    return [place(window.view, "inductor", 208 + 160 * i, 208) for i in range(count)]


def couple(monkeypatch, names, factor, remove=False):
    seen = []

    def run_dialog(dialog):
        seen.append((dialog.coils(), dialog.factor.text()))
        for name, check in dialog.checks.items():
            check.setChecked(name in names)
        dialog.factor.setText(factor)
        dialog._remove() if remove else dialog._check()
        seen.append(dialog.problem.text() or dialog.ratio.text())
        return dialog.result()
    monkeypatch.setattr(CouplingDialog, "exec_", run_dialog)
    return seen


def test_coupling_inductors(window, monkeypatch):
    view, document = window.view, window.view.document
    one, two, three = coils(window)
    two.attributes["Value"] = "40u"
    view.select({one.id, two.id})
    seen = couple(monkeypatch, {"L1", "L2"}, "0.9")
    QTest.keyClick(view, Qt.Key_K)
    assert seen[0] == (["L1", "L2"], "1")
    assert "1 : 2" in seen[1] and "1.9 uH" in seen[1]
    text = document.texts[-1]
    assert (text.text, text.directive) == ("K1 L1 L2 0.9", True)
    assert not view.grab().isNull()

    view.select({two.id})                       # one of them: the same coupling
    window.component.refresh()
    assert window.component.fields["Coupled with"].text() == "L1 (k = 0.9)"
    seen = couple(monkeypatch, {"L1", "L2", "L3"}, "0.99")
    window.component.fields["Coupled with"].click()
    assert seen[0] == (["L1", "L2"], "0.9") and document.texts[-1].text == "K1 L1 L2 L3 0.99"

    window.component._rename(two, "Lsec")
    assert document.texts[-1].text == "K1 L1 Lsec L3 0.99"
    view.select({three.id})
    view.delete()
    assert document.texts[-1].text == "K1 L1 Lsec 0.99"
    seen = couple(monkeypatch, {"L1", "Lsec"}, "0.99", remove=True)
    window._edit_item(document.texts[-1])
    assert seen[0][0] == ["L1", "Lsec"] and not document.couplings()
    view.undo()
    assert window.view.document.couplings()[0].coils == ["L1", "Lsec"]


@pytest.mark.parametrize("names, factor, problem", [
    ({"L1"}, "1", "at least two"), ({"L1", "L2"}, "1.5", "at most 1"), ({"L1", "L2"}, "0", "at most 1"),
    ({"L1", "L2"}, "x", "not a number")])
def test_wrong_values_of_a_coupling(window, monkeypatch, names, factor, problem):
    coils(window, 2)
    before = len(window.view.document.texts)
    seen = couple(monkeypatch, names, factor)
    window.couple()
    assert problem in seen[1] and len(window.view.document.texts) == before


def test_coupling_with_a_missing_inductor(window):
    coils(window, 2)
    window.view.document.flags.append(Flag(224, 224, "0"))
    window.view.document.texts.append(Text(0, 0, "K1 L1 L9 1", True))
    with pytest.raises(NetlistError, match="K1 couples L9"):
        window.view.document.netlist()


def pin_names(comp):
    """The names inside a symbol with the area they take, and some more, as fonts differ."""
    font = QFont("Segoe UI")
    font.setPixelSize(13)
    metrics = QFontMetricsF(font)
    height = metrics.capHeight() + 1
    for pin in comp.definition.pins:
        if (place := pin_name_place(comp, pin)) is not None:
            x, y, dx, dy, turned = place
            width = 1.15 * metrics.horizontalAdvance(pin.name.removeprefix("_"))
            left, top = (dx - 1) * width / 2, 8 * dy - height / 2
            yield pin.name, (QRectF(x + top, y - left - width, height, width) if turned
                             else QRectF(x + left, y + top, width, height))


@pytest.mark.parametrize("orientation", ["R0", "R90", "R180", "R270", "M0", "M90", "M180", "M270"])
def test_names_of_the_oscillator_pins_have_room(qapp, orientation):
    """Also when the part is turned: no name lies on another one or on the outline."""
    parts = [p for p in PARTS.values() if p.category == "Crystals and oscillators"]
    checked = 0
    for part in parts:
        comp = new_component(part, 0, 0, orientation)
        names = list(pin_names(comp))
        checked += len(names)
        for i, (name, area) in enumerate(names):
            left, top, right, bottom = next(s for s in comp.definition.shapes if s.kind == "rect").points
            outline = QRectF(QPointF(*comp.at(left, top)), QPointF(*comp.at(right, bottom))).normalized()
            assert outline.contains(area), (part.id, name)
            for other, place in names[i + 1:]:
                assert not area.intersects(place.adjusted(-2, 0, 2, 0)), (part.id, name, other)
    assert checked > 100


@pytest.mark.parametrize("orientation", ["R90", "R270", "M90", "M270"])
def test_names_have_as_much_room_when_turned(qapp, orientation):
    """They are written upwards, so no names touch that do not also touch in the upright symbol."""
    def touching(part, way):
        names = list(pin_names(new_component(part, 0, 0, way)))
        return {(one, other) for i, (one, area) in enumerate(names) for other, place in names[i + 1:]
                if area.intersects(place)}

    parts = list({p.symbol: p for p in PARTS.values()}.values())
    assert len(parts) > 200
    for part in parts:
        assert touching(part, orientation) == touching(part, "R0"), part.id


def test_turned_names_are_written_upwards(window):
    """A turned name is written from the bottom to the top.

    It looks at where and how the text is painted, not at the picture: GitHub's Windows
    machines draw no text."""
    class Recorder(QPainter):
        def drawText(self, box, align, text):
            t = self.transform()
            found.append((text, (round(t.m11()), round(t.m12())), t.mapRect(box)))

    def painted(orientation):
        found.clear()
        comp = new_component(PARTS["LM386"], 0, 0, orientation)
        pin = next(p for p in comp.definition.pins if p.name == "BYPASS")
        painter = Recorder(image)
        window.view._paint_pin_name(painter, comp, pin)
        painter.end()
        (text, direction, box), = found
        assert text == "BYPASS"
        x, y = comp.at(pin.x, pin.y)            # the name begins or ends near its pin
        assert box.adjusted(-30, -30, 30, 30).contains(x, y)
        return direction, (box.width(), box.height())

    found, image = [], QImage(10, 10, QImage.Format_RGB32)
    for orientation in ("R0", "R180", "M0", "M180"):
        assert painted(orientation) == ((1, 0), (120, 20))
    for orientation in ("R90", "R270", "M90", "M270"):
        assert painted(orientation) == ((0, -1), (20, 120))
