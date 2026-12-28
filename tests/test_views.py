"""The views of the plot, its axes and its place in the window."""

import numpy as np
import pytest
from PyQt5.QtCore import QEvent, QPointF, QSettings, Qt
from PyQt5.QtGui import QDropEvent, QMouseEvent, QWheelEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication
from test_app import finish, tick, window  # noqa: F401

from simplespice import app as app_module
from simplespice.panels import si_number
from simplespice.scope import ScopeView, Trace, drag_data
from simplespice.simulate import Signal
from simplespice.units import si

T = np.linspace(0, 1, 201)
UNITS = {"V": "voltage", "I": "current", "l": "logic"}


def traces(*names):
    return [Trace(Signal(n, UNITS[n[0]], T, np.sin(7 * T * (i + 1)) * (i + 1)
                         if n[0] != "l" else (T > 0.5) * 1.0), "#ff0000")
            for i, n in enumerate(names)]


@pytest.fixture
def scope(qapp):
    scope = ScopeView()
    scope.resize(700, 600)
    scope.set_traces(traces("V(a)", "V(b)", "V(c)", "I(R1)", "I(R2)", "l1", "l2", "l3"), 0, 1)
    scope.show()
    yield scope
    scope.close()


def mouse(scope, kind, pos, button=Qt.LeftButton):
    held = Qt.NoButton if kind == QEvent.MouseButtonRelease else button
    QApplication.sendEvent(scope, QMouseEvent(kind, pos, button, held, Qt.NoModifier))


def tag(scope, name):
    return next(rect.center() for rect, trace, _ in scope.tags(*scope.layout_panes())
                if trace.signal.name == name)


def drag(scope, name, to):
    mouse(scope, QEvent.MouseButtonPress, tag(scope, name))
    mouse(scope, QEvent.MouseMove, tag(scope, name) + QPointF(15, 10))
    mouse(scope, QEvent.MouseMove, to)
    assert not scope.grab().isNull()
    mouse(scope, QEvent.MouseButtonRelease, to)


def rect(scope, view):
    return next(p.rect for p in scope.layout_panes()[0] if p.view == view)


def test_first_a_view_for_the_voltages_and_one_for_the_currents(scope):
    assert scope.views == [["V(a)", "V(b)", "V(c)"], ["I(R1)", "I(R2)"]]


def test_drag_to_an_edge_makes_a_new_view(scope):
    drag(scope, "V(b)", QPointF(300, rect(scope, 0).bottom() - 4))
    assert scope.views == [["V(a)", "V(c)"], ["V(b)"], ["I(R1)", "I(R2)"]]
    drag(scope, "V(c)", QPointF(300, rect(scope, 0).top() + 4))
    assert scope.views == [["V(c)"], ["V(a)"], ["V(b)"], ["I(R1)", "I(R2)"]]
    drag(scope, "V(c)", rect(scope, 2).center())
    assert scope.views == [["V(a)"], ["V(b)", "V(c)"], ["I(R1)", "I(R2)"]]


def test_a_current_among_voltages_has_its_own_axis(scope):
    drag(scope, "I(R1)", rect(scope, 0).center())
    assert scope.views == [["V(a)", "V(b)", "V(c)", "I(R1)"], ["I(R2)"]]
    left, right, _ = scope.layout_panes()[0]
    assert (left.unit, right.unit, right.second) == ("V", "A", True) and left.rect == right.rect
    assert left.rect.right() < scope.width() - 60
    scope._hover = left.rect.center()
    assert not scope.grab().isNull()


def test_drag_nowhere_and_escape(scope):
    before = [list(v) for v in scope.views]
    drag(scope, "V(b)", QPointF(-50, 100))
    mouse(scope, QEvent.MouseButtonPress, tag(scope, "V(b)"))
    mouse(scope, QEvent.MouseMove, rect(scope, 1).center())
    QTest.keyClick(scope, Qt.Key_Escape)
    mouse(scope, QEvent.MouseButtonRelease, rect(scope, 1).center())
    assert scope.views == before


def test_logic_signals_change_their_order(scope):
    lanes = scope.layout_panes()[1]
    drag(scope, "l3", lanes[0][0].topLeft() + QPointF(50, 2))
    assert [t.signal.name for _, t in scope.layout_panes()[1]] == ["l3", "l1", "l2"]
    drag(scope, "l3", scope.layout_panes()[1][2][0].bottomLeft() + QPointF(50, -1))
    assert [t.signal.name for _, t in scope.layout_panes()[1]] == ["l1", "l2", "l3"]


def test_split_and_join(scope):
    scope.split_views(True)
    assert len(scope.views) == 5
    scope.set_traces([*scope.traces, *traces("V(new)")], 0, 1)
    assert scope.views[-1] == ["V(new)"]
    scope.split_views(False)
    assert [len(v) for v in scope.views] == [4, 2]


def test_a_hidden_signal_returns_to_its_view(scope):
    drag(scope, "V(b)", QPointF(300, rect(scope, 0).bottom() - 4))
    every = scope.traces
    scope.set_traces([t for t in every if t.signal.name != "V(b)"], 0, 1)
    assert len(scope.layout_panes()[0]) == 2
    scope.set_traces(every, 0, 1)
    assert len(scope.layout_panes()[0]) == 3


def test_menu_of_a_name(scope):
    hidden = []
    scope.hide_requested.connect(hidden.append)
    own, hide = scope._tag_menu(next(t for t in scope.traces if t.signal.name == "V(a)")).actions()
    own.trigger()
    hide.trigger()
    assert ["V(a)"] in scope.views and hidden == ["V(a)"]


def test_many_names_stay_in_the_view(scope):
    scope.set_traces(traces(*(f"V(long_name_{i})" for i in range(200))), 0, 1)
    pane = scope.layout_panes()[0][0]
    tags = scope.tags(*scope.layout_panes())
    assert 5 < len(tags) < 200 and all(pane.rect.contains(r) for r, *_ in tags)


# -- axes --------------------------------------------------------------------
@pytest.mark.parametrize("text, unit, value", [
    ("5", "V", 5), ("2.5 MHz", "Hz", 2.5e6), ("10m", "V", 0.01), ("-3,5 mV", "V", -3.5e-3),
    ("1e-3", "s", 1e-3), ("10 µs", "s", 1e-5), ("-40 dB", "dB", -40), (".5k", "", 500)])
def test_numbers_for_the_axes(text, unit, value):
    assert si_number(text, unit) == pytest.approx(value)


@pytest.mark.parametrize("text", ["", "x", "5 V V", "1 2", "5q"])
def test_wrong_numbers_for_the_axes(text):
    with pytest.raises(ValueError):
        si_number(text, "V")


def test_shown_numbers_can_be_read():
    for value in (1.5e-12, -2e-7, 0.0, 33.0, 4.7e3, 2.2e6, 1e9):
        assert si_number(si(value, "", 6), "V") == pytest.approx(value)


def enter(panel, key, column, text):
    field = panel.rows[key][column]
    field.setFocus()
    field.selectAll()
    QTest.keyClicks(field, text)
    QTest.keyClick(field, Qt.Key_Return)


@pytest.fixture
def plot(logic_sim, window):  # noqa: F811
    window.set_text("t\nV1 a 0 SINE(0 5 1k) AC 1\nR1 a b 1k\nC1 b 0 100n\n.tran 5m\n.end", None)
    window.run()
    finish(window)
    return window


def test_axes_in_the_panel(plot):
    panel, scope = plot.axes, plot.scope
    assert list(panel.rows) == [(-1, ""), (0, "V")]
    enter(panel, (0, "V"), 0, "-10")
    enter(panel, (0, "V"), 1, "20 V")
    pane = scope.layout_panes()[0][0]
    assert (pane.low, pane.high) == (-10, 20)
    enter(panel, (-1, ""), 1, "2m")
    assert (scope.t0, scope.t1) == pytest.approx((0, 2e-3))

    tick(plot, "I(R1)", True)                   # other axes keep the values
    assert scope.views[0].ranges == {"V": (-10, 20)}
    scope.move("I(R1)", ("into", 0))
    assert list(panel.rows) == [(-1, ""), (0, "V"), (0, "A")]
    assert scope.views[0].ranges == {"V": (-10, 20)}
    plot.run()                                  # and so does another run
    finish(plot)
    assert scope.views[0].ranges == {"V": (-10, 20)}

    panel.rows[0, "V"][3].click()
    assert not scope.views[0].ranges and not panel.rows[0, "V"][3].isEnabled()
    panel.all.click()
    assert scope.t1 == pytest.approx(5e-3)


def test_wrong_values_in_the_panel(plot):
    panel, scope = plot.axes, plot.scope
    field = panel.rows[0, "V"][0]
    for text, problem in (("abc", "not a number"), ("100", "below the end")):
        enter(panel, (0, "V"), 0, text)
        assert problem in field.toolTip() and not scope.views[0].ranges
    plot.plots.bar.set_choice(False, "log")
    enter(panel, (0, "V"), 0, "0")
    assert "above 0" in panel.rows[0, "V"][0].toolTip()
    enter(panel, (0, "V"), 0, "10m")
    assert scope.layout_panes()[0][0].low == pytest.approx(-2)


def labels(scope, pane=0):
    return [text for _, text in scope._pane_ticks(scope.layout_panes()[0][pane])[0]]


def test_ticks_in_the_panel(plot):
    panel, scope = plot.axes, plot.scope
    enter(panel, (0, "V"), 0, "-6")
    enter(panel, (0, "V"), 1, "6")
    enter(panel, (0, "V"), 2, "3")
    assert labels(scope) == ["-6 V", "-3 V", "0 V", "3 V", "6 V"]
    enter(panel, (0, "V"), 2, "2500 mV")
    assert labels(scope) == ["-5.0 V", "-2.5 V", "0 V", "2.5 V", "5.0 V"]
    assert panel.rows[0, "V"][2].text() == "2.5" and panel.rows[0, "V"][3].isEnabled()
    enter(panel, (-1, ""), 2, "1250u")
    assert [t for _, t in scope._time_ticks()[0]] == ["0 ms", "1.25 ms", "2.50 ms", "3.75 ms",
                                                      "5.00 ms"]
    assert not scope.grab().isNull()
    enter(panel, (-1, ""), 2, "100u")           # not every tick has room for a number
    numbers, lines = scope._time_ticks()
    assert len(numbers) + len(lines) == 51 and len(numbers) < 20
    scope.zoom(1e-6)                            # too few of them: automatic
    assert len(scope._time_ticks()[0]) > 1
    field = panel.rows[-1, ""][2]
    field.setFocus()
    field.selectAll()
    QTest.keyClick(field, Qt.Key_Delete)        # empty: automatic
    QTest.keyClick(field, Qt.Key_Return)
    assert scope.step is None and field.placeholderText() == "auto"
    panel.rows[0, "V"][3].click()
    assert not scope.views[0].steps and not scope.views[0].ranges
    enter(panel, (0, "V"), 2, "1")
    panel.all.click()
    assert not scope.views[0].steps


@pytest.mark.parametrize("text, problem", [
    ("0", "above 0"), ("-1", "above 0"), ("x", "not a number"), ("1m", "more than 200"),
    ("100", "too short")])
def test_wrong_ticks_in_the_panel(plot, text, problem):
    enter(plot.axes, (0, "V"), 2, text)
    assert problem in plot.axes.rows[0, "V"][2].toolTip() and not plot.scope.views[0].steps


def test_ticks_and_the_scale(plot):
    panel, scope = plot.axes, plot.scope
    enter(panel, (0, "V"), 2, "1")
    enter(panel, (-1, ""), 2, "1m")
    plot.plots.bar.set_choice(False, "log")
    assert not scope.views[0].steps and scope.step == 1e-3
    assert not panel.rows[0, "V"][2].isEnabled() and panel.rows[-1, ""][2].text() == "1m"
    plot.plots.bar.set_choice(True, "linear")
    assert not panel.rows[-1, ""][2].isEnabled() and not scope.grab().isNull()


def test_axes_of_an_ac_analysis(plot):
    plot.set_text(plot.editor.toPlainText().replace(".tran 5m", ".ac dec 20 10 1Meg"), None)
    plot.run()
    finish(plot)
    panel, scope = plot.axes, plot.scope
    assert list(panel.rows) == [(-1, ""), (0, "V"), (-1, "°")]
    assert panel.rows[-1, ""][1].text() == "1M"
    enter(panel, (0, "V"), 0, "-60 dB")
    enter(panel, (-1, "°"), 1, "45")
    enter(panel, (-1, ""), 0, "100")
    panes = scope.layout_panes()[0]
    assert panes[0].low == -60 and panes[1].high == 45 and scope.t0 == pytest.approx(100)
    enter(panel, (0, "V"), 2, "25")
    enter(panel, (-1, "°"), 2, "22.5")
    assert labels(scope) == ["-50 dB", "-25 dB", "0 dB"]
    assert "22.5°" in labels(scope, 1)


def test_axes_follow_the_fft(plot):
    plot.a_fft.trigger()
    assert plot.axes.scope is plot.plots.fft.scope and plot.axes.rows[-1, ""]
    plot.plots.setCurrentIndex(0)
    assert plot.axes.scope is plot.scope


def test_double_click_and_wheel_on_an_axis(plot):
    scope = plot.scope
    pane = scope.layout_panes()[0][0]
    at = QPointF(20, pane.rect.center().y())
    mouse(scope, QEvent.MouseButtonDblClick, at)
    assert plot.axes.rows[0, "V"][0].hasSelectedText()
    QApplication.sendEvent(scope, QWheelEvent(
        at, at, at.toPoint(), QPointF(0, 120).toPoint(), Qt.NoButton, Qt.NoModifier,
        Qt.NoScrollPhase, False))
    low, high = scope.views[0].ranges["V"]
    assert high - low == pytest.approx(0.8 * (pane.high - pane.low))
    assert plot.axes.rows[0, "V"][3].isEnabled()
    mouse(scope, QEvent.MouseButtonDblClick, pane.rect.center())
    assert not scope.views[0].ranges


# -- the window --------------------------------------------------------------
def test_drop_from_the_list(plot):
    scope = plot.scope
    item = next(i for i in plot.list.items() if i.text(0) == "I(R1)")
    data = plot.list.mimeData([item])
    assert data.formats() == plot.list.mimeTypes()
    drop = QDropEvent(rect(scope, 0).center(), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier)
    scope.dropEvent(drop)
    assert item.checkState(0) == Qt.Checked and "I(R1)" in scope.views[0]
    fft = plot.plots.fft
    plot.plots.setCurrentIndex(1)
    data = drag_data("V(b)", "voltage")         # the event does not keep it alive
    fft.scope.dropEvent(QDropEvent(QPointF(200, 100), Qt.CopyAction, data, Qt.LeftButton,
                                   Qt.NoModifier))
    assert fft.shown.name == "V(b)"


def test_click_and_hide(plot):
    scope = plot.scope
    mouse(scope, QEvent.MouseButtonPress, tag(scope, "V(b)"))
    mouse(scope, QEvent.MouseButtonRelease, tag(scope, "V(b)"))
    assert plot.list.currentItem().text(0) == "V(b)"
    scope.hide_requested.emit("V(b)")
    assert "V(b)" not in plot.shown


def test_place_of_the_plot(logic_sim, window, tmp_path):  # noqa: F811
    window.open_example(app_module.EXAMPLES / "lm317_regulator.asc")
    finish(window)
    dock, view = window.dock_plot, window.pane_drawing

    def corner(widget):
        QApplication.processEvents()
        return widget.mapTo(window, widget.rect().topLeft())
    assert corner(dock).y() > corner(view).y() and corner(dock).x() == corner(view).x()
    window.place_plot(Qt.RightDockWidgetArea)
    assert corner(dock).x() > corner(view).x() and corner(dock).y() == corner(view).y()
    assert view.width() == pytest.approx(dock.width(), rel=0.15)

    window.view.set_saved()                     # the place is kept for the next time
    window.close()
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.IniFormat)
    assert settings.value("plot_state") is not None
    again = app_module.MainWindow()
    assert again.dock_plot.isHidden()
    assert again.middle.dockWidgetArea(again.dock_plot) == Qt.RightDockWidgetArea
    again.place_plot(None)
    assert again.dock_plot.isFloating()
    again.place_plot(Qt.BottomDockWidgetArea)
    assert not again.dock_plot.isFloating()
    again.close()


def test_a_new_circuit_starts_with_new_views(plot):
    plot.scope.split_views(True)
    plot.open_example(app_module.EXAMPLES / "lm317_regulator.asc")
    finish(plot)
    assert not plot.scope.separate and all(len(set(n[0] for n in v)) == 1 for v in plot.scope.views)
