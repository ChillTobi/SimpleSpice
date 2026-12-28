"""Minimize and maximize the drawing and the plot, and delete in the plot."""

import pytest
from PyQt5.QtCore import QEvent, QPointF, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication
from test_app import finish, window  # noqa: F401
from test_views import mouse, plot, rect, scope, tag  # noqa: F401

from simplespice import app as app_module
from simplespice.titles import THICK

BELOW, BESIDE = Qt.BottomDockWidgetArea, Qt.RightDockWidgetArea


@pytest.fixture
def both(logic_sim, window):  # noqa: F811
    window.open_example(app_module.EXAMPLES / "lm317_regulator.asc")
    finish(window)
    settle()
    return window


def settle():
    for _ in range(5):
        QApplication.processEvents()


def click(bar, name):
    QTest.mouseClick(bar.buttons[name], Qt.LeftButton)
    settle()


@pytest.mark.parametrize("area", [BELOW, BESIDE])
def test_minimize_and_maximize(both, area):
    drawing, dock, middle = both.pane_drawing, both.dock_plot, both.middle
    both.place_plot(area)
    settle()

    def size(widget):
        return widget.height() if area == BELOW else widget.width()
    first = size(drawing), size(dock)
    assert min(first) > 150
    whole = size(middle)

    click(both.title_plot, "minimize")
    assert size(dock) == THICK and size(drawing) > whole - THICK - 20 and both.view.isVisible()
    bar = both.title_plot                           # as long as the side, with the way back on it
    assert max(bar.width(), bar.height()) > 250 and bar.buttons["minimize"].toolTip() == "Restore"
    assert all(bar.rect().contains(b.geometry()) for b in bar.buttons.values())
    assert not bar.grab().isNull()
    click(both.title_plot, "minimize")
    assert (size(drawing), size(dock)) == pytest.approx(first, abs=3)

    click(both.title_drawing, "minimize")
    assert size(drawing) == THICK and size(dock) > whole - THICK - 20 and both.scope.isVisible()
    click(both.title_plot, "minimize")              # from one to the other
    assert size(dock) == THICK and size(drawing) > whole - THICK - 20 and both.view.isVisible()
    click(both.title_plot, "minimize")

    click(both.title_plot, "maximize")
    assert not drawing.isVisible() and size(dock) == whole
    click(both.title_plot, "maximize")
    assert (size(drawing), size(dock)) == pytest.approx(first, abs=3)

    click(both.title_drawing, "maximize")
    assert not dock.isVisible() and size(drawing) == whole
    click(both.title_drawing, "maximize")
    assert (size(drawing), size(dock)) == pytest.approx(first, abs=3)


def test_a_run_shows_the_plot_again(both):
    click(both.title_drawing, "maximize")
    both.run()
    finish(both)
    assert both.dock_plot.isVisible() and both.arranged is None


def test_never_without_both(both):
    for bar, name in ((both.title_drawing, "minimize"), (both.title_plot, "maximize")):
        click(bar, name)
        click(both.title_plot, "close")
        assert both.view.isVisible() and both.pane_drawing.height() > 300 and not both.arranged
        both.dock_plot.show()
        settle()


def test_new_circuit_and_netlist(both):
    click(both.title_drawing, "minimize")
    both.new()
    assert both.view.isVisible() and both.dock_plot.isHidden()
    both.new_netlist()
    settle()
    assert not both.pane_drawing.isVisible() and both.dock_plot.isVisible()
    assert not both.title_plot.buttons["maximize"].isVisible()


def test_own_window(both):
    click(both.title_plot, "float")
    assert both.dock_plot.isFloating() and both.view.isVisible()
    click(both.title_plot, "maximize")
    assert both.dock_plot.isMaximized()
    click(both.title_plot, "maximize")
    assert not both.dock_plot.isMaximized()
    click(both.title_plot, "float")
    assert not both.dock_plot.isFloating()


# -- deleting ----------------------------------------------------------------
def select(scope, name, keys=Qt.NoModifier):  # noqa: F811
    QTest.mouseClick(scope, Qt.LeftButton, keys, tag(scope, name).toPoint())


def left(scope):  # noqa: F811
    return [t.signal.name for t in scope.traces]


@pytest.fixture
def live(scope):  # noqa: F811
    """A screen that removes signals like the window does."""
    scope.hide_requested.connect(lambda name: scope.set_traces(
        [t for t in scope.traces if t.signal.name != name], 0, 1))
    return scope


def test_delete_the_selected_signals(live):
    select(live, "V(b)")
    assert live.selected == {"V(b)"} and not live.grab().isNull()
    QTest.keyClick(live, Qt.Key_Delete)
    assert "V(b)" not in left(live) and not live.deleting and not live.selected
    select(live, "V(a)")
    select(live, "l2", Qt.ControlModifier)
    QTest.keyClick(live, Qt.Key_Delete)
    assert left(live) == ["V(c)", "I(R1)", "I(R2)", "l1", "l3"]


def test_select_by_the_line(live):
    pane = live.layout_panes()[0][0]
    trace = next(t for t in pane.traces if t.signal.name == "V(c)")
    at = QPointF(live.x(0.7), pane.y(float(trace.signal.y[140])))
    QTest.mouseClick(live, Qt.LeftButton, Qt.NoModifier, at.toPoint())
    assert live.selected == {"V(c)"}
    empty = QPointF(at.x(), pane.rect.bottom() - 3)
    QTest.mouseClick(live, Qt.LeftButton, Qt.NoModifier, empty.toPoint())
    assert not live.selected


def test_red_cross(live):
    closed = []
    live.close_requested.connect(lambda: closed.append(True))
    QTest.keyClick(live, Qt.Key_Delete)
    assert live.deleting and not live.cursor().pixmap().isNull()

    mouse(live, QEvent.MouseMove, tag(live, "V(b)"), Qt.NoButton)
    assert not live.grab().isNull() and live._victim(tag(live, "V(b)"))[0] == "signal"
    QTest.mouseClick(live, Qt.LeftButton, Qt.NoModifier, tag(live, "V(b)").toPoint())
    assert "V(b)" not in left(live) and live.deleting       # and the next one

    corner = rect(live, 1).bottomRight() - QPointF(4, 4)    # nothing there: the whole view
    assert live._victim(corner) == ("view", 1)
    mouse(live, QEvent.MouseMove, corner, Qt.NoButton)
    assert not live.grab().isNull()
    QTest.mouseClick(live, Qt.LeftButton, Qt.NoModifier, corner.toPoint())
    assert left(live) == ["V(a)", "V(c)", "l1", "l2", "l3"] and not closed

    corner = rect(live, 0).bottomRight() - QPointF(4, 4)    # the last view: the plot
    QTest.mouseClick(live, Qt.LeftButton, Qt.NoModifier, corner.toPoint())
    assert closed and not live.deleting and len(left(live)) == 5


@pytest.mark.parametrize("end", ["Esc", "right-click", "Del"])
def test_end_of_the_red_cross(live, end):
    live.delete()
    if end == "right-click":
        QTest.mouseClick(live, Qt.RightButton, Qt.NoModifier, tag(live, "V(a)").toPoint())
    else:
        QTest.keyClick(live, Qt.Key_Escape if end == "Esc" else Qt.Key_Delete)
    assert not live.deleting and live.cursor().shape() == Qt.ArrowCursor and len(left(live)) == 8


def test_in_the_window(both):
    scope = both.scope  # noqa: F811
    name = scope.traces[0].signal.name
    select(scope, name)
    assert both.list.currentItem().text(0) == name
    parts = len(both.view.document.components)
    QTest.keyClick(scope, Qt.Key_Delete)
    assert name not in both.shown and len(both.view.document.components) == parts
    while scope.traces:
        both._tick(scope.traces[0].signal.name, False)
    scope.delete()
    QTest.mouseClick(scope, Qt.LeftButton, Qt.NoModifier, scope.rect().center())
    assert both.dock_plot.isHidden() and both.view.isVisible()
    both.run()
    finish(both)
    assert both.dock_plot.isVisible() and scope.traces


def test_in_the_fft(plot):  # noqa: F811
    plot.plots.setCurrentIndex(1)
    fft = plot.plots.fft
    select(fft.scope, fft.shown.name)
    QTest.keyClick(fft.scope, Qt.Key_Delete)
    assert fft.shown is None and not fft.scope.traces and plot.scope.traces
    fft.choose("V(b)")
    fft.refresh()
    assert fft.shown.name == "V(b)"
