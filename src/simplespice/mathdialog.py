"""The dialog for a math signal: a formula, its name, and lists to choose from."""

from __future__ import annotations

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .formula import FUNCTIONS, MAX_LENGTH, Formula, FormulaError, evaluate
from .simulate import Result

OPERATORS = "+  −  *  /  ^ (power)  < >  ( )      time, pi, 4.7k, 10m, 1Meg"


class MathDialog(QDialog):
    def __init__(self, parent: QWidget, result: Result, formula: Formula | None = None,
                 taken: set[str] | None = None) -> None:
        """formula: the one to change. taken: names in lower case that are not free."""
        super().__init__(parent)
        self.result, self.taken = result, taken or set()
        self.setWindowTitle("Math Signal")
        self.resize(560, 440)
        box = QVBoxLayout(self)
        form = QFormLayout()
        self.text = QLineEdit(formula.text if formula else "")
        self.text.setPlaceholderText("V(in)-V(out)")
        self.text.setMaxLength(MAX_LENGTH)
        own_name = formula is not None and formula.name != formula.text
        self.name = QLineEdit(formula.name if own_name else "")
        self.name.setPlaceholderText("the formula")
        form.addRow("Formula:", self.text)
        form.addRow("Name:", self.name)
        box.addLayout(form)
        self.state = QLabel()
        self.state.setWordWrap(True)
        self.state.setMinimumHeight(34)
        box.addWidget(self.state)
        note = QLabel("Double-click to insert:")
        note.setStyleSheet("color: #aab2bd;")
        box.addWidget(note)
        lists = QHBoxLayout()
        self.signals, self.functions = QListWidget(), QListWidget()
        own = formula.name.lower() if formula else ""
        for name in dict.fromkeys(s.base for s in result.signals):
            if name.lower() != own:
                self.signals.addItem(name)
        for name, (title, tip) in FUNCTIONS.items():
            item = QListWidgetItem(f"{title}   {tip}")
            item.setToolTip(tip)
            item.setData(Qt.UserRole, name)
            self.functions.addItem(item)
        lists.addWidget(self.signals, 2)
        lists.addWidget(self.functions, 3)
        box.addLayout(lists, 1)
        operators = QLabel(OPERATORS)
        operators.setStyleSheet("color: #aab2bd;")
        box.addWidget(operators)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.ok = buttons.button(QDialogButtonBox.Ok)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        self.signals.itemActivated.connect(lambda item: self._insert(self._quoted(item.text())))
        self.functions.itemActivated.connect(lambda item: self._insert(item.data(Qt.UserRole), True))
        self.text.textChanged.connect(self._check)
        self.name.textChanged.connect(self._check)
        self._check()
        self.text.setFocus()

    def formula(self) -> Formula:
        text = " ".join(self.text.text().split())
        return Formula(" ".join(self.name.text().split()) or text, text)

    def _quoted(self, name: str) -> str:
        """In quotes, if it would not be read as one name."""
        try:
            evaluate(Formula("x", name), self.result)
        except FormulaError:
            return f'"{name}"'
        return name

    def _insert(self, text: str, function: bool = False) -> None:
        """A function goes around the selected text."""
        inside = self.text.selectedText() if function else ""
        self.text.insert(f"{text}({inside})" if function else text)
        if function and not inside:
            self.text.cursorBackward(False)
        self.text.setFocus()

    def _check(self) -> None:
        formula, problem, color, text = self.formula(), "", "#aab2bd", ""
        if not formula.text:
            text = "Write a formula, or choose signals and functions below."
        elif formula.name.lower() in self.taken:
            problem = "There is another signal with this name."
        else:
            try:
                unit = evaluate(formula, self.result)[0].math_unit
                text = f"The result is in {unit}." if unit else "The result has no unit."
            except FormulaError as error:
                problem = str(error)
        self.state.setStyleSheet(f"color: {'#ff4d4d' if problem else color};")
        self.state.setText(problem or text)
        self.ok.setEnabled(bool(formula.text) and not problem)
