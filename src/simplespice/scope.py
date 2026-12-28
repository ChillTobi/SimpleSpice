"""The screen for the simulated signals, in the style of SimpleLog's scope.

From top to bottom: one pane with its own axis for the voltages, one for the
currents, and one lane for every logic net. All share the time axis. The results
of an AC analysis and spectra have a frequency axis and a pane for the phase.
Both axes can be logarithmic.

Based on ScopeView in SimpleLog (SimpleLog.py, commit ef208a2), Copyright (C)
the SimpleLog authors, GPL-3.0. Changed for simulation results: panes instead
of volts per division, logic lanes, samples at irregular times, and frequencies.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from PyQt5.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PyQt5.QtWidgets import QSizePolicy, QWidget

from .simulate import Signal
from .theme import fast_polygon, runs
from .units import si, time_formatter

LANE = 30                       # height of a logic lane
GAP = 10                        # between the panes
UNKNOWN = "#ff4d4d"
LIMIT = 1e5                     # largest pixel coordinate given to Qt
DECADES = 10                    # shown at most below the largest value of a logarithmic axis
SCALES = ("linear", "log", "dB")
PARTS = ("magnitude", "real", "imaginary")


@dataclass
class Trace:
    signal: Signal
    color: str


@dataclass
class _Pane:
    unit: str
    rect: QRectF
    traces: list[Trace]
    low: float                      # as it is drawn: log10 of the value, or dB
    high: float
    scale: str = "linear"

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


class ScopeView(QWidget):
    view_changed = pyqtSignal()         # the visible time or the cursors

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(420, 260)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.traces: list[Trace] = []
        self.tstart, self.tstop = 0.0, 0.0      # times, or frequencies
        self.frequency = False
        self.log_x = False
        self.scale = "linear"                   # one of SCALES
        self.part = "magnitude"                 # one of PARTS, for complex values
        self.phase = True                       # with a pane for the phase
        self.decades = DECADES
        self._drawn: dict[str, tuple[np.ndarray, np.ndarray | None]] = {}
        self.t0, self.t1 = 0.0, 1.0
        self.ranges: dict[str, tuple[float, float]] = {}     # zoomed axes by unit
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
        if (tstart, tstop, frequency) != (self.tstart, self.tstop, self.frequency):
            self.tstart, self.tstop, self.frequency = tstart, tstop, frequency
            self.t0, self.t1 = self.first, tstop
            self.ranges.clear()
            if self.cursors is not None:
                self.cursors = None
                self.set_cursors(True)
        if self.log_x and not self.t0 > 0:
            self.t0 = self.first
        self._prepare()
        self.view_changed.emit()
        self.update()

    def set_axes(self, log_x: bool | None = None, scale: str | None = None,
                 part: str | None = None, phase: bool | None = None) -> None:
        if log_x is not None and log_x != self.log_x:
            self.log_x = log_x
            self.t0, self.t1 = self.first, self.tstop
        self.scale = scale or self.scale
        self.part = part or self.part
        self.phase = self.phase if phase is None else phase
        self.ranges.clear()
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
        self.ranges.clear()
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
    def plot_rect(self) -> QRectF:
        return QRectF(74, 10, max(50, self.width() - 90), max(50, self.height() - 38))

    def layout_panes(self) -> tuple[list[_Pane], list[tuple[QRectF, Trace]]]:
        area = self.plot_rect()
        logic = [t for t in self.traces if t.signal.kind == "logic"]
        analog = [(unit, group) for unit in ("V", "A")
                  if (group := [t for t in self.traces if t.signal.unit == unit])]
        lane = LANE
        if logic:
            most = area.height() * (0.6 if analog else 1.0)
            lane = min(LANE if analog else 48, most / len(logic))
        rest = area.height() - lane * len(logic) - (GAP if logic and analog else 0)
        panes, top = [], area.top()
        turned = [t for t in self.traces if self._drawn.get(t.signal.name, (0, None))[1] is not None]
        if turned:
            analog.append(("°", turned))
        # voltages get twice the height of the currents
        shares = {"V": 2.0, "A": 1.0, "°": 1.0}
        total = sum(shares[unit] for unit, _ in analog)
        rest -= GAP * max(0, len(analog) - 1)
        for unit, group in analog:
            height = rest * shares[unit] / total
            low, high = self.ranges.get(unit) or self._full_range(group, unit)
            panes.append(_Pane(unit, QRectF(area.left(), top, area.width(), height),
                               group, low, high, "linear" if unit == "°" else self.scale))
            top += height + GAP
        lanes = [(QRectF(area.left(), top + i * lane, area.width(), lane), trace)
                 for i, trace in enumerate(logic)]
        return panes, lanes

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
            return
        panes, lanes = self.layout_panes()
        count = max(2, int(self.plot_rect().width() / 95))
        if self.log_x:
            labels, lines = log_ticks(self.t0, self.t1, count)
            times, step = np.array([*labels, *lines]), 0.0
        else:
            times, step = ticks(self.t0, self.t1, count)
            labels = list(times)
        for pane in panes:
            self._paint_axis(p, pane, times)
            p.save()
            p.setClipRect(pane.rect.adjusted(1, 1, -1, -1))
            for trace in pane.traces:
                self._paint_analog(p, pane, trace)
            p.restore()
            self._paint_names(p, pane)
        for rect, trace in lanes:
            self._paint_logic(p, rect, trace, times)
        self._paint_time_axis(p, labels, step)
        self._paint_cursors(p)
        self._paint_selection(p)
        self._paint_hover(p, panes, lanes)

    def _paint_axis(self, p: QPainter, pane: _Pane, times: np.ndarray) -> None:
        g = pane.rect
        p.setPen(QPen(QColor("#4a5360")))
        p.setBrush(QColor("#0b0d10"))
        p.drawRect(g)
        count = max(2, int(g.height() / 34))
        lines = []
        if pane.scale == "log":
            labels, lines = log_ticks(10 ** pane.low, 10 ** pane.high, count)
            values = [(math.log10(v), si(v, pane.unit, 4)) for v in labels if v > 0]
        elif pane.scale == "dB" or pane.unit == "°":
            unit = "°" if pane.unit == "°" else " dB"
            values = [(v, f"{v:.4g}{unit}") for v in self._round_ticks(pane, count)]
        else:
            values = [(v, si(v, pane.unit, 4)) for v in ticks(pane.low, pane.high, count)[0]]
        p.setFont(self.font_small)
        p.setPen(QPen(QColor("#1c2129"), 1, Qt.DotLine))
        for v in lines:
            y = pane.y(math.log10(v))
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
        p.setPen(QPen(QColor(trace.color), 1.0))
        for a, b in runs(np.isfinite(y)):
            p.drawPolyline(fast_polygon(x[a:b], y[a:b]))
        p.setRenderHint(QPainter.Antialiasing, False)

    def _paint_names(self, p: QPainter, pane: _Pane) -> None:
        p.setFont(self.font_label)
        fm = QFontMetrics(self.font_label)
        x = pane.rect.left() + 8
        if pane.unit == "°":
            p.setPen(QColor("#aab2bd"))
            p.drawText(QRectF(x, pane.rect.top() + 5, 80, 17), Qt.AlignLeft | Qt.AlignVCenter,
                       "Phase")
            return
        for trace in pane.traces:
            w = fm.horizontalAdvance(trace.signal.name) + 12
            if x + w > pane.rect.right() - 4:
                break
            r = QRectF(x, pane.rect.top() + 5, w, 17)
            p.setPen(QPen(QColor(trace.color)))
            p.setBrush(QColor(20, 23, 28, 215))
            p.drawRoundedRect(r, 3, 3)
            p.drawText(r, Qt.AlignCenter, trace.signal.name)
            x += w + 6

    def _paint_logic(self, p: QPainter, rect: QRectF, trace: Trace, times: np.ndarray) -> None:
        p.setPen(QPen(QColor("#2b323c")))
        p.setBrush(QColor("#0b0d10"))
        p.drawRect(rect)
        self._paint_time_grid(p, rect, times)
        color = QColor(trace.color)
        p.setPen(color)
        p.setFont(self.font_label)
        name = QFontMetrics(self.font_label).elidedText(trace.signal.name, Qt.ElideLeft,
                                                        int(rect.left()) - 10)
        p.drawText(QRectF(4, rect.top(), rect.left() - 10, rect.height()),
                   Qt.AlignRight | Qt.AlignVCenter, name)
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
        p.setPen(QPen(color, 1.0))
        p.drawPolyline(fast_polygon(px, py))
        p.restore()

    def _paint_time_axis(self, p: QPainter, times: list[float], step: float) -> None:
        area = self.plot_rect()
        if self.log_x or self.frequency:
            def label(t: float) -> str:
                return si(t, "Hz" if self.frequency else "s", 4)
        else:
            label = time_formatter(max(abs(self.t0), abs(self.t1)), step)
        p.setFont(self.font_small)
        p.setPen(QColor("#aab2bd"))
        for t in times:
            x = min(max(self.x(t), area.left() + 20), area.right() - 24)
            p.drawText(QRectF(x - 60, area.bottom() + 4, 120, 16), Qt.AlignCenter, label(t))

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
        if self._hover is None or self._drag is not None or not area.contains(self._hover):
            return
        x = self._hover.x()
        t = self.time(x)
        p.setPen(QPen(QColor(220, 225, 232, 120), 1, Qt.DashLine))
        p.drawLine(QPointF(x, area.top()), QPointF(x, area.bottom()))
        step = (self.t1 - self.t0) / 1000
        lines = [("#e2e5e9", si(t, "Hz", 5) if self.frequency else si(t, "s", 5) if self.log_x
                  else time_formatter(max(abs(t), step), step)(t))]
        shown = [tr for pane in panes if pane.unit != "°" for tr in pane.traces]
        shown += [tr for _, tr in lanes]
        width = max(len(tr.signal.name) for tr in shown)
        for tr in shown:
            v = value_at(tr.signal, t)
            text = self.text(v, tr.signal.unit) if tr.signal.kind != "logic" else \
                "U" if math.isnan(v) else str(int(v))
            lines.append((tr.color, f"{tr.signal.name:<{width}}  {text}"))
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
        if not self.has_data or not self.plot_rect().contains(e.localPos()):
            return
        x = e.localPos().x()
        if e.button() == Qt.RightButton or \
                (e.button() == Qt.LeftButton and e.modifiers() & Qt.ControlModifier):
            self._drag = ("select", x)
        elif e.button() in (Qt.LeftButton, Qt.MiddleButton):
            cursor = self._cursor_at(x) if e.button() == Qt.LeftButton else None
            self._drag = ("cursor", cursor) if cursor is not None else ("pan", x, self.t0, self.t1)

    def mouseMoveEvent(self, e) -> None:
        self._hover = e.localPos()
        x = self._hover.x()
        if self._drag is None:
            self.setCursor(Qt.SizeHorCursor if self._cursor_at(x) is not None else Qt.ArrowCursor)
        elif self._drag[0] == "pan":
            _, x0, t0, t1 = self._drag
            self._shift((x0 - x) / self.plot_rect().width(), t0, t1)
        elif self._drag[0] == "cursor":
            self.cursors[self._drag[1]] = min(max(self.time(x), self.first), self.tstop)
            self.view_changed.emit()
        self.update()

    def mouseReleaseEvent(self, e) -> None:
        drag, self._drag = self._drag, None
        if drag is not None and drag[0] == "select" and abs(e.localPos().x() - drag[1]) > 4:
            a, b = sorted((self.time(drag[1]), self.time(e.localPos().x())))
            self.set_time(max(a, self.t0), min(b, self.t1))
        self.update()

    def mouseDoubleClickEvent(self, e) -> None:
        if e.button() == Qt.LeftButton:
            self.fit()

    def leaveEvent(self, _event) -> None:
        self._hover = None
        self.update()

    def wheelEvent(self, e) -> None:
        steps = e.angleDelta().y() / 120 or e.angleDelta().x() / 120
        if not steps or not self.has_data:
            return
        if e.modifiers() & Qt.ControlModifier:
            self._zoom_axis(e.position(), 0.8 ** steps)
        elif e.modifiers() & Qt.ShiftModifier:
            self._shift(-steps / 10, self.t0, self.t1)
        else:
            self.zoom(0.7 ** steps, self.time(e.position().x()))

    def _zoom_axis(self, pos: QPointF, factor: float) -> None:
        for pane in self.layout_panes()[0]:
            if pane.rect.top() <= pos.y() <= pane.rect.bottom():
                at = pane.value(pos.y())
                low, high = at - (at - pane.low) * factor, at + (pane.high - at) * factor
                if high - low > 1e-12 * max(1.0, abs(at)):
                    self.ranges[pane.unit] = low, high
                self.update()

    def keyPressEvent(self, e) -> None:
        if e.key() == Qt.Key_Escape:
            self._drag = None
            self.update()
        else:
            super().keyPressEvent(e)
