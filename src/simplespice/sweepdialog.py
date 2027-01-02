"""The dialog for a parameter sweep: which value of the drawing, and the values it takes.

A sweep is stored as in LTspice: the value of the part becomes {R1_value}, .param has its usual
value, and .step the ones to simulate. Without the sweep, the part gets its value back.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from PyQt5.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from . import formulas, sources
from .library import library
from .logic import number
from .panels import LABELS, LINE, VALUES, parasitics
from .schematic import Component, Schematic, plain_value, sweep_name
from .sweep import MOST_RUNS, OWN, evenly, evenness, is_step, parse, short, step_line

PAIR = r"(?<!\S){}\s*=\s*(\{{[^}}]*\}}|\S+)"


@dataclass
class Target:
    """A value that can be swept."""
    comp: Component | None          # None: a parameter that .param defines
    key: str                        # "" for the value itself, a name=value pair, or a parameter
    label: str
    value: str                      # as it is now, {R1_value} if it is swept already
    place: int = -1                 # which number of PULSE(...) or SINE(...)

    @property
    def parameter(self) -> str:
        """The name of the parameter for it."""
        if self.comp is None:
            return self.key
        return sweep_name(self.comp) + (f"_{self.key}" if self.key else OWN)

    def put(self, text: str | None) -> None:
        """Another text instead of the value. None takes a name=value pair out."""
        comp = self.comp
        if self.place >= 0:
            split = sources.split_ac(comp.get("Value"), comp.get("Value2"))
            form, numbers = sources.parse(split[0])
            numbers[self.place] = text or "0"
            if split[1]:
                comp.attributes["Value2"] = f"AC {split[1]} {split[2]}".strip()
            comp.attributes["Value"] = sources.build(form, numbers)
        elif not self.key:
            comp.attributes["Value"] = text or "0"
        else:
            home = "Value" if comp.definition.prefix[:1].upper() == "T" else "SpiceLine"
            old, new = comp.get(home), f"{self.key}={text}" if text is not None else ""
            pattern = re.compile(PAIR.format(re.escape(self.key)), re.I)
            found = pattern.search(old)
            comp.attributes[home] = " ".join(
                (old[:found.start()] + new + old[found.end():] if found else f"{old} {new}").split())
            if not comp.attributes[home]:
                del comp.attributes[home]


def targets(document: Schematic, comp: Component | None = None) -> list[Target]:
    """What can be swept, in the whole drawing or of one part."""
    found = []
    for part in [comp] if comp else sorted(document.components, key=lambda c: _order(c.name)):
        if part.definition is None:
            continue
        letter = part.definition.prefix[:1].upper()
        if letter in "RCLEG":
            found.append(Target(part, "", VALUES[letter], part.get("Value")))
            found += [Target(part, name, f"{label} in {unit}", value or "0")
                      for name, label, unit, value in parasitics(part)]
        elif letter in "VI":
            split = sources.split_ac(part.get("Value"), part.get("Value2"))
            form = sources.parse(split[0]) if split else None
            for i, (label, _) in enumerate(sources.FORMS[form[0]][1] if form else ()):
                if form[0] not in ("PWL", "FILE"):
                    key = "" if form[0] == "DC" else re.sub(r"\W", "_", label.lower())
                    found.append(Target(part, key, label, form[1][i], i))
        elif letter in "XT":
            known = LINE if letter == "T" else library().parameters(part.get("Value"))
            text = part.get("Value" if letter == "T" else "SpiceLine")
            for name, default in known.items():
                given = re.search(PAIR.format(re.escape(name)), text, re.I)
                found.append(Target(part, name, LABELS.get(name, name), given[1] if given else default))
    own = {t.parameter.lower() for t in found if t.value == "{" + t.parameter + "}"}
    if comp is None:
        found += [Target(None, name, "Parameter", value) for name, value in document.parameters().items()
                  if name.lower() not in own]
    usual = _usual(document)
    return [t for t in found if t.value.startswith("{" + t.parameter + "}")
            or _number(t.value, usual) is not None]


def _order(name: str) -> list:
    return [int(w) if w.isdigit() else w.lower() for w in re.split(r"(\d+)", name)]


def _usual(document: Schematic) -> formulas.Values:
    return formulas.parameters([f".param {k}={v}" for k, v in document.parameters().items()], number)


def _number(text: str, usual: formulas.Values) -> float | None:
    try:
        return formulas.evaluate(plain_value(text), usual, number)
    except ValueError:
        return None


def current(document: Schematic) -> tuple[Target, list[float]] | None:
    """The first sweep in the drawing that the dialog can show."""
    lines = document.sweeps()
    known = {t.parameter.lower(): t for t in reversed(targets(document))} if lines else {}
    for line in lines:
        try:
            step = parse(line)
        except ValueError:
            continue
        if step.kind == "param" and step.name.lower() in known:
            return known[step.name.lower()], step.values
    return None


def set_sweep(document: Schematic, target: Target | None, values: list[float]) -> None:
    """In place of the sweep that ``current`` gives. None: no sweep any more."""
    old = current(document)
    again = old and target and old[0].parameter.lower() == target.parameter.lower()
    if old and not again:
        name = old[0].parameter
        document.remove_step(name)
        usual = document.parameters().get(name, "")
        if old[0].comp is not None and usual:
            # what the part had not at all before, it need not have now
            nothing = old[0].key in {n for n, *_ in parasitics(old[0].comp)} and usual == "0"
            old[0].put(None if nothing else usual)
            document.remove_parameter(name)
        if target is not None:          # its place can have moved, as in a source with AC
            target = next((t for t in targets(document) if t.parameter == target.parameter), target)
    if target is None:
        return
    name = target.parameter
    document.remove_step(name)
    new = []
    if target.comp is not None and target.value != "{" + name + "}":
        new.append(f".param {name}={plain_value(target.value)}")
        target.put("{" + name + "}")
    document.add_lines([*new, step_line(name, values)])


class SweepDialog(QDialog):
    def __init__(self, parent: QWidget | None, document: Schematic,
                 comp: Component | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Parameter Sweep")
        self.document = document
        self.old = current(document)
        self.usual = _usual(document)
        self.all = targets(document)
        box = QVBoxLayout(self)
        note = QLabel("Simulates the circuit once for each value, and shows all curves together.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #aab2bd;")
        box.addWidget(note)
        form = QFormLayout()
        box.addLayout(form)
        self.part, self.what = QComboBox(), QComboBox()
        for part in dict.fromkeys(self._home(t) for t in self.all):
            self.part.addItem(part)
        self.spacing = QComboBox()
        for title, name in (("Evenly from ... to", "lin"), ("Logarithmic from ... to", "log"),
                            ("A list of values", "list")):
            self.spacing.addItem(title, name)
        self.first, self.last, self.list = QLineEdit(), QLineEdit(), QLineEdit()
        self.list.setPlaceholderText("1k 2.2k 4.7k")
        self.count = QSpinBox()
        self.count.setRange(2, MOST_RUNS)
        self.count.setValue(5)
        form.addRow("Part:", self.part)
        form.addRow("Value:", self.what)
        form.addRow("Values:", self.spacing)
        self.rows = {}
        for label, field in (("From:", self.first), ("To:", self.last),
                             ("Number of values:", self.count), ("List:", self.list)):
            form.addRow(label, field)
            self.rows[field] = form.labelForField(field)
        self.preview = QLabel()
        self.preview.setWordWrap(True)
        self.preview.setMinimumWidth(380)
        box.addWidget(self.preview)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.ok = buttons.button(QDialogButtonBox.Ok)
        self.remove = QPushButton("Remove Sweep")
        self.remove.clicked.connect(lambda: self.done(2))
        if self.old is not None:
            buttons.addButton(self.remove, QDialogButtonBox.DestructiveRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)

        self.part.currentIndexChanged.connect(self._part_chosen)
        self.what.currentIndexChanged.connect(self._value_chosen)
        self.spacing.currentIndexChanged.connect(self._update)
        self.count.valueChanged.connect(self._update)
        for edit in (self.first, self.last, self.list):
            edit.textChanged.connect(self._update)
        start = self.old[0] if self.old and comp in (None, self.old[0].comp) else \
            next((t for t in self.all if comp is not None and t.comp is comp), None)
        self._part_chosen()
        if start is not None:
            self.part.setCurrentText(self._home(start))
            self.what.setCurrentIndex([t.parameter for t in self._here()].index(start.parameter))
        self._update()

    @staticmethod
    def _home(target: Target) -> str:
        return target.comp.name if target.comp else "Parameters (.param)"

    def _here(self) -> list[Target]:
        return [t for t in self.all if self._home(t) == self.part.currentText()]

    @property
    def target(self) -> Target | None:
        here = self._here()
        return here[self.what.currentIndex()] if 0 <= self.what.currentIndex() < len(here) else None

    def _part_chosen(self) -> None:
        self.what.blockSignals(True)
        self.what.clear()
        for t in self._here():
            self.what.addItem(t.label if t.comp else t.key)
        self.what.blockSignals(False)
        self._value_chosen()

    def _value_chosen(self) -> None:
        """Useful values to start with: those of its sweep, or around the usual value."""
        target = self.target
        if target is None:
            return
        if self.old and self.old[0].parameter == target.parameter:
            values = self.old[1]
        else:
            usual = _number(target.value, self.usual) or 0.0
            values = evenly(usual / 2, usual * 2, 4) if usual else [0.0, 1.0]
        self.spacing.setCurrentIndex(self.spacing.findData(
            evenness(values) if self.old and values is self.old[1] else "lin"))
        self.first.setText(short(values[0]))
        self.last.setText(short(values[-1]))
        self.count.setValue(max(2, len(values)))
        self.list.setText(" ".join(map(short, values)))

    def values(self) -> list[float]:
        """ValueError with a text for the user if something is wrong."""
        def read(text: str) -> float:
            try:
                return number(plain_value(text))
            except ValueError:
                raise ValueError(f"{text.strip()!r} is not a number. "
                                 "Examples: 4.7k, 100n, 1Meg") from None
        kind = self.spacing.currentData()
        if kind == "list":
            text = re.sub(r"[;,]\s+", " ", self.list.text()).replace(";", " ")
            values = list(dict.fromkeys(read(w) for w in text.split()))
            if len(values) < 2:
                raise ValueError("At least two different values are needed.")
            if len(values) > MOST_RUNS:
                raise ValueError(f"{len(values)} values are too many. {MOST_RUNS} are possible.")
            return values
        for edit in (self.first, self.last):
            if not edit.text().strip():
                raise ValueError("The first and the last value are needed.")
        return evenly(read(self.first.text()), read(self.last.text()), self.count.value(), kind == "log")

    def _update(self) -> None:
        kind = self.spacing.currentData()
        for field, label in self.rows.items():
            for widget in (field, label):
                widget.setVisible((field is self.list) == (kind == "list"))
        try:
            if self.target is None:
                raise ValueError("There is no value to sweep in this drawing.")
            values = self.values()
        except ValueError as exc:
            self.preview.setStyleSheet("color: #ff4d4d;")
            self.preview.setText(str(exc))
            self.ok.setEnabled(False)
            return
        texts = [short(v, 4) for v in values]
        if len(texts) > 12:
            texts = [*texts[:8], "...", *texts[-2:]]
        others = [line for line in self.document.sweeps()
                  if self.old is None or parse_name(line) != self.old[0].parameter.lower()]
        more = "\nThe drawing has another .step command, too: every combination is simulated." \
            if others else ""
        self.preview.setStyleSheet("color: #aab2bd;")
        self.preview.setText(f"{len(values)} simulations: {', '.join(texts)}{more}")
        self.ok.setEnabled(True)


def parse_name(line: str) -> str:
    try:
        return parse(line).name.lower() if is_step(line) else ""
    except ValueError:
        return ""
