"""Packages and heat sinks: an estimate of how well a part gets rid of its heat.

The heat goes from the chip through the package (junction to case), a layer such as grease or a
pad, and the metal of the heat sink into still air. The heat sink is an upright plate, with fins
if there are any. Its surface cools by convection, which gets better the warmer it is, and by
radiation. The estimate is good to perhaps 30 %: how the plate is mounted, air from a fan and other
parts nearby are not in it.

In the netlist it is a comment, so LTspice can still read the drawing::

    *@package M1 TO-247
    *@heatsink M1 5                                     5 K/W from the case to the air
    *@heatsink M1 material=aluminium size=50x50x3 fins=6x20x1.5 layer=grease

The size is width x height x thickness in mm, the fins are number x depth x thickness in mm.
area= is the surface in cm², if it is not the one of these dimensions. thickness= (mm) and
conductivity= (W/mK) are those of the layer.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Package:
    air: float                  # K/W from the chip to the air, without a heat sink
    case: float                 # K/W from the chip to the case, typical for the package
    area: float                 # mm² that touch the heat sink


# Typical values. For the package that a part really has, its own data are used.
PACKAGES = {
    "TO-18": Package(438, 146, 10), "TO-39": Package(219, 50, 40),
    "TO-92": Package(200, 83, 20), "TO-126": Package(100, 8, 60), "TO-220": Package(62, 1.5, 150),
    "TO-220 insulated": Package(62, 3.5, 150), "TO-247": Package(40, 0.7, 250),
    "TO-264": Package(40, 0.6, 400), "TO-3": Package(35, 1.5, 500),
    "SC-70": Package(500, 250, 2), "SOT-23": Package(350, 150, 4), "SOT-223": Package(62, 12, 12),
    "SOT-89": Package(125, 20, 8),
    "DPAK": Package(50, 2, 30), "D2PAK": Package(40, 1.2, 65), "SON 2x2": Package(65, 7.5, 3),
    "SON 3x3": Package(55, 2.5, 6), "SON 5x6": Package(50, 1, 20), "SOIC-4": Package(90, 25, 25),
    "TO-220-15": Package(35, 3, 200), "TO-263": Package(45, 1.5, 150),
    "SOIC-16": Package(80, 38, 30), "DIP-16": Package(70, 30, 60),
    "SOIC-8": Package(120, 45, 20), "DIP-4": Package(150, 60, 30), "DIP-6": Package(130, 55, 50),
    "DIP-8": Package(100, 45, 60), "DO-35": Package(300, 100, 5), "DO-41": Package(80, 25, 12),
    "SOD-80": Package(300, 100, 4), "SOD-123": Package(340, 150, 3), "SOD-323": Package(500, 200, 2),
    "SOD-523": Package(500, 200, 2), "SOD-882": Package(500, 200, 2), "IPAK": Package(100, 2, 350),
    "RD91": Package(50, 1, 500), "SMBflat-3L": Package(75, 14, 10),
    "DO-15": Package(75, 20, 20), "DO-201": Package(35, 10, 40), "SMA": Package(88, 28, 8),
    "SMB": Package(80, 20, 12), "SMC": Package(55, 15, 25), "GBU": Package(22, 4, 350),
    "KBPC": Package(15, 1.4, 700), "LED 5 mm": Package(300, 150, 15), "LED SMD": Package(450, 200, 3),
    "Power LED": Package(60, 10, 40),
    "Chip 0603": Package(1000, 250, 1.3), "Chip 0805": Package(800, 200, 2.5),
    "Chip 1206": Package(400, 100, 5), "Chip 2010": Package(200, 50, 12),
    "Chip 2512": Package(100, 25, 20), "Chip 2816": Package(50, 12, 28),
    "Chip 4527": Package(100, 25, 70), "Axial resistor": Package(70, 18, 40),
}


@dataclass(frozen=True)
class Material:
    title: str
    conductivity: float         # W/mK
    density: float              # kg/m³
    heat: float                 # J/kgK
    emissivity: float           # how well it radiates, 1 = perfectly


MATERIALS = {
    "aluminium": Material("Aluminium, plain", 200, 2700, 900, 0.1),
    "aluminium-black": Material("Aluminium, black anodized", 200, 2700, 900, 0.85),
    "copper": Material("Copper", 390, 8930, 385, 0.1),
    "brass": Material("Brass", 110, 8500, 380, 0.1),
    "steel": Material("Steel", 50, 7850, 470, 0.3),
    "ceramic": Material("Ceramic (alumina)", 25, 3800, 880, 0.9),
}


@dataclass(frozen=True)
class Layer:
    title: str
    thickness: float            # mm
    conductivity: float         # W/mK


LAYERS = {
    "none": Layer("Nothing (dry, a thin gap of air)", 0.005, 0.03),
    "grease": Layer("Thermal grease", 0.05, 1.0),
    "glue": Layer("Thermal glue", 0.1, 1.2),
    "tape": Layer("Thermal tape", 0.2, 0.8),
    "pad": Layer("Silicone pad, insulating", 0.2, 1.0),
    "softpad": Layer("Soft gap pad", 1.0, 3.0),
    "mica": Layer("Mica with grease, insulating", 0.1, 0.5),
    "ceramic": Layer("Ceramic disc with grease, insulating", 1.0, 8.0),
    "solder": Layer("Solder", 0.1, 50.0),
}

AIR = {"k": 0.027, "nu": 1.75e-5, "alpha": 2.45e-5}         # at about 40 °C


@dataclass(frozen=True)
class HeatSink:
    fixed: float | None = None                  # K/W from the case to the air; the rest is unused
    material: str = "aluminium"
    size: tuple[float, float, float] = (50.0, 50.0, 3.0)    # mm: width, height, thickness
    fins: tuple[int, float, float] | None = None            # number, depth and thickness in mm
    area: float | None = None                   # cm², None = from the dimensions
    layer: str = "grease"
    thickness: float | None = None              # mm, None = the usual one of the layer
    conductivity: float | None = None           # W/mK, None = the usual one

    # -- what follows from the dimensions --------------------------------------------
    @property
    def volume(self) -> float:
        """cm³ of metal"""
        w, h, t = self.size
        n, depth, thick = self.fins or (0, 0, 0)
        return (w * h * t + n * depth * thick * h) / 1e3

    @property
    def mass(self) -> float:
        """g"""
        return self.volume * MATERIALS[self.material].density / 1e3

    @property
    def capacity(self) -> float:
        """J/K: the energy that makes it 1 K warmer"""
        return self.mass / 1e3 * MATERIALS[self.material].heat

    @property
    def own_area(self) -> float:
        """cm², from the dimensions"""
        w, h, t = self.size
        n, depth, thick = self.fins or (0, 0, 0)
        return (2 * (w * h + w * t + h * t) + 2 * n * depth * (h + thick)) / 100

    @property
    def surface(self) -> float:
        """cm²"""
        return self.own_area if self.area is None else self.area

    def layer_resistance(self, contact: float) -> float:
        """K/W, for a contact area in mm²"""
        layer = LAYERS[self.layer]
        thick = layer.thickness if self.thickness is None else self.thickness
        return thick * 1e3 / ((self.conductivity or layer.conductivity) * contact)

    def spreading(self, contact: float) -> float:
        """K/W: how much hotter the plate is at the part than on average"""
        w, h, t = self.size
        ratio = math.sqrt(max(w * h / contact, 1.0))
        return max(0.0, math.log(ratio) - 0.75) / (
            2 * math.pi * MATERIALS[self.material].conductivity * t * 1e-3)

    def loss(self, rise: float, air: float = 27.0) -> float:
        """The watts it gives off when it is so many K warmer than the air."""
        if rise <= 0:
            return 0.0
        w, h, t = (v * 1e-3 for v in self.size)
        metal, kelvin = MATERIALS[self.material], air + 273.15
        ra = 9.81 * rise / (kelvin + rise / 2) / (AIR["nu"] * AIR["alpha"])     # times length³
        # a single upright plate (Churchill and Chu)
        plate = AIR["k"] / h * (0.68 + 0.515 * (ra * h ** 3) ** 0.25)
        flat = 2 * (w * h + w * t + h * t)
        watts = plate * flat
        if self.fins and self.fins[0]:
            n, depth, thick = self.fins[0], self.fins[1] * 1e-3, self.fins[2] * 1e-3
            conv = plate
            if n > 1:           # air between the fins (Bar-Cohen and Rohsenow)
                gap = max((w - n * thick) / (n - 1), 1e-5)
                el = max(ra * gap ** 4 / h, 1e-12)
                conv = min(plate, AIR["k"] / gap * (576 / el ** 2 + 2.873 / math.sqrt(el)) ** -0.5)
            m = math.sqrt(2 * conv / (metal.conductivity * thick)) * depth
            watts += conv * 2 * n * depth * (h + thick) * (math.tanh(m) / m if m > 1e-6 else 1.0)
        else:
            depth = 0.0
        share = self.surface / self.own_area
        # Fins see each other, so only the outside of the whole block radiates.
        block = 2 * (w * h + (w + h) * (t + depth))
        shine = metal.emissivity * 5.67e-8 * ((kelvin + rise) ** 4 - kelvin ** 4)
        return watts * rise * share + shine * min(block, self.surface * 1e-4)

    def warmth(self, watts: float, air: float = 27.0) -> float:
        """K between the metal and the air at this loss."""
        if watts <= 0:
            return 0.0
        low, high = 0.0, 1.0
        while self.loss(high, air) < watts and high < 1e5:
            low, high = high, high * 2
        for _ in range(50):
            middle = (low + high) / 2
            low, high = (middle, high) if self.loss(middle, air) < watts else (low, middle)
        return high

    def rise(self, watts: float, contact: float, air: float = 27.0) -> float:
        """K between the case of the part and the air."""
        if self.fixed is not None:
            return watts * self.fixed
        return self.warmth(watts, air) + watts * (self.layer_resistance(contact) +
                                                  self.spreading(contact))

    def seconds(self, watts: float, air: float = 27.0) -> float:
        """How long it takes to 63 % of the final temperature."""
        return self.capacity * self.warmth(watts, air) / watts

    # -- text -----------------------------------------------------------------------
    def __str__(self) -> str:
        if self.fixed is not None:
            return f"{self.fixed:g}"
        words = [f"material={self.material}", "size=" + "x".join(f"{v:g}" for v in self.size)]
        if self.fins and self.fins[0]:
            words.append("fins=" + "x".join(f"{v:g}" for v in self.fins))
        words += [f"{name}={value:g}" for name, value in (("area", self.area),) if value is not None]
        words.append(f"layer={self.layer}")
        words += [f"{name}={value:g}" for name, value in (
            ("thickness", self.thickness), ("conductivity", self.conductivity)) if value is not None]
        return " ".join(words)

    def brief(self) -> str:
        """For the properties of a part."""
        if self.fixed is not None:
            return f"{self.fixed:g} K/W"
        w, h, _ = self.size
        return f"{MATERIALS[self.material].title.split(',')[0]}, {w:g} x {h:g} mm, " \
               f"{self.surface:.3g} cm²"


def amount(text: str) -> float:
    try:
        return float(text.strip().replace(",", "."))
    except ValueError:
        raise ValueError(f"'{text}' is not a number.") from None


def parse(text: str) -> HeatSink:
    """The words after the name of the part. ValueError with the reason if they make no sense."""
    words = text.split()
    if len(words) == 1 and "=" not in words[0]:
        return checked(HeatSink(fixed=amount(words[0])))
    sink = HeatSink()
    for word in words:
        name, sign, value = word.partition("=")
        name = name.lower()
        if not sign:
            raise ValueError(f"'{word}' is not of the form name=value.")
        if name in ("material", "layer"):
            sink = replace(sink, **{name: value.lower()})
        elif name in ("size", "fins"):
            values = [amount(v) for v in re.split(r"[x×*]", value.lower())]
            if len(values) != 3:
                raise ValueError(f"{name} needs three numbers, such as 50x50x3.")
            sink = replace(sink, size=tuple(values)) if name == "size" else \
                replace(sink, fins=(round(values[0]), values[1], values[2]))
        elif name in ("area", "thickness", "conductivity"):
            sink = replace(sink, **{name: amount(value)})
        else:
            raise ValueError(f"'{name}' is not known here.")
    return checked(sink)


def checked(sink: HeatSink) -> HeatSink:
    if sink.fixed is not None:
        if not 0 <= sink.fixed < 1e6:
            raise ValueError("The thermal resistance cannot be negative.")
        return sink
    if sink.material not in MATERIALS:
        raise ValueError(f"The material '{sink.material}' is not known. There are: "
                         + ", ".join(MATERIALS) + ".")
    if sink.layer not in LAYERS:
        raise ValueError(f"The layer '{sink.layer}' is not known. There are: "
                         + ", ".join(LAYERS) + ".")
    if not all(0 < v <= 5000 for v in sink.size):
        raise ValueError("Width, height and thickness must be larger than 0 mm.")
    if sink.fins and sink.fins[0]:
        n, depth, thick = sink.fins
        if n < 0 or depth <= 0 or thick <= 0:
            raise ValueError("Depth and thickness of the fins must be larger than 0 mm.")
        if n * thick >= sink.size[0]:
            raise ValueError("So many fins do not fit on the width of the plate.")
    if sink.area is not None and not 0 < sink.area < 1e7:
        raise ValueError("The surface must be larger than 0 cm².")
    if sink.thickness is not None and sink.thickness < 0:
        raise ValueError("The thickness of the layer cannot be negative.")
    if sink.conductivity is not None and sink.conductivity <= 0:
        raise ValueError("The conductivity of the layer must be larger than 0.")
    return sink
