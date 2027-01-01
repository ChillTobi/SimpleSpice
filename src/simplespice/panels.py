"""The list of parts, and the properties of what is selected in the drawing."""

from __future__ import annotations

import re
from pathlib import Path

from PyQt5.QtCore import QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QTextCursor
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import sources
from .canvas import SchematicView, symbol_icon
from .chooser import Chooser, amount
from .heat import USUAL, thermal
from .heat import settings as heat_settings
from .heatsink import PACKAGES
from .library import KINDS, SPECS, Part, library, symbols
from .logic import PARASITIC, NetlistError, number, temperature_line, temperature_text
from .schematic import (
    Component,
    Coupling,
    Flag,
    Text,
    Wire,
    plain_value,
    shown_name,
    sweep_name,
)
from .scope import MAX_TICKS, ScopeView, user_ticks
from .sweep import is_step
from .sweep import parse as parse_step
from .theme import icon
from .tolerance import group_of, parse_spec
from .units import si, si_number

LOGIC = {"Vhigh": "1", "Vlow": "0", "Td": "0", "Trise": "0", "Rout": "1"}
LINE = {"Td": "50n", "Z0": "50"}
LOGIC_MORE = {"SCHMITT": {"Vt": "0.5", "Vh": "0"}, "SRFLOP": {"IC": "0"}, "DFLOP": {"IC": "0"}}
LABELS = {
    "Vhigh": "High level (V)", "Vlow": "Low level (V)", "Td": "Delay (s)",
    "Trise": "Rise time (s)", "Rout": "Output resistance", "Vt": "Threshold (V)",
    "Vh": "Hysteresis ± (V)", "IC": "Start level (0/1)", "Ron": "On resistance",
    "Roff": "Off resistance", "Ton": "Closes at (s)", "Toff": "Opens at (s)",
    "VCC": "Supply voltage (V)", "F": "Frequency (Hz)", "R": "Resistance (Ω)",
    "Duty": "Duty cycle while D is open (0 to 1)", "Pos": "Position while S is open (0 to 1)",
    "Vz": "Zener voltage (V)", "Iz": "at the current (A)", "Rz": "Resistance there (Ω)",
    "Z0": "Impedance Z0 (Ω)", "Len": "Length (m)", "VF": "Velocity factor (0 to 1)",
    "Loss": "Loss (dB/m)", "Floss": "Loss is at the frequency (Hz)",
    "TanD": "Loss factor of the insulation, tan δ", "W": "Width of the trace (m)",
    "H": "Height above ground (m)", "Er": "Permittivity εr of the board",
    "CTR": "Current transfer ratio at 10 mA", "Igt": "Gate current that switches it on (A)",
    "Ih": "Holding current (A)", "Vdrm": "Largest voltage (V)", "Vf": "Forward voltage (V)",
    "If": "at the current (A)", "Vr": "Largest reverse voltage (V)", "R25": "Resistance at 25 °C (Ω)",
    "Beta": "β value", "Tref": "Switching temperature (°C)", "Lux": "Light (lux)",
    "R10": "Resistance at 10 lux (Ω)", "Gamma": "Slope γ", "V1": "Voltage at 1 mA (V)",
    "K": "Exponent K", "Rs": "Series resistance (Ω)", "I2t": "Melting energy I²t (A²s)",
    "Cm": "Motional capacitance (F)", "C0": "Parallel capacitance (F)", "Ri": "Inner resistance (Ω)",
    "Th": "Thermal time (s)", "Aol": "Open-loop gain", "GBW": "Bandwidth (Hz)", "SR": "Slew rate (V/s)",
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


def _wrap(label: QLabel) -> None:
    """Use the whole width of a form, and as many lines as the text needs."""
    label.setWordWrap(True)
    policy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.MinimumExpanding)
    policy.setHeightForWidth(True)
    label.setSizePolicy(policy)


class PartList(QWidget):
    """All parts of the library, by category. A click starts to place one."""

    chosen = pyqtSignal(object)
    edit_requested = pyqtSignal(str)
    remove_requested = pyqtSignal(str)

    def __init__(self) -> None:
        super().__init__()
        box = QVBoxLayout(self)
        box.setContentsMargins(4, 4, 4, 4)
        self.search = QLineEdit()
        self.search.setToolTip("The list shows the generic types. The search finds every part")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(14)
        self.tree.setIconSize(QSize(24, 24))
        self.tree.setMinimumWidth(220)
        box.addWidget(self.search)
        box.addWidget(self.tree)
        self.tree.itemClicked.connect(self._clicked)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        self.fill()

    def _menu(self, place) -> None:
        """Right-click on a part that the user has drawn."""
        item = self.tree.itemAt(place)
        key = item.data(0, Qt.UserRole) if item else None
        if key not in library().designs:
            return
        menu = QMenu(self)
        menu.addAction("Edit Part...", lambda: self.edit_requested.emit(key))
        menu.addAction("Remove Part...", lambda: self.remove_requested.emit(key))
        menu.exec_(self.tree.viewport().mapToGlobal(place))

    def fill(self) -> None:
        self.search.setPlaceholderText(f"Search all {len(library().parts)} parts")
        self.tree.clear()
        icons = {}                          # many parts share a symbol, and drawing one takes time
        for category, parts in library().categories.items():
            top = QTreeWidgetItem(self.tree, [category])
            top.setFlags(Qt.ItemIsEnabled)
            for part in parts:
                item = QTreeWidgetItem(top, [part.title])
                if part.symbol not in icons:
                    icons[part.symbol] = symbol_icon(part.symbol)
                item.setIcon(0, icons[part.symbol])
                item.setToolTip(0, part.info or part.title)
                item.setData(0, Qt.UserRole, part.id)
            top.setExpanded(category in ("Passive", "Sources"))
        self._filter(self.search.text())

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
                hit = all(w in hay for w in words) if words else is_type(part)
                item.setHidden(not hit)
                count += hit
            top.setHidden(not count)
            if words:
                top.setExpanded(True)


def is_type(part: Part) -> bool:
    """Offered in the menus: of a component type only the generic part."""
    return not part.kind or KINDS[part.kind].generic == part.id or part.id in library().designs


class ComponentPanel(QScrollArea):
    """Shows and changes the selected part. Every change is one undo step."""

    details_requested = pyqtSignal(object)
    coupling_requested = pyqtSignal(object)
    sweep_requested = pyqtSignal(object)
    tolerance_requested = pyqtSignal(object)
    sink_requested = pyqtSignal(object)
    problem = pyqtSignal(str)
    download_requested = pyqtSignal(object, str)    # component, part whose model is wanted
    model_requested = pyqtSignal(object, str)       # component, component type
    remove_requested = pyqtSignal(object)
    edit_requested = pyqtSignal(str)                # a part from the part editor

    def __init__(self, view: SchematicView) -> None:
        super().__init__()
        self.view = view
        self.setWidgetResizable(True)
        self.setMinimumWidth(260)
        self.fields: dict[str, QWidget] = {}
        self._first: QWidget | None = None
        self.chooser: Chooser | None = None
        self._choosing: int | None = None       # the component whose list is open
        self._searches: dict[str, dict] = {}    # what was searched, by component type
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
        self.fields, self._first, self.chooser = {}, None, None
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
        self.place_of_list = QVBoxLayout()
        box.addLayout(self.place_of_list)
        self.more = QFormLayout()               # below the list of components
        self.more.setLabelAlignment(Qt.AlignRight)
        self.more.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        box.addLayout(self.more)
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
        button = self.fields.get("Choose Component")
        if self._first is None and button is not None:
            if not button.isChecked():
                button.click()
            elif self.chooser is not None:
                self.chooser.search.setFocus()
        elif self._first is not None:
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
            self._which(comp, part)
            self.form = self.more
        if part and part.id in library().designs:
            self._drawn(part)
        letter = symbol.prefix[:1].upper()
        value = comp.get("Value")
        if library().has_temperature(value):
            own = self.view.document.part_lines("temperature").get(shown_name(comp).lower(), "")
            field = self._line("Temperature (°C)", own, lambda text: self._own_temperature(comp, text),
                               "as the circuit")
            field.setToolTip("Only of this part. Several, such as -50 25 150, or -50 to 150 step 25, "
                             "are simulated one after the other. That of the whole circuit is in "
                             "Simulation, Settings")
        if letter in "VI":
            self._source(comp)
        elif letter in "FH":
            self._current_controlled(comp, value)
        elif letter == "A":
            known = LOGIC | LOGIC_MORE.get(comp.get("SpiceModel").upper(), {})
            self._parameters(comp, known, "Value")
        elif letter == "T":
            self._parameters(comp, LINE, "Value")
        elif letter == "X" and value.lower() in library().models:
            self._parameters(comp, library().parameters(value), "SpiceLine")
        elif letter in VALUES:
            self._first = self._line(VALUES[letter], value, lambda text: self._set(comp, "Value", text))
        elif part is None or not part.family:
            self._first = self._line("Value", value, lambda text: self._set(comp, "Value", text))
        if letter in "RCLEGVIXT":
            swept = [line for line in self.view.document.sweeps()
                     if re.search(rf"\s{re.escape(sweep_name(comp))}_", line, re.I)]
            button = QPushButton("Change the Sweep..." if swept else "Sweep a Value...")
            button.setToolTip("Simulates the circuit with several values of this part, and shows "
                              "all curves together")
            button.clicked.connect(lambda: self.sweep_requested.emit(comp))
            self.form.addRow(button)
            self.fields["Sweep"] = button
        self._tolerance(comp, part)
        known = parasitics(comp)
        if known:
            button = QPushButton(", ".join(f"{name} = {value}" for name, _, _, value in known
                                           if value) or "None")
            button.setToolTip("Change them here, or with a right-click on the part")
            button.clicked.connect(lambda: self.details_requested.emit(comp))
            self.form.addRow("Parasitics:", button)
            self.fields["Parasitics"] = button

        if letter == "L":
            coupling = self.view.document.coupling_of(comp)
            text = "None"
            if coupling:
                others = [c for c in coupling.coils if c.lower() != comp.name.lower()]
                text = f"{', '.join(others)} (k = {coupling.factor})"
            button = QPushButton(text)
            button.setToolTip("Couple this inductor with others, as in a transformer")
            button.clicked.connect(lambda: self.coupling_requested.emit(comp))
            self.form.addRow("Coupled with:", button)
            self.fields["Coupled with"] = button

    def _tolerance(self, comp: Component, part: Part | None) -> None:
        """For the worst case: of the value itself, and a dialog for all others."""
        document = self.view.document
        found, main = document.tolerable(comp)
        if not found:
            return
        given = document.tolerances(comp)
        if main is not None:
            group = group_of(comp.definition.prefix[:1].upper(), part.category if part else "")
            usual = document.part_lines("tolerance").get(group, "") if group else ""
            field = self._line("Tolerance", given.get("", given.get(main, "")),
                               lambda text: self._set_tolerance(comp, main, text),
                               f"{usual} (all {group})" if usual else "none")
            field.setToolTip("For the worst case and Monte Carlo (F8): 1%, -20%/+80%, or the limits "
                             "themselves, such as 95..110. 0 means exact")
        others = [f"{found[key].key} {text}" for key, text in given.items() if key not in ("", main)
                  and key in found]
        if len(found) > (main is not None):
            button = QPushButton(", ".join(others) or ("More Tolerances..." if main is not None
                                                       else "Tolerances..."))
            button.setToolTip("Tolerances of the values of this part and its model, such as the gain of "
                              "a transistor, for the worst case and Monte Carlo (F8)")
            button.clicked.connect(lambda: self.tolerance_requested.emit(comp))
            self.form.addRow(button)
            self.fields["Tolerances"] = button

    def _set_tolerance(self, comp: Component, main: str, text: str) -> None:
        try:
            spec = str(parse_spec(text)) if text else ""
        except ValueError as exc:
            self.refresh()
            self.problem.emit(str(exc))
            return
        given = self.view.document.tolerances(comp)
        given.pop(main, None)
        self.view.document.set_tolerances(comp, {"": spec, **{k: v for k, v in given.items() if k}})
        self._changed()

    def _drawn(self, part: Part) -> None:
        """Who made a part from the part editor, and the way back to it."""
        for label, text in (("Type:", "" if part.kind else part.type), ("Library:", part.category),
                            ("Author:", part.author), ("Date:", part.date)):
            if text:
                shown = QLabel(text)
                shown.setTextFormat(Qt.PlainText)
                self.form.addRow(label, shown)
        button = QPushButton("Edit Part")
        button.setToolTip("Opens the part editor")
        button.clicked.connect(lambda: self.edit_requested.emit(part.id))
        self.form.addRow(button)
        self.fields["Edit Part"] = button

    def _which(self, comp: Component, part: Part) -> None:
        """The component type and the component, and the list to choose another one from."""
        kinds = library().kinds(part)
        if len(kinds) > 1:
            entries = [(kind, KINDS[kind].generic) for kind in kinds]
            self._choice("Type", entries, KINDS[part.kind].generic,
                         lambda key: self._exchange(comp, key))
        elif not part.kind:
            self.form.addRow("Type:", QLabel(part.category))
        label = QLabel(part.title)
        label.setStyleSheet("font-weight: bold;")
        _wrap(label)
        self.form.addRow("Component:", label)
        self.fields["Component"] = label
        values = [f"{SPECS[k].label} {amount(v, SPECS[k].unit)}" for k, v in part.specs.items()]
        if values:
            label = QLabel(", ".join(values))
            _wrap(label)
            label.setToolTip("Typical values from the datasheet, and the limits for voltage and "
                             "current")
            self.form.addRow("Data:", label)
        self._thermal(comp, part)
        base = part.base or part.id
        offer = library().offers.get(base)
        if offer:
            other = library().own_id(base, offer.maker)
            here = other in library().parts
            combo = self._choice("Model from", [
                ("SimpleSpice", base), (offer.maker + ("" if here else " (download)"), other)],
                part.id, lambda key: self._exchange(comp, key) if key in library().parts
                else self.download_requested.emit(comp, base))
            combo.setToolTip(f"{offer.maker} has a model of this part on its site. It is downloaded "
                             "to this computer; the maker's license terms apply")
        button = QPushButton("Choose Component")
        button.setCheckable(True)
        button.setToolTip("Opens the list of components, with a search")
        button.setChecked(self._choosing == comp.id)
        button.toggled.connect(lambda on: self._show_list(comp, part, on, True))
        self.form.addRow(button)
        self.fields["Choose Component"] = button
        if part.source and not offer and part.id not in library().designs:
            remove = QPushButton("Remove This Model")
            remove.setToolTip("Takes the model out of the library on this computer")
            remove.clicked.connect(lambda: self.remove_requested.emit(comp))
            self.form.addRow(remove)
            self.fields["Remove This Model"] = remove
        self._show_list(comp, part, button.isChecked(), False)

    def _show_list(self, comp: Component, part: Part, on: bool, clicked: bool) -> None:
        self._choosing = comp.id if on else None
        if self.chooser is not None:
            self.place_of_list.removeWidget(self.chooser)
            self.chooser.deleteLater()
            self.chooser = None
        if not on:
            return
        parts = library().alternatives(part)
        state = self._searches.setdefault(part.kind or part.family, {})
        self.chooser = Chooser(parts, part.id, state)
        self.chooser.chosen.connect(
            lambda key: self._exchange(comp, key) if key != part.id else None)
        self.chooser.add_requested.connect(lambda: self.model_requested.emit(comp, part.kind))
        self.place_of_list.addWidget(self.chooser)
        if clicked:
            self.chooser.search.setFocus()

    def _source(self, comp: Component) -> None:
        unit = "V" if comp.definition.prefix.upper().startswith("V") else "A"
        split = sources.split_ac(comp.get("Value"), comp.get("Value2"))
        value, amplitude, phase = split or (comp.get("Value"), "", "")
        self._time_function(comp, value, unit)
        if split is None:
            self._line("More", comp.get("Value2"), lambda text: self._set(comp, "Value2", text))
            return

        def change(size: str, angle: str) -> None:
            comp.attributes["Value"] = value
            self._set(comp, "Value2", f"AC {size or 1} {angle}".strip() if size or angle else "")

        self._line(f"AC amplitude ({unit})", amplitude, lambda text: change(text, phase), "none")
        self._line("AC phase (°)", phase, lambda text: change(amplitude, text), "0")

    def _time_function(self, comp: Component, value: str, unit: str) -> None:
        def store(text: str) -> None:
            if sources.split_ac(comp.get("Value"), "") != (comp.get("Value"), "", ""):
                # AC stands behind the first value, and has to stay
                _, size, angle = sources.split_ac(comp.get("Value"), "")
                comp.attributes["Value2"] = f"AC {size} {angle}".strip()
            self._set(comp, "Value", text)

        parsed = sources.parse(value)
        entries = [(title, name) for name, (title, _) in sources.FORMS.items()]
        if parsed is None:
            entries.append(("Other", "OTHER"))
        form = parsed[0] if parsed else "OTHER"

        def change_form(name: str) -> None:
            if name in sources.FORMS and name != form:
                values = [d for _, d in sources.FORMS[name][1]]
                store(sources.build(name, values))

        self._choice("Shape", entries, form, change_form)
        if parsed is None:
            self._first = self._line("Value", value, lambda text: store(text))
            return
        values = list(parsed[1])
        for i, (label, _default) in enumerate(sources.FORMS[form][1]):
            def change(text: str, i: int = i) -> None:
                values[i] = text
                store(sources.build(form, values))
            if label in ("Value", "Low level", "High level", "Offset", "Amplitude"):
                label += f" ({unit})"
            edit = self._line(label, values[i], change)
            self._first = self._first or edit
            if label == "File":
                edit.setPlaceholderText("points.txt, signals.csv or sound.wav")
                edit.setToolTip("A text or CSV file with a time and a value in each line, or a WAV "
                                "file, whose loudest sound is 1 V. Its folder is that of the drawing.")
                look = edit.addAction(icon("open"),
                                      QLineEdit.TrailingPosition)
                look.setToolTip("Choose a file")
                look.triggered.connect(
                    lambda _=False, change=change, edit=edit: self._choose_file(edit, change))

    def _choose_file(self, edit: QLineEdit, change) -> None:
        """Keeps the name only, if the file is in the folder of the drawing or below it."""
        folder = symbols().drawing_folder
        start = (folder or Path.home()) / edit.text()
        path, _ = QFileDialog.getOpenFileName(
            self, "File of the source", str(start),
            "Signals (*.txt *.csv *.tsv *.dat *.wav);;All files (*)")
        if not path:
            return
        if folder is not None and Path(path).is_relative_to(folder):
            path = Path(path).relative_to(folder).as_posix()
        edit.setText(path)
        change(path)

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
        supplied = comp.part is None or comp.part.id not in library().designs

        for key, default in known.items():
            def change(new: str, key: str = key) -> None:
                name = names.get(key.lower(), key)
                pairs.pop(name, None)
                if new:
                    pairs[name] = new
                self._set(comp, attribute, " ".join(f"{k}={v}" for k, v in pairs.items()))
            edit = self._line(LABELS.get(key, key) if supplied else key, given.get(key.lower(), ""),
                              change, default)
            self._first = self._first or edit

    # -- changes --------------------------------------------------------------------
    def _set(self, comp: Component, attribute: str, value: str) -> None:
        comp.attributes[attribute] = value
        self._changed()

    def _thermal(self, comp: Component, part: Part) -> None:
        """The package and the heat sink."""
        origin = part if part.thermal or not part.base else library().parts[part.base]
        if not origin.thermal:
            return
        document, name = self.view.document, shown_name(comp)
        settings = heat_settings("\n".join(document._lines()))
        data = thermal(name, part.value, settings)
        if data is None:
            return
        entries = [(f"{origin.package} (datasheet)", "")] + [
            (title, title) for title in PACKAGES if title != origin.package]
        combo = self._choice("Package", entries, settings.packages.get(name.lower(), ""),
                             lambda key: self._package(comp, key))
        combo.setToolTip("Gives the thermal resistance. The usual package has the values of the "
                         "datasheet, the others typical ones")
        label = QLabel(f"Air {data.air:g}, case {data.case:g} K/W\nUp to {data.limit:g} °C")
        label.setWordWrap(True)
        label.setToolTip("With 1 W, the chip gets that much warmer than the air: without a heat "
                         "sink, or than the case with one")
        self.form.addRow("Thermal:", label)
        self.fields["Thermal"] = label
        button = QPushButton(data.sink.brief() if data.sink else "None")
        button.setToolTip("Material, dimensions, surface, and the layer between the part and the "
                          "heat sink")
        button.clicked.connect(lambda: self.sink_requested.emit(comp))
        self.form.addRow("Heat sink:", button)
        self.fields["Heat sink"] = button

    def _own_temperature(self, comp: Component, text: str) -> None:
        try:
            line = temperature_line(text)
        except NetlistError as exc:
            self.refresh()
            self.problem.emit(str(exc))
            return
        self.view.document.set_part_line("temperature", shown_name(comp), temperature_text(line) or None)
        self._changed()

    def _package(self, comp: Component, key: str) -> None:
        self.view.document.set_part_line("package", shown_name(comp), key or None)
        self._changed()

    def _rename(self, comp: Component, name: str) -> None:
        name = re.sub(r"\s+", "_", name)
        others = {c.name.lower() for c in self.view.document.components if c is not comp}
        if name and name.lower() not in others:
            before = comp.name
            old, swept = shown_name(comp), sweep_name(comp)
            comp.attributes["InstName"] = name
            self.view.document.rename_part_lines(old, shown_name(comp))
            self.view.document.rename_sweep(comp, swept, sweep_name(comp))
            if comp in self.view.document.inductors():
                self.view.document.rename_coil(before, name)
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


ABOVE_ZERO = {"R", "F", "Z0", "Len", "VF", "Floss", "W", "H"}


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
                elif value == 0 and not self.extra and name in ABOVE_ZERO:
                    problem = "it must be above zero."
                elif value <= 1 and name == "Er":
                    problem = "it must be above 1, that of air."
                elif value > 1 and name in ("Duty", "Pos", "VF"):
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


class AnalysisDialog(QDialog):
    """The settings of the simulation, the .tran or .ac line."""

    STEPS = (("Points per decade", "dec"), ("Points per octave", "oct"), ("Points in total", "lin"))

    def __init__(self, parent: QWidget, text: str, temperature: str = "",
                 heating: bool = False) -> None:
        """text: the directive. Its simulation is shown; the settings of the other kind come
        from a line that is switched off with ;
        temperature: as from Schematic.temperature()"""
        super().__init__(parent)
        self.setWindowTitle("Simulation Settings")
        lines = {m[2].lower(): m[0] for m in reversed(list(ANALYSIS.finditer(text)))}
        active = next((m[2].lower() for m in ANALYSIS.finditer(text) if not m[1]), "tran")
        words = lines.get("tran", "").split()[1:]
        numbers = [w for w in words if w[:1].isdigit() or w[:1] == "."]
        stop = numbers[0] if len(numbers) == 1 else numbers[1] if len(numbers) > 1 else "10m"
        start = numbers[2] if len(numbers) > 2 else "0"
        step = numbers[3] if len(numbers) > 3 else ""
        box = QVBoxLayout(self)
        form = QFormLayout()
        self.kind = QComboBox()
        self.kind.addItem("Signals over time (.tran)", "tran")
        self.kind.addItem("Frequency response (.ac)", "ac")
        form.addRow("Simulation:", self.kind)
        box.addLayout(form)
        time = QWidget()
        form = QFormLayout(time)
        self.stop, self.start, self.step = QLineEdit(stop), QLineEdit(start), QLineEdit(step)
        self.step.setPlaceholderText("automatic")
        self.begin = QComboBox()
        self.begin.addItems(["Operating point", "Everything at zero"])
        self.begin.setCurrentIndex(int("uic" in (w.lower() for w in words)))
        form.addRow("Stop time (s):", self.stop)
        form.addRow("Record from (s):", self.start)
        form.addRow("Largest time step (s):", self.step)
        form.addRow("Start with:", self.begin)
        words = lines.get("ac", "").split()[1:]
        words = words if len(words) == 4 else ["dec", "100", "10", "1Meg"]
        sweep = QWidget()
        form = QFormLayout(sweep)
        self.first, self.last, self.points = (QLineEdit(words[i]) for i in (2, 3, 1))
        self.steps = QComboBox()
        for title, name in self.STEPS:
            self.steps.addItem(title, name)
        self.steps.setCurrentIndex(max(0, self.steps.findData(words[0].lower())))
        form.addRow("First frequency (Hz):", self.first)
        form.addRow("Last frequency (Hz):", self.last)
        form.addRow("Steps:", self.steps)
        form.addRow("Number of points:", self.points)
        note = QLabel("The source at the input needs an AC amplitude, usually 1. Then the "
                      "signals are the gain. Set it in the properties of the source.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #aab2bd;")
        form.addRow(note)
        self.pages = QStackedWidget()
        self.pages.addWidget(time)
        self.pages.addWidget(sweep)
        box.addWidget(self.pages)
        more = QWidget()
        form = QFormLayout(more)
        self.temperature = QLineEdit(temperature)
        self.temperature.setPlaceholderText(f"{USUAL:g}")
        self.temperature.setToolTip("Of the air around the parts. Several, such as -50 25 150, or "
                                    "-50 to 150 step 25, are simulated one after the other")
        self.heating = QCheckBox("Transistors and diodes warm up by their own loss")
        self.heating.setChecked(heating)
        self.heating.setToolTip("Finds the temperature that a part has in the long run, and "
                                "simulates it that hot. Set heat sinks in the properties of a part")
        form.addRow("Temperature (°C):", self.temperature)
        form.addRow(self.heating)
        box.addWidget(more)
        self.kind.currentIndexChanged.connect(
            lambda at: self.heating.setEnabled(self.kind.itemData(at) == "tran"))
        self.kind.currentIndexChanged.connect(self.pages.setCurrentIndex)
        self.kind.setCurrentIndex(self.kind.findData(active))
        self.problem = QLabel()
        self.problem.setWordWrap(True)
        self.problem.setStyleSheet("color: #ff4d4d;")
        box.addWidget(self.problem)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._check)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)

    def _check(self) -> None:
        try:
            if self.kind.currentData() == "ac":
                first, last = number(self.first.text()), number(self.last.text())
                points = number(self.points.text())
                if not 0 < first <= last:
                    raise NetlistError("The frequencies must be above zero, the last above the first.")
                if points < 1 or points != int(points):
                    raise NetlistError("The number of points must be a whole number above zero.")
            else:
                stop, start = number(self.stop.text()), number(self.start.text() or "0")
                step = number(self.step.text()) if self.step.text().strip() else 1.0
                if not 0 <= start < stop:
                    raise NetlistError("The stop time must be later than the start.")
                if step <= 0:
                    raise NetlistError("The time step must be above zero.")
            temperature_line(self.temperature.text())
        except ValueError as exc:
            self.problem.setText(str(exc))
            return
        self.accept()

    def line(self) -> str:
        if self.kind.currentData() == "ac":
            return " ".join([".ac", self.steps.currentData(),
                             *(w.text().strip() for w in (self.points, self.first, self.last))])
        stop, start, step = (w.text().strip() for w in (self.stop, self.start, self.step))
        text = f".tran 0 {stop} {start or 0}" + (f" {step}" if step else "")
        if not step and start in ("", "0"):
            text = f".tran {stop}"
        return text + (" uic" if self.begin.currentIndex() else "")


class AxesPanel(QWidget):
    """The start, the end and the ticks of every axis of the plot, to be set by the user."""

    TIP = "A number such as 5, 2.5m or 10k. Enter takes it.\np n u m k M G: m is milli, M is mega"
    STYLE = "padding: 4px 5px;"
    TICKS = "The distance between two ticks, such as 2 or 500m. Empty: automatic"

    def __init__(self) -> None:
        super().__init__()
        box = QVBoxLayout(self)
        box.setContentsMargins(8, 8, 8, 8)
        self.setMinimumWidth(370)       # as with the rows, so that nothing moves when they come
        self.hint = QLabel("Run a simulation first")
        self.hint.setStyleSheet("color: #aab2bd;")
        self.hint.setWordWrap(True)
        self.grid = QGridLayout()
        self.all = QPushButton("All Automatic")
        self.all.clicked.connect(self._all_automatic)
        box.addWidget(self.hint)
        box.addLayout(self.grid)
        box.addWidget(self.all, 0, Qt.AlignLeft)
        box.addStretch(1)
        self.scope: ScopeView | None = None
        self.rows: dict[tuple[int, str], tuple[QLineEdit, QLineEdit, QLineEdit,
                                              QPushButton]] = {}
        self._titles: list[str] = []

    def follow(self, scope: ScopeView) -> None:
        """Show the axes of this screen."""
        if scope is not self.scope:
            if self.scope is not None:
                self.scope.view_changed.disconnect(self.refresh)
            self.scope = scope
            scope.view_changed.connect(self.refresh)
        self.refresh()

    # the time or frequency axis has the key (-1, "")
    def _axes(self) -> dict[tuple[int, str], tuple[str, str, float, float, float | None, bool,
                                                   bool]]:
        """{key: (title, unit, from, to, distance of the ticks, logarithmic?, automatic?)}"""
        scope = self.scope
        if not scope.has_data or not scope.traces:
            return {}
        axes = {(-1, ""): ("Temperature" if scope.temperature else
                           "Frequency" if scope.frequency else "Time",
                           scope.axis_unit, scope.t0, scope.t1,
                           scope.step, scope.log_x,
                           scope.shows_everything and scope.step is None)}
        panes = scope.layout_panes()[0]
        numbers = {view: n for n, view in enumerate(
            dict.fromkeys(p.view for p in panes if p.view >= 0), 1)}
        for pane in panes:
            title = {"V": "Voltage", "A": "Current", "W": "Power", "°": "Phase",
                     "": "Value"}.get(pane.unit, "Math")
            if len(numbers) > 1 and pane.view >= 0:
                title = f"View {numbers[pane.view]}"
            unit, low, high = pane.unit, pane.low, pane.high
            if pane.scale == "log":
                low, high = 10 ** low, 10 ** high
            elif pane.scale == "dB":
                unit = "dB"
            view = scope.view(pane.view)
            axes[pane.view, pane.unit] = (
                title, unit, low, high, view.steps.get(pane.unit), pane.scale == "log",
                pane.unit not in view.ranges and pane.unit not in view.steps)
        return axes

    def refresh(self) -> None:
        axes = self._axes()
        self.hint.setVisible(not axes)
        self.all.setVisible(bool(axes))
        titles = [f"{title} ({unit})" if unit else title for title, unit, *_ in axes.values()]
        if list(axes) != list(self.rows) or titles != self._titles:
            self._build(axes, titles)
        for key, (_, unit, low, high, step, logarithmic, automatic) in axes.items():
            start, end, distance, button = self.rows[key]
            for field, value in ((start, low), (end, high), (distance, step)):
                if not (field.hasFocus() and field.isModified()):       # being written
                    if value is None or field is distance and logarithmic:
                        field.setText("")
                    else:
                        field.setText(f"{value:.4g}" if unit in ("dB", "°", "°C") else
                                      si(value, "", 4).replace(" ", ""))
                    field.setCursorPosition(0)          # the sign is in view
                    self._mark(field, "")
            distance.setEnabled(not logarithmic)        # its ticks are the decades
            distance.setPlaceholderText("log" if logarithmic else "auto")
            button.setEnabled(not automatic)

    def _build(self, axes: dict, titles: list[str]) -> None:
        while self.grid.count():
            old = self.grid.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        self.rows, self._titles = {}, titles
        for column, text in enumerate(("", "From", "To", "Ticks") if axes else ()):
            self.grid.addWidget(QLabel(text), 0, column)
        for row, (key, title) in enumerate(zip(axes, titles), 1):
            start, end, distance = fields = QLineEdit(), QLineEdit(), QLineEdit()
            for field in fields:
                field.setMinimumWidth(70)        # -420.5m
                field.setStyleSheet(self.STYLE)
                field.setToolTip(self.TICKS if field is distance else self.TIP)
                field.editingFinished.connect(lambda k=key, f=field: self._entered(k, f))
            button = QPushButton("Auto")
            button.setToolTip("Show everything")
            button.setStyleSheet("padding: 4px 6px;")
            button.clicked.connect(lambda _c=False, k=key: self._automatic(k))
            self.rows[key] = start, end, distance, button
            for column, widget in enumerate((QLabel(title + ":"), *fields, button)):
                self.grid.addWidget(widget, row, column)

    def _mark(self, field: QLineEdit, problem: str) -> None:
        field.setStyleSheet(self.STYLE + ("border: 1px solid #ff4d4d;" if problem else ""))
        ticks = any(field is row[2] for row in self.rows.values())
        field.setToolTip(problem or (self.TICKS if ticks else self.TIP))

    def _entered(self, key: tuple[int, str], field: QLineEdit) -> None:
        if not field.isModified() or key not in (axes := self._axes()):
            return
        _, unit, low, high, _, logarithmic, _ = axes[key]
        column = self.rows[key].index(field)
        problem = ""
        try:
            value = None if column == 2 and not field.text().strip() else \
                si_number(field.text(), unit)
            if column < 2:
                low, high = (value, high) if column == 0 else (low, value)
            if column == 2:
                if value is not None and value <= 0:
                    problem = "The distance of the ticks has to be above 0"
                elif value is not None and (high - low) / value > MAX_TICKS:
                    problem = f"These are more than {MAX_TICKS} ticks"
                elif value is not None and user_ticks(low, high, value, 1) is None:
                    problem = "The axis is too short for two of these ticks"
            elif low >= high:
                problem = "The start has to be below the end"
            elif logarithmic and low <= 0:
                problem = "A logarithmic axis starts above 0"
        except ValueError:
            problem = f'"{field.text()}" is not a number'
        self._mark(field, problem)
        if problem:
            return
        field.setModified(False)
        if column == 2:
            self.scope.set_step(*key, value)
        elif key == (-1, ""):
            self.scope.set_time(low, high)
        else:
            self.scope.set_range(*key, low, high)

    def _all_automatic(self) -> None:
        self.scope.clear_steps()
        self.scope.fit()

    def _automatic(self, key: tuple[int, str]) -> None:
        self.scope.set_step(*key, None)
        if key == (-1, ""):
            self.scope.set_time(self.scope.first, self.scope.tstop)
        else:
            self.scope.set_range(*key)

    def edit(self, view: int, unit: str) -> None:
        """Go to the numbers of an axis."""
        if (view, unit) in self.rows:
            self.rows[view, unit][0].setFocus()
            self.rows[view, unit][0].selectAll()


class CouplingDialog(QDialog):
    """Which inductors share a core, and how well they are coupled."""

    def __init__(self, parent: QWidget, coils: list[Component], chosen: set[str],
                 coupling: Coupling | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Couple Inductors" if coupling is None else f"Coupling {coupling.name}")
        self.removed = False
        box = QVBoxLayout(self)
        note = QLabel("Inductors on the same core form a transformer. A dot marks the start of "
                      "each winding; flip an inductor to turn its winding around.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #aab2bd;")
        box.addWidget(note)
        self.checks: dict[str, QCheckBox] = {}
        self.sizes: dict[str, float | None] = {}
        for coil in coils:
            name = coil.name if coil.name[:1].upper() == "L" else f"L{coil.name}"
            check = QCheckBox(f"{name} = {coil.get('Value')}")
            check.setChecked(name.lower() in {c.lower() for c in chosen})
            check.toggled.connect(self._show_ratio)
            box.addWidget(check)
            self.checks[name] = check
            try:
                self.sizes[name] = number(plain_value(coil.get("Value")))
            except ValueError:
                self.sizes[name] = None         # a formula
        form = QFormLayout()
        self.factor = QLineEdit(coupling.factor if coupling else "1")
        self.factor.setToolTip("1 is a perfect transformer. Real ones have 0.95 to 0.999, coils "
                               "in the air 0.1 to 0.5")
        self.factor.textChanged.connect(self._show_ratio)
        form.addRow("Coupling factor k (0 to 1):", self.factor)
        box.addLayout(form)
        self.ratio = QLabel()
        self.ratio.setWordWrap(True)
        box.addWidget(self.ratio)
        self.problem = QLabel()
        self.problem.setWordWrap(True)
        self.problem.setStyleSheet("color: #ff4d4d;")
        box.addWidget(self.problem)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        if coupling is not None:
            remove = buttons.addButton("Remove Coupling", QDialogButtonBox.DestructiveRole)
            remove.clicked.connect(self._remove)
        buttons.accepted.connect(self._check)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        self._show_ratio()

    def coils(self) -> list[str]:
        return [] if self.removed else [n for n, check in self.checks.items() if check.isChecked()]

    def _value(self) -> float | None:
        """The factor; None for a formula."""
        text = self.factor.text().strip()
        return None if text.startswith("{") and text.endswith("}") else number(text)

    def _show_ratio(self) -> None:
        self.problem.clear()
        coils = self.coils()
        sizes = [self.sizes[name] for name in coils]
        if len(coils) < 2 or not all(sizes):
            self.ratio.clear()
            return
        turns = " : ".join(f"{(size / sizes[0]) ** 0.5:.4g}" for size in sizes)
        text = f"Turns {' : '.join(coils)} = {turns}"
        try:
            k = self._value()
        except ValueError:
            k = None
        if k is not None and 0 < abs(k) <= 1:
            text += f"\nLeakage inductance seen at {coils[0]}: {si(sizes[0] * (1 - k * k), 'H', 3)}"
        self.ratio.setText(text)

    def _check(self) -> None:
        problem = ""
        if len(self.coils()) < 2:
            problem = "Tick at least two inductors."
        else:
            try:
                k = self._value()
                if k is not None and not 0 < abs(k) <= 1:
                    problem = "The coupling factor is above 0 and at most 1."
            except ValueError:
                problem = f'"{self.factor.text()}" is not a number.'
        self.problem.setText(problem)
        if not problem:
            self.accept()

    def _remove(self) -> None:
        self.removed = True
        self.accept()


# a line with a simulation, perhaps switched off with ;
ANALYSIS = re.compile(r"^[ \t]*(;?)[ \t]*\.(tran|ac)\b.*$", re.I | re.M)


def with_analysis(text: str, line: str) -> str:
    """The directive with this simulation. One of the other kind stays, switched off."""
    new = line.split()[0][1:].lower()
    kept = [part for part in text.split("\n") if part.strip()]
    out, placed = [], False
    for part in kept:
        match = ANALYSIS.fullmatch(part)
        if not match:
            out.append(part)
            continue
        if not placed:
            out.append(line)
            placed = True
        if match[2].lower() != new:
            out.append(";" + part.strip().lstrip(";").strip())
    return "\n".join(out if placed else [line, *out])


# {title: what it puts into the text}
COMMANDS = {
    "Parameter, used as {R} in a value": ".param R=10k",
    "Model of a diode, transistor or switch": ".model MyDiode D(Is=1n Rs=0.1 Bv=50)",
    "Several values, one after the other": ".step param R 1k 10k 3k",
    "Several values as a list": ".step param R list 1k 2.2k 4.7k",
    "Several values, two per decade": ".step dec param R 1k 100k 2",
    "Several voltages of a source": ".step V1 5 15 5",
    "Several temperatures in °C": ".step temp -50 150 25",
    "Transistors and diodes warm up": "*@heating",
    "Heat sink of a part in K/W": "*@heatsink Q1 5",
    "Heat sink with material and dimensions":
        "*@heatsink Q1 material=aluminium size=50x50x3 fins=6x20x1.5 layer=grease",
    "Temperature of one part": "*@temperature R1 85",
    "One part at several temperatures": "*@temperature R1 -50 to 150 step 25",
    "Another package of a part": "*@package Q1 TO-247",
    "Starting voltage": ".ic V(out)=0",
    "Models from a file": ".include models.lib",
    "Accuracy": ".options reltol=1e-4",
    "Temperature in °C": ".temp 50",
    "Simulation over time": ".tran 10m",
    "Frequency response (AC analysis)": ".ac dec 100 10 1Meg",
}
OTHER_ANALYSES = (".dc", ".op", ".noise", ".tf", ".step", ".four", ".meas", ".measure", ".pz")


class TextDialog(QDialog):
    """A comment, or netlist commands (SPICE directives)."""

    def __init__(self, parent: QWidget, directive: bool, item: Text | None = None,
                 has_analysis: bool = False) -> None:
        super().__init__(parent)
        self.has_analysis = has_analysis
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
        analyses = 0
        for line in filter(None, map(str.strip, self.text.split("\n"))):
            word = line.split()[0].lower()
            analyses += word in (".tran", ".ac")
            if word == ".step":
                try:
                    if is_step(line):
                        parse_step(line)
                except ValueError as exc:
                    return f"{line}: {exc}"
            elif word in OTHER_ANALYSES:
                return f"{word} is not supported yet. SimpleSpice runs .tran and .ac."
            if not (re.match(r"\.[a-z]", word) or word[0] in "+*;"
                    or (word[0].isalpha() and len(line.split()) > 2)):
                return (f'"{line}" is not a command. Commands start with a dot, such as .param; '
                        "a part line needs a name, its nets and a value.")
        if analyses > 1 or analyses and self.has_analysis:
            return ("There can be only one simulation, .tran or .ac. Double-click the one in the "
                    "drawing to change it.")
        return ""
