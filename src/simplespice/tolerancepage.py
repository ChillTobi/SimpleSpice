"""The tab with the result of a worst case or Monte Carlo analysis."""

from __future__ import annotations

import math

import numpy as np
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .theme import rainbow
from .tolerance import AC_MEASURES, CASES, MEASURES, Report
from .units import si

COLUMNS = ("Value", "Usual", "Tolerance", "Limits", "Effect", "Share", "At the lowest", "At the highest")
TIPS = ("The part, and which of its values", "", "", "",
        "How far the result moves when this value goes from its lower to its upper limit. Monte Carlo: "
        "estimated from all simulations", "Of all effects together",
        "The value with which the result is lowest", "The value with which the result is highest")
BINS = 24


class Histogram(QWidget):
    """How often each result came up, with the usual one and what is still good."""

    def __init__(self) -> None:
        super().__init__()
        self.report: Report | None = None
        self.setMinimumHeight(130)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def bins(self) -> tuple[np.ndarray, np.ndarray]:
        """(how many, the edges)"""
        values = self.report.values
        low, high = float(values.min()), float(values.max())
        if high - low <= 1e-12 * max(abs(low), abs(high), 1e-30):
            size = abs(low) * 1e-3 or 1e-3
            low, high = low - size, high + size
        return np.histogram(values, BINS, (low, high))

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#08090b"))
        if self.report is None or not len(self.report.values):
            return
        counts, edges = self.bins()
        shown = [edges[0], edges[-1], self.report.nominal]
        low, high = min(shown), max(shown)
        room = QRectF(12, 20, self.width() - 24, self.height() - 44)
        unit = room.width() / (high - low)
        limits = (self.report.plan.low, self.report.plan.high)

        def x(value: float) -> float:
            return room.left() + (value - low) * unit

        for count, a, b in zip(counts, edges, edges[1:]):
            middle = (a + b) / 2
            good = (limits[0] is None or middle >= limits[0]) and (
                limits[1] is None or middle <= limits[1])
            height = room.height() * count / counts.max()
            p.fillRect(QRectF(x(a) + 0.5, room.bottom() - height, max(1.0, x(b) - x(a) - 1), height),
                       QColor("#3d9be9" if good else "#e05252"))
        p.setPen(QPen(QColor("#5b6470"), 1))
        p.drawLine(room.bottomLeft(), room.bottomRight())
        p.setPen(QColor("#d5dae1"))
        duty = self.report.plan.measure == "duty"

        def text(value: float) -> str:
            return f"{value * 100:.4g} %" if duty else si(value, self.report.unit, 4)
        strip = QRectF(room.left(), room.bottom() + 2, room.width(), 20)
        p.drawText(strip, Qt.AlignLeft | Qt.AlignVCenter, text(low))
        p.drawText(strip, Qt.AlignRight | Qt.AlignVCenter, text(high))
        p.drawText(strip, Qt.AlignCenter, text((low + high) / 2))
        marks = [(self.report.nominal, "usual", "#d5dae1"), (limits[0], "at least", "#e0a852"),
                 (limits[1], "at most", "#e0a852")]
        for value, name, color in marks:
            if value is None or not low <= value <= high:
                continue
            p.setPen(QPen(QColor(color), 1, Qt.DashLine))
            p.drawLine(QPointF(x(value), 18), QPointF(x(value), room.bottom()))
            place = QRectF(x(value) - 50, 1, 100, 17)
            place.moveLeft(min(max(place.left(), 0), self.width() - 100))
            p.drawText(place, Qt.AlignCenter, name)


class TolerancePage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.report: Report | None = None
        self.summary = QLabel()
        self.summary.setTextFormat(Qt.RichText)
        self.summary.setWordWrap(True)
        self.summary.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.copy = QPushButton("Copy Table")
        self.copy.setToolTip("For a spreadsheet")
        self.copy.clicked.connect(self._copy)
        top = QHBoxLayout()
        top.setContentsMargins(10, 6, 8, 0)
        top.addWidget(self.summary, 1)
        top.addWidget(self.copy, 0, Qt.AlignTop)
        self.histogram = Histogram()
        self.table = QTreeWidget()
        self.table.setRootIsDecorated(False)
        self.table.setAlternatingRowColors(True)
        self.table.header().setStretchLastSection(False)
        self.table.setHeaderLabels(COLUMNS)
        for column, tip in enumerate(TIPS):
            self.table.headerItem().setToolTip(column, tip)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addLayout(top)
        box.addWidget(self.histogram, 2)
        box.addWidget(self.table, 3)

    def set_report(self, report: Report | None) -> None:
        self.report = self.histogram.report = report
        self.table.clear()
        self.summary.setText(self._summary() if report else "")
        self.histogram.setVisible(report is not None and report.plan.random)
        self.histogram.update()
        for cells in self._cells() if report else ():
            item = QTreeWidgetItem(self.table, cells)
            for column in range(1, len(cells)):
                item.setTextAlignment(column, Qt.AlignRight | Qt.AlignVCenter)
        for column in range(len(COLUMNS)):
            self.table.resizeColumnToContents(column)

    def _amount(self, value: float) -> str:
        if self.report.plan.measure == "duty":
            return f"{value * 100:.4g} %"
        return si(value, self.report.unit, 5)

    def _summary(self) -> str:
        report, plan = self.report, self.report.plan
        title = dict((*AC_MEASURES, *MEASURES))[plan.measure]
        lines = [f"<b>{title} of {plan.signal}</b>"]
        cells = []
        for i, (case, name) in enumerate(zip(CASES, ("Lowest", "Usual parts", "Highest"))):
            value = getattr(report, case)
            text = f"{name}: <b>{self._amount(value)}</b>"
            if case != "nominal" and report.nominal:
                text += f" ({(value - report.nominal) / abs(report.nominal) * 100:+.3g} %)"
            if len(set(report.temperatures)) > 1:
                text += f" at {report.temperatures[i]:g} °C"
            cells.append(f"<span style='color:{rainbow(i, 3)}'>■</span> {text}")
        lines.append(" &nbsp; ".join(cells))
        done = report.runs - report.failed
        if plan.random:
            if len(report.values):
                width = float(report.values.std(ddof=1)) if len(report.values) > 1 else 0.0
                stats = f"Mean {self._amount(float(report.values.mean()))}, standard deviation " \
                        f"{self._amount(width)}"
                if math.isfinite(report.good):
                    stats += f", <b>{report.good * 100:.3g} % within the limits</b>"
                lines.append(stats)
            lines.append(f"{len(report.values)} random circuits. The real limits can lie further out.")
        else:
            lines.append(f"{done} simulations, " + (
                "with every combination of the limits." if report.every else
                "one value after the other, then all the bad ones together."))
        return "<br>".join(lines)

    def _cells(self) -> list[list[str]]:
        effects = [abs(row.effect) for row in self.report.rows if math.isfinite(row.effect)]
        total, found = sum(effects), []
        for row in self.report.rows:
            warm = row.name == "Temperature"

            def show(value: float, warm: bool = warm) -> str:
                return f"{value:g} °C" if warm else si(value, "", 4)
            known = math.isfinite(row.effect)
            found.append([
                row.name, show(row.usual), "" if ".." in row.spec else row.spec,
                f"{show(row.low)} ... {show(row.high)}",
                ("+" if row.effect > 0 else "") + self._amount(row.effect) if known else "—",
                f"{abs(row.effect) / total * 100:.0f} %" if known and total else "—",
                show(row.at_lowest), show(row.at_highest)])
        return found

    def _copy(self) -> None:
        if self.report is not None:
            lines = [COLUMNS, *self._cells()]
            QApplication.clipboard().setText("\n".join("\t".join(line) for line in lines))
