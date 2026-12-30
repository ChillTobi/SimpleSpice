"""The dialogs for tolerances: those of one part, and the worst case or Monte Carlo analysis."""

from __future__ import annotations

import re

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .logic import NetlistError, number, temperature_list
from .panels import LABELS, PARASITICS
from .schematic import Component, Schematic, plain_value, shown_name
from .sweep import short
from .tolerance import (
    AC_MEASURES,
    ANALYSIS,
    GROUPS,
    MEASURES,
    MOST_CORNERS,
    MOST_RUNS,
    TOLERANCE,
    Circuit,
    Plan,
    parse_plan,
    parse_spec,
)

GREY, RED = "color: #aab2bd;", "color: #ff4d4d;"
# the values of models that people know from datasheets; they come first
MODEL = {"bf": "Current gain", "vto": "Threshold voltage (V)", "kp": "Transconductance (A/V²)",
         "bv": "Breakdown voltage (V)", "is": "Saturation current (A)",
         "beta": "Transconductance (A/V²)",
         "rd": "Drain resistance (Ω)", "rs": "Series resistance (Ω)", "rdc": "Winding resistance (Ω)",
         "isat": "Saturation current (A)", "esr": "Series resistance (ESR) (Ω)", "c": "Capacitance (F)",
         "l": "Inductance (H)", "vo": "Output voltage (V)", "vr": "Reference voltage (V)",
         "cgs": "Gate-source capacitance (F)", "cjo": "Junction capacitance (F)",
         "vaf": "Early voltage (V)", "tt": "Transit time (s)", "ilim": "Current limit (A)",
         "iq": "Quiescent current (A)", "ro": "Output resistance (Ω)", "ib": "Input current (A)"}


def label_of(comp: Component, key: str) -> str:
    """What a value is called."""
    letter = comp.definition.prefix[:1].upper()
    for name, label, unit in PARASITICS.get(letter, ()):
        if name.lower() == key.lower():
            return f"{label} ({unit})"
    if key.lower() in MODEL and (key not in LABELS or letter == "X"):
        return MODEL[key.lower()]
    return LABELS.get(key, "Value" if not key else key)


class ToleranceDialog(QDialog):
    """All values of a part that can have a tolerance."""

    def __init__(self, parent: QWidget | None, document: Schematic, comp: Component) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Tolerances of {shown_name(comp)}")
        self.resize(560, 440)
        self.found, self.main = document.tolerable(comp)
        given = document.tolerances(comp)
        if self.main and "" in given:
            given[self.main] = given.pop("")
        self.strange = {k: v for k, v in given.items() if k not in self.found}
        box = QVBoxLayout(self)
        note = QLabel("For the worst case and Monte Carlo (F8). 1%, -20%/+80%, or the limits "
                      "themselves, such as 110..800. Empty means the usual value.")
        note.setWordWrap(True)
        note.setStyleSheet(GREY)
        box.addWidget(note)
        self.table = QTableWidget(len(self.found), 3)
        self.table.setHorizontalHeaderLabels(["Value", "Usual", "Tolerance"])
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.setColumnWidth(2, 150)
        self.keys = sorted(self.found, key=lambda k: (k != self.main, k not in given, k not in MODEL))
        for row, key in enumerate(self.keys):
            item = self.found[key]
            title = label_of(comp, item.key)
            for column, text in enumerate((title if title in (item.key, "Value") else
                                           f"{title}: {item.key}" if item.key else title,
                                           short(item.usual, 6), given.get(key, ""))):
                cell = QTableWidgetItem(text)
                if column < 2:
                    cell.setFlags(Qt.ItemIsEnabled)
                self.table.setItem(row, column, cell)
        self.table.cellChanged.connect(self._check)
        box.addWidget(self.table, 1)
        self.problem = QLabel()
        self.problem.setWordWrap(True)
        self.problem.setStyleSheet(RED)
        box.addWidget(self.problem)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.ok = buttons.button(QDialogButtonBox.Ok)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)

    def _check(self, *_place: int) -> None:
        try:
            self.chosen()
        except ValueError as exc:
            self.problem.setText(str(exc))
        else:
            self.problem.setText("")
        self.ok.setEnabled(not self.problem.text())

    def chosen(self) -> dict[str, str]:
        """For Schematic.set_tolerances. ValueError with a text for the user."""
        found = dict(self.strange)
        for row, key in enumerate(self.keys):
            text = self.table.item(row, 2).text().strip()
            if not text:
                continue
            item = self.found[key]
            spec = parse_spec(text)
            low, high = spec.limits(item.usual)
            if not low <= item.usual <= high:
                raise ValueError(f"{item.key or 'Value'}: the usual value {short(item.usual, 6)} "
                                 "must lie between the limits.")
            found["" if key == self.main else item.key] = str(spec)
        return found


class ExtremesDialog(QDialog):
    """Returns 0: no change, 1: as it is entered, 2: no analysis any more."""

    def __init__(self, parent: QWidget | None, document: Schematic, signals: list[str]) -> None:
        super().__init__(parent)
        self.setWindowTitle("Worst Case and Monte Carlo")
        self.document = document
        text = document.analysis()
        self.ac = bool(text and re.search(r"^\s*\.ac\b", text.text, re.I | re.M))
        try:
            old = parse_plan(document.extremes())
        except ValueError:
            old = None
        self.old = old
        try:
            self.netlist = document.netlist().text
            self.obstacle = ""
        except NetlistError as exc:
            self.netlist, self.obstacle = "", str(exc)
        box = QVBoxLayout(self)
        self.kind = QComboBox()
        self.kind.addItems(["Worst case: the limits of a signal",
                            "Monte Carlo: random values within the tolerances"])
        form = QFormLayout()
        form.addRow("Analysis:", self.kind)
        self.signal = QComboBox()
        self.signal.setEditable(True)
        nets = sorted(set(document.nets().values()) - {"0"}, key=str.lower)
        signals = signals or [f"V({net})" for net in nets]
        self.signal.addItems(signals)
        self.measure = QComboBox()
        for key, title in AC_MEASURES if self.ac else MEASURES:
            self.measure.addItem(title, key)
        row = QHBoxLayout()
        row.addWidget(self.signal, 1)
        row.addWidget(self.measure, 1)
        form.addRow("What counts:", row)
        self.start, self.stop = QLineEdit(), QLineEdit()
        for edit, text in ((self.start, "from the start"), (self.stop, "to the end")):
            edit.setPlaceholderText(text)
        form.addRow("Frequencies:" if self.ac else "Time:", self._pair(self.start, self.stop))
        box.addLayout(form)

        title = QLabel("Usual tolerances")
        title.setStyleSheet("font-weight: bold;")
        box.addWidget(title)
        grid = QGridLayout()
        self.groups: dict[str, QLineEdit] = {}
        usual = document.part_lines("tolerance")
        for i, name in enumerate(GROUPS):
            edit = QLineEdit(usual.get(name, ""))
            edit.setPlaceholderText("none")
            edit.setToolTip("Of all parts that have no tolerance of their own: 1%, or -20%/+80%")
            grid.addWidget(QLabel(name.capitalize() + ":"), i // 2, 2 * (i % 2))
            grid.addWidget(edit, i // 2, 2 * (i % 2) + 1)
            self.groups[name] = edit
        box.addLayout(grid)
        own = [f"{shown_name(c)} ({text})" for c in document.components if c.definition
               and (text := usual.get(shown_name(c).lower()))]
        note = QLabel(("Parts with their own: " + ", ".join(own) + ". " if own else "")
                      + "A single part gets its own tolerance in its properties, a transistor also for "
                        "its gain or threshold.")
        note.setWordWrap(True)
        note.setStyleSheet(GREY)
        box.addWidget(note)

        form = QFormLayout()
        self.temperature = QLineEdit()
        self.temperature.setPlaceholderText("as in the settings (F6)")
        self.temperature.setToolTip("Also at these temperatures in °C, such as -50 25 150. Monte Carlo "
                                    "takes random ones between the lowest and the highest")
        form.addRow("Temperatures (°C):", self.temperature)
        self.runs = QSpinBox()
        self.runs.setRange(10, MOST_RUNS)
        self.runs.setValue(100)
        self.spread = QComboBox()
        self.spread.addItem("Even: every value is as likely", "uniform")
        self.spread.addItem("Normal: most are near the usual value (3 σ)", "normal")
        self.low, self.high = QLineEdit(), QLineEdit()
        for edit, text in ((self.low, "at least"), (self.high, "at most")):
            edit.setPlaceholderText(text)
        limits = self._pair(self.low, self.high)
        limits.setToolTip("Counts how many circuits are within these limits")
        self.only_random = []
        for text, field in (("Simulations:", self.runs), ("Spread:", self.spread),
                            ("Good if the result is:", limits)):
            form.addRow(text, field)
            self.only_random += [field, form.labelForField(field)]
        box.addLayout(form)
        self.preview = QLabel()
        self.preview.setWordWrap(True)
        self.preview.setMinimumWidth(460)
        box.addWidget(self.preview)
        box.addStretch(1)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.ok = buttons.button(QDialogButtonBox.Ok)
        self.remove = QPushButton("Remove Analysis")
        self.remove.setToolTip("Simulate only the usual values again. The tolerances stay")
        self.remove.clicked.connect(lambda: self.done(2))
        if document.extremes():
            buttons.addButton(self.remove, QDialogButtonBox.DestructiveRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        if old is not None:
            self._show(old)
        elif named := next((s for s in signals if re.fullmatch(r"V\(\w*out\w*\)", s, re.I)), None):
            self.signal.setCurrentText(named)
        for combo in (self.kind, self.measure, self.spread):
            combo.currentIndexChanged.connect(self._update)
        self.runs.valueChanged.connect(self._update)
        self.signal.editTextChanged.connect(self._update)
        for edit in (self.start, self.stop, self.temperature, self.low, self.high,
                     *self.groups.values()):
            edit.textChanged.connect(self._update)
        self._update()

    @staticmethod
    def _pair(first: QWidget, second: QWidget) -> QWidget:
        both = QWidget()
        row = QHBoxLayout(both)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(first)
        row.addWidget(second)
        return both

    def _show(self, old: Plan) -> None:
        self.kind.setCurrentIndex(int(old.random))
        self.signal.setCurrentText(old.signal)
        self.measure.setCurrentIndex(max(0, self.measure.findData(old.measure)))
        for edit, value in ((self.start, old.start), (self.stop, old.stop), (self.low, old.low),
                            (self.high, old.high)):
            edit.setText("" if value is None else short(value))
        self.temperature.setText(" ".join(f"{t:g}" for t in old.temperatures))
        self.runs.setValue(old.runs)
        self.spread.setCurrentIndex(int(old.normal))

    def plan(self) -> Plan:
        """ValueError with a text for the user if something is wrong."""
        def read(edit: QLineEdit) -> float | None:
            text = edit.text().strip()
            if not text:
                return None
            try:
                return number(plain_value(text))
            except ValueError:
                raise ValueError(f"{text!r} is not a number. Examples: 3.3, 10m, 1.5k") from None
        signal = re.sub(r"\s+", "", self.signal.currentText())
        if not signal:
            raise ValueError("Choose a signal, such as V(out).")
        try:
            warm = temperature_list(self.temperature.text()) if self.temperature.text().strip() else []
        except NetlistError as exc:
            raise ValueError(str(exc)) from None
        made = Plan(bool(self.kind.currentIndex()), signal, self.measure.currentData(), warm,
                    read(self.start), read(self.stop))
        if made.random:
            made.runs, made.normal = self.runs.value(), bool(self.spread.currentIndex())
            made.low, made.high = read(self.low), read(self.high)
        return parse_plan(made.line())

    def tolerances(self) -> dict[str, str]:
        found = {}
        for name, edit in self.groups.items():
            try:
                found[name] = str(parse_spec(edit.text())) if edit.text().strip() else ""
                if ".." in found[name]:
                    raise ValueError("a group needs a tolerance in percent")
            except ValueError as exc:
                raise ValueError(f"{name.capitalize()}: {exc}") from None
        return found

    def _update(self) -> None:
        random = bool(self.kind.currentIndex())
        changed = self.runs.isHidden() == random
        for widget in self.only_random:
            widget.setVisible(random)
        if changed:                         # the texts need a height for the width, see below
            QTimer.singleShot(0, self._fit)
        try:
            made, groups = self.plan(), self.tolerances()
            if self.document.sweeps():
                raise ValueError("The drawing has a parameter sweep. Remove it first (F7): both "
                                 "together are not possible.")
            text = self._count(made, groups)
        except (ValueError, NetlistError) as exc:
            self.preview.setStyleSheet(RED)
            self.preview.setText(str(exc))
            self.ok.setEnabled(False)
            return
        self.preview.setStyleSheet(GREY)
        self.preview.setText(text)
        self.ok.setEnabled(True)

    def _fit(self) -> None:
        """Make the window high enough for what it shows."""
        self.layout().activate()
        width = max(self.width(), self.minimumSizeHint().width())
        self.resize(width, max(self.sizeHint().height(), self.layout().totalHeightForWidth(width)))

    def _count(self, made: Plan, groups: dict[str, str]) -> str:
        """What will be simulated."""
        if self.obstacle:
            return f"The circuit cannot be simulated yet: {self.obstacle}"
        lines = [line for line in self.netlist.split("\n") if not ANALYSIS.match(line) and not (
            (match := TOLERANCE.match(line)) and match[1].lower() in GROUPS)]
        lines[1:1] = [f"*@tolerance {name} {text}" for name, text in groups.items() if text]
        items, warnings = Circuit("\n".join(lines)).items()
        warm = max(1, len(made.temperatures) or len(temperature_list(self.document.temperature()))
                   if self.document.temperature() or made.temperatures else 1)
        if not items and warm < 2:
            return "No part has a tolerance yet. Enter the usual ones above."
        names = ", ".join(item.name for item in items[:10]) + (", ..." if len(items) > 10 else "")
        toleranced = f"{len(items)} value{'s' * (len(items) != 1)} with a tolerance: {names}. "
        if made.random:
            count, how = made.runs + 1, "with random values, and the usual ones"
        elif len(items) <= MOST_CORNERS:
            count = 1 + warm * 2 ** len(items)
            how = "every combination of the limits, and the usual values"
        else:
            count = 1 + warm * (2 * len(items) + 3)
            how = "one value after the other, then all the bad ones together"
        if count > MOST_RUNS + 1:
            raise ValueError(f"This needs {count} simulations. {MOST_RUNS} are possible.")
        return f"{toleranced}{count} simulations: {how}." + "".join(f"\n{w}" for w in warnings)

    def apply(self, remove: bool) -> None:
        """Write it into the drawing."""
        if remove:
            self.document.set_extremes("")
            return
        line, groups = self.plan().line(), self.tolerances()
        for name, text in groups.items():
            self.document.set_part_line("tolerance", name, text or None)
        self.document.set_extremes(line)
