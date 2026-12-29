"""Circuit symbols in LTspice's .asy format, and how they are turned and mirrored."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

ORIENTATIONS = ("R0", "R90", "R180", "R270", "M0", "M90", "M180", "M270")


def turn(x: float, y: float, orientation: str) -> tuple[float, float]:
    """A point of a symbol in the drawing: first turned clockwise, then mirrored."""
    for _ in range(int(orientation[1:]) // 90):
        x, y = -y, x
    return (-x, y) if orientation[0] == "M" else (x, y)


def rotated(orientation: str) -> str:
    """The orientation after a quarter turn clockwise on the screen."""
    angle = int(orientation[1:])
    if orientation[0] == "M":       # mirrored: the inner angle runs the other way
        return f"M{(angle - 90) % 360}"
    return f"R{(angle + 90) % 360}"


def mirrored(orientation: str) -> str:
    return ("R" if orientation[0] == "M" else "M") + orientation[1:]


@dataclass(frozen=True)
class Pin:
    x: int
    y: int
    name: str
    order: int
    label: str = "NONE"             # where the name is written: LEFT, RIGHT, TOP, BOTTOM
    offset: int = 0


@dataclass(frozen=True)
class Shape:
    kind: str                       # "line", "rect", "circle", "arc" or "text"
    points: tuple[int, ...]
    text: str = ""
    align: str = "Left"


@dataclass
class Symbol:
    name: str
    shapes: list[Shape] = field(default_factory=list)
    pins: list[Pin] = field(default_factory=list)       # in SPICE order
    attributes: dict[str, str] = field(default_factory=dict)
    windows: dict[int, tuple[int, int, str]] = field(default_factory=dict)

    @property
    def prefix(self) -> str:
        return self.attributes.get("Prefix", "X")

    @property
    def description(self) -> str:
        return self.attributes.get("Description", "")

    def box(self) -> tuple[int, int, int, int]:
        """left, top, right, bottom of the drawing and the pins."""
        xs, ys = [p.x for p in self.pins], [p.y for p in self.pins]
        for shape in self.shapes:
            if shape.kind == "text":
                continue
            points = shape.points[:4]
            xs += points[0::2]
            ys += points[1::2]
        if not xs:
            return -16, -16, 16, 16
        return min(xs), min(ys), max(xs), max(ys)


_KINDS = {"LINE": "line", "RECTANGLE": "rect", "CIRCLE": "circle", "ARC": "arc"}
_COUNT = {"line": 4, "rect": 4, "circle": 4, "arc": 8}


def parse_shape(line: str) -> Shape | None:
    """A LINE, RECTANGLE, CIRCLE or ARC line of an .asy or .asc file."""
    words = line.split()
    kind = _KINDS.get(words[0].upper()) if words else None
    if kind is None or len(words) < 2 + _COUNT[kind]:
        return None
    try:
        return Shape(kind, tuple(int(w) for w in words[2:2 + _COUNT[kind]]))
    except ValueError:
        return None


def parse_symbol(name: str, text: str) -> Symbol:
    symbol = Symbol(name)
    pins: list[dict] = []
    for line in text.splitlines():
        words = line.split()
        if not words:
            continue
        key = words[0].upper()
        if key in _KINDS:
            shape = parse_shape(line)
            if shape:
                symbol.shapes.append(shape)
        elif key == "TEXT" and len(words) >= 6:
            symbol.shapes.append(Shape("text", (int(words[1]), int(words[2])),
                                       line.split(None, 5)[5], words[3]))
        elif key == "WINDOW" and len(words) >= 5:
            symbol.windows[int(words[1])] = (int(words[2]), int(words[3]), words[4])
        elif key == "SYMATTR" and len(words) >= 2:
            symbol.attributes[words[1]] = line.split(None, 2)[2].strip() if len(words) > 2 else ""
        elif key == "PIN":
            pins.append({"x": int(words[1]), "y": int(words[2]), "name": "", "order": len(pins) + 1,
                         "label": words[3].upper() if len(words) > 3 else "NONE",
                         "offset": int(words[4]) if len(words) > 4 else 0})
        elif key == "PINATTR" and pins and len(words) > 2:
            if words[1].lower() == "pinname":
                pins[-1]["name"] = words[2]
            elif words[1].lower() == "spiceorder":
                pins[-1]["order"] = int(words[2])
    symbol.pins = sorted((Pin(**p) for p in pins), key=lambda p: p.order)
    return symbol


def symbol_text(symbol: Symbol) -> str:
    """The other way round, as an .asy file."""
    out = ["Version 4", "SymbolType CELL"]
    names = {kind: word for word, kind in _KINDS.items()}
    for shape in symbol.shapes:
        if shape.kind == "text":
            out.append(f"TEXT {shape.points[0]} {shape.points[1]} {shape.align} 2 {shape.text}")
        else:
            out.append(f"{names[shape.kind]} Normal " + " ".join(map(str, shape.points)))
    out += [f"WINDOW {n} {x} {y} {align} 2" for n, (x, y, align) in symbol.windows.items()]
    out += [f"SYMATTR {name} {value}" for name, value in symbol.attributes.items() if value]
    for i, pin in enumerate(symbol.pins, 1):
        out += [f"PIN {pin.x} {pin.y} {pin.label} {pin.offset}",
                f"PINATTR PinName {pin.name or i}", f"PINATTR SpiceOrder {i}"]
    return "\n".join(out) + "\n"


def read_text(path: str | Path) -> str:
    """LTspice writes UTF-8, UTF-16 or the Windows character set."""
    data = Path(path).read_bytes()
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = data.decode("utf-16")
    elif data[1:2] == b"\0":
        text = data.decode("utf-16-le")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252", errors="replace")
    return re.sub(r"\r\n?", "\n", text)


class SymbolStore:
    """Finds symbols by name: first next to the drawing, then in SimpleSpice's library."""

    def __init__(self, folder: Path) -> None:
        self._own = {p.stem.lower(): p for p in folder.glob("*.asy")}
        self._cache: dict[Path, Symbol] = {}
        self._folder: Path | None = None
        self._beside: dict[str, Path] = {}
        self._drawn: dict[str, Symbol] = {}         # by the user, in the part editor

    def add(self, name: str, symbol: Symbol) -> None:
        self._drawn[name.lower()] = symbol

    def remove(self, name: str) -> None:
        self._drawn.pop(name.lower(), None)

    def supplied(self, name: str) -> bool:
        """Does SimpleSpice come with a symbol of this name?"""
        return name.lower() in self._own

    @property
    def drawing_folder(self) -> Path | None:
        return self._folder

    @drawing_folder.setter
    def drawing_folder(self, folder: Path | None) -> None:
        """Setting it reads the folder again."""
        for path in self._beside.values():
            self._cache.pop(path, None)
        self._folder = folder
        self._beside = {p.stem.lower(): p for p in folder.glob("*.asy")} if folder else {}

    def get(self, name: str) -> Symbol | None:
        """name: as in the .asc file, such as "res" or "Digital\\\\and"."""
        stem = re.split(r"[\\/]+", name)[-1]
        path = self._beside.get(stem.lower()) or self._own.get(stem.lower())
        if path is None:
            return self._drawn.get(stem.lower())
        if path not in self._cache:
            self._cache[path] = parse_symbol(stem, read_text(path))
        return self._cache[path]
