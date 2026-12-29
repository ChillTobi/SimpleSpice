"""The dialog for the heat sink of a part, with what follows from its dimensions."""

from __future__ import annotations

from PyQt5.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .heat import USUAL, Thermal
from .heatsink import LAYERS, MATERIALS, HeatSink, amount, checked


def duration(seconds: float) -> str:
    return f"{seconds:.0f} s" if seconds < 120 else f"{seconds / 60:.0f} min"


class HeatSinkDialog(QDialog):
    """``data``: the part without its heat sink. ``watts``: its loss in the last simulation."""

    def __init__(self, parent: QWidget | None, name: str, data: Thermal, sink: HeatSink | None,
                 watts: float | None = None, air: float = USUAL) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Heat Sink of {name}")
        self.setMinimumWidth(440)
        self.data, self.air = data, air
        box = QVBoxLayout(self)
        self.kind = QComboBox()
        for title, key in (("None", "none"), ("Material and dimensions", "size"),
                           ("Known thermal resistance", "fixed")):
            self.kind.addItem(title, key)
        form = QFormLayout()
        form.addRow("Heat sink:", self.kind)
        box.addLayout(form)
        shape = sink if sink and sink.fixed is None else HeatSink()
        self.pages = QStackedWidget()
        self.pages.addWidget(QWidget())
        self.pages.addWidget(self._dimensions(shape))
        page = QWidget()
        form = QFormLayout(page)
        self.fixed = self._field(f"{sink.fixed:g}" if sink and sink.fixed is not None else "5",
                                 "From the case to the air, with the layer in between")
        form.addRow("Case to air (K/W):", self.fixed)
        self.pages.addWidget(page)
        box.addWidget(self.pages)

        group = QGroupBox("Estimate")
        form = QFormLayout(group)
        text = f"{watts:.3g}" if watts and watts > 0 else "5"
        self.watts = self._field(text, "The loss for this estimate. It is the one of the last "
                                 "simulation, if there is one")
        form.addRow("Power loss (W):", self.watts)
        self.estimate = QLabel()
        self.estimate.setWordWrap(True)
        form.addRow(self.estimate)
        box.addWidget(group)
        self.problem = QLabel()
        self.problem.setWordWrap(True)
        self.problem.setStyleSheet("color: #ff4d4d;")
        box.addWidget(self.problem)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.ok = buttons.button(QDialogButtonBox.Ok)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        self.kind.currentIndexChanged.connect(self.pages.setCurrentIndex)
        self.kind.currentIndexChanged.connect(self._show)
        # The dialog of a part without a heat sink offers one: that is why it was opened.
        self.kind.setCurrentIndex(2 if sink and sink.fixed is not None else 1)
        self._show()

    def _field(self, text: str, tip: str = "", empty: str = "") -> QLineEdit:
        edit = QLineEdit(text)
        edit.setToolTip(tip)
        edit.setPlaceholderText(empty)
        edit.textChanged.connect(self._show)
        return edit

    def _row(self, fields: list[QLineEdit]) -> QHBoxLayout:
        row = QHBoxLayout()
        for i, field in enumerate(fields):
            if i:
                row.addWidget(QLabel("x"))
            row.addWidget(field)
        return row

    def _dimensions(self, sink: HeatSink) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        self.material = QComboBox()
        for key, material in MATERIALS.items():
            self.material.addItem(material.title, key)
        self.material.setCurrentIndex(self.material.findData(sink.material))
        self.material.currentIndexChanged.connect(self._show)
        form.addRow("Material:", self.material)
        tips = ("Width", "Height: the direction in which the air rises", "Thickness")
        self.size = [self._field(f"{v:g}", t) for v, t in zip(sink.size, tips, strict=True)]
        form.addRow("Plate: width x height x thickness (mm):", self._row(self.size))
        fins = sink.fins or (0, 20, 1.5)
        tips = ("How many, 0 = a flat plate", "How far they stand out", "Thickness of one fin")
        self.fins = [self._field(f"{v:g}", t) for v, t in zip(fins, tips, strict=True)]
        form.addRow("Fins: number x depth x thickness (mm):", self._row(self.fins))
        self.area = self._field("" if sink.area is None else f"{sink.area:g}",
                                "Empty: calculated from the dimensions")
        form.addRow("Surface (cm²):", self.area)
        self.layer = QComboBox()
        for key, layer in LAYERS.items():
            self.layer.addItem(layer.title, key)
        self.layer.setCurrentIndex(self.layer.findData(sink.layer))
        form.addRow("Between part and heat sink:", self.layer)
        self.thickness = self._field("" if sink.thickness is None else f"{sink.thickness:g}")
        self.conductivity = self._field("" if sink.conductivity is None
                                        else f"{sink.conductivity:g}")
        form.addRow("Its thickness (mm):", self.thickness)
        form.addRow("Its conductivity (W/mK):", self.conductivity)
        self.layer.currentIndexChanged.connect(self._layer_changed)
        self._usual_layer()
        return page

    def _usual_layer(self) -> None:
        layer = LAYERS[self.layer.currentData()]
        self.thickness.setPlaceholderText(f"{layer.thickness:g}")
        self.conductivity.setPlaceholderText(f"{layer.conductivity:g}")

    def _layer_changed(self) -> None:
        self.thickness.clear()          # they were those of the other layer
        self.conductivity.clear()
        self._usual_layer()
        self._show()

    def sink(self) -> HeatSink | None:
        """What is set now. ValueError with the reason if it makes no sense."""
        kind = self.kind.currentData()
        if kind == "none":
            return None
        if kind == "fixed":
            return checked(HeatSink(fixed=amount(self.fixed.text())))
        size = tuple(amount(f.text()) for f in self.size)
        n = amount(self.fins[0].text() or "0")
        if n != int(n) or n < 0:
            raise ValueError("The number of fins must be a whole number.")
        fins = (int(n), amount(self.fins[1].text()), amount(self.fins[2].text())) if n else None
        area, thick, conducts = (amount(f.text()) if f.text().strip() else None
                                 for f in (self.area, self.thickness, self.conductivity))
        return checked(HeatSink(None, self.material.currentData(), size, fins, area,
                                self.layer.currentData(), thick, conducts))

    def _show(self) -> None:
        if not hasattr(self, "ok"):
            return                      # still being built
        self.problem.clear()
        self.estimate.clear()
        self.ok.setEnabled(True)
        try:
            sink = self.sink()
        except ValueError as exc:
            self.problem.setText(str(exc))
            self.ok.setEnabled(False)
            return
        lines = []
        if sink is not None and sink.fixed is None:
            self.area.setPlaceholderText(f"{sink.own_area:.4g}")
            lines.append(f"Volume {sink.volume:.3g} cm³, mass {sink.mass:.3g} g, heat capacity "
                         f"{sink.capacity:.3g} J/K, surface {sink.surface:.3g} cm²")
        try:
            watts = amount(self.watts.text())
        except ValueError:
            watts = 0.0
        if watts > 0:
            data, air = self.data, self.air
            if sink is None:
                rise = watts * data.air
                lines.append(f"Without a heat sink: {data.air:.3g} K/W from the chip to the air")
            else:
                rise = watts * data.case + sink.rise(watts, data.contact, air)
                if sink.fixed is None:
                    warm = sink.warmth(watts, air)
                    lines.append(f"Chip to case {data.case:.3g} K/W, layer "
                                 f"{sink.layer_resistance(data.contact):.2g} K/W, heat sink "
                                 f"{warm / watts + sink.spreading(data.contact):.3g} K/W")
                    lines.append(f"Heat sink {air + warm:.0f} °C, after "
                                 f"{duration(sink.seconds(watts, air))} it has 63 % of the rise")
            hot = air + rise
            color = "#ff4d4d" if hot > data.limit else "#4dd07a"
            lines.append(f"<b style='color:{color}'>Chip {hot:.0f} °C</b> of at most "
                         f"{data.limit:g} °C, at {air:g} °C around it")
        self.estimate.setText("<br>".join(lines))
