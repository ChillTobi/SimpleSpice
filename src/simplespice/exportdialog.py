"""The dialog that asks which signals go into which kind of file."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from . import export, smith
from .export import ExportError
from .logic import number
from .plots import Plots
from .schematic import plain_value
from .simulate import Result, Signal
from .units import si

# {key: (title, file ending, filter, what it is for)}
FORMATS = {
    "csv": ("Table, 1.5 and comma (CSV)", ".csv", "CSV (*.csv)",
            "For Python, MATLAB, LibreOffice and an English Excel."),
    "german": ("Table, 1,5 and semicolon (CSV)", ".csv", "CSV (*.csv)",
               "For an Excel in German, and in other languages with a decimal comma."),
    "points": ("Points for a source", ".txt", "Text (*.txt)",
               "One signal from time zero on. A voltage or current source follows it with the "
               'shape "From a file", also in LTspice.'),
    "wav": ("Sound (WAV)", ".wav", "Sound (*.wav)",
            "To listen to one signal, or to two as left and right."),
    "raw": ("LTspice (RAW)", ".raw", "LTspice (*.raw)",
            "For LTspice's plot and programs that read its files. It has voltages, currents and "
            "logic signals, but no power and no math."),
}
RATES = (44100, 48000, 22050, 96000, 192000)
EVERYTHING, VISIBLE, CURSORS = "Everything", "What the plot shows", "Between T1 and T2"


@dataclass
class Choice:
    format: str = "csv"
    every: bool = False             # all signals, not only those on the screen
    range: str = EVERYTHING
    step: float = 0.0
    left: str = ""
    right: str = ""
    rate: int = RATES[0]
    full: float = 0.0
    centred: bool = True


def formats(plots: Plots, result: Result) -> list[str]:
    """What the tab on the screen can be written to."""
    if plots.current is not plots.scope:
        return ["csv", "german"]
    return ["csv", "german", "raw"] if result.ac else list(FORMATS)


def write(path: str, plots: Plots, result: Result, choice: Choice, title: str = "") -> str:
    """Writes the file and returns what the user should know about it."""
    page = plots.current
    style = export.GERMAN if choice.format == "german" else export.ENGLISH
    if page is plots.smith:
        export.write_table(path, *smith.table(page.chart.curves), style)
        return ""
    limits = None
    if page is plots.scope:
        if choice.range == CURSORS and page.cursors:
            limits = min(page.cursors), max(page.cursors)
        elif choice.range == VISIBLE:
            limits = page.t0, page.t1
    if choice.format in ("csv", "german"):
        shown = result.signals if choice.every and page is plots.scope else \
            [t.signal for t in page.traces]
        if any(s.y.dtype.kind == "c" for s in shown):
            export.write_complex(path, shown, style, limits)
        else:
            axis = "temperature (°C)" if page.temperature else "time (s)"
            export.write_signals(path, shown, axis, style, limits, choice.step)
        return ""
    if choice.format == "raw":
        shown = result.signals if choice.every else [t.signal for t in page.traces]
        count = export.write_raw(path, shown, title, result.ac, limits)
        names = len({s.base for s in shown})
        return f"{names - count} of {names} signals are left out: LTspice's files have no power " \
            "and no math." if count < names else ""
    if choice.format == "points":
        export.write_points(path, result[choice.left], limits)
        return 'To use it, give a voltage or current source the shape "From a file".'
    tracks: list[Signal] = [result[n] for n in (choice.left, choice.right) if n]
    full = export.write_sound(path, tracks, choice.rate, choice.full, choice.centred, limits)
    return f"The loudest sound stands for {si(full, tracks[0].unit)}."


class ExportDialog(QDialog):
    def __init__(self, parent: QWidget, plots: Plots, result: Result,
                 last: Choice | None = None) -> None:
        super().__init__(parent)
        last = last or Choice()
        self.setWindowTitle("Export Signals")
        self.setMinimumWidth(470)
        box = QVBoxLayout(self)
        self.form = QFormLayout()
        main = plots.current is plots.scope
        self.time = main and not result.ac

        self.format = QComboBox()
        for key in formats(plots, result):
            self.format.addItem(FORMATS[key][0], key)
        self.format.setCurrentIndex(max(0, self.format.findData(last.format)))
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setMinimumHeight(38)
        self.note.setStyleSheet("color: #aab2bd;")

        self.signals = QComboBox()
        shown = len(plots.scope.traces) if main else 0
        self.signals.addItem(f"The {shown if shown != 1 else 'one'} on the screen", False)
        self.signals.addItem(f"All {len(result.signals)}", True)
        self.signals.setCurrentIndex(int(last.every or not shown))
        names = [s.name for s in result.signals]
        first = [t.signal.name for t in plots.scope.traces]
        self.left, self.right = QComboBox(), QComboBox()
        self.left.addItems(names)
        self.right.addItem("none", "")
        for name in names:
            self.right.addItem(name, name)
        wanted = last.left if last.left in names else next(iter(first), "")
        self.left.setCurrentIndex(max(0, self.left.findText(wanted)))
        self.right.setCurrentIndex(max(0, self.right.findData(last.right)))

        self.range = QComboBox()
        self.range.addItems([EVERYTHING, VISIBLE, *([CURSORS] if plots.scope.cursors else [])])
        self.range.setCurrentIndex(max(0, self.range.findText(last.range)))
        self.step = QLineEdit(f"{last.step:g}" if last.step else "")
        self.step.setPlaceholderText("every time of the simulation")
        self.rate = QComboBox()
        for rate in RATES:
            self.rate.addItem(f"{rate} Hz", rate)
        self.rate.setCurrentIndex(max(0, self.rate.findData(last.rate)))
        self.full = QLineEdit(f"{last.full:g}" if last.full else "")
        self.full.setPlaceholderText("the largest value")
        self.centred = QCheckBox("Take out the constant part")
        self.centred.setChecked(last.centred)

        tables = ("csv", "german")
        self.rows: list[tuple[QWidget, tuple[str, ...]]] = []
        for label, widget, where in (
                ("Format", self.format, tuple(FORMATS)), ("", self.note, tuple(FORMATS)),
                ("Signals", self.signals, (*tables, "raw") if main else ()),
                ("Signal", self.left, ("points", "wav")), ("Right channel", self.right, ("wav",)),
                ("Range", self.range, tuple(FORMATS) if main else ()),
                ("Time step", self.step, tables if self.time else ()),
                ("Sample rate", self.rate, ("wav",)), ("Loudest at", self.full, ("wav",)),
                ("", self.centred, ("wav",))):
            self.form.addRow(label + ":" if label else "", widget)
            self.rows.append((widget, where))
        box.addLayout(self.form)
        self.problem = QLabel()
        self.problem.setStyleSheet("color: #ff4d4d;")
        box.addWidget(self.problem)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._check)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        self.format.currentIndexChanged.connect(self._format_changed)
        self._format_changed()

    def _format_changed(self, *_) -> None:
        key = self.format.currentData()
        self.note.setText(FORMATS[key][3])
        for widget, where in self.rows:
            widget.setVisible(key in where)
            if label := self.form.labelForField(widget):
                label.setVisible(key in where)
        self.problem.setText("")
        self.adjustSize()

    def _check(self) -> None:
        for edit, name in ((self.step, "Time step"), (self.full, "Loudest at")):
            if edit.isHidden() or not edit.text().strip():
                continue
            try:
                good = number(plain_value(edit.text())) > 0
            except ValueError:
                good = False
            if not good:
                self.problem.setText(f"{name}: a value above zero, such as 10u, or nothing.")
                edit.setFocus()
                return
        self.accept()

    def choice(self) -> Choice:
        def value(edit: QLineEdit) -> float:
            try:
                return number(plain_value(edit.text()))
            except ValueError:
                return 0.0
        return Choice(self.format.currentData(), self.signals.currentData(), self.range.currentText(),
                      value(self.step), self.left.currentText(), self.right.currentData(),
                      self.rate.currentData(), value(self.full), self.centred.isChecked())


def suggested(folder: str, key: str) -> str:
    return str(Path(folder) / f"signals{FORMATS[key][1]}")


__all__ = ["CURSORS", "EVERYTHING", "FORMATS", "VISIBLE", "Choice", "ExportDialog", "ExportError",
           "formats", "suggested", "write"]
