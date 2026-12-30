"""Choosing a component: the list with its search, and adding the model file of a manufacturer."""

from __future__ import annotations

import re
import threading
from pathlib import Path

from PyQt5.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .library import KINDS, SPECS, Part, library, own
from .library.modelfile import Model, ModelFileError, main_models, read_models, unpack
from .units import si, si_number

BAD = "border: 1px solid #ff5555;"


def amount(value: float, unit: str) -> str:
    """Short, for a column of a table."""
    if unit == "rpm":                       # nobody says krpm
        return f"{value:.4g} rpm" if value < 1e4 else f"{value:.0f} rpm"
    return si(value, unit, 3).strip() if unit else f"{value:,.0f}".replace(",", " ")


class _Row(QTreeWidgetItem):
    def __lt__(self, other: QTreeWidgetItem) -> bool:
        column = self.treeWidget().sortColumn()
        one, two = (item.data(column, Qt.UserRole + 1) for item in (self, other))
        if column == 0 or one is None and two is None:
            return self.text(0).lower() < other.text(0).lower()
        if one is None or two is None:          # parts without the value come last
            return (two is None) == (self.treeWidget().header().sortIndicatorOrder()
                                     == Qt.AscendingOrder)
        return one < two


class Chooser(QWidget):
    """The parts of one component type, by name and by their most important values."""

    chosen = pyqtSignal(str)
    add_requested = pyqtSignal()

    def __init__(self, parts: list[Part], current: str, state: dict) -> None:
        super().__init__()
        self.parts, self.state = parts, state           # state: what was typed, for the next time
        kind = KINDS.get(parts[0].kind)
        self.keys = kind.specs if kind else ()
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        self.search = QLineEdit(state.get("search", ""))
        self.search.setPlaceholderText("Search by name")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter)
        self.search.returnPressed.connect(self._first)
        box.addWidget(self.search)
        grid = QGridLayout()
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(3)
        self.ranges: dict[str, tuple[QLineEdit, QLineEdit]] = {}
        for row, key in enumerate(self.keys):
            spec = SPECS[key]
            label = QLabel(f"{spec.label} ({spec.unit})" if spec.unit else spec.label)
            label.setToolTip(spec.tip)
            grid.addWidget(label, row, 0)
            fields = []
            for column, hint in ((1, "from"), (2, "to")):
                field = QLineEdit(state.get("ranges", {}).get(key, ("", ""))[column - 1])
                field.setPlaceholderText(hint)
                field.setToolTip(f"{spec.tip}.\nWith a prefix: 20m, 1.5k, 10M")
                field.textChanged.connect(self.filter)
                grid.addWidget(field, row, column)
                fields.append(field)
            self.ranges[key] = (fields[0], fields[1])
        box.addLayout(grid)
        line = QHBoxLayout()
        self.count = QLabel()
        self.count.setStyleSheet("color: #aab2bd;")
        self.clear = QPushButton("Clear")
        self.clear.setToolTip("Show all again")
        self.clear.clicked.connect(self._clear)
        line.addWidget(self.count, 1)
        line.addWidget(self.clear)
        box.addLayout(line)

        self.table = QTreeWidget()
        self.table.setRootIsDecorated(False)
        self.table.setUniformRowHeights(True)
        self.table.setAlternatingRowColors(True)
        self.table.setHeaderLabels(["Component", *(SPECS[key].label for key in self.keys)])
        self.table.setMinimumHeight(260)
        self.table.setHorizontalScrollMode(QTreeWidget.ScrollPerPixel)
        marked = None
        for part in parts:
            item = _Row(self.table, [part.title.split("  ")[0]])
            item.setData(0, Qt.UserRole, part.id)
            item.setToolTip(0, part.info or part.title)
            for column, key in enumerate(self.keys, 1):
                if key in part.specs:
                    item.setText(column, amount(part.specs[key], SPECS[key].unit))
                    item.setData(column, Qt.UserRole + 1, float(part.specs[key]))
                    item.setTextAlignment(column, Qt.AlignRight | Qt.AlignVCenter)
                item.setToolTip(column, part.info or part.title)
            if part.id == current:
                marked = item
        for column, key in enumerate(self.keys, 1):
            self.table.headerItem().setToolTip(column, SPECS[key].tip)
        if "sort" in state:                             # at first as in the library
            self.table.sortItems(*state["sort"])
        self.table.setSortingEnabled("sort" in state)
        self.table.header().setSectionsClickable(True)
        self.table.header().setStretchLastSection(False)
        for column in range(self.table.columnCount()):
            self.table.resizeColumnToContents(column)
        self.table.header().sectionClicked.connect(self._sort)
        if marked is not None:
            self.table.setCurrentItem(marked)
        self.table.itemClicked.connect(self._chosen)
        self.table.itemActivated.connect(self._chosen)      # Enter
        box.addWidget(self.table, 1)
        add = QPushButton("Add Model File...")
        add.setToolTip("Add a SPICE model from a manufacturer or your own: .lib, .mod, .sub, .zip")
        add.clicked.connect(self.add_requested)
        add.setVisible(bool(kind))
        box.addWidget(add)
        self.filter()
        if marked is not None and "scroll" in state:
            QTimer.singleShot(0, self._scroll_back)
        self.table.verticalScrollBar().valueChanged.connect(lambda y: state.update(scroll=y))

    def _scroll_back(self) -> None:
        self.table.verticalScrollBar().setValue(self.state.get("scroll", 0))

    def _sort(self, column: int) -> None:
        old, order = self.state.get("sort", (-1, Qt.DescendingOrder))
        order = Qt.DescendingOrder if old == column and order == Qt.AscendingOrder \
            else Qt.AscendingOrder
        self.state["sort"] = (column, order)
        self.table.setSortingEnabled(True)
        self.table.sortItems(column, order)

    def _clear(self) -> None:
        self.search.clear()
        for fields in self.ranges.values():
            for field in fields:
                field.clear()

    def _limits(self) -> dict[str, tuple[float, float]]:
        found = {}
        for key, fields in self.ranges.items():
            limits = [float("-inf"), float("inf")]
            for i, field in enumerate(fields):
                field.setStyleSheet("")
                if text := field.text().strip():
                    try:
                        limits[i] = abs(si_number(text, SPECS[key].unit))
                    except ValueError:
                        field.setStyleSheet(BAD)
            if limits != [float("-inf"), float("inf")]:
                found[key] = (limits[0], limits[1])
        return found

    def filter(self) -> None:
        words = self.search.text().lower().split()
        limits = self._limits()
        self.state["search"] = self.search.text()
        self.state["ranges"] = {k: (a.text(), b.text()) for k, (a, b) in self.ranges.items()}
        shown = 0
        for i in range(self.table.topLevelItemCount()):
            item = self.table.topLevelItem(i)
            part = library().parts[item.data(0, Qt.UserRole)]
            hay = f"{part.title} {part.info}".lower()
            fits = all(w in hay for w in words) and all(
                key in part.specs and low * 0.9999 <= part.specs[key] <= high * 1.0001
                for key, (low, high) in limits.items())
            item.setHidden(not fits)
            shown += fits
        self.count.setText(f"{shown} of {len(self.parts)}")
        self.clear.setEnabled(bool(words or limits))

    def shown(self) -> list[str]:
        """The parts in the list, from the top."""
        items = (self.table.topLevelItem(i) for i in range(self.table.topLevelItemCount()))
        return [item.data(0, Qt.UserRole) for item in items if not item.isHidden()]

    def _first(self) -> None:
        if shown := self.shown():
            self.chosen.emit(shown[0])

    def _chosen(self, item: QTreeWidgetItem, _column: int = 0) -> None:
        self.chosen.emit(item.data(0, Qt.UserRole))


class Download(QObject):
    """Gets a model from the manufacturer's site, without blocking the window."""

    finished = pyqtSignal(str, object)          # part, the data or an exception

    def start(self, key: str) -> None:
        url = library().offers[key].url

        def work() -> None:
            try:
                result = own.download(url)
            except Exception as error:          # shown to the user
                result = error
            try:
                self.finished.emit(key, result)
            except RuntimeError:                # the window is closed
                pass

        threading.Thread(target=work, daemon=True).start()


# How files name the pins, for each pin of the symbols.
PIN_NAMES = {
    "A": ("a", "anode", "an", "p", "plus", "+"), "K": ("k", "c", "cathode", "kathode", "ca", "n", "-"),
    "C": ("c", "collector", "col", "nc", "collect"), "B": ("b", "base", "nb"),
    "E": ("e", "emitter", "em", "ne"),
    "D": ("d", "drain", "nd"), "G": ("g", "gate", "ng"), "S": ("s", "source", "ns"),
    "IN+": ("in+", "+in", "inp", "vin+", "in_p", "ip", "non-inverting", "noninverting", "vinp"),
    "IN-": ("in-", "-in", "inn", "vin-", "in_n", "inm", "in", "inverting", "vinn", "vinm"),
    "V+": ("v+", "vcc", "vdd", "vs+", "vp", "+vs", "vccp", "positive"),
    "V-": ("v-", "vee", "vss", "vs-", "vn", "-vs", "gnd", "negative"),
    "OUT": ("out", "vout", "o", "output", "vo", "sw", "switch"),
    "IN": ("in", "vin", "i", "input", "vi"), "VIN": ("vin", "in", "input", "vi"),
    "GND": ("gnd", "ground", "g", "com", "common", "agnd", "vss", "adj"),
    "ADJ": ("adj", "adjust", "ref", "fb"), "REF": ("ref", "r", "vref", "adj", "fb"),
    "FB": ("fb", "vfb", "feedback", "sense"),
    "ON/OFF": ("on/off", "on_off", "onoff", "en", "enable", "shdn", "on"),
    "MT1": ("mt1", "a1", "t1"), "MT2": ("mt2", "a2", "t2"), "A1": ("a1", "coil1"),
    "A2": ("a2", "coil2"), "COM": ("com", "common"), "NC": ("nc",), "NO": ("no",),
    "AC1": ("ac1", "ac"), "AC2": ("ac2",), "+": ("+", "p", "plus", "pos"),
    "-": ("-", "n", "minus", "neg"), "REF1": ("ref1", "ref"), "REF2": ("ref2",),
    "RG1": ("rg1", "rg-", "rgm", "rg"),
    "RG2": ("rg2", "rg+", "rgp"), "HIN": ("hin", "hi", "inh"), "LIN": ("lin", "li", "inl"),
    "VB": ("vb", "hb", "boot", "bst"), "HO": ("ho", "outh", "hgate"),
    "VS": ("vs", "hs", "sw", "phase"), "LO": ("lo", "outl", "lgate"),
}


def guess_order(model: Model, pins: tuple[str, ...]) -> list[int]:
    """Which pin of the model is which pin of the symbol, from the names or the comments."""
    order: list[int | None] = [None] * len(pins)
    named = [p.lower() for p in model.pins]
    notes = " | ".join(model.notes).lower()
    for i, pin in enumerate(pins):
        for name in PIN_NAMES[pin]:
            if name in named and named.index(name) not in order:
                order[i] = named.index(name)
                break
        else:
            for name in (n for n in PIN_NAMES[pin] if len(n) > 3):
                match = re.search(rf"node\s*(\w+)\s*[-=:]*>?\s*{re.escape(name)}\b"
                                  rf"|{re.escape(name)}\w*\s*\(\s*(?:node|pin)?\s*(\w+)\s*\)", notes)
                key = match and (match[1] or match[2])
                if key in named and named.index(key) not in order:
                    order[i] = named.index(key)
                    break
    free = [k for k in range(len(named)) if k not in order]
    return [k if k is not None else (free.pop(0) if free else 0) for k in order]


def guess_kind(model: Model) -> str:
    fixed = {"D": "Diode", "NPN": "NPN transistor", "PNP": "PNP transistor", "NMOS": "N-MOSFET",
             "PMOS": "P-MOSFET", "NJF": "N-JFET", "PJF": "P-JFET",
             "VDMOS": "P-MOSFET" if "pchan" in model.text.lower() else "N-MOSFET"}
    if model.type in fixed:
        return fixed[model.type]
    notes, body = " ".join(model.notes).lower(), model.text.lower()
    names = {p.lower() for p in model.pins}
    if len(model.pins) == 5:
        return "Comparator" if "comparator" in notes else "Op-amp"
    if len(model.pins) == 2:
        return "Schottky diode" if "schottky" in notes else "LED" if re.search(r"\bled\b", notes) \
            else "Diode"
    if "collector" in notes or {"c", "b", "e"} <= names or not re.search(r"\b[np]mos\b", body):
        kind = "Darlington" if len(re.findall(r"^q", body, re.M)) > 1 else "transistor"
        return ("PNP " if re.search(r"\bpnp\b", body) else "NPN ") + kind
    first = re.search(r"^m\S*(?:\s+\S+){4}\s+(\S+)", body, re.M)
    channel = first and re.search(rf"\.model\s+{re.escape(first[1])}\s+([np])mos", body)
    return "P-MOSFET" if channel and channel[1] == "p" else "N-MOSFET"


class ModelDialog(QDialog):
    """Adds a model from a file: which one it is, and what its pins are."""

    def __init__(self, parent: QWidget | None, path: str, data: bytes, kind: str = "") -> None:
        super().__init__(parent)
        self.setWindowTitle("Add Model")
        self.wanted = kind
        self.models: list[tuple[list[Model], Model]] = []
        problem = ""
        for text in unpack(data, Path(path).name).values():
            try:
                models = read_models(text)
            except ModelFileError as error:
                problem = problem or str(error)
                continue
            mains = main_models(models)
            self.models += [(models, model) for model in mains
                            if any(self._fits(model, k) for k in KINDS)]
        if not self.models:
            raise ModelFileError(problem or "There is no model of a diode, transistor, op-amp or "
                                            "comparator in this file.")
        box = QVBoxLayout(self)
        note = QLabel("The model is kept on this computer and is then offered for all drawings.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #aab2bd;")
        box.addWidget(note)
        self.form = QFormLayout()
        box.addLayout(self.form)
        self.model = QComboBox()
        for _, model in self.models:
            self.model.addItem(model.name)
        self.name = QLineEdit()
        self.kind = QComboBox()
        self.form.addRow("Model in the file:", self.model)
        self.form.addRow("Name:", self.name)
        self.form.addRow("Component type:", self.kind)
        self.pin_box = QWidget()
        self.pin_form = QFormLayout(self.pin_box)
        self.pin_form.setContentsMargins(0, 0, 0, 0)
        self.pins: list[QComboBox] = []
        box.addWidget(self.pin_box)
        self.problem = QLabel()
        self.problem.setWordWrap(True)
        self.problem.setStyleSheet("color: #ff7777;")
        box.addWidget(self.problem)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        box.addWidget(self.buttons)
        self.model.currentIndexChanged.connect(self._model_changed)
        self.kind.currentIndexChanged.connect(self._kind_changed)
        self.name.textChanged.connect(self._check)
        self._model_changed()

    @staticmethod
    def _fits(model: Model, kind: str) -> bool:
        entry = KINDS[kind]
        if model.type not in entry.models:
            return False
        if model.type == "VDMOS":
            return ("pchan" in model.text.lower()) == (kind == "P-MOSFET")
        return model.type != "SUBCKT" or len(model.pins) == len(entry.pins)

    def _model_changed(self) -> None:
        model = self.models[self.model.currentIndex()][1]
        self.name.setText(model.name)
        fitting = [k for k in KINDS if self._fits(model, k)]
        guess = guess_kind(model)
        if self.wanted in fitting and model.type != "SUBCKT":
            guess = self.wanted
        self.kind.blockSignals(True)
        self.kind.clear()
        self.kind.addItems(fitting)
        self.kind.setCurrentText(guess if guess in fitting else fitting[0])
        self.kind.blockSignals(False)
        self._kind_changed()

    def _kind_changed(self) -> None:
        model = self.models[self.model.currentIndex()][1]
        while self.pin_form.rowCount():
            self.pin_form.removeRow(0)
        self.pins = []
        self.pin_box.setVisible(model.type == "SUBCKT")
        if model.type == "SUBCKT":
            symbol = KINDS[self.kind.currentText()].pins
            label = QLabel("Please check the pins. The file calls them:")
            label.setToolTip("\n".join(model.notes[-40:]))
            self.pin_form.addRow(label)
            for pin, index in zip(symbol, guess_order(model, symbol)):
                combo = QComboBox()
                combo.addItems(model.pins)
                combo.setCurrentIndex(index)
                combo.currentIndexChanged.connect(self._check)
                self.pin_form.addRow(f"{pin}:", combo)
                self.pins.append(combo)
        self._check()

    def _check(self) -> None:
        order = [combo.currentIndex() for combo in self.pins]
        text = ""
        if not own.safe_name(self.name.text()):
            text = "The part needs a name."
        elif len(set(order)) < len(order):
            text = "Two pins have the same place in the file."
        elif library().own_id(self.name.text().strip(), "") in library().parts:
            text = ""
        self.problem.setText(text)
        self.problem.setVisible(bool(text))
        self.buttons.button(QDialogButtonBox.Ok).setEnabled(not text)

    def add(self, origin: str = "") -> Part:
        models, model = self.models[self.model.currentIndex()]
        order = [combo.currentIndex() for combo in self.pins] or None
        return library().add_model(self.name.text().strip(), self.kind.currentText(), models, model,
                                   order, "", origin)
