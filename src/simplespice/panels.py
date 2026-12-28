"""The list of parts, and the properties of what is selected in the drawing."""

from __future__ import annotations

import re

from PyQt5.QtCore import QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import sources
from .canvas import SchematicView, symbol_icon
from .library import library
from .logic import NetlistError, number
from .schematic import Component, Flag, Text, Wire

LOGIC = {"Vhigh": "1", "Vlow": "0", "Td": "0", "Trise": "0", "Rout": "1"}
LOGIC_MORE = {"SCHMITT": {"Vt": "0.5", "Vh": "0"}, "SRFLOP": {"IC": "0"}, "DFLOP": {"IC": "0"}}
LABELS = {
    "Vhigh": "High level (V)", "Vlow": "Low level (V)", "Td": "Delay (s)",
    "Trise": "Rise time (s)", "Rout": "Output resistance", "Vt": "Threshold (V)",
    "Vh": "Hysteresis ± (V)", "IC": "Start level (0/1)", "Ron": "On resistance",
    "Roff": "Off resistance", "Ton": "Closes at (s)", "Toff": "Opens at (s)",
    "Aol": "Open-loop gain", "GBW": "Bandwidth (Hz)", "SR": "Slew rate (V/s)",
}
VALUES = {"R": "Resistance (Ω)", "C": "Capacitance (F)", "L": "Inductance (H)", "E": "Gain (V/V)",
          "G": "Transconductance (A/V)", "F": "Gain (A/A)", "H": "Transresistance (V/A)"}


class PartList(QWidget):
    """All parts of the library, by category. A click starts to place one."""

    chosen = pyqtSignal(object)

    def __init__(self) -> None:
        super().__init__()
        box = QVBoxLayout(self)
        box.setContentsMargins(4, 4, 4, 4)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search parts")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(14)
        self.tree.setIconSize(QSize(24, 24))
        self.tree.setMinimumWidth(220)
        box.addWidget(self.search)
        box.addWidget(self.tree)
        for category, parts in library().categories.items():
            top = QTreeWidgetItem(self.tree, [category])
            top.setFlags(Qt.ItemIsEnabled)
            for part in parts:
                item = QTreeWidgetItem(top, [part.title])
                item.setIcon(0, symbol_icon(part.symbol))
                item.setToolTip(0, part.info or part.title)
                item.setData(0, Qt.UserRole, part.id)
            top.setExpanded(category in ("Passive", "Sources"))
        self.tree.itemClicked.connect(self._clicked)

    def _clicked(self, item: QTreeWidgetItem) -> None:
        key = item.data(0, Qt.UserRole)
        if key:
            self.chosen.emit(library().parts[key])
        else:
            item.setExpanded(not item.isExpanded())

    def _filter(self, text: str) -> None:
        words = text.lower().split()
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            count = 0
            for k in range(top.childCount()):
                item = top.child(k)
                part = library().parts[item.data(0, Qt.UserRole)]
                hay = f"{part.title} {part.category} {part.info}".lower()
                hit = all(w in hay for w in words)
                item.setHidden(not hit)
                count += hit
            top.setHidden(not count)
            if words:
                top.setExpanded(True)


class ComponentPanel(QScrollArea):
    """Shows and changes the selected part. Every change is one undo step."""

    def __init__(self, view: SchematicView) -> None:
        super().__init__()
        self.view = view
        self.setWidgetResizable(True)
        self.setMinimumWidth(260)
        self.fields: dict[str, QWidget] = {}
        self._first: QWidget | None = None
        view.selection_changed.connect(self.refresh)
        view.changed.connect(self.refresh)
        self._busy = False
        self.refresh()

    # -- building ---------------------------------------------------------------
    def refresh(self) -> None:
        if self._busy:
            return
        items = self.view.selected()
        page = QWidget()
        box = QVBoxLayout(page)
        self.fields, self._first = {}, None
        title, note = QLabel(), QLabel()
        title.setStyleSheet("font-weight: bold;")
        note.setStyleSheet("color: #aab2bd;")
        note.setWordWrap(True)
        box.addWidget(title)
        box.addWidget(note)
        self.form = QFormLayout()
        self.form.setLabelAlignment(Qt.AlignRight)
        self.form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        box.addLayout(self.form)
        box.addStretch(1)
        item = items[0] if len(items) == 1 else None
        if isinstance(item, Component):
            self._component(item, title, note)
        elif isinstance(item, Flag):
            title.setText("Ground" if item.name == "0" else "Net name")
            note.setText("All nets with the same name are connected.")
            if item.name != "0":
                self._line("Name", item.name, lambda text: self._set_flag(item, text))
        elif isinstance(item, Text):
            title.setText("SPICE directive" if item.directive else "Comment")
            note.setText("Double-click it to edit.")
        elif isinstance(item, Wire):
            title.setText("Wire")
            note.setText(f"Net {self.view.document.nets()[item.a]}")
        elif items:
            title.setText(f"{len(items)} items selected")
        else:
            title.setText("Nothing selected")
            note.setText("Click a part in the drawing to see and change its values.")
        self.setWidget(page)

    def focus_value(self) -> None:
        """After a double-click on a part."""
        if self._first is not None:
            self._first.setFocus()
            if isinstance(self._first, QLineEdit):
                self._first.selectAll()

    def _line(self, label: str, text: str, change, default: str = "") -> QLineEdit:
        edit = QLineEdit(text)
        edit.setPlaceholderText(default)
        shown = [text]

        def finished() -> None:
            if edit.text() != shown[0]:
                shown[0] = edit.text()
                change(edit.text().strip())

        edit.editingFinished.connect(finished)
        self.form.addRow(label + ":", edit)
        self.fields[label] = edit
        return edit

    def _choice(self, label: str, entries: list[tuple[str, object]], current, change) -> QComboBox:
        combo = QComboBox()
        combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        for text, data in entries:
            combo.addItem(text, data)
        combo.setCurrentIndex(max(0, combo.findData(current)))
        combo.activated.connect(lambda _i: change(combo.currentData()))
        self.form.addRow(label + ":", combo)
        self.fields[label] = combo
        return combo

    def _component(self, comp: Component, title: QLabel, note: QLabel) -> None:
        part, symbol = comp.part, comp.definition
        title.setText(part.title if part else comp.get("Value") or comp.symbol)
        if symbol is None:
            note.setText(f"The symbol {comp.symbol} is not in the library.")
            return
        note.setText(part.info if part and part.info else symbol.description)
        self._line("Name", comp.name, lambda text: self._rename(comp, text))
        if part and part.family:
            entries = [(p.title, p.id) for p in library().family(part)]
            self._first = self._choice("Part", entries, part.id, lambda key: self._exchange(comp, key))
        letter = symbol.prefix[:1].upper()
        value = comp.get("Value")
        if letter in "VI":
            self._source(comp, value)
        elif letter in "FH":
            self._current_controlled(comp, value)
        elif letter == "A":
            known = LOGIC | LOGIC_MORE.get(comp.get("SpiceModel").upper(), {})
            self._parameters(comp, known, "Value")
        elif letter == "X" and value.lower() in library().models:
            self._parameters(comp, library().parameters(value), "SpiceLine")
        elif letter in VALUES:
            self._first = self._line(VALUES[letter], value, lambda text: self._set(comp, "Value", text))
        elif part is None or not part.family:
            self._first = self._line("Value", value, lambda text: self._set(comp, "Value", text))

    def _source(self, comp: Component, value: str) -> None:
        parsed = sources.parse(value)
        entries = [(title, name) for name, (title, _) in sources.FORMS.items()]
        if parsed is None:
            entries.append(("Other", "OTHER"))
        form = parsed[0] if parsed else "OTHER"

        def change_form(name: str) -> None:
            if name in sources.FORMS and name != form:
                values = [d for _, d in sources.FORMS[name][1]]
                self._set(comp, "Value", sources.build(name, values))

        self._choice("Shape", entries, form, change_form)
        if parsed is None:
            self._first = self._line("Value", value, lambda text: self._set(comp, "Value", text))
            return
        values = list(parsed[1])
        unit = "V" if comp.definition.prefix.upper().startswith("V") else "A"
        for i, (label, _default) in enumerate(sources.FORMS[form][1]):
            def change(text: str, i: int = i) -> None:
                values[i] = text
                self._set(comp, "Value", sources.build(form, values))
            if label in ("Value", "Low level", "High level", "Offset", "Amplitude"):
                label += f" ({unit})"
            edit = self._line(label, values[i], change)
            self._first = self._first or edit

    def _current_controlled(self, comp: Component, value: str) -> None:
        words = value.split()
        source, gain = (words + ["", ""])[:2]
        names = [c.name for c in self.view.document.components
                 if c.definition and c.definition.prefix.upper() == "V"]
        if source.lower() not in (n.lower() for n in names):
            names.insert(0, source)
        self._choice("Current through", [(n, n) for n in names],
                     next((n for n in names if n.lower() == source.lower()), source),
                     lambda name: self._set(comp, "Value", f"{name} {gain}"))
        self._first = self._line(VALUES[comp.definition.prefix[0].upper()], gain,
                                 lambda text: self._set(comp, "Value", f"{source} {text}"))

    def _parameters(self, comp: Component, known: dict[str, str], attribute: str) -> None:
        """Fields for "name=value" pairs."""
        text = comp.get(attribute)
        pairs = dict(re.findall(r"([^\s=]+)\s*=\s*([^\s=]+)", text))
        given = {k.lower(): v for k, v in pairs.items()}
        names = {k.lower(): k for k in pairs}

        for key, default in known.items():
            def change(new: str, key: str = key) -> None:
                name = names.get(key.lower(), key)
                pairs.pop(name, None)
                if new:
                    pairs[name] = new
                self._set(comp, attribute, " ".join(f"{k}={v}" for k, v in pairs.items()))
            edit = self._line(LABELS.get(key, key), given.get(key.lower(), ""), change, default)
            self._first = self._first or edit

    # -- changes --------------------------------------------------------------------
    def _set(self, comp: Component, attribute: str, value: str) -> None:
        comp.attributes[attribute] = value
        self._changed()

    def _rename(self, comp: Component, name: str) -> None:
        name = re.sub(r"\s+", "_", name)
        others = {c.name.lower() for c in self.view.document.components if c is not comp}
        if name and name.lower() not in others:
            comp.attributes["InstName"] = name
        self._changed()

    def _set_flag(self, flag: Flag, name: str) -> None:
        if name:
            flag.name = re.sub(r"\s+", "_", name)
        self._changed()

    def _exchange(self, comp: Component, key: str) -> None:
        self.view.document.exchange(comp, library().parts[key])
        self._changed()

    def _changed(self) -> None:
        self._busy = True
        self.view.commit()
        self._busy = False
        # after the event of the field that made the change
        QTimer.singleShot(0, self.refresh)


class TranDialog(QDialog):
    """The settings of the simulation, the .tran line."""

    def __init__(self, parent: QWidget, line: str) -> None:
        super().__init__(parent)
        self.setWindowTitle("Simulation Settings")
        words = line.split()[1:]
        self.uic = "uic" in (w.lower() for w in words)
        numbers = [w for w in words if w[:1].isdigit() or w[:1] == "."]
        stop = numbers[0] if len(numbers) == 1 else numbers[1] if len(numbers) > 1 else "10m"
        start = numbers[2] if len(numbers) > 2 else "0"
        step = numbers[3] if len(numbers) > 3 else ""
        box = QVBoxLayout(self)
        form = QFormLayout()
        self.stop, self.start, self.step = QLineEdit(stop), QLineEdit(start), QLineEdit(step)
        self.step.setPlaceholderText("automatic")
        self.begin = QComboBox()
        self.begin.addItems(["Operating point", "Everything at zero"])
        self.begin.setCurrentIndex(int(self.uic))
        form.addRow("Stop time (s):", self.stop)
        form.addRow("Record from (s):", self.start)
        form.addRow("Largest time step (s):", self.step)
        form.addRow("Start with:", self.begin)
        box.addLayout(form)
        self.problem = QLabel()
        self.problem.setStyleSheet("color: #ff4d4d;")
        box.addWidget(self.problem)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._check)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)

    def _check(self) -> None:
        try:
            stop, start = number(self.stop.text()), number(self.start.text() or "0")
            step = number(self.step.text()) if self.step.text().strip() else 1.0
            if not 0 <= start < stop:
                raise NetlistError("The stop time must be later than the start.")
            if step <= 0:
                raise NetlistError("The time step must be above zero.")
        except ValueError as exc:
            self.problem.setText(str(exc))
            return
        self.accept()

    def line(self) -> str:
        stop, start, step = (w.text().strip() for w in (self.stop, self.start, self.step))
        text = f".tran 0 {stop} {start or 0}" + (f" {step}" if step else "")
        if not step and start in ("", "0"):
            text = f".tran {stop}"
        return text + (" uic" if self.begin.currentIndex() else "")


class TextDialog(QDialog):
    """A comment, or SPICE directives."""

    def __init__(self, parent: QWidget, text: str = "", directive: bool = True) -> None:
        super().__init__(parent)
        self.setWindowTitle("Text")
        box = QVBoxLayout(self)
        self.kind = QComboBox()
        self.kind.addItems(["Comment", "SPICE directive, such as .param or .model"])
        self.kind.setCurrentIndex(int(directive))
        self.edit = QPlainTextEdit(text)
        self.edit.setMinimumSize(420, 140)
        box.addWidget(self.kind)
        box.addWidget(self.edit)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        self.edit.setFocus()

    @property
    def directive(self) -> bool:
        return self.kind.currentIndex() == 1

    @property
    def text(self) -> str:
        return self.edit.toPlainText().strip()
