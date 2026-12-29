"""The Smith chart: an impedance from an AC analysis, as its reflection at a reference
impedance. Impedance = one voltage / one current of the circuit."""

from __future__ import annotations

import csv
import math
import re
from dataclasses import dataclass

import numpy as np
from PyQt5.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QSizePolicy, QWidget

from .logic import NetlistError, number
from .simulate import Result
from .theme import COLORS, fast_polygon, rainbow, runs
from .units import si

CIRCLES = (0.2, 0.5, 1.0, 2.0, 5.0)             # r and x of the lines, in units of Z0
FINE = (0.1, 0.3, 0.4, 0.6, 0.8, 1.5, 3.0, 4.0, 10.0)
GRIDS = ("Impedance", "Admittance", "Both")
HUGE = 1e12                                     # an open end, instead of infinity


@dataclass
class Curve:
    name: str                                   # "" or the run of a sweep: R=1k
    f: np.ndarray
    z: np.ndarray                               # in ohm
    color: str
    gamma: np.ndarray                           # the reflection


def reflection(z: np.ndarray, z0: float) -> np.ndarray:
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(np.abs(z) >= HUGE, 1.0, (z - z0) / (z + z0))


def impedance(gamma: complex, z0: float) -> complex:
    return z0 * (1 + gamma) / (1 - gamma) if abs(1 - gamma) > 1e-12 else complex(HUGE)


def swr(gamma: complex) -> float:
    size = abs(gamma)
    return (1 + size) / (1 - size) if size < 1 - 1e-12 else math.inf


def describe(f: float, z: complex, z0: float) -> list[str]:
    """What the chart says about one point."""
    gamma = complex(reflection(np.array([z]), z0)[0])
    part = ""
    if abs(z) >= HUGE:
        first = "Z = open"
    else:
        first = f"Z = {si(z.real, 'Ω', 4)} {'−' if z.imag < 0 else '+'} j {si(abs(z.imag), 'Ω', 4)}"
        if f > 0 and abs(z.imag) > 1e-6 * z0:   # as parts in series
            part = si(z.imag / (2 * math.pi * f), "H", 4) if z.imag > 0 else \
                si(-1 / (2 * math.pi * f * z.imag), "F", 4)
            part = f"{si(z.real, 'Ω', 4)} in series with {part}"
    size, ratio = abs(gamma), swr(gamma)
    loss = f"{-20 * math.log10(size):.4g} dB" if size > 1e-9 else "∞ dB"
    lines = [f"f = {si(f, 'Hz', 5)}", first, part,
             f"Γ = {size:.4f} ∠ {math.degrees(math.atan2(gamma.imag, gamma.real)):.1f}°",
             f"VSWR = {'∞' if math.isinf(ratio) else f'{ratio:.4g}'}   "
             f"return loss = {loss}"]
    return [line for line in lines if line]


def suggestion(netlist: str, z0: float) -> tuple[str, str] | None:
    """(voltage, current with its sign) at the first source with an AC value. If there is a
    resistor of z0 in series, it is the inside of a generator, and the voltage is behind it."""
    parts = [line.split() for line in netlist.splitlines()
             if line[:1].isalpha() and len(line.split()) > 3]
    for name, plus, minus, *rest in parts:
        if name[0] not in "VIvi" or not re.search(r"\bac\s+[^0\s]", " ".join(rest), re.I):
            continue
        if name[0] in "Ii":                     # it pushes its current out of the second node
            if plus == "0":
                return f"V({minus})", f"I({name})"
            if minus == "0":
                return f"V({plus})", f"-I({name})"
            continue
        if minus != "0":
            continue
        others = [p for p in parts if p[0] != name and plus in p[1:-1]]
        if len(others) == 1 and others[0][0][0] in "Rr":
            _, a, b, value, *_ = others[0]
            behind = b if a == plus else a
            try:
                inside = math.isclose(number(value), z0)
            except (ValueError, NetlistError):
                inside = False
            if inside and behind != "0":
                return f"V({behind})", f"-I({name})"
        return f"V({plus})", f"-I({name})"
    return None


def curves(result: Result, voltage: str, current: str, z0: float) -> list[Curve]:
    """One for every run. voltage and current without the run; the current may have a minus."""
    sign, base = (-1, current[1:]) if current.startswith("-") else (1, current)
    volts = {s.run: s for s in result.signals if s.base == voltage}
    amps = {s.run: s for s in result.signals if s.base == base}
    found = [run for run in volts if run in amps]
    out = []
    for at, run in enumerate(found):
        u, i = volts[run], sign * amps[run].y
        with np.errstate(divide="ignore", invalid="ignore"):
            z = np.where(np.abs(i) > np.abs(u.y) / HUGE, u.y / i, HUGE + 0j)
        out.append(Curve(run, u.t, z, rainbow(at, len(found)) if len(found) > 1 else COLORS[0],
                         reflection(z, z0)))
    return out


def write_csv(path: str, found: list[Curve]) -> None:
    header, columns = ["frequency (Hz)"], [c.f for c in found[:1]]
    for c in found:
        header += [f"{name} {c.name}".strip() for name in
                   ("R (ohm)", "X (ohm)", "reflection", "phase (deg)", "VSWR")]
        columns += [c.z.real, c.z.imag, np.abs(c.gamma), np.degrees(np.angle(c.gamma)),
                    [swr(g) for g in c.gamma]]
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows([f"{v:.10g}" for v in row] for row in zip(*columns))


class SmithChart(QWidget):
    """The picture. The cursors f1 and f2 belong to the page, which shares them with the curves
    over the frequency."""

    moved = pyqtSignal(int, float)              # a cursor was dragged: which, new frequency

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(300, 180)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.curves: list[Curve] = []
        self.cursors: list[float] | None = None
        self.z0, self.grid, self.limit = 50.0, GRIDS[0], 0.0        # limit: a circle of this VSWR
        self.title, self.hint = "", ""
        self.scale, self.middle = 1.0, QPointF(0, 0)                # zoom, and Γ in the middle
        self.chosen = ""                        # the run that f1 and f2 describe
        self._hover: QPointF | None = None
        self._drag: tuple | None = None
        self.font_small, self.font_label = QFont("Segoe UI", 8), QFont("Segoe UI", 8, QFont.Bold)
        self.font_mono = QFont("Consolas", 9)
        self.font_mono.setStyleHint(QFont.Monospace)

    # -- places -------------------------------------------------------------
    def radius(self) -> float:
        return max(20.0, min(self.width(), self.height()) / 2 - 22) * self.scale

    def point(self, gamma: complex) -> QPointF:
        r = self.radius()
        return QPointF(self.width() / 2 + (gamma.real - self.middle.x()) * r,
                       self.height() / 2 - (gamma.imag - self.middle.y()) * r)

    def gamma(self, pos: QPointF) -> complex:
        r = self.radius()
        return complex((pos.x() - self.width() / 2) / r + self.middle.x(),
                       (self.height() / 2 - pos.y()) / r + self.middle.y())

    def fit(self) -> None:
        self.scale, self.middle = 1.0, QPointF(0, 0)
        self.update()

    def zoom(self, factor: float, at: QPointF | None = None) -> None:
        """As in the other plots: 0.5 shows half as much."""
        at = QPointF(self.width() / 2, self.height() / 2) if at is None else at
        before = self.gamma(at)
        self.scale = min(max(self.scale / factor, 0.2), 200.0)
        after = self.gamma(at)
        self.middle += QPointF(before.real - after.real, before.imag - after.imag)
        self.update()

    def at(self, curve: Curve, f: float) -> complex | None:
        """The impedance of a curve at a frequency: between two points on the way of Γ."""
        if not len(curve.f) or not curve.f[0] <= f <= curve.f[-1]:
            return None
        g = complex(np.interp(f, curve.f, curve.gamma.real), np.interp(f, curve.f, curve.gamma.imag))
        return impedance(g, self.z0) if math.isfinite(abs(g)) else None

    def nearest(self, pos: QPointF, reach: float = 14.0) -> tuple[Curve, int] | None:
        best = None
        for curve in self.curves:
            r = self.radius()
            x = self.width() / 2 + (curve.gamma.real - self.middle.x()) * r - pos.x()
            y = self.height() / 2 - (curve.gamma.imag - self.middle.y()) * r - pos.y()
            away = np.where(np.isfinite(x + y), np.hypot(x, y), np.inf)
            if len(away) and away.min() < reach:
                reach, best = float(away.min()), (curve, int(away.argmin()))
        return best

    def _cursor_near(self, pos: QPointF) -> int | None:
        for i, f in enumerate(self.cursors or ()):
            for curve in self.curves:
                z = self.at(curve, f)
                if z is not None:
                    p = self.point(complex(reflection(np.array([z]), self.z0)[0])) - pos
                    if math.hypot(p.x(), p.y()) < 9:
                        return i
        return None

    # -- painting -----------------------------------------------------------
    def _circle(self, p: QPainter, centre: complex, radius: float) -> None:
        r = radius * self.radius()
        p.drawEllipse(self.point(centre), r, r)

    def _grid(self, p: QPainter, admittance: bool, color: QColor) -> None:
        side = -1 if admittance else 1          # the same lines, mirrored
        fine = self.scale > 1.8
        for value in CIRCLES + (FINE if fine else ()):
            p.setPen(QPen(color, 1, Qt.SolidLine if value in CIRCLES else Qt.DotLine))
            self._circle(p, complex(side * value / (1 + value), 0), 1 / (1 + value))
            for sign in (1, -1):
                self._circle(p, complex(side, sign / value), 1 / value)
        p.setPen(QPen(color, 1))
        p.drawLine(self.point(-1 + 0j), self.point(1 + 0j))

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#0b0d10"))
        p.setRenderHint(QPainter.Antialiasing, True)
        rim = QPainterPath()
        rim.addEllipse(self.point(0j), self.radius(), self.radius())
        p.save()
        p.setClipPath(rim)
        if self.grid != GRIDS[1]:
            self._grid(p, False, QColor("#3a4350"))
        if self.grid != GRIDS[0]:
            self._grid(p, True, QColor("#3b5a4a" if self.grid == GRIDS[2] else "#3a4350"))
        p.restore()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#7d8794"), 1.4))
        p.drawPath(rim)
        self._numbers(p)
        if self.limit > 1:
            p.setPen(QPen(QColor("#ff9f43"), 1.2, Qt.DashLine))
            size = (self.limit - 1) / (self.limit + 1)
            self._circle(p, 0j, size)
            p.setFont(self.font_small)
            p.drawText(self.point(complex(0, -size)) + QPointF(4, 12), f"VSWR {self.limit:g}")
        if not self.curves:
            p.setPen(QColor("#aab2bd"))
            p.drawText(self.rect().adjusted(20, 20, -20, -20), Qt.AlignCenter | Qt.TextWordWrap,
                       self.hint)
            return
        for curve in self.curves:
            self._curve(p, curve)
        self._names(p)
        self._cursors(p)
        self._readout(p)

    def _numbers(self, p: QPainter) -> None:
        """r along the middle and x along the rim, in ohm (or in S for admittances)."""
        p.setFont(self.font_small)
        p.setPen(QColor("#aab2bd"))
        fm = QFontMetrics(self.font_small)
        y = self.grid == GRIDS[1]
        side = -1 if y else 1

        def text(value: float) -> str:
            return si(value / self.z0, "S", 3) if y else f"{value * self.z0:.4g}"
        for value in CIRCLES:
            at = self.point(complex(side * (value - 1) / (value + 1), 0))
            p.drawText(at + QPointF(3, -3), text(value))
            for sign in (1, -1):
                label = f"{'−' if sign < 0 else '+'}j{text(value)}"
                # x = +value lies in the upper half of an impedance chart
                angle = 2 * math.atan2(1, value) * sign
                g = complex(math.cos(angle), math.sin(angle)) * side
                out = self.point(g * (1 + 11 / self.radius()))
                w = fm.horizontalAdvance(label)
                p.drawText(QRectF(out.x() - w / 2 + g.real * w / 2, out.y() - 8, w + 2, 16),
                           Qt.AlignCenter, label)

    def _curve(self, p: QPainter, curve: Curve) -> None:
        r = self.radius()
        x = np.clip(self.width() / 2 + (curve.gamma.real - self.middle.x()) * r, -1e5, 1e5)
        y = np.clip(self.height() / 2 - (curve.gamma.imag - self.middle.y()) * r, -1e5, 1e5)
        p.setPen(QPen(QColor(curve.color), 1.8))
        known = runs(np.isfinite(x) & np.isfinite(y))
        for a, b in known:
            p.drawPolyline(fast_polygon(x[a:b], y[a:b]))
        if known:                               # where it starts; it ends without a dot
            p.setBrush(QColor(curve.color))
            p.drawEllipse(QPointF(x[known[0][0]], y[known[0][0]]), 3, 3)
            p.setBrush(Qt.NoBrush)

    def _box(self, p: QPainter, x: float, y: float, lines: list[tuple[str, str]],
             right: bool = False) -> float:
        """Text on a dark ground; gives its lower edge."""
        p.setFont(self.font_mono)
        fm = QFontMetrics(self.font_mono)
        w = max(fm.horizontalAdvance(text) for _, text in lines) + 14
        h = len(lines) * (fm.height() + 1) + 8
        x = x - w if right else x
        p.setPen(QColor("#3b424d"))
        p.setBrush(QColor(20, 23, 28, 225))
        p.drawRoundedRect(QRectF(x, y, w, h), 4, 4)
        for i, (color, text) in enumerate(lines):
            p.setPen(QColor(color))
            p.drawText(QRectF(x + 7, y + 4 + i * (fm.height() + 1), w, fm.height()),
                       Qt.AlignLeft | Qt.AlignVCenter, text)
        p.setBrush(Qt.NoBrush)
        return y + h

    def _names(self, p: QPainter) -> None:
        lines = [("#e2e5e9", self.title), ("#aab2bd", f"Z0 = {si(self.z0, 'Ω', 4)}")]
        room = max(1, int((self.height() - 60) / (QFontMetrics(self.font_mono).height() + 1)))
        named = [c for c in self.curves if c.name]
        lines += [(c.color, c.name) for c in named[:room]]
        if len(named) > room:
            lines.append(("#aab2bd", f"and {len(named) - room} more"))
        self._box(p, 8, 8, lines)

    def _cursors(self, p: QPainter) -> None:
        if self.cursors is None:
            return
        y = 8.0
        described = next((c for c in self.curves if c.name == self.chosen), self.curves[0])
        for i, f in enumerate(self.cursors):
            for curve in self.curves:
                z = self.at(curve, f)
                if z is None:
                    continue
                at = self.point(complex(reflection(np.array([z]), self.z0)[0]))
                p.setPen(QPen(QColor("#f2f4f7"), 1.6))
                p.setBrush(QColor(curve.color))
                p.drawEllipse(at, 4.5, 4.5)
                p.setBrush(Qt.NoBrush)
                if curve is described:
                    p.setFont(self.font_label)
                    p.drawText(at + QPointF(8, -6), f"f{i + 1}")
                    head, *rest = describe(f, z, self.z0)
                    lines = [("#f2f4f7", f"f{i + 1}: {head[4:]}")] + [("#c9d0d9", t) for t in rest]
                    if len(self.curves) > 1:
                        lines.insert(1, (curve.color, curve.name))
                    y = self._box(p, self.width() - 8, y, lines, right=True) + 6

    def _readout(self, p: QPainter) -> None:
        if self._hover is None or self._drag is not None:
            return
        found = self.nearest(self._hover)
        if found is None:
            return
        curve, i = found
        at = self.point(complex(curve.gamma[i]))
        p.setPen(QPen(QColor("#f2f4f7"), 1.4))
        p.drawEllipse(at, 5, 5)
        head, *rest = describe(float(curve.f[i]), complex(curve.z[i]), self.z0)
        lines = [(curve.color, f"{head}  {curve.name}".rstrip())] + [("#c9d0d9", t) for t in rest]
        fm = QFontMetrics(self.font_mono)
        w = max(fm.horizontalAdvance(t) for _, t in lines) + 14
        h = len(lines) * (fm.height() + 1) + 8
        x = at.x() + 14 if at.x() + 14 + w < self.width() else at.x() - 14 - w
        self._box(p, max(2.0, x), min(max(4.0, at.y() - h / 2), self.height() - h - 4), lines)

    # -- mouse --------------------------------------------------------------
    def mousePressEvent(self, e) -> None:
        pos = e.localPos()
        if e.button() == Qt.LeftButton and (which := self._cursor_near(pos)) is not None:
            self._drag = "cursor", which
        elif e.button() in (Qt.LeftButton, Qt.MiddleButton):
            self._drag = "move", pos, QPointF(self.middle)
            if e.button() == Qt.LeftButton and (found := self.nearest(pos)) is not None:
                self.chosen = found[0].name
                self.update()

    def mouseMoveEvent(self, e) -> None:
        self._hover = pos = e.localPos()
        if self._drag is not None and self._drag[0] == "move":
            by = (pos - self._drag[1]) / self.radius()
            self.middle = self._drag[2] + QPointF(-by.x(), by.y())
        elif self._drag is not None:
            found = self.nearest(pos, math.inf)
            if found is not None:
                self.moved.emit(self._drag[1], float(found[0].f[found[1]]))
        self.update()

    def mouseReleaseEvent(self, _event) -> None:
        self._drag = None
        self.update()

    def mouseDoubleClickEvent(self, _event) -> None:
        self.fit()

    def leaveEvent(self, _event) -> None:
        self._hover = None
        self.update()

    def wheelEvent(self, e) -> None:
        self.zoom(0.8 if e.angleDelta().y() > 0 else 1.25, QPointF(e.position()))
