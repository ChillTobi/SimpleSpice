"""The user can draw a part, connect its pins with a netlist, and use it like any other."""

import time

import numpy as np
import pytest

pytest.importorskip("PyQt5")

from PyQt5.QtCore import QPoint, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QMessageBox, QPushButton, QToolButton
from test_canvas import window  # noqa: F401

from simplespice.library import Design, DesignError, library, symbols
from simplespice.library.design import build, export, import_symbol, nets
from simplespice.parteditor import LOGIC, PartEditor, arc_through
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


SQUARES = "V1 a 0 PULSE(0 5 0.5m 1u 1u 0.5m 1m)\nV2 c 0 PULSE(0 5 1m 1u 1u 1m 2m)\nRl b 0 10k"


def at(result, name, *times):
    signal = result[name]
    return [round(float(np.interp(t, signal.t, signal.y)), 1) for t in times]


def with_part(design, call, source=SQUARES, more=""):
    text = library().design_text(design)
    return simulate(f"* t\n{source}\nXU1 {call}\n{more}\n{text}\n.tran 2m\n.end")


def test_logic_inside(lib, logic_sim):
    """A plain gate, and formulas for ngspice beside one whose levels are parameters."""
    design = drawn("I1", "I2", "O", title="Gate", nets=["i1", "i2", "o"],
                   netlist="A1 i1 i2 0 0 0 0 o 0 AND Vhigh=5 Td=10n")
    result = with_part(design, "a c b Gate")
    assert at(result, "V(b)", 0.2e-3, 0.7e-3, 1.2e-3, 1.7e-3) == [0, 0, 0, 5]
    design = drawn("I1", "I2", "O", "P", title="Gate", nets=["i1", "i2", "o", "p"], params="vcc=5 k=1",
                   netlist="A1 i1 i2 0 0 0 0 q 0 AND Vhigh={vcc} Td={d}\n.param d=10n\n"
                           ".param z={if(k>1,3,4)}\nE1 o 0 value={V(q)*k}\nB1 p 0 V=V(q)+z\n")
    result = with_part(design, "a c b d Gate vcc=3 k=2", more="XU2 a c e f Gate")
    assert at(result, "V(b)", 1.2e-3, 1.7e-3) == [0, 6] and at(result, "V(d)", 1.2e-3, 1.7e-3) == [3, 6]
    assert at(result, "V(e)", 1.2e-3, 1.7e-3) == [0, 5] and at(result, "V(f)", 1.2e-3, 1.7e-3) == [4, 9]


def test_chips_of_the_library_inside(lib, logic_sim):
    """Also two pins on one net, which puts a second subcircuit around it, and a transistor."""
    design = drawn("I1", "I2", "O", "OC", "O2", title="Driver", params="v=5",
                   nets=["i1", "i2", "o", "oc", "o"],
                   netlist="X1 i1 i2 n 74HC00 VCC={v}\nX2 n n o 74HC00 VCC={v}\nQ1 oc n 0 BC547\n")
    result = with_part(design, "a c b d z Driver v=4.5", more="R9 c d 1k")
    assert at(result, "V(b)", 1.2e-3, 1.7e-3) == [0, 4.5]
    assert at(result, "V(d)", 1.2e-3, 1.7e-3) == [0, 5]


def test_flip_flop_inside_of_a_part_inside_of_a_part(lib, logic_sim):
    lib.add_design(drawn("CK", "Q", title="Half", nets=["ck", "q"],
                         netlist="A1 nq 0 ck 0 0 nq q 0 DFLOP Vhigh=5 Td=10n\n"))
    design = drawn("CK", "Q", title="Quarter", nets=["ck", "q"], netlist="X1 ck m Half\nX2 m q Half\n")
    result = with_part(design, "a b Quarter", SQUARES.replace("0.5m 1m", "0.1m 0.2m"))
    signal = result["V(b)"]
    edges = np.count_nonzero(np.diff((signal.y > 2.5).astype(int)) == 1)
    assert edges in (2, 3)          # 7 or 8 pulses, by four


def test_wrong_logic_inside(lib):
    for line, problem in (("A1 i 0 0 0 0 0 o 0 COUNTER Vhigh=5", "COUNTER is not supported"),
                          ("A1 i 0 0 0 0 0 o 0 BUF Vhi=5", "Vhi=5"),
                          ("A1 i 0 0 0 0 0 o 0 BUF Vhigh={nix}", "nix")):
        design = drawn("I", "O", title="Bad", nets=["i", "o"], netlist=line)
        with pytest.raises(ValueError, match=problem):
            with_part(design, "a b Bad")


def test_logic_in_a_file_beside_the_drawing(lib, logic_sim, tmp_path, monkeypatch):
    design = drawn("I", "O", title="Inv", nets=["i", "o"],
                   netlist="A1 i 0 0 0 0 o 0 0 BUF Vhigh=5 Td=10n\n")
    export(design, "Inv", build(design, "Inv"), tmp_path)
    (tmp_path / "other.lib").write_text(".subckt Two i o\nA1 i 0 0 0 0 0 o 0 BUF Vhigh=2\n.ends\n")
    monkeypatch.chdir(tmp_path)
    result = simulate(f'* t\n{SQUARES}\n.include "Inv.lib"\n.lib other.lib\nX1 a b Inv\nX2 a d Two\n'
                      ".tran 2m\n.end")
    assert at(result, "V(b)", 0.2e-3, 0.7e-3) == [5, 0] and at(result, "V(d)", 0.2e-3, 0.7e-3) == [0, 2]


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


def test_every_button_has_a_symbol(editor):
    buttons = [b for b in editor.findChildren((QPushButton, QToolButton)) if b.text()]
    assert len(buttons) >= 25
    for button in buttons:
        image = button.icon().pixmap(24, 24).toImage()
        assert any(image.pixelColor(x, y).alpha() for x in range(image.width())
                   for y in range(image.height())), button.text()


def test_insert_logic(editor, lib, logic_sim):
    editor.netlist.setPlainText("R1 out 0 10k\n")
    editor._fill_logic()
    actions = {a.text(): a for a in editor.logic_menu.actions()}
    assert {"AND", "D flip-flop", "74HC logic"} <= actions.keys()
    actions["NAND"].trigger()
    editor.insert_chip("74HC04")
    lines = editor.netlist.toPlainText().split("\n")
    assert sorted(lines) == ["", "A1 in1 in2 0 0 0 out 0 0 AND Vhigh=5 Td=10n", "R1 out 0 10k",
                             "X1 a y 74HC04 VCC=5"]
    editor.box_from_netlist()
    assert set(editor.canvas.nets) == {"in1", "in2", "out", "a", "y"}
    editor.title.setText("Two gates")
    editor.save()
    finished(editor)
    assert "Two_gates" in lib.designs, editor.message.text()
    editor.netlist.setPlainText("R1 a b 1k")            # no line break at the end
    editor.insert_line("X", "a 74HC04")
    assert editor.netlist.toPlainText() == "R1 a b 1k\nX1 a 74HC04"
    # into a whole .subckt
    editor.netlist.setPlainText(".subckt A in1 in2 out\n.ends")
    editor.insert_line("A", "in1 in2 0 0 0 0 out 0 AND")
    assert editor.netlist.toPlainText().split("\n")[1].startswith("A1 in1") \
        and editor.netlist.toPlainText().endswith(".ends")


@pytest.mark.parametrize("line", LOGIC.values(), ids=LOGIC)
def test_lines_of_the_menu(lib, logic_sim, line):
    pins = [n for n in dict.fromkeys(line.split()[:8]) if n != "0"]
    design = drawn(*pins, title="Menu", nets=pins, netlist=f"A1 {line}")
    calls = " ".join({"in1": "a", "in": "a", "s": "a", "d": "c", "in2": "c", "r": "c", "clk": "a",
                      "out": "b", "q": "b"}.get(p, p) for p in pins)
    signal = with_part(design, f"{calls} Menu")["V(b)"]
    assert signal.y.max() == pytest.approx(5, abs=0.01) and signal.y.min() == pytest.approx(0, abs=0.01)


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
