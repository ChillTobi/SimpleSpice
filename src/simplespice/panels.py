"""The list of parts, and the properties of what is selected in the drawing."""

from __future__ import annotations

import re

from PyQt5.QtCore import QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QTextCursor
from PyQt5.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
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
from .logic import PARASITIC, NetlistError, number
from .schematic import Component, Flag, Text, Wire, plain_value

LOGIC = {"Vhigh": "1", "Vlow": "0", "Td": "0", "Trise": "0", "Rout": "1"}
LOGIC_MORE = {"SCHMITT": {"Vt": "0.5", "Vh": "0"}, "SRFLOP": {"IC": "0"}, "DFLOP": {"IC": "0"}}
LABELS = {
    "Vhigh": "High level (V)", "Vlow": "Low level (V)", "Td": "Delay (s)",
    "Trise": "Rise time (s)", "Rout": "Output resistance", "Vt": "Threshold (V)",
    "Vh": "Hysteresis ± (V)", "IC": "Start level (0/1)", "Ron": "On resistance",
    "Roff": "Off resistance", "Ton": "Closes at (s)", "Toff": "Opens at (s)",
    "VCC": "Supply voltage (V)", "F": "Frequency (Hz)", "R": "Resistance (Ω)",
    "Duty": "Duty cycle while D is open (0 to 1)", "Pos": "Position while S is open (0 to 1)",
    "Vz": "Zener voltage (V)", "Iz": "at the current (A)", "Rz": "Resistance there (Ω)",
    "Aol": "Open-loop gain", "GBW": "Bandwidth (Hz)", "SR": "Slew rate (V/s)",
}
VALUES = {"R": "Resistance (Ω)", "C": "Capacitance (F)", "L": "Inductance (H)", "E": "Gain (V/V)",
          "G": "Transconductance (A/V)", "F": "Gain (A/A)", "H": "Transresistance (V/A)"}


# What a real part has besides its value, with LTspice's names: {letter: [(name, label, unit)]}
PARASITICS = {
    "C": [("Rser", "Series resistance (ESR)", "Ω"), ("Lser", "Series inductance (ESL)", "H"),
          ("Rpar", "Parallel resistance (leakage)", "Ω")],
    "L": [("Rser", "Series resistance (DCR)", "Ω"), ("Cpar", "Parallel capacitance", "F"),
          ("Rpar", "Parallel resistance (core loss)", "Ω")],
    "R": [("Lser", "Series inductance", "H"), ("Cpar", "Parallel capacitance", "F")],
    "V": [("Rser", "Internal resistance", "Ω"), ("Cpar", "Parallel capacitance", "F")],
}


def parasitics(comp: Component) -> list[tuple[str, str, str, str]]:
    """(name, label, unit, value) of everything the part can have; no value is ""."""
    if comp.definition is None:
        return []
    given = {k.lower(): v for k, v in PARASITIC.findall(comp.get("SpiceLine"))}
    return [(name, label, unit, given.get(name.lower(), ""))
            for name, label, unit in PARASITICS.get(comp.definition.prefix[:1].upper(), [])]


def values(comp: Component) -> list[tuple[str, str, str, str]]:
    """(name, label, value, default) of what a right-click shows."""
    known = parasitics(comp)
    if known:
        return [(name, f"{label} in {unit}", value, "none") for name, label, unit, value in known]
    if comp.definition is None or not comp.definition.prefix.upper().startswith("X"):
        return []
    given = {k.lower(): v for k, v in re.findall(r"(\w+)\s*=\s*(\{[^}]*\}|\S+)", comp.get("SpiceLine"))}
    return [(name, LABELS.get(name, name), given.get(name.lower(), ""), default)
            for name, default in library().parameters(comp.get("Value")).items()]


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

    details_requested = pyqtSignal(object)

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
        known = parasitics(comp)
        if known:
            button = QPushButton(", ".join(f"{name} = {value}" for name, _, _, value in known
                                           if value) or "None")
            button.setToolTip("Change them here, or with a right-click on the part")
            button.clicked.connect(lambda: self.details_requested.emit(comp))
            self.form.addRow("Parasitics:", button)
            self.fields["Parasitics"] = button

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


class ValuesDialog(QDialog):
    """A right-click on a part: its parasitic values, or the parameters of its model."""

    def __init__(self, parent: QWidget, comp: Component) -> None:
        super().__init__(parent)
        self.comp = comp
        self.extra = bool(parasitics(comp))
        self.setWindowTitle(f"{'Parasitic Values' if self.extra else 'Values'} of {comp.name}")
        box = QVBoxLayout(self)
        note = QLabel(f"{comp.name} = {comp.get('Value')}. The simulation uses these values, but "
                      "the drawing does not show them.\nEmpty means none." if self.extra else
                      f"{comp.definition.description}.\nEmpty means the value in grey.")
        note.setStyleSheet("color: #aab2bd;")
        box.addWidget(note)
        form = QFormLayout()
        self.edits: dict[str, QLineEdit] = {}
        for name, label, value, default in values(comp):
            edit = QLineEdit(value)
            edit.setPlaceholderText(default)
            form.addRow(label + ":", edit)
            self.edits[name] = edit
        box.addLayout(form)
        self.problem = QLabel()
        self.problem.setStyleSheet("color: #ff4d4d;")
        box.addWidget(self.problem)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._check)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)

    def _check(self) -> None:
        for name, edit in self.edits.items():
            text = plain_value(edit.text())
            if not text or text.startswith("{"):
                continue
            try:
                value = number(text)
            except ValueError:
                problem = f'"{edit.text()}" is not a value like 50m or 4.7k.'
            else:
                if value < 0 and not name.startswith("V"):
                    problem = "it cannot be negative."
                elif value == 0 and not self.extra and name in ("R", "F"):
                    problem = "it must be above zero."
                elif value > 1 and name in ("Duty", "Pos"):
                    problem = "it goes from 0 to 1."
                else:
                    continue
            self.problem.setText(f"{name}: {problem}")
            edit.setFocus()
            return
        self.accept()

    def line(self) -> str:
        """The new SpiceLine. What the dialog does not know stays in it."""
        rest = self.comp.get("SpiceLine")
        for name in self.edits:
            rest = re.sub(rf"(?<!\S){name}\s*=\s*(\{{[^}}]*\}}|\S+)", "", rest, flags=re.I)
        given = [f"{name}={plain_value(edit.text())}" for name, edit in self.edits.items()
                 if edit.text().strip()]
        return " ".join([*rest.split(), *given])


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


# {title: what it puts into the text}
COMMANDS = {
    "Parameter, used as {R} in a value": ".param R=10k",
    "Model of a diode, transistor or switch": ".model MyDiode D(Is=1n Rs=0.1 Bv=50)",
    "Starting voltage": ".ic V(out)=0",
    "Coupled inductors (transformer)": "K1 L1 L2 1",
    "Models from a file": ".include models.lib",
    "Accuracy": ".options reltol=1e-4",
    "Temperature in °C": ".temp 50",
    "Simulation time": ".tran 10m",
}
OTHER_ANALYSES = (".ac", ".dc", ".op", ".noise", ".tf", ".step", ".four", ".meas", ".measure", ".pz")


class TextDialog(QDialog):
    """A comment, or netlist commands (SPICE directives)."""

    def __init__(self, parent: QWidget, directive: bool, item: Text | None = None,
                 has_tran: bool = False) -> None:
        super().__init__(parent)
        self.has_tran = has_tran
        box = QVBoxLayout(self)
        self.kind = QComboBox()         # an existing text can become the other kind
        self.kind.addItems(["Comment", "Netlist command"])
        self.kind.setCurrentIndex(int(directive))
        self.kind.setVisible(item is not None)
        self.kind.currentIndexChanged.connect(self._show_kind)
        box.addWidget(self.kind)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color: #aab2bd;")
        box.addWidget(self.note)
        self.examples = QComboBox()
        self.examples.addItems(["Insert an example...", *COMMANDS])
        self.examples.activated.connect(self._insert)
        box.addWidget(self.examples)
        self.edit = QPlainTextEdit(item.text if item else "")
        self.edit.setMinimumSize(420, 140)
        box.addWidget(self.edit)
        self.problem = QLabel()
        self.problem.setWordWrap(True)
        self.problem.setStyleSheet("color: #ff4d4d;")
        box.addWidget(self.problem)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._check)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        self._show_kind()
        self.edit.setFocus()

    @property
    def directive(self) -> bool:
        return self.kind.currentIndex() == 1

    @property
    def text(self) -> str:
        return self.edit.toPlainText().strip()

    def _show_kind(self) -> None:
        self.setWindowTitle("Netlist Command" if self.directive else "Comment")
        self.note.setText("Goes into the netlist as it is, one command per line."
                          if self.directive else "Only a note in the drawing. "
                          "The simulation ignores it.")
        self.examples.setVisible(self.directive)
        self.problem.clear()

    def _insert(self, index: int) -> None:
        if index:
            text = self.text
            command = COMMANDS[self.examples.itemText(index)]
            self.edit.setPlainText(f"{text}\n{command}" if text else command)
            self.edit.moveCursor(QTextCursor.End)
            self.examples.setCurrentIndex(0)
        self.edit.setFocus()

    def _check(self) -> None:
        problem = self._wrong_command() if self.directive else ""
        self.problem.setText(problem)
        if not problem:
            self.accept()

    def _wrong_command(self) -> str:
        trans = 0
        for line in filter(None, map(str.strip, self.text.split("\n"))):
            word = line.split()[0].lower()
            trans += word == ".tran"
            if word in OTHER_ANALYSES:
                return f"{word} is not supported yet. SimpleSpice runs .tran simulations."
            if not (re.match(r"\.[a-z]", word) or word[0] in "+*;"
                    or (word[0].isalpha() and len(line.split()) > 2)):
                return (f'"{line}" is not a command. Commands start with a dot, such as .param; '
                        "a part line needs a name, its nets and a value.")
        if trans > 1 or trans and self.has_tran:
            return "The drawing already has a .tran command. Double-click that one to change it."
        return ""
