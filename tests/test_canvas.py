"""The drawing area, used with mouse and keys."""

import time

import pytest
from PyQt5.QtCore import QEvent, QPoint, QPointF, QSettings, Qt
from PyQt5.QtGui import QMouseEvent, QWheelEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from simplespice import app as app_module
from simplespice.app import EXAMPLES, MainWindow
from simplespice.library import library
from simplespice.panels import TranDialog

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
    window.set_tran(".tran 1m")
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
    combo = panel.fields["Part"]
    combo.setCurrentIndex(combo.findData("BSS84"))
    combo.activated.emit(combo.currentIndex())
    assert comp.symbol == "pmos"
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
    ("", ".tran 10m"), (".tran 3m", ".tran 3m"), (".tran 0 2m 1m 1u uic", ".tran 0 2m 1m 1u uic")])
def test_settings(window, line, result):
    assert TranDialog(window, line).line() == result


def test_part_list_search(window):
    window.parts.search.setText("bc55")
    tree = window.parts.tree
    shown = [tree.topLevelItem(i).child(k).text(0) for i in range(tree.topLevelItemCount())
             for k in range(tree.topLevelItem(i).childCount())
             if not tree.topLevelItem(i).child(k).isHidden()]
    assert shown == ["BC556", "BC557", "BC558"]
