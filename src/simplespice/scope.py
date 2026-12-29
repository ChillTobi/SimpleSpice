"""The screen for the simulated signals, in the style of SimpleLog's scope.

From top to bottom: the views with the voltages and currents, and one lane for
every logic net. All share the time axis. At first there is a view for the
voltages and one for the currents; the names can be dragged from view to view.
With both in one view, the currents have their axis on the right. The results of
an AC analysis and spectra have a frequency axis and a pane for the phase. The
values of several temperatures have a temperature axis. Both
axes can be logarithmic.

Based on ScopeView in SimpleLog (SimpleLog.py, commit ef208a2), Copyright (C)
the SimpleLog authors, GPL-3.0. Changed for simulation results: panes instead
of volts per division, logic lanes, samples at irregular times, and frequencies.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

import numpy as np
from PyQt5.QtCore import QMimeData, QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import (
    QColor,
    QCursor,
    QFont,
    QFontMetrics,
    QPainter,
    QPen,
    QPixmap,
)
from PyQt5.QtWidgets import QApplication, QMenu, QSizePolicy, QWidget

from .plotfile import interval, positive
from .simulate import Signal, base_name
from .theme import fast_polygon, runs
from .units import axis_formatter, si

LANE = 30                       # height of a logic lane
GAP = 10                        # between the panes
RED = UNKNOWN = "#ff4d4d"
LIMIT = 1e5                     # largest pixel coordinate given to Qt
DECADES = 10                    # shown at most below the largest value of a logarithmic axis
SCALES = ("linear", "log", "dB")
PARTS = ("magnitude", "real", "imaginary")
MAX_TICKS = 200                 # more are not drawn, and not accepted
MARGIN = 74                     # beside the views, for the numbers of an axis
SIGNAL = "application/x-simplespice-signal"     # what the signal list gives when dragged


@dataclass
class Trace:
    signal: Signal
    color: str


def guessed_unit(name: str) -> str:
    """By the name, until the signal is there. A math signal can have any unit."""
    match = re.match(r"(V|P|I[a-z]?)\(", name)
    return {"V": "V", "P": "W"}.get(match[1], "A") if match else ""


class View(list):
    """The names of the signals in a view, also of those that are not shown now."""

    def __init__(self, names: list[str]) -> None:
        super().__init__(names)
        self.ranges: dict[str, tuple[float, float]] = {}    # axes set by the user, by unit
        self.steps: dict[str, float] = {}       # the distance of their ticks


@dataclass
class _Pane:
    unit: str
    rect: QRectF
    traces: list[Trace]
    low: float                      # as it is drawn: log10 of the value, or dB
    high: float
    scale: str = "linear"
    view: int = -1                  # index in ScopeView.views; -1: the phase
    second: bool = False            # the axis on the right side of a view with two

    def y(self, value):
        return self.rect.bottom() - (value - self.low) / (self.high - self.low) * self.rect.height()

    def value(self, y: float) -> float:
        return self.low + (self.rect.bottom() - y) / self.rect.height() * (self.high - self.low)


def nice_step(span: float, count: int) -> float:
    """A step of 1, 2 or 5 x 10^n that divides span into at most count parts."""
    raw = span / max(1, count)
    base = 10.0 ** math.floor(math.log10(raw))
    return next(m * base for m in (1, 2, 5, 10) if m * base >= raw * 0.999)


def ticks(low: float, high: float, count: int) -> tuple[np.ndarray, float]:
    step = nice_step(high - low, count)
    first, last = math.ceil(low / step - 1e-9), math.floor(high / step + 1e-9)
    return np.arange(first, last + 1) * step, step


def user_ticks(low: float, high: float, step: float, room: int) -> tuple[list, list] | None:
    """(values with a label, values with only a line) for the step of the user. Only every 2nd,
    5th, 10th ... has a label if there is room for less. None: the step does not fit at all."""
    first, last = math.ceil(low / step - 1e-9), math.floor(high / step + 1e-9)
    if last - first < 1:
        return None
    every = next(m * 10 ** n for n in range(400) for m in (1, 2, 5)
                 if (last - first) / (m * 10 ** n) <= max(1, room))
    labels = [n * every * step for n in range(math.ceil(first / every), last // every + 1)]
    lines = [n * step for n in range(first, last + 1) if n % every] \
        if last - first < MAX_TICKS else []
    return labels, lines


def log_ticks(low: float, high: float, count: int) -> tuple[list[float], list[float]]:
    """(values with a label, values with only a line) between two values above zero."""
    a, b = math.log10(low), math.log10(high)
    if b - a < 1:
        return [float(v) for v in ticks(low, high, count)[0]], []
    every = math.ceil((b - a) / max(1, count))
    decades = range(math.floor(a), math.ceil(b) + 1)
    labels = [10.0 ** n for n in decades if n % every == 0]
    lines = [m * 10.0 ** n for n in decades for m in range(1, 10)] if every == 1 else \
        [10.0 ** n for n in decades]
    if b - a < 0.4 * count:
        labels += [m * 10.0 ** n for n in decades for m in (2, 5)]
    labels = sorted(v for v in labels if low * 0.9999 <= v <= high * 1.0001)
    return labels, [v for v in lines if low < v < high and v not in labels]


def scaled(y: np.ndarray, scale: str) -> np.ndarray:
    """Values as they are drawn; nan where a logarithmic axis has no place for them."""
    if scale == "linear":
        return y
    y = np.abs(y) if scale == "dB" else y
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(y > 0, np.log10(y), np.nan) * (20 if scale == "dB" else 1)


def phase(y: np.ndarray) -> np.ndarray:
    """In degrees, without jumps by 360. nan where there is nothing."""
    size = np.abs(y)
    out = np.full(len(y), np.nan)
    known = size > 1e-15 * size.max(initial=0)
    out[known] = np.degrees(np.unwrap(np.angle(y[known])))
    return out


def value_at(signal: Signal, t: float) -> float | complex:
    if signal.kind == "logic":
        i = int(np.searchsorted(signal.t, t, side="right")) - 1
        return float(signal.y[max(i, 0)]) if len(signal.y) else math.nan
    if np.iscomplexobj(signal.y):
        # between two points, size and phase change, not the way straight from one to the other
        i = min(max(int(np.searchsorted(signal.t, t)), 1), len(signal.t) - 1)
        a, b = complex(signal.y[i - 1]), complex(signal.y[i])
        part = float(np.clip((t - signal.t[i - 1]) / (signal.t[i] - signal.t[i - 1]), 0, 1))
        return a * (b / a) ** part if a and b else a + (b - a) * part
    return float(np.interp(t, signal.t, signal.y))


def envelope(x: np.ndarray, y: np.ndarray, width: int) -> tuple[np.ndarray, np.ndarray]:
    """The points of a line with at most four points in every pixel column: the first, the
    lowest, the highest and the last. The drawn picture stays the same."""
    if len(x) <= 4 * width:
        return x, y
    column = np.floor(x).astype(np.int64)
    start = np.flatnonzero(np.r_[True, np.diff(column) != 0])
    end = np.r_[start[1:], len(x)] - 1
    low, high = np.fmin.reduceat(y, start), np.fmax.reduceat(y, start)
    px = np.repeat(x[start], 4)
    px[3::4] = x[end]
    py = np.empty(4 * len(start))
    py[0::4], py[1::4], py[2::4], py[3::4] = y[start], low, high, y[end]
    py[0::4] = np.where(np.isnan(py[0::4]), low, py[0::4])
    py[3::4] = np.where(np.isnan(py[3::4]), high, py[3::4])
    return px, py


def delete_cursor() -> QCursor:
    """A red X. Its middle is where it points."""
    pixmap = QPixmap(24, 24)
    pixmap.fill(Qt.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.Antialiasing)
    for color, width in (("#ffffff", 6.0), ("#e81123", 3.4)):   # seen on every ground
        p.setPen(QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(5, 5), QPointF(19, 19))
        p.drawLine(QPointF(19, 5), QPointF(5, 19))
    p.end()
    return QCursor(pixmap, 12, 12)


def dragged_signal(data: QMimeData) -> tuple[str, bool]:
    """(name, is it a logic signal?)"""
    kind, _, name = bytes(data.data(SIGNAL)).decode().partition(" ")
    return name, kind == "logic"


def drag_data(name: str, kind: str) -> QMimeData:
    data = QMimeData()
    data.setData(SIGNAL, f"{kind} {name}".encode())
    return data


class ScopeView(QWidget):
    view_changed = pyqtSignal()         # the visible time, the axes or the cursors
    axis_requested = pyqtSignal(int, str)       # a double-click on an axis: view and unit,
                                                # -1 and "" for the time
    picked = pyqtSignal(str)            # a click on a name
    hide_requested = pyqtSignal(str)
    math_requested = pyqtSignal(str)    # change the formula of this signal
    close_requested = pyqtSignal()      # delete the plot itself
    said = pyqtSignal(str)              # for the status bar
    dropped = pyqtSignal(str, object)   # a signal from the list: name, place (see drop_place)

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(300, 180)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.traces: list[Trace] = []
        self.tstart, self.tstop = 0.0, 0.0      # times, or frequencies
        self.frequency = False
        self.temperature = False                # the axis is in °C, with a point for every run
        self.log_x = False
        self.scale = "linear"                   # one of SCALES
        self.part = "magnitude"                 # one of PARTS, for complex values
        self.phase = True                       # with a pane for the phase
        self.decades = DECADES
        self._drawn: dict[str, tuple[np.ndarray, np.ndarray | None]] = {}
        self.t0, self.t1 = 0.0, 1.0
        self.views: list[View] = []
        self.phase_view = View([])              # only for the range of its axis
        self.step: float | None = None          # the ticks of the time axis, set by the user
        self._span: tuple[float, float] | None = None   # from a file, until there is data
        self.lanes: list[str] = []              # the order of the logic signals
        self.separate = False                   # every new signal gets its own view
        self._units: dict[str, str] = {}
        self._place_shown: tuple | None = None  # where the dragged signal would go
        self.setAcceptDrops(True)
        self.selected: set[str] = set()
        self.deleting = False                   # the mouse deletes what it clicks
        self.cursors: list[float] | None = None
        self.hint = "Open or write a netlist, then press Run (F5)"
        self._hover: QPointF | None = None
        self._drag: tuple | None = None
        self.font_small = QFont("Segoe UI", 8)
        self.font_label = QFont("Segoe UI", 8, QFont.Bold)
        self.font_mono = QFont("Consolas", 9)
        self.font_mono.setStyleHint(QFont.Monospace)

    # -- data ---------------------------------------------------------------
    def set_traces(self, traces: list[Trace], tstart: float, tstop: float,
                   frequency: bool = False) -> None:
        """Show these signals. The visible time stays, unless the simulated time changed."""
        self.traces = traces
        self.selected &= {trace.signal.name for trace in traces}
        if frequency != self.frequency:
            self.clear_ranges()
            self.clear_steps()
            self._span = None
        if (tstart, tstop, frequency) != (self.tstart, self.tstop, self.frequency):
            self.tstart, self.tstop, self.frequency = tstart, tstop, frequency
            self.t0, self.t1 = self.first, tstop
            if self.cursors is not None:
                self.cursors = None
                self.set_cursors(True)
        if self.log_x and not self.t0 > 0:
            self.t0 = self.first
        self._arrange()
        self._prepare()
        if self._span is not None and self.has_data:
            span, self._span = self._span, None
            self.set_time(*span)
        self.view_changed.emit()
        self.update()

    @property
    def axis_unit(self) -> str:
        return "°C" if self.temperature else "Hz" if self.frequency else "s"

    # -- views --------------------------------------------------------------
    def _arrange(self) -> None:
        """Find a view for the signals that have none."""
        for trace in self.traces:
            name, unit = trace.signal.name, trace.signal.unit
            if trace.signal.kind == "logic":
                if name not in self.lanes:
                    self.lanes.append(name)
                continue
            self._units[name] = unit
            if any(name in view for view in self.views):
                continue
            if trace.signal.run and "=" in trace.signal.run and not self.separate:
                # the curves of a sweep differ in their colours, so each signal has its own view
                base = trace.signal.base
                home = next((view for view in self.views if any(
                    base_name(n) == base and n != base for n in view)), None)
                if home is None:
                    self.views.append(View([name]))
                else:
                    home.append(name)
                continue
            homes = [] if self.separate else [
                view for view in self.views if unit in {self._units.get(n) for n in view}]
            # rather one without the other unit
            homes.sort(key=lambda view: len({self._units.get(n) for n in view}))
            if homes:
                homes[0].append(name)
                continue
            if unit == "V" and not self.separate:
                self.views.insert(0, View([name]))
            else:
                self.views.append(View([name]))
        # A view has two axes. The unit of a math signal can change with its formula.
        shown = {trace.signal.name for trace in self.traces}
        for view in list(self.views):
            units = list(dict.fromkeys(self._units.get(n) for n in view if n in shown))
            for unit in units[2:]:
                more = [n for n in view if n in shown and self._units.get(n) == unit]
                view[:] = [n for n in view if n not in more]
                self.views.insert(self.views.index(view) + 1, View(more))

    def reset_views(self) -> None:
        self.views, self.lanes, self.separate = [], [], False
        self._span = None
        self.clear_ranges()
        self.clear_steps()

    @property
    def shows_everything(self) -> bool:
        """Is all of the time axis visible?"""
        return math.isclose(self.t1, self.tstop, rel_tol=1e-9) and \
            math.isclose(self.t0, self.first, rel_tol=1e-9, abs_tol=abs(self.tstop) * 1e-12)

    def state(self) -> dict:
        """The views and axes, for a file."""
        span = self._span if not self.has_data else \
            None if self.shows_everything else (self.t0, self.t1)
        return {"frequency": self.frequency, "separate": self.separate, "lanes": self.lanes,
                "span": span,
                "views": [{"signals": list(view), "axes": view.ranges, "ticks": view.steps}
                          for view in self.views],
                "phase": self.phase_view.ranges, "phase_ticks": self.phase_view.steps,
                "ticks": self.step}

    def restore(self, state: dict) -> None:
        """Before the results come. ValueError, TypeError or KeyError if it makes no sense."""
        def ranges(axes: dict) -> dict[str, tuple[float, float]]:
            return {str(unit): interval(value) for unit, value in axes.items()}

        # the ticks are not in the files of the first version
        def steps(entry: dict, key: str) -> dict[str, float]:
            return {str(unit): positive(value) for unit, value in entry.get(key, {}).items()}
        views = []
        for entry in state["views"]:
            views.append(View([str(name) for name in entry["signals"]]))
            views[-1].ranges = ranges(entry["axes"])
            views[-1].steps = steps(entry, "ticks")
        phase_ranges, phase_steps = ranges(state["phase"]), steps(state, "phase_ticks")
        step = None if state.get("ticks") is None else positive(state["ticks"])
        lanes = [str(name) for name in state["lanes"]]
        span = None if state["span"] is None else interval(state["span"])
        self.views, self.lanes, self._span = views, lanes, span
        self.phase_view.ranges, self.phase_view.steps, self.step = phase_ranges, phase_steps, step
        self.separate, self.frequency = bool(state["separate"]), bool(state["frequency"])
        self._units = {name: guessed_unit(name) for view in views for name in view}

    def clear_ranges(self) -> None:
        for view in (*self.views, self.phase_view):
            view.ranges.clear()

    def clear_steps(self) -> None:
        self.step = None
        for view in (*self.views, self.phase_view):
            view.steps.clear()

    def view(self, index: int) -> View:
        return self.phase_view if index < 0 else self.views[index]

    def set_range(self, index: int, unit: str, low: float | None = None,
                  high: float | None = None) -> None:
        """The axis of a view in volts, amperes, dB or degrees; without values: automatic."""
        ranges = self.view(index).ranges
        if low is None or high is None:
            ranges.pop(unit, None)
        else:
            if self.scale == "log" and unit != "°":
                low, high = math.log10(low), math.log10(high)
            ranges[unit] = low, high
        self.view_changed.emit()
        self.update()

    def set_step(self, index: int, unit: str, step: float | None) -> None:
        """The distance of the ticks of an axis, as it is drawn; None: automatic. The time or
        frequency axis is -1 and ""."""
        if index < 0 and not unit:
            self.step = step
        elif step is None:
            self.view(index).steps.pop(unit, None)
        else:
            self.view(index).steps[unit] = step
        self.view_changed.emit()
        self.update()

    def split_views(self, on: bool) -> None:
        """A view for every signal, or one for all voltages and one for all currents."""
        shown = {t.signal.name for t in self.traces}
        names = [name for view in self.views for name in view if name in shown]
        self.views = [View([name]) for name in names] if on else []
        self.separate = on
        self._arrange()
        self.view_changed.emit()
        self.update()

    def drop_place(self, pos: QPointF, logic: bool) -> tuple | None:
        """Where a signal goes that is dropped at pos: ("into", view), ("new", index of the
        new view) or ("lane", name of the logic signal below it, None at the end)."""
        panes, lanes = self.layout_panes()
        if logic:
            below = next((t.signal.name for rect, t in lanes if pos.y() < rect.center().y()), None)
            return "lane", below
        for pane in panes:
            if pane.view < 0 or pane.second or pos.y() > pane.rect.bottom() + GAP / 2:
                continue
            edge = min(pane.rect.height() / 4, 40)
            if pos.y() < pane.rect.top() + edge:
                return "new", pane.view
            if pos.y() > pane.rect.bottom() - edge:
                return "new", pane.view + 1
            return "into", pane.view
        return "new", len(self.views)

    def move(self, name: str, place: tuple) -> None:
        """Put a signal into another place. It does not have to be on the screen yet."""
        what, where = place
        if what == "lane":
            if where != name:
                self.lanes = [n for n in self.lanes if n != name]
                at = self.lanes.index(where) if where in self.lanes else len(self.lanes)
                self.lanes.insert(at, name)
        else:
            before = [list(view) for view in self.views]
            if what == "into" and name in before[where]:
                return
            if what == "into" and not self._fits(name, where):
                what, where = "new", where + 1
            for view in self.views:
                if name in view:
                    view.remove(name)
            if what == "into":
                self.views[where].append(name)
                # the newcomer may be outside
                self.views[where].ranges.pop(self._units.get(name), None)
                self.views[where].steps.pop(self._units.get(name), None)
            else:
                self.views.insert(where, View([name]))
            self.views = [view for view in self.views if view]
        self.view_changed.emit()
        self.update()

    def rename(self, before: str, after: str) -> None:
        """A signal has another name now, and keeps its place."""
        for names in (*self.views, self.lanes):
            if before in names:
                names[names.index(before)] = after
        if before in self._units:
            self._units[after] = self._units.pop(before)

    def _fits(self, name: str, view: int) -> bool:
        """A view has an axis on the left and one on the right, so two units at most."""
        shown = {t.signal.name for t in self.traces} - {name}
        units = {self._units.get(n) for n in self.views[view] if n in shown}
        return len(units | {self._units.get(name, guessed_unit(name))}) <= 2

    def set_axes(self, log_x: bool | None = None, scale: str | None = None,
                 part: str | None = None, phase: bool | None = None) -> None:
        if log_x is not None and log_x != self.log_x:
            self.log_x = log_x
            self.t0, self.t1 = self.first, self.tstop
        if scale is not None and scale != self.scale:
            self.scale = scale
            for view in self.views:             # volts are not dB
                view.steps.clear()
        self.part = part or self.part
        self.phase = self.phase if phase is None else phase
        self.clear_ranges()
        self._prepare()
        self.view_changed.emit()
        self.update()

    def _prepare(self) -> None:
        """The values as they are drawn, and the phases."""
        self._drawn = {}
        for trace in self.traces:
            signal = trace.signal
            if signal.kind != "logic":
                angle = phase(signal.y) if np.iscomplexobj(signal.y) and self.phase \
                    and self.part == "magnitude" else None
                self._drawn[signal.name] = scaled(self.shown_part(signal.y), self.scale), angle

    def shown_part(self, y):
        if not np.iscomplexobj(y):
            return y
        return np.abs(y) if self.part == "magnitude" else \
            y.real if self.part == "real" else y.imag

    @property
    def first(self) -> float:
        """The start of the axis: a logarithmic one cannot begin at zero."""
        if not self.log_x or self.tstart > 0:
            return self.tstart
        starts = [float(s.t[i]) for s in (trace.signal for trace in self.traces)
                  if (i := int(np.searchsorted(s.t, 0, side="right"))) < len(s.t)]
        return max(min(starts, default=0), self.tstop * 1e-6)

    @property
    def has_data(self) -> bool:
        return self.tstop > self.tstart

    # -- view ---------------------------------------------------------------
    def fit(self) -> None:
        self.clear_ranges()
        self.set_time(self.first, self.tstop)

    def set_time(self, t0: float, t1: float) -> None:
        """Set the visible time, kept within the simulated time."""
        if not self.has_data:
            return
        first, last = self._place(self.first), self._place(self.tstop)
        t0, t1 = self._place(max(t0, self.first)) if self.log_x else t0, self._place(t1)
        whole = last - first
        span = min(max(t1 - t0, whole * 1e-9), whole)
        t0 = min(max(t0, first), last - span)
        self.t0, self.t1 = self._value(t0), self._value(t0 + span)
        self.view_changed.emit()
        self.update()

    def zoom(self, factor: float, at: float | None = None) -> None:
        """Show factor times the time, keeping the time ``at`` in its place."""
        t0, t1 = self._place(self.t0), self._place(self.t1)
        at = (t0 + t1) / 2 if at is None else self._place(at)
        self.set_time(self._value(at - (at - t0) * factor), self._value(at + (t1 - at) * factor))

    def _shift(self, parts: float, t0: float, t1: float) -> None:
        """Show what is ``parts`` of the width to the right of t0 to t1."""
        a, b = self._place(t0), self._place(t1)
        first, last = self._place(self.first), self._place(self.tstop)
        by = min(max(parts * (b - a), first - a), last - b)
        self.set_time(self._value(a + by), self._value(b + by))

    def set_cursors(self, on: bool) -> None:
        if on and self.cursors is None and self.has_data:
            a, b = self._place(self.t0), self._place(self.t1)
            self.cursors = [self._value(a + (b - a) / 3), self._value(a + 2 * (b - a) / 3)]
        elif not on:
            self.cursors = None
        self.view_changed.emit()
        self.update()

    def measured_range(self) -> tuple[float, float]:
        """Between the cursors, or the visible time."""
        if self.cursors is not None:
            return min(self.cursors), max(self.cursors)
        return self.t0, self.t1

    # -- layout -------------------------------------------------------------
    def _shown_views(self) -> list[tuple[int, dict[str, list[Trace]]]]:
        """(index, traces by unit) of the views with something to show. The unit of the left
        axis comes first."""
        traces = {t.signal.name: t for t in self.traces if t.signal.kind != "logic"}
        found = []
        for i, view in enumerate(self.views):
            units: dict[str, list[Trace]] = {}
            for name in view:
                if name in traces:
                    units.setdefault(traces[name].signal.unit, []).append(traces[name])
            if units:
                found.append((i, dict(sorted(units.items(), key=lambda u: u[0] != "V"))))
        return found

    def plot_rect(self) -> QRectF:
        two = any(len(units) > 1 for _, units in self._shown_views())
        right = MARGIN if two else 16
        return QRectF(MARGIN, 10, max(50, self.width() - MARGIN - right),
                      max(50, self.height() - 38))

    def layout_panes(self) -> tuple[list[_Pane], list[tuple[QRectF, Trace]]]:
        area = self.plot_rect()
        logic = sorted((t for t in self.traces if t.signal.kind == "logic"),
                       key=lambda t: self.lanes.index(t.signal.name))
        analog = self._shown_views()
        lane = LANE
        if logic:
            most = area.height() * (0.6 if analog else 1.0)
            lane = min(LANE if analog else 48, most / len(logic))
        rest = area.height() - lane * len(logic) - (GAP if logic and analog else 0)
        panes, top = [], area.top()
        turned = [t for t in self.traces if self._drawn.get(t.signal.name, (0, None))[1] is not None]
        if turned:
            analog.append((-1, {"°": turned}))
        # voltages get twice the height of the currents, until there are more views
        many = sum(view >= 0 for view, _ in analog) > 2
        shares = [2.0 if "V" in units or many and view >= 0 else 1.0 for view, units in analog]
        rest -= GAP * max(0, len(analog) - 1)
        for (view, units), share in zip(analog, shares):
            height = rest * share / sum(shares)
            for second, (unit, group) in enumerate(units.items()):
                low, high = self.view(view).ranges.get(unit) or self._full_range(group, unit)
                panes.append(_Pane(unit, QRectF(area.left(), top, area.width(), height),
                                   group, low, high, "linear" if unit == "°" else self.scale,
                                   view, bool(second)))
            top += height + GAP
        lanes = [(QRectF(area.left(), top + i * lane, area.width(), lane), trace)
                 for i, trace in enumerate(logic)]
        return panes, lanes

    def tags(self, panes: list[_Pane],
             lanes: list[tuple[QRectF, Trace]]) -> list[tuple[QRectF, Trace, str]]:
        """The names on the screen: place, signal and text. They can be dragged."""
        fm = QFontMetrics(self.font_label)
        found = []
        x, row, last, before = 0.0, 0, None, None
        for pane in panes:
            if pane.view < 0:
                continue
            if pane.view != last:
                x, row, last = pane.rect.left() + 8, 0, pane.view
                before = None
            for trace in pane.traces:
                signal = trace.signal
                # behind V(out) R=1k, the next one is only R=2k
                text = signal.run if signal.run and signal.base == before else signal.name
                before = signal.base
                text += " ▸" if pane.second else ""
                w = fm.horizontalAdvance(text) + 12
                if x + w > pane.rect.right() - 4 and x > pane.rect.left() + 8:
                    x, row = pane.rect.left() + 8, row + 1
                if row and 5 + (row + 1) * 20 > pane.rect.height() / 2:
                    break                       # the others are in the list
                found.append((QRectF(x, pane.rect.top() + 5 + 20 * row, w, 17), trace, text))
                x += w + 6
        for rect, trace in lanes:
            found.append((QRectF(4, rect.top(), rect.left() - 10, rect.height()), trace,
                          fm.elidedText(trace.signal.name, Qt.ElideLeft, int(rect.left()) - 10)))
        return found

    def _tag_at(self, pos: QPointF) -> Trace | None:
        if not self.has_data:
            return None
        return next((trace for rect, trace, _ in self.tags(*self.layout_panes())
                     if rect.contains(pos)), None)

    def _trace_at(self, pos: QPointF) -> Trace | None:
        """The signal whose name or line is at this place."""
        if not self.has_data or (tag := self._tag_at(pos)) is not None:
            return tag if self.has_data else None
        panes, lanes = self.layout_panes()
        for rect, trace in lanes:
            if rect.contains(pos):
                return trace
        found, nearest = None, 6.0
        for pane in panes:
            if not pane.rect.contains(pos):
                continue
            for trace in pane.traces:
                t, v = self._visible(trace.signal, self._values(trace, pane.unit))
                x, y = self.x(t), pane.y(v)
                # its lowest and highest place around the mouse, which suits steep edges
                edges = np.array([pos.x() - 3, pos.x() + 3])
                near = np.r_[np.interp(edges, x, y, np.nan, np.nan),
                             y[(x > edges[0]) & (x < edges[1])]]
                near = near[np.isfinite(near)]
                if len(near):
                    away = max(near.min() - pos.y(), pos.y() - near.max(), 0.0)
                    if away < nearest:
                        found, nearest = trace, away
        return found

    # -- deleting ----------------------------------------------------------
    def delete(self) -> None:
        """Del: the selected signals go. If none is selected, the mouse chooses what goes."""
        if self.selected and not self.deleting:
            for name in sorted(self.selected):
                self.hide_requested.emit(name)
            self.selected.clear()
        else:
            self.set_deleting(not self.deleting)
        self.update()

    def set_deleting(self, on: bool) -> None:
        self.deleting = on
        if on:
            self.setCursor(delete_cursor())
        else:
            self.unsetCursor()
        self.said.emit("Click a signal to remove it, an empty place to remove the view or the plot. "
                       "Esc or a right-click ends it" if on else "")
        self.update()

    def _victim(self, pos: QPointF) -> tuple[str, object] | None:
        """What a click would delete: ("signal", trace), ("view", index) or ("plot", None)."""
        trace = self._trace_at(pos)
        if trace is not None:
            return "signal", trace
        panes = self.layout_panes()[0] if self.has_data and self.traces else []
        views = {pane.view for pane in panes if pane.view >= 0}
        at = next((pane.view for pane in panes if pane.rect.contains(pos)), None)
        return ("view", at) if len(views) > 1 and at in views else ("plot", None)

    def _delete_at(self, pos: QPointF) -> None:
        what, which = self._victim(pos)
        if what == "signal":
            self.hide_requested.emit(which.signal.name)
        elif what == "view":
            shown = {trace.signal.name for trace in self.traces}
            for name in [name for name in self.views[which] if name in shown]:
                self.hide_requested.emit(name)
        else:
            self.set_deleting(False)
            self.close_requested.emit()

    def _paint_victim(self, p: QPainter, panes: list[_Pane],
                      lanes: list[tuple[QRectF, Trace]]) -> None:
        if not self.deleting or self._hover is None:
            return
        what, which = self._victim(self._hover)
        red = QColor(RED)
        p.setPen(QPen(red, 2))
        p.setBrush(QColor(255, 77, 77, 28))
        if what == "signal":
            for rect, trace, _ in self.tags(panes, lanes):
                if trace is which:
                    p.drawRoundedRect(rect.adjusted(-1, -1, 1, 1), 3, 3)
            text = which.signal.name
        elif what == "view":
            p.drawRect(next(pane.rect for pane in panes if pane.view == which))
            text = "this view"
        else:
            p.drawRect(QRectF(self.rect()).adjusted(1, 1, -1, -1))
            text = "the plot"
        p.setFont(self.font_label)
        text = f"Remove {text}"
        w = QFontMetrics(self.font_label).horizontalAdvance(text) + 12
        x = self._hover.x() + 14
        self._paint_tag(p, QRectF(x if x + w < self.width() else x - w - 28,
                                  min(self._hover.y() + 12, self.height() - 19), w, 17), text, RED)

    def _values(self, trace: Trace, unit: str) -> np.ndarray:
        return self._drawn[trace.signal.name][unit == "°"]

    def _full_range(self, traces: list[Trace], unit: str) -> tuple[float, float]:
        values = [y[np.isfinite(y)] for y in (self._values(t, unit) for t in traces)]
        values = [y for y in values if len(y)]
        if not values:
            return -1.0, 1.0
        low = min(float(y.min()) for y in values)
        high = max(float(y.max()) for y in values)
        if self.scale != "linear" and unit != "°":
            low = max(low, high - self.decades * (20 if self.scale == "dB" else 1))
            if high - low < 1e-6:                   # a constant signal
                return low - 1, high + 1
        if unit == "°" and high - low < 1:
            return low - 45, high + 45
        margin = (high - low) * 0.06
        if margin < 1e-6 * max(abs(low), abs(high)) or margin == 0:
            margin = 0.5 * abs(high) or 1e-3        # a constant signal
        return low - margin, high + margin

    def _place(self, t):
        """A time or frequency on the axis, and back."""
        if not self.log_x:
            return t
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.log10(t)

    def _value(self, place: float) -> float:
        return float(10.0 ** place) if self.log_x else place

    def x(self, t):
        area = self.plot_rect()
        t0, t1 = self._place(self.t0), self._place(self.t1)
        return area.left() + (self._place(t) - t0) / (t1 - t0) * area.width()

    def time(self, x: float) -> float:
        area = self.plot_rect()
        t0, t1 = self._place(self.t0), self._place(self.t1)
        return self._value(t0 + (x - area.left()) / area.width() * (t1 - t0))

    # -- painting -----------------------------------------------------------
    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#08090b"))
        if not self.has_data or not self.traces:
            p.setPen(QColor("#8a929d"))
            p.setFont(QFont("Segoe UI", 11))
            text = self.hint if not self.has_data else "Tick a signal in the list to show it"
            p.drawText(QRectF(self.rect()), Qt.AlignCenter, text)
            self._paint_victim(p, [], [])
            return
        panes, lanes = self.layout_panes()
        labels, lines = self._time_ticks()
        times = np.array([v for v, _ in labels] + lines)
        for pane in panes:
            self._paint_axis(p, pane, times)
            p.save()
            p.setClipRect(pane.rect.adjusted(1, 1, -1, -1))
            for trace in pane.traces:
                self._paint_analog(p, pane, trace)
            p.restore()
        for rect, trace in lanes:
            self._paint_logic(p, rect, trace, times)
        self._paint_names(p, panes, lanes)
        self._paint_time_axis(p, labels)
        self._paint_cursors(p)
        self._paint_selection(p)
        self._paint_hover(p, panes, lanes)
        self._paint_drop(p, panes, lanes)
        self._paint_victim(p, panes, lanes)

    def _paint_axis(self, p: QPainter, pane: _Pane, times: np.ndarray) -> None:
        g = pane.rect
        if not pane.second:
            p.setPen(QPen(QColor("#4a5360")))
            p.setBrush(QColor("#0b0d10"))
            p.drawRect(g)
        values, lines = self._pane_ticks(pane)
        p.setFont(self.font_small)
        if pane.second:                         # the lines belong to the left axis
            p.setPen(QColor("#aab2bd"))
            for v, text in values:
                y = pane.y(v)
                p.drawLine(QPointF(g.right() - 4, y), QPointF(g.right(), y))
                p.drawText(QRectF(g.right() + 6, y - 8, MARGIN - 8, 16),
                           Qt.AlignLeft | Qt.AlignVCenter, text)
            return
        p.setPen(QPen(QColor("#1c2129"), 1, Qt.DotLine))
        for v in lines:
            y = pane.y(v)
            p.drawLine(QPointF(g.left() + 1, y), QPointF(g.right() - 1, y))
        for v, text in values:
            y = pane.y(v)
            zero = v == 0 and pane.scale == "linear"
            p.setPen(QPen(QColor("#3a424e") if zero else QColor("#262c35"), 1,
                          Qt.SolidLine if zero else Qt.DotLine))
            p.drawLine(QPointF(g.left() + 1, y), QPointF(g.right() - 1, y))
            p.setPen(QColor("#aab2bd"))
            p.drawText(QRectF(0, y - 8, g.left() - 6, 16), Qt.AlignRight | Qt.AlignVCenter, text)
        self._paint_time_grid(p, g, times)

    def _pane_ticks(self, pane: _Pane) -> tuple[list[tuple[float, str]], list[float]]:
        """([(value, label)], values with only a line), as they are drawn"""
        height = pane.rect.height()
        count = max(3 if height > 56 else 2, int(height / 34))
        if pane.scale == "log":
            labels, lines = log_ticks(10 ** pane.low, 10 ** pane.high, count)
            return [(math.log10(v), si(v, pane.unit, 4)) for v in labels if v > 0], \
                [math.log10(v) for v in lines]
        step = self.view(pane.view).steps.get(pane.unit)
        chosen = user_ticks(pane.low, pane.high, step, int(height / 16)) if step else None
        plain = pane.scale == "dB" or pane.unit == "°"
        if chosen:
            values, lines = chosen
        elif plain:
            values, lines = self._round_ticks(pane, count), []
        else:
            found, step = ticks(pane.low, pane.high, count)
            values, lines = list(found), []
        if plain:
            unit = "°" if pane.unit == "°" else " dB"
            return [(v, f"{v:.6g}{unit}") for v in values], lines
        label = axis_formatter(max(map(abs, values), default=0), step, pane.unit)
        return [(v, label(v)) for v in values], lines

    def _time_ticks(self) -> tuple[list[tuple[float, str]], list[float]]:
        width = self.plot_rect().width()
        count = max(2, int(width / 95))
        unit = self.axis_unit
        if self.log_x:
            labels, lines = log_ticks(self.t0, self.t1, count)
            return [(t, si(t, unit, 4)) for t in labels], lines
        largest = max(abs(self.t0), abs(self.t1))
        if self.step:
            label = self._axis_label(largest, self.step)
            size = QFontMetrics(self.font_small).horizontalAdvance(label(largest)) + 14
            chosen = user_ticks(self.t0, self.t1, self.step, int(width / size))
            if chosen:
                return [(t, label(t)) for t in chosen[0]], chosen[1]
        times, step = ticks(self.t0, self.t1, count)
        label = self._axis_label(largest, step)
        return [(float(t), label(t)) for t in times], []

    def _axis_label(self, largest: float, step: float):
        if self.temperature:                    # without a prefix
            return lambda t: f"{round(t / step) * step + 0.0:.6g} °C"
        return axis_formatter(largest, step, self.axis_unit)

    @staticmethod
    def _round_ticks(pane: _Pane, count: int) -> list[float]:
        """Steps that suit dB and degrees: 20 dB, 45° ..."""
        span = pane.high - pane.low
        steps = (15, 30, 45, 90, 180, 360) if pane.unit == "°" else (10, 20, 40, 60, 100)
        step = next((s for s in steps if span / s <= count + 1), None)
        if step is None or span / step < 1:
            return [float(v) for v in ticks(pane.low, pane.high, count)[0]]
        return [float(n * step) for n in range(math.ceil(pane.low / step),
                                               math.floor(pane.high / step) + 1)]

    def _paint_time_grid(self, p: QPainter, g: QRectF, times: np.ndarray) -> None:
        p.setPen(QPen(QColor("#262c35"), 1, Qt.DotLine))
        for t in times:
            x = self.x(t)
            if g.left() + 1 < x < g.right() - 1:
                p.drawLine(QPointF(x, g.top() + 1), QPointF(x, g.bottom() - 1))

    def _visible(self, signal: Signal, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """The points of a signal in view, and one more on each side."""
        a = max(0, int(np.searchsorted(signal.t, self.t0)) - 1)
        b = int(np.searchsorted(signal.t, self.t1, side="right")) + 1
        t, y = signal.t[a:b], y[a:b]
        if self.log_x and len(t) > 1 and t[0] <= 0:     # has no place on the axis
            y = np.r_[np.interp(self.t0, t[:2], y[:2]), y[1:]]
            t = np.r_[self.t0, t[1:]]
        return t, y

    def _paint_analog(self, p: QPainter, pane: _Pane, trace: Trace) -> None:
        t, v = self._visible(trace.signal, self._values(trace, pane.unit))
        x = np.clip(self.x(t), -LIMIT, LIMIT)
        y = np.clip(pane.y(v), -LIMIT, LIMIT)
        points = len(x)
        x, y = envelope(x, y, int(pane.rect.width()))
        # Smooth lines are slow where the line is dense, and not visible there.
        p.setRenderHint(QPainter.Antialiasing, len(x) == points)
        p.setPen(QPen(QColor(trace.color), 2.5 if trace.signal.name in self.selected else 1.0))
        for a, b in runs(np.isfinite(y)):
            p.drawPolyline(fast_polygon(x[a:b], y[a:b]))
        if self.temperature:                    # what was simulated; between them it is a guess
            p.setBrush(QColor(trace.color))
            for at in np.flatnonzero(np.isfinite(y)):
                p.drawEllipse(QPointF(x[at], y[at]), 2.5, 2.5)
            p.setBrush(Qt.NoBrush)
        p.setRenderHint(QPainter.Antialiasing, False)

    def _paint_names(self, p: QPainter, panes: list[_Pane],
                     lanes: list[tuple[QRectF, Trace]]) -> None:
        p.setFont(self.font_label)
        for pane in panes:
            if pane.view < 0:
                p.setPen(QColor("#aab2bd"))
                p.drawText(QRectF(pane.rect.left() + 8, pane.rect.top() + 5, 80, 17),
                           Qt.AlignLeft | Qt.AlignVCenter, "Phase")
        for rect, trace, text in self.tags(panes, lanes):
            chosen = trace.signal.name in self.selected
            if trace.signal.kind == "logic" and not chosen:
                p.setPen(QColor(trace.color))
                p.drawText(rect, Qt.AlignRight | Qt.AlignVCenter, text)
            else:
                self._paint_tag(p, rect, text, trace.color, chosen)

    @staticmethod
    def _paint_tag(p: QPainter, rect: QRectF, text: str, color: str, filled: bool = False) -> None:
        p.setPen(QPen(QColor(color)))
        p.setBrush(QColor(color) if filled else QColor(20, 23, 28, 215))
        p.drawRoundedRect(rect, 3, 3)
        if filled:
            p.setPen(QColor("#08090b"))
        p.drawText(rect, Qt.AlignCenter, text)

    def _paint_drop(self, p: QPainter, panes: list[_Pane],
                    lanes: list[tuple[QRectF, Trace]]) -> None:
        """Where the dragged signal would go, and its name at the mouse."""
        if self._place_shown is not None:
            what, where = self._place_shown
            area = self.plot_rect()
            blue = QColor("#1cc6fb")
            rects = {pane.view: pane.rect for pane in panes if pane.view >= 0}
            if what == "into":
                p.setPen(QPen(blue, 2))
                p.setBrush(QColor(28, 198, 251, 35))
                p.drawRect(rects[where])
            else:
                if what == "lane":
                    y = next((r.top() for r, t in lanes if t.signal.name == where),
                             lanes[-1][0].bottom() if lanes else area.bottom())
                else:
                    after = [r.top() - GAP / 2 for view, r in rects.items() if view >= where]
                    y = min(after) if after else max(
                        (r.bottom() + GAP / 2 for r in rects.values()), default=area.top())
                p.fillRect(QRectF(area.left(), y - 2, area.width(), 4), blue)
        if self._drag is not None and self._drag[0] == "signal" and self._drag[3] and self._hover:
            trace = self._drag[1]
            p.setFont(self.font_label)
            w = QFontMetrics(self.font_label).horizontalAdvance(trace.signal.name) + 12
            rect = QRectF(self._hover.x() + 10, self._hover.y() + 6, w, 17)
            self._paint_tag(p, rect, trace.signal.name, trace.color)

    def _paint_logic(self, p: QPainter, rect: QRectF, trace: Trace, times: np.ndarray) -> None:
        p.setPen(QPen(QColor("#2b323c")))
        p.setBrush(QColor("#0b0d10"))
        p.drawRect(rect)
        self._paint_time_grid(p, rect, times)
        color = QColor(trace.color)
        p.setFont(self.font_label)
        t, v = trace.signal.t, trace.signal.y
        a = max(0, int(np.searchsorted(t, self.t0, side="right")) - 1)
        b = int(np.searchsorted(t, self.t1))
        t, v = t[a:b], v[a:b]
        if not len(t):
            return
        pad = min(6.0, rect.height() * 0.2)
        high, low = rect.top() + pad, rect.bottom() - pad
        x = np.clip(self.x(np.r_[t, min(self.t1, self.tstop)]), rect.left(), rect.right())
        p.save()
        p.setClipRect(rect.adjusted(1, 1, -1, -1))
        for k in np.flatnonzero(np.isnan(v)):       # unknown level
            r = QRectF(x[k], high, max(1.0, x[k + 1] - x[k]), low - high)
            p.fillRect(r, QColor(255, 77, 77, 70))
            p.setPen(QColor(UNKNOWN))
            p.drawRect(r)
            if r.width() > 14:
                p.drawText(r, Qt.AlignCenter, "U")
        fill = QColor(color)
        fill.setAlpha(45)
        level = np.where(np.isnan(v), (high + low) / 2, np.where(v > 0.5, high, low))
        px, py = np.repeat(x, 2)[1:-1], np.repeat(level, 2)
        px, py = envelope(px, py, int(rect.width()))
        if len(v) <= 2 * rect.width():
            for k in np.flatnonzero(v == 1):
                p.fillRect(QRectF(x[k], high, x[k + 1] - x[k], low - high), fill)
        p.setPen(QPen(color, 2.5 if trace.signal.name in self.selected else 1.0))
        p.drawPolyline(fast_polygon(px, py))
        p.restore()

    def _paint_time_axis(self, p: QPainter, labels: list[tuple[float, str]]) -> None:
        area = self.plot_rect()
        p.setFont(self.font_small)
        p.setPen(QColor("#aab2bd"))
        for t, text in labels:
            x = min(max(self.x(t), area.left() + 20), area.right() - 24)
            p.drawText(QRectF(x - 60, area.bottom() + 4, 120, 16), Qt.AlignCenter, text)

    def _paint_cursors(self, p: QPainter) -> None:
        if self.cursors is None:
            return
        area = self.plot_rect()
        p.setFont(self.font_label)
        white = QColor("#f2f4f7")
        for i, t in enumerate(self.cursors):
            x = self.x(t)
            inside = area.left() <= x <= area.right()
            text = f"{'f' if self.frequency else 'T'}{i + 1}"
            if inside:
                p.setPen(QPen(white, 1, Qt.DashLine if i == 0 else Qt.DashDotLine))
                p.drawLine(QPointF(x, area.top()), QPointF(x, area.bottom()))
            else:                           # off screen: the label shows the direction
                text = f"◀ {text}" if x < area.left() else f"{text} ▶"
            w = QFontMetrics(self.font_label).horizontalAdvance(text) + 10
            r = QRectF(min(max(x - w / 2, area.left()), area.right() - w),
                       area.top() + 26 + i * 18, w, 16)
            p.setPen(white)
            p.setBrush(QColor(20, 23, 28, 230))
            p.drawRoundedRect(r, 3, 3)
            p.drawText(r, Qt.AlignCenter, text)
        dt = self.cursors[1] - self.cursors[0]
        text = f"Δt = {si(dt, 's', 5)}"
        if dt:
            text += f"   1/Δt = {si(1 / abs(dt), 'Hz', 5)}"
        if self.frequency:
            text = f"Δf = {si(dt, 'Hz', 5)}"
        elif self.temperature:
            text = f"ΔT = {dt:.4g} K"
        w = QFontMetrics(self.font_label).horizontalAdvance(text) + 16
        r = QRectF(area.right() - w - 6, area.top() + 5, w, 18)
        p.setPen(QColor("#3b424d"))
        p.setBrush(QColor(20, 23, 28, 230))
        p.drawRoundedRect(r, 3, 3)
        p.setPen(white)
        p.drawText(r, Qt.AlignCenter, text)

    def _paint_selection(self, p: QPainter) -> None:
        if self._drag is None or self._drag[0] != "select" or self._hover is None:
            return
        area = self.plot_rect()
        a, b = sorted((self._drag[1], self._hover.x()))
        a, b = max(a, area.left()), min(b, area.right())
        p.fillRect(QRectF(a, area.top(), b - a, area.height()), QColor(84, 138, 194, 70))

    def _paint_hover(self, p: QPainter, panes: list[_Pane],
                     lanes: list[tuple[QRectF, Trace]]) -> None:
        area = self.plot_rect()
        if self._hover is None or self._drag is not None or self.deleting \
                or not area.contains(self._hover):
            return
        x = self._hover.x()
        t = self.time(x)
        p.setPen(QPen(QColor(220, 225, 232, 120), 1, Qt.DashLine))
        p.drawLine(QPointF(x, area.top()), QPointF(x, area.bottom()))
        step = (self.t1 - self.t0) / 1000
        lines = [("#e2e5e9", f"{t:.4g} °C" if self.temperature else
                  si(t, "Hz", 5) if self.frequency else si(t, "s", 5) if self.log_x
                  else axis_formatter(max(abs(t), step), 10 ** math.floor(math.log10(step)), "s")(t))]
        shown = [tr for pane in panes if pane.unit != "°" for tr in pane.traces]
        shown += [tr for _, tr in lanes]
        most = int((area.height() - 16) / (QFontMetrics(self.font_mono).height() + 1)) - 2
        hidden = 0
        if len(shown) > max(3, most):           # those next to the mouse
            def away(tr: Trace) -> float:
                pane = next((q for q in panes if q.unit != "°"
                             and any(other is tr for other in q.traces)), None)
                if pane is None:
                    return math.inf
                y = pane.y(float(np.interp(t, tr.signal.t, self._values(tr, pane.unit))))
                return abs(y - self._hover.y()) if math.isfinite(y) else math.inf
            near = sorted(shown, key=away)[:max(3, most)]
            hidden = len(shown) - len(near)
            names = {tr.signal.name for tr in near}
            shown = [tr for tr in shown if tr.signal.name in names]
        width = max(len(tr.signal.name) for tr in shown)
        for tr in shown:
            v = value_at(tr.signal, t)
            text = self.text(v, tr.signal.unit) if tr.signal.kind != "logic" else \
                "U" if math.isnan(v) else str(int(v))
            lines.append((tr.color, f"{tr.signal.name:<{width}}  {text}"))
        if hidden:
            lines.append(("#aab2bd", f"and {hidden} more"))
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setBrush(Qt.NoBrush)
        for pane in panes:
            for tr in pane.traces:
                value = float(np.interp(t, tr.signal.t, self._values(tr, pane.unit)))
                if not math.isfinite(value):
                    continue
                y = pane.y(value)
                if pane.rect.top() <= y <= pane.rect.bottom():
                    p.setPen(QPen(QColor(tr.color)))
                    p.drawEllipse(QPointF(x, y), 3.5, 3.5)
        p.setRenderHint(QPainter.Antialiasing, False)
        p.setFont(self.font_mono)
        fm = QFontMetrics(self.font_mono)
        w = max(fm.horizontalAdvance(text) for _, text in lines) + 14
        h = len(lines) * (fm.height() + 1) + 8
        bx = x + 12 if x + 12 + w < area.right() else x - 12 - w
        by = max(area.top() + 4, min(self._hover.y() - h / 2, area.bottom() - h - 4))
        p.setPen(QColor("#3b424d"))
        p.setBrush(QColor(20, 23, 28, 235))
        p.drawRoundedRect(QRectF(bx, by, w, h), 4, 4)
        for i, (color, text) in enumerate(lines):
            p.setPen(QColor(color))
            p.drawText(QRectF(bx + 7, by + 4 + i * (fm.height() + 1), w, fm.height()),
                       Qt.AlignLeft | Qt.AlignVCenter, text)

    def text(self, value: complex, unit: str) -> str:
        """A value for reading, complex ones in the way they are drawn."""
        if not isinstance(value, complex):
            return si(value, unit, 5)
        if self.part != "magnitude":
            return si(value.real if self.part == "real" else value.imag, unit, 5)
        size = abs(value)
        decibel = f"{20 * math.log10(size):.2f} dB" if size else "−∞ dB"
        angle = math.degrees(math.atan2(value.imag, value.real))
        return f"{si(size, unit, 4)}  {decibel}  {angle:.1f}°"

    # -- mouse --------------------------------------------------------------
    def _cursor_at(self, x: float) -> int | None:
        if self.cursors is None:
            return None
        area = self.plot_rect()
        distance = [abs(min(max(self.x(t), area.left()), area.right()) - x) for t in self.cursors]
        i = int(np.argmin(distance))
        return i if distance[i] <= 6 else None

    def mousePressEvent(self, e) -> None:
        if self.deleting:
            if e.button() == Qt.LeftButton:
                self._delete_at(e.localPos())
            else:
                self.set_deleting(False)
            return
        tag = self._tag_at(e.localPos())
        if tag is not None and e.button() == Qt.LeftButton:
            self._drag = ("signal", tag, e.localPos(), False)
            return
        if tag is not None and e.button() == Qt.RightButton:
            self._tag_menu(tag).exec_(e.globalPos())
            return
        if not self.has_data or not self.plot_rect().contains(e.localPos()):
            return
        x = e.localPos().x()
        if e.button() == Qt.RightButton or \
                (e.button() == Qt.LeftButton and e.modifiers() & Qt.ControlModifier):
            self._drag = ("select", x)
        elif e.button() in (Qt.LeftButton, Qt.MiddleButton):
            cursor = self._cursor_at(x) if e.button() == Qt.LeftButton else None
            self._drag = ("cursor", cursor) if cursor is not None else \
                ("pan", x, self.t0, self.t1, e.localPos(), e.button())

    def _tag_menu(self, trace: Trace) -> QMenu:
        menu = QMenu(self)
        name = trace.signal.name
        if trace.signal.kind != "logic":
            at = next(i for i, view in enumerate(self.views) if name in view)
            own = menu.addAction("Own View", lambda: self.move(name, ("new", at + 1)))
            own.setEnabled(len(self.views[at]) > 1)
        if trace.signal.kind == "math":
            menu.addAction("Change the Formula...", lambda: self.math_requested.emit(trace.signal.base))
        menu.addAction("Remove", lambda: self.hide_requested.emit(name))
        return menu

    def mouseMoveEvent(self, e) -> None:
        self._hover = e.localPos()
        x = self._hover.x()
        if self.deleting:
            self.update()
            return
        if self._drag is None:
            tag = self._tag_at(self._hover) is not None
            self.setCursor(Qt.OpenHandCursor if tag else Qt.SizeHorCursor
                           if self._cursor_at(x) is not None else Qt.ArrowCursor)
        elif self._drag[0] == "signal":
            _, trace, start, moving = self._drag
            if moving or (self._hover - start).manhattanLength() >= QApplication.startDragDistance():
                self._drag = ("signal", trace, start, True)
                self.setCursor(Qt.ClosedHandCursor)
                inside = QRectF(self.rect()).contains(self._hover)
                self._place_shown = self.drop_place(
                    self._hover, trace.signal.kind == "logic") if inside else None
        elif self._drag[0] == "pan":
            _, x0, t0, t1, *_ = self._drag
            self._shift((x0 - x) / self.plot_rect().width(), t0, t1)
        elif self._drag[0] == "cursor":
            self.cursors[self._drag[1]] = min(max(self.time(x), self.first), self.tstop)
            self.view_changed.emit()
        self.update()

    def mouseReleaseEvent(self, e) -> None:
        drag, self._drag = self._drag, None
        if drag is not None and drag[0] == "signal":
            place, self._place_shown = self._place_shown, None
            self.unsetCursor()
            if not drag[3]:
                self._select(drag[1], e.modifiers())
            elif place is not None:
                self.move(drag[1].signal.name, place)
        if drag is not None and drag[0] == "pan" and drag[5] == Qt.LeftButton and \
                (e.localPos() - drag[4]).manhattanLength() < 4:
            self._select(self._trace_at(e.localPos()), e.modifiers())
        if drag is not None and drag[0] == "select" and abs(e.localPos().x() - drag[1]) > 4:
            a, b = sorted((self.time(drag[1]), self.time(e.localPos().x())))
            self.set_time(max(a, self.t0), min(b, self.t1))
        self.update()

    def _select(self, trace: Trace | None, keys) -> None:
        """A click: this signal, or none. With Ctrl: also this one, or no longer."""
        if trace is None:
            self.selected.clear()
        elif keys & Qt.ControlModifier:
            self.selected ^= {trace.signal.name}
        else:
            self.selected = {trace.signal.name}
        if trace is not None:
            self.picked.emit(trace.signal.name)

    def mouseDoubleClickEvent(self, e) -> None:
        if e.button() != Qt.LeftButton or self.deleting:
            return
        axis = self.axis_at(e.localPos())
        self.fit() if axis is None else self.axis_requested.emit(*axis)

    # signals from the list
    def dragEnterEvent(self, e) -> None:
        if e.mimeData().hasFormat(SIGNAL) and self.has_data:
            e.acceptProposedAction()

    def dragMoveEvent(self, e) -> None:
        _, logic = dragged_signal(e.mimeData())
        self._place_shown = self.drop_place(QPointF(e.pos()), logic)
        e.acceptProposedAction()
        self.update()

    def dragLeaveEvent(self, _event) -> None:
        self._place_shown = None
        self.update()

    def dropEvent(self, e) -> None:
        name, logic = dragged_signal(e.mimeData())
        self._place_shown = None
        e.acceptProposedAction()
        self.dropped.emit(name, self.drop_place(QPointF(e.pos()), logic))
        self.update()

    def leaveEvent(self, _event) -> None:
        self._hover = None
        self.update()

    def wheelEvent(self, e) -> None:
        steps = e.angleDelta().y() / 120 or e.angleDelta().x() / 120
        if not steps or not self.has_data:
            return
        axis = self.axis_at(e.position())
        if e.modifiers() & Qt.ControlModifier or axis is not None and axis[1]:
            self._zoom_axis(e.position(), 0.8 ** steps)
        elif e.modifiers() & Qt.ShiftModifier:
            self._shift(-steps / 10, self.t0, self.t1)
        else:
            self.zoom(0.7 ** steps, self.time(e.position().x()))

    def axis_at(self, pos: QPointF) -> tuple[int, str] | None:
        """The axis whose numbers are at pos: (view, unit), or (-1, "") for the time."""
        area = self.plot_rect()
        if not self.has_data or area.contains(pos):
            return None
        if pos.y() > area.bottom():
            return -1, ""
        return next(((pane.view, pane.unit) for pane in self.layout_panes()[0]
                     if pane.rect.top() <= pos.y() <= pane.rect.bottom()
                     and pane.second == (pos.x() > area.right())), None)

    def _zoom_axis(self, pos: QPointF, factor: float) -> None:
        for pane in self.layout_panes()[0]:
            if pane.second and pos.x() < pane.rect.left() or \
                    not pane.second and pos.x() > pane.rect.right():
                continue                        # at the numbers of the other axis
            if pane.rect.top() <= pos.y() <= pane.rect.bottom():
                at = pane.value(pos.y())
                low, high = at - (at - pane.low) * factor, at + (pane.high - at) * factor
                if high - low > 1e-12 * max(1.0, abs(at)):
                    self.view(pane.view).ranges[pane.unit] = low, high
        self.view_changed.emit()
        self.update()

    def keyPressEvent(self, e) -> None:
        if e.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.delete()
        elif e.key() == Qt.Key_Escape:
            self.set_deleting(False)
            self.selected.clear()
            self._drag = self._place_shown = None
            self.update()
        else:
            super().keyPressEvent(e)
