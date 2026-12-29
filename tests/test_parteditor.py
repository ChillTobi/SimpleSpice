"""The user can draw a part, connect its pins with a netlist, and use it like any other."""

import time

import pytest

pytest.importorskip("PyQt5")

from PyQt5.QtCore import QPoint, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QMessageBox
from test_canvas import window  # noqa: F401

from simplespice.library import Design, DesignError, library, symbols
from simplespice.library.design import build, export, import_symbol, nets
from simplespice.parteditor import PartEditor, arc_through
from simplespice.schematic import Flag, Schematic, new_component
from simplespice.simulate import simulate
from simplespice.symbols import Pin, Symbol, parse_symbol, symbol_text

RC = "R1 in out {R}\nC1 out 0 {C}\n"


def drawn(*names, **fields):
    pins = [Pin(-48 if i % 2 == 0 else 48, 32 * (i // 2), n, i + 1) for i, n in enumerate(names)]
    return Design(symbol=Symbol("", [], pins), **fields)


@pytest.fixture
def lib():
    known = library()
    yield known
    for key in list(known.designs):
        known.remove_model(key)


@pytest.mark.parametrize("text, found", [
    (RC, ["in", "out"]),
    ("Q1 c b e BC547\nQ2 c b2 e sub MYQ\n.model MYQ NPN\nM1 d g s s IRF1", ["c", "b", "e", "b2", "sub",
                                                                          "d", "g", "s"]),
    ("X1 a b c THING k=2\nE1 o 0 value={V(a)*2}\nE2 p 0 a b 3\nB1 q 0 V=V(o)\nD1 a k DX",
     ["a", "b", "c", "o", "p", "q", "k"]),
    (".subckt AMP inp inn out gain=10\nE1 out 0 inp inn {gain}\n.ends", ["inp", "inn", "out"]),
    ("", []), (".subckt broken", []),
])
def test_nets_of_a_netlist(text, found):
    assert nets(text, library().models) == found


def level(part_text, name, pins, source="V1 a 0 1"):
    result = simulate(f"* t\n{source}\nX1 {pins} {name}\n{part_text}\n.tran 0 10m\n.end")
    return next(s for s in result.signals if s.name.lower() == "v(b)").y[-1]


def test_order_ground_and_double_pins(logic_sim):
    divider = "R1 x y 1k\nR2 y com 3k\n"
    design = drawn("Y", "X", "COM", title="Div", netlist=divider, nets=["y", "x", "com"])
    assert level(build(design, "Div"), "Div", "b a 0") == pytest.approx(0.75)
    # two pins on one net, one at ground, and one that goes nowhere
    design = drawn("Y", "X", "X2", "G", "NC", title="Div", netlist="R1 x y 1k\nR2 y 0 3k\n",
                   nets=["y", "x", "x", "0", ""])
    assert level(build(design, "Div"), "Div", "b q a 0 z") == pytest.approx(0.75, abs=1e-3)
    # a whole .subckt with a parameter, wrapped as well
    whole = ".subckt G1 i o k=2\nE1 o 0 i 0 {k}\n.ends"
    design = drawn("O", "I", "NC", title="Amp", netlist=whole, nets=["o", "i", ""])
    text = build(design, "Amp")
    assert level(text, "Amp", "b a z") == pytest.approx(2, abs=1e-3)
    assert level(text, "Amp k=5", "b a z") == pytest.approx(5, abs=1e-2)


@pytest.mark.parametrize("fields, message", [
    ({"netlist": "", "nets": ["in", "out"]}, "netlist is empty"),
    ({"netlist": RC, "nets": ["", ""]}, "No pin is connected"),
    ({"netlist": RC, "nets": ["in", "elsewhere"]}, "elsewhere is not in"),
    ({"netlist": ".subckt A a b c\nR1 a b 1\nR2 b c 1\n.ends", "nets": ["a", "b"]}, "connected to c"),
])
def test_what_is_missing(fields, message):
    with pytest.raises(DesignError, match=message):
        build(drawn("A", "B", title="T", **fields), "T")


def test_names_that_are_taken(lib):
    for title in ("", "BC547", "nmos", "+"):
        with pytest.raises(DesignError):
            lib.add_design(drawn("A", "B", title=title, netlist=RC, nets=["in", "out"],
                                 params="R=1 C=1"))


def test_symbol_file_round_trip():
    for name in ("cd4013", "npn", "LED", "relay"):
        symbol = symbols().get(name)
        again = parse_symbol(name, symbol_text(symbol))
        assert again.shapes == symbol.shapes and again.pins == symbol.pins


def test_library_drawing_and_restart(lib, logic_sim):
    design = drawn("IN", "OUT", title="My RC", type="Filter", group="Filters of mine", author="A. Smith",
                   date="2026-12-29", info="Low pass", letter="F", params="R=1k C=1u", netlist=RC,
                   nets=["in", "out"])
    part = lib.add_design(design)
    assert part.id == "My_RC" and part in lib.categories["Filters of mine"]
    doc = Schematic.parse("Version 4\nSHEET 1 880 680\nTEXT 0 200 Left 2 !.tran 0 1m\n")
    comp = new_component(part, 0, 0)
    doc.components.append(comp)
    doc.flags.append(Flag(-48, 0, "0"))
    comp.attributes["InstName"] = "F1"
    comp.attributes["SpiceLine"] = "R=2k"
    doc = Schematic.parse(doc.text() if hasattr(doc, "text") else doc.to_text())
    assert doc.components[0].part is part
    text = doc.netlist().text
    assert "My_RC R=2k" in text and ".subckt My_RC" in text
    # the same part after a restart of the program
    again = type(lib)()
    assert again.designs["My_RC"] == lib.designs["My_RC"]
    assert again.parts["My_RC"].author == "A. Smith"


def test_transistor_of_the_library_inside(lib):
    design = drawn("C", "B", "E", title="Pair", type="NPN transistor",
                   netlist="Q1 c b x BC547\nQ2 c x e BC337\n", nets=["c", "b", "e"])
    part = lib.add_design(design)
    assert part.kind == "NPN transistor" and part.family == lib.parts["NPN"].family
    text = lib.models_for({"Pair"}).lower()
    assert ".model bc547" in text and ".model bc337" in text


def test_files_for_ltspice(lib, tmp_path, logic_sim, monkeypatch):
    design = drawn("OUT", "IN", title="Halver", type="IC", author="Me", info="Half of it",
                   netlist="R1 in out 1k\nR2 out 0 1k\n", nets=["out", "in"])
    paths = export(design, "Halver", build(design, "Halver"), tmp_path)
    back = import_symbol(paths[0])
    assert (back.title, back.author, back.info, back.type) == ("Halver", "Me", "Half of it", "IC")
    assert [p.name for p in back.symbol.pins] == ["OUT", "IN"]
    assert back.nets == ["out", "in"]
    assert level(build(back, "Halver"), "Halver", "b a") == pytest.approx(0.5)
    # beside a drawing the files are enough
    symbols().drawing_folder = tmp_path
    monkeypatch.chdir(tmp_path)
    try:
        doc = Schematic.parse("Version 4\nSHEET 1 880 680\nSYMBOL Halver 0 0 R0\nSYMATTR InstName U1\n"
                              "FLAG -48 0 0\n"
                              "TEXT 0 200 Left 2 !.tran 0 1m\n")
        text = doc.netlist().text
        assert '.include "Halver.lib"' in text
        assert simulate(text).points > 1
    finally:
        symbols().drawing_folder = None


def test_arc():
    arc = arc_through((0, 0), (32, 0), (16, -16))
    assert arc.points[:4] == (0, -16, 32, 16)
    back = arc_through((32, 0), (0, 0), (16, -16))
    assert set((arc.points[4:6], arc.points[6:])) == set((back.points[4:6], back.points[6:]))
    assert arc.points == back.points                    # the same arc, drawn from the other end
    assert arc_through((0, 0), (32, 0), (16, 16)).points[4:6] == arc.points[6:]
    assert arc_through((0, 0), (32, 0), (16, 0)) is None


# -- the window ----------------------------------------------------------------------------
@pytest.fixture
def editor(qapp, lib, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *_a, **_k: QMessageBox.Yes)
    editor = PartEditor()
    editor.show()
    QApplication.processEvents()
    yield editor
    editor.clean = editor.design()
    editor.close()


def drag(canvas, start, end):
    def at(point):
        return QPoint(round(canvas.origin.x() + canvas.scale * point[0]),
                      round(canvas.origin.y() + canvas.scale * point[1]))
    QTest.mousePress(canvas, Qt.LeftButton, Qt.NoModifier, at(start))
    if end != start:
        QTest.mouseMove(canvas, at(end))
    QTest.mouseRelease(canvas, Qt.LeftButton, Qt.NoModifier, at(end))
    QApplication.processEvents()


def finished(editor):
    until = time.monotonic() + 40
    while editor.process is not None and time.monotonic() < until:
        QApplication.processEvents()
        time.sleep(0.01)
    QApplication.processEvents()


def test_draw_with_the_mouse(editor):
    canvas = editor.canvas
    canvas.set_tool("rect")
    drag(canvas, (-32, -32), (32, 32))
    canvas.set_tool("pin")
    drag(canvas, (-49, 2), (-49, 2))
    drag(canvas, (48, 0), (48, 0))
    assert [(p.x, p.y, p.label) for p in canvas.pins] == [(-48, 0, "LEFT"), (48, 0, "RIGHT")]
    assert [s.points for s in canvas.shapes[1:]] == [(-32, 0, -48, 0), (32, 0, 48, 0)]
    # a pin takes its line along
    canvas.set_tool("select")
    drag(canvas, (48, 0), (0, 64))
    assert (canvas.pins[1].x, canvas.pins[1].y, canvas.pins[1].label) == (0, 64, "BOTTOM")
    assert canvas.shapes[2].points == (0, 32, 0, 64)
    canvas.undo()
    assert canvas.pins[1].x == 48
    # a corner of the rectangle
    canvas._select({("shape", 0)})
    drag(canvas, (32, 32), (32, 48))
    assert canvas.shapes[0].points == (-32, -32, 32, 48)
    canvas._select({("pin", 0)})
    QTest.keyClick(canvas, Qt.Key_Delete)
    assert len(canvas.pins) == 1 and len(canvas.shapes) == 2 and editor.table.rowCount() == 1


def test_arc_circle_line_and_right_click(editor):
    canvas = editor.canvas
    canvas.set_tool("arc")
    drag(canvas, (0, 0), (32, 0))
    assert not canvas.shapes and canvas._chord
    drag(canvas, (16, -16), (16, -16))
    assert canvas.shapes[0].kind == "arc"
    canvas.set_tool("circle")
    drag(canvas, (0, 32), (32, 64))
    canvas.set_tool("line")
    drag(canvas, (48, 0), (48, 0))              # click, click
    drag(canvas, (48, 40), (48, 40))
    assert [s.kind for s in canvas.shapes] == ["arc", "circle", "line"]
    assert canvas.shapes[2].points == (48, 0, 48, 40)
    QTest.mouseClick(canvas, Qt.RightButton)
    assert canvas.tool == "select" and editor.tool_buttons["select"].isChecked()


def test_from_netlist_to_library(editor, lib, logic_sim):
    editor.netlist.setPlainText(RC)
    editor.box_from_netlist()
    assert [p.name for p in editor.canvas.pins] == ["in", "out"] and editor.canvas.nets == ["in", "out"]
    editor.save()
    assert "needs a name" in editor.message.text()
    editor.title.setText("Low pass")
    editor.values.setText("R=1k C=1u")
    editor.type.setEditText("Filter")
    editor.group.setEditText("Mine")
    editor.author.setText("Me")
    found = []
    editor.saved.connect(lambda part, before: found.append((part, before)))
    editor.save()
    finished(editor)
    assert found and found[0][0].id == "Low_pass" and found[0][1] is None, editor.message.text()
    assert lib.parts["Low_pass"].category == "Mine"
    assert editor.design() == editor.clean
    # saved again: the same part
    editor.info.setText("changed")
    editor.save()
    finished(editor)
    assert lib.parts["Low_pass"].info == "changed" and found[1][1] is not None


def test_a_netlist_that_does_not_work(editor, lib, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *_a, **_k: QMessageBox.Cancel)
    editor.netlist.setPlainText("R1 a b 1k\nQ1 a b 0 NOSUCHMODEL\n")
    editor.canvas.make_box(["a", "b"])
    editor.title.setText("Bad")
    editor.save()
    finished(editor)
    assert "does not accept" in editor.message.text() and "Bad" not in lib.designs


def test_connect_by_name_and_order(editor):
    editor.netlist.setPlainText(".subckt A in out vcc\nR1 in out 1\nR2 vcc out 1\n.ends")
    canvas = editor.canvas
    for i, name in enumerate(("VCC", "In", "OUT")):
        canvas.add_pin(0, 32 * i, name)
    canvas.commit()
    editor.connect_by_name()
    assert canvas.nets == ["vcc", "in", "out"]
    canvas._select({("pin", 0)})
    editor._shift(1)
    assert [p.name for p in canvas.pins] == ["In", "VCC", "OUT"] and canvas.nets[1] == "vcc"
    assert not editor.values.isEnabled()


def test_own_part_in_the_window(window, lib, logic_sim):  # noqa: F811
    design = drawn("IN", "OUT", title="My RC", type="Filter", author="Me", params="R=1k C=1u",
                   netlist=RC, nets=["in", "out"])
    part = lib.add_design(design)
    window._part_saved(part, None)
    view = window.view
    comp = new_component(part, 0, 0)
    view.document.components.append(comp)
    comp.attributes["InstName"] = "U1"
    view.commit()
    view.select({comp.id})
    assert {"Edit Part", "R", "C"} <= set(window.component.fields)
    window.component.fields["Edit Part"].click()
    editor = window.part_editor
    assert editor.isVisible() and editor.key == "My_RC" and editor.author.text() == "Me"
    # the wires follow a pin that moves
    from simplespice.schematic import Wire
    view.document.wires.append(Wire((48, 0), (160, 0)))
    before = lib.designs["My_RC"].symbol
    moved = drawn("IN", "OUT", title="My RC", params="R=1k C=1u", netlist=RC, nets=["in", "out"])
    moved.symbol.pins[1] = Pin(64, 32, "OUT", 2)
    window._part_saved(lib.add_design(moved), before)
    ends = {p for w in view.document.wires for p in (w.a, w.b)}
    assert (64, 32) in ends and (160, 0) in ends
    editor.clean = editor.design()
    editor.close()
