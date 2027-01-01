"""A circuit drawing: LTspice's .asc file format, editing, and the netlist.

Coordinates are LTspice's: x to the right, y down, pins on a grid of 16. Wires are
kept split at every connection, so two things are connected if they share a point.
"""

from __future__ import annotations

import copy
import itertools
import re
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from .heat import HEATING, OWN, PACKAGE, SINK
from .library import Part, library, symbols
from .logic import NetlistError, number, temperature_text
from .sweep import is_step
from .symbols import (
    ORIENTATIONS,
    Pin,
    Shape,
    Symbol,
    mirrored,
    parse_shape,
    read_text,
    rotated,
    turn,
)
from .tolerance import ANALYSIS, TOLERANCE, Circuit, Item

GRID = 16
Point = tuple[int, int]
_ids = itertools.count(1)
ATTRIBUTES = {0: "InstName", 3: "Value", 123: "Value2", 38: "SpiceModel", 39: "SpiceLine",
              40: "SpiceLine2"}


def snap(value: float, grid: int = GRID) -> int:
    return round(value / grid) * grid


PART_LINES = {"heatsink": SINK, "package": PACKAGE, "temperature": OWN,          # see heat.py
              "tolerance": TOLERANCE}


@dataclass
class Component:
    symbol: str                     # as in the file, such as "res" or "Digital\\and"
    x: int
    y: int
    orientation: str = "R0"
    attributes: dict[str, str] = field(default_factory=dict)
    windows: dict[int, tuple[int, int, str, str]] = field(default_factory=dict)
    id: int = field(default_factory=lambda: next(_ids), compare=False)

    @property
    def definition(self) -> Symbol | None:
        return symbols().get(self.symbol)

    def may_stay_open(self, pin: Pin) -> bool:
        if self.definition.prefix == "A":           # unused inputs of a gate
            return True
        return bool(self.part) and pin.name in self.part.open.split()

    def get(self, name: str) -> str:
        """An attribute, or its default from the symbol."""
        if name in self.attributes:
            return self.attributes[name]
        return self.definition.attributes.get(name, "") if self.definition else ""

    @property
    def name(self) -> str:
        return self.attributes.get("InstName", "")

    def at(self, x: float, y: float) -> tuple[float, float]:
        """A point of the symbol in the drawing."""
        dx, dy = turn(x, y, self.orientation)
        return self.x + dx, self.y + dy

    def pins(self) -> list[Point]:
        return [self.at(p.x, p.y) for p in self.definition.pins] if self.definition else []

    def box(self) -> tuple[int, int, int, int]:
        left, top, right, bottom = self.definition.box() if self.definition else (-32, -32, 32, 32)
        (x0, y0), (x1, y1) = self.at(left, top), self.at(right, bottom)
        return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)

    @property
    def part(self) -> Part | None:
        return library().find(self.symbol, self.get("Value"))


@dataclass
class Wire:
    a: Point
    b: Point
    id: int = field(default_factory=lambda: next(_ids), compare=False)


@dataclass
class Flag:
    """The name of a net; "0" is ground."""
    x: int
    y: int
    name: str
    direction: str = ""             # of an input or output label (IOPIN)
    id: int = field(default_factory=lambda: next(_ids), compare=False)


@dataclass
class Text:
    """A comment, or SPICE directives."""
    x: int
    y: int
    text: str                       # lines separated by \n
    directive: bool = False
    align: str = "Left"
    size: int = 2
    id: int = field(default_factory=lambda: next(_ids), compare=False)


@dataclass
class Label:
    """A text of a component, placed so that it can be read."""
    attribute: str
    text: str
    x: float
    y: float
    horizontal: int                 # -1: starts at x, 0: centred, 1: ends at x
    vertical: int                   # -1: below y, 0: centred, 1: above y


@dataclass
class Netlist:
    text: str
    warnings: list[str]
    nets: dict[Point, str]          # the name of the net at every connected point


def _on(p: Point, wire: Wire) -> bool:
    """Is the point on the wire, or one of its ends?"""
    (ax, ay), (bx, by) = wire.a, wire.b
    if not (min(ax, bx) <= p[0] <= max(ax, bx) and min(ay, by) <= p[1] <= max(ay, by)):
        return False
    return (bx - ax) * (p[1] - ay) == (by - ay) * (p[0] - ax)


def _automatic_windows(comp: Component) -> dict[int, tuple[int, int, str, str]]:
    """Texts of a part that lies on its side: above and below, as LTspice does it."""
    if comp.definition is None or comp.orientation[1:] not in ("90", "270"):
        return {}
    left, top, right, bottom = comp.definition.box()
    middle = (top + bottom) // 2
    if comp.orientation[1:] == "90":
        return {0: (left, middle, "VBottom", "2"), 3: (right, middle, "VTop", "2")}
    return {0: (right, middle, "VTop", "2"), 3: (left, middle, "VBottom", "2")}


def labels(comp: Component) -> list[Label]:
    """The visible texts of a component."""
    symbol = comp.definition
    if symbol is None:
        return [Label("InstName", f"{comp.name} ({comp.symbol})", comp.x, comp.y - 40, 0, 0)]
    automatic = _automatic_windows(comp)
    windows = {n: (*w, "2") for n, w in symbol.windows.items()} | automatic | comp.windows
    windows.setdefault(0, (0, 0, "Left", "2"))
    found = []
    for index, (x, y, align, _size) in windows.items():
        attribute = ATTRIBUTES.get(index)
        text = comp.get(attribute) if attribute else ""
        if not text or align == "Invisible":
            continue
        along = turn(0, -1, comp.orientation) if align[0] == "V" else turn(1, 0, comp.orientation)
        if along[0] == 0 and index in automatic:       # would be written upwards
            x, y, align, _ = automatic[index]
            along = turn(0, -1, comp.orientation)
        side = align.removeprefix("V").lower()
        px, py = comp.at(x, y)
        if side in ("left", "right"):
            horizontal = (-1 if side == "left" else 1) * (1 if along[0] >= 0 else -1)
            vertical = 0
        else:
            horizontal = 0
            # the direction from the anchor to the text
            up = turn(-1, 0, comp.orientation) if align[0] == "V" else turn(0, -1, comp.orientation)
            vertical = {"bottom": 1, "top": -1}.get(side, 0) * (1 if up[1] <= 0 else -1)
        found.append(Label(attribute, text, px, py, horizontal, vertical))
    return found


@dataclass
class Coupling:
    """A line such as K1 L1 L2 0.99 in one of the texts."""

    text: Text
    line: str
    name: str
    coils: list[str]
    factor: str


class Schematic:
    def __init__(self) -> None:
        self.components: list[Component] = []
        self.wires: list[Wire] = []
        self.flags: list[Flag] = []
        self.texts: list[Text] = []
        self.shapes: list[Shape] = []
        self.sheet = "SHEET 1 1600 1000"
        self._kept: list[str] = []          # lines of the file that are not understood

    # -- file format ----------------------------------------------------------
    @classmethod
    def parse(cls, text: str) -> Schematic:
        self = cls()
        comp: Component | None = None
        for row, line in enumerate(text.splitlines(), 1):
            words = line.split()
            if not words:
                continue
            key = words[0].upper()
            try:
                if key == "VERSION":
                    continue
                elif key == "SHEET":
                    self.sheet = line.strip()
                elif key == "WIRE":
                    x0, y0, x1, y1 = map(int, words[1:5])
                    self.wires.append(Wire((x0, y0), (x1, y1)))
                elif key == "FLAG":
                    self.flags.append(Flag(int(words[1]), int(words[2]), " ".join(words[3:])))
                elif key == "IOPIN" and self.flags:
                    self.flags[-1].direction = words[3]
                elif key == "SYMBOL":
                    # the name may contain spaces
                    match = re.match(r"SYMBOL\s+(.+?)\s+(-?\d+)\s+(-?\d+)\s+(\w+)\s*$", line, re.I)
                    if not match or match[4] not in ORIENTATIONS:
                        raise ValueError
                    comp = Component(match[1].replace("\\\\", "\\"), int(match[2]), int(match[3]),
                                     match[4])
                    self.components.append(comp)
                elif key == "WINDOW" and comp is not None:
                    comp.windows[int(words[1])] = (int(words[2]), int(words[3]), words[4],
                                                   words[5] if len(words) > 5 else "2")
                elif key == "SYMATTR" and comp is not None:
                    parts = line.split(None, 2)
                    comp.attributes[parts[1]] = parts[2].strip() if len(parts) > 2 else ""
                elif key == "TEXT":
                    parts = line.split(None, 5)
                    content = parts[5] if len(parts) > 5 else ";"
                    directive = content[0] == "!"
                    if content[0] in "!;":
                        content = content[1:]
                    self.texts.append(Text(int(words[1]), int(words[2]),
                                           content.replace("\\n", "\n"), directive, words[3],
                                           int(words[4])))
                elif (shape := parse_shape(line)) is not None:
                    self.shapes.append(shape)
                    self._kept.append(line)
                else:
                    self._kept.append(line)
            except (ValueError, IndexError):
                raise NetlistError(f"Line {row} of the drawing cannot be read: {line}") from None
        if not text.lstrip().lower().startswith("version"):
            raise NetlistError("This is not an LTspice drawing (.asc).")
        for comp in self.components:
            automatic = _automatic_windows(comp)
            comp.windows = {n: w for n, w in comp.windows.items() if w != automatic.get(n)}
        return self

    @classmethod
    def load(cls, path: str | Path) -> Schematic:
        symbols().drawing_folder = Path(path).parent
        return cls.parse(read_text(path))

    def to_text(self) -> str:
        out = ["Version 4", self.sheet]
        out += [f"WIRE {w.a[0]} {w.a[1]} {w.b[0]} {w.b[1]}" for w in self.wires]
        for f in self.flags:
            out.append(f"FLAG {f.x} {f.y} {f.name}")
            if f.direction:
                out.append(f"IOPIN {f.x} {f.y} {f.direction}")
        for c in self.components:
            out.append("SYMBOL {} {} {} {}".format(c.symbol.replace("\\", "\\\\"), c.x, c.y,
                                                   c.orientation))
            for n, w in (_automatic_windows(c) | c.windows).items():
                out.append(f"WINDOW {n} {w[0]} {w[1]} {w[2]} {w[3]}")
            out += [f"SYMATTR {k} {v}".rstrip() for k, v in c.attributes.items()]
        for t in self.texts:
            content = t.text.replace("\n", "\\n")
            out.append(f"TEXT {t.x} {t.y} {t.align} {t.size} {'!' if t.directive else ';'}{content}")
        return "\n".join(out + self._kept) + "\n"

    def copy(self) -> Schematic:
        return copy.deepcopy(self)

    # -- items ------------------------------------------------------------------
    def items(self) -> Iterable[Component | Wire | Flag | Text]:
        return itertools.chain(self.components, self.wires, self.flags, self.texts)

    def by_id(self, ids: set[int]) -> list[Component | Wire | Flag | Text]:
        return [i for i in self.items() if i.id in ids]

    def pin_points(self) -> set[Point]:
        return {p for c in self.components for p in c.pins()}

    def free_name(self, letter: str) -> str:
        used = {c.name.lower() for c in self.components}
        return next(f"{letter}{n}" for n in itertools.count(1) if f"{letter}{n}".lower() not in used)

    def add_part(self, part: Part, x: int, y: int, orientation: str = "R0",
                 attributes: dict[str, str] | None = None) -> Component:
        """Place a part. A wire that runs from pin to pin below it is cut."""
        comp = new_component(part, x, y, orientation)
        comp.attributes.update(attributes or {})
        comp.attributes["InstName"] = self.free_name(part.name or comp.definition.prefix[0]
                                                     if comp.definition.prefix != "X"
                                                     else part.name or "U")
        self.components.append(comp)
        self.tidy()
        pins = set(comp.pins())
        self.wires = [w for w in self.wires if not (w.a in pins and w.b in pins)]
        return comp

    def add_wire(self, *points: Point) -> None:
        self.wires += [Wire(a, b) for a, b in zip(points, points[1:]) if a != b]
        self.tidy()

    def drawn(self, points: list[Point]) -> list[tuple[Point, Point]]:
        """The pieces of a wire that is drawn along these points. Where it runs through a part,
        from a pin to the one on the other side, the piece inside is left out: it would short the
        part. A wire from just one pin to the other is meant as a short, and stays."""
        path: list[Point] = []
        for point in points:                    # without the points inside a straight line
            if path and point == path[-1]:
                continue
            if len(path) > 1 and any(path[-2][i] == path[-1][i] == point[i] and
                                     (path[-1][1 - i] - path[-2][1 - i]) *
                                     (point[1 - i] - path[-1][1 - i]) > 0 for i in (0, 1)):
                path.pop()
            path.append(point)
        lines = list(zip(path, path[1:]))
        gaps = [] if len(lines) == 1 and set(lines[0]) in self._across() else self._across()
        pieces = []
        for a, b in lines:
            along = 0 if a[1] == b[1] else 1
            if a[1 - along] != b[1 - along]:
                pieces.append((a, b))
                continue
            low, high = sorted((a, b))
            for p, q in sorted(sorted(gap) for gap in gaps):
                if p[1 - along] == q[1 - along] == a[1 - along] and \
                        low[along] <= p[along] and q[along] <= high[along]:
                    if p > low:
                        pieces.append((low, p))
                    low = max(low, q)
            if high > low:
                pieces.append((low, high))
        return pieces

    def _across(self) -> list[set[Point]]:
        """The pairs of pins in one line on opposite sides of a part, such as collector and
        emitter. Not the inputs of a gate, which are all on one side."""
        found = []
        for comp in self.components:
            pins, box = comp.pins(), comp.box()
            for p, q in itertools.combinations(pins, 2):
                for i in (0, 1):                # i: across the line, 1 - i: along it
                    if p[i] == q[i] and p != q and (len(pins) == 2 or (
                            box[i] < p[i] < box[i + 2] and
                            sorted((p[1 - i], q[1 - i])) == [box[1 - i], box[3 - i]])):
                        found.append({p, q})
        return found

    def remove(self, ids: set[int]) -> None:
        for comp in self.components:
            if comp.id in ids and comp.definition:
                self.rename_coil(spice_name(comp), None)
                self.rename_part_lines(shown_name(comp), None)
                self.rename_sweep(comp, sweep_name(comp), None)
        for items in (self.components, self.wires, self.flags, self.texts):
            items[:] = [i for i in items if i.id not in ids]
        self.tidy()

    def add(self, other: Schematic) -> set[int]:
        """Insert a copy of the items of another drawing. Returns their ids."""
        new = other.copy()
        ids = set()
        for item in new.items():
            item.id = next(_ids)
            ids.add(item.id)
        for comp in new.components:
            if any(c.name.lower() == comp.name.lower() for c in self.components):
                comp.attributes["InstName"] = self.free_name(comp.name.rstrip("0123456789") or "U")
            self.components.append(comp)
        self.wires += new.wires
        self.flags += new.flags
        self.texts += new.texts
        return ids

    def part_of(self, ids: set[int]) -> Schematic:
        """A drawing with only these items."""
        found = self.copy()
        for items in (found.components, found.wires, found.flags, found.texts):
            items[:] = [i for i in items if i.id in ids]
        found.shapes, found._kept = [], []
        return found

    def exchange(self, comp: Component, part: Part) -> None:
        """Make another part of a component: BC547 -> BSS84. Its wires follow the pins."""
        before = comp.pins()
        comp.symbol = part.symbol
        comp.windows = {}
        new = new_component(part, comp.x, comp.y, comp.orientation)
        # a longer cable stays longer: values that the new part has too
        known = {n.lower() for n in library().parameters(part.value)} if not part.params else ()
        kept = [f"{n}={v}" for n, v in re.findall(r"(\w+)\s*=\s*(\{[^}]*\}|\S+)", comp.get("SpiceLine"))
                if n.lower() in known]
        if kept:
            new.attributes["SpiceLine"] = " ".join(kept)
        for name in ("Value", "Value2", "SpiceLine", "SpiceLine2", "SpiceModel"):
            comp.attributes.pop(name, None)
            if name in new.attributes:
                comp.attributes[name] = new.attributes[name]
        after = comp.pins()
        others = {p for c in self.components if c is not comp for p in c.pins()}
        others |= {(f.x, f.y) for f in self.flags}
        if len(before) == len(after):
            self._drag({a: b for a, b in zip(before, after) if a != b}, others, set())
        self.tidy()

    # -- moving -------------------------------------------------------------------
    def move(self, ids: set[int], dx: int, dy: int) -> None:
        """Move items. Wires that are connected to them are stretched."""
        if not dx and not dy:
            return
        moved: set[Point] = set()
        fixed: set[Point] = set()
        for comp in self.components:
            (moved if comp.id in ids else fixed).update(comp.pins())
        for flag in self.flags:
            (moved if flag.id in ids else fixed).add((flag.x, flag.y))
        for wire in self.wires:
            if wire.id in ids:
                moved.update((wire.a, wire.b))
        for item in self.by_id(ids):
            if isinstance(item, Wire):
                item.a = (item.a[0] + dx, item.a[1] + dy)
                item.b = (item.b[0] + dx, item.b[1] + dy)
            else:
                item.x += dx
                item.y += dy
        self._drag({p: (p[0] + dx, p[1] + dy) for p in moved}, fixed, ids)

    def follow_symbol(self, name: str, before: Symbol) -> bool:
        """A symbol was drawn anew: the wires follow the pins of the same name."""
        users = [c for c in self.components if c.symbol.lower() == name.lower() and c.definition]
        for comp in users:
            new = {p.name: comp.at(p.x, p.y) for p in comp.definition.pins}
            others = {p for c in self.components if c is not comp for p in c.pins()}
            others |= {(f.x, f.y) for f in self.flags}
            self._drag({comp.at(p.x, p.y): new[p.name] for p in before.pins
                        if p.name in new and new[p.name] != comp.at(p.x, p.y)}, others, set())
        self.tidy()
        return bool(users)

    def _drag(self, moves: dict[Point, Point], fixed: set[Point], skip: set[int]) -> None:
        """Let the wires follow points that have moved, with right angles."""
        added: list[Wire] = []
        for wire in self.wires:
            if wire.id in skip:
                continue
            a, b = (p in moves and p not in fixed for p in (wire.a, wire.b))
            if a and b:
                wire.a, wire.b = moves[wire.a], moves[wire.b]
            elif a or b:
                old, end = (wire.a, wire.b) if a else (wire.b, wire.a)
                new = moves[old]
                # the piece at the fixed end keeps its direction
                corner = (new[0], end[1]) if old[1] == end[1] else (end[0], new[1])
                wire.a, wire.b = new, corner
                added.append(Wire(corner, end))
        # two pins that touched, or a wire that ends at both: connect them again
        for old, new in moves.items():
            if old in fixed and old != new:
                corner = (new[0], old[1])
                added += [Wire(old, corner), Wire(corner, new)]
        self.wires += added

    def pivot(self, ids: set[int]) -> tuple[float, float]:
        """The middle of the items (of their pins, if there are any)."""
        points: list[tuple[float, float]] = []
        for item in self.by_id(ids):
            if isinstance(item, Component):
                points += item.pins() or [(item.x, item.y)]
            elif isinstance(item, Wire):
                points += [item.a, item.b]
            else:
                points.append((item.x, item.y))
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2

    def rotate(self, ids: set[int], pivot: tuple[float, float] | None = None) -> None:
        """A quarter turn clockwise."""
        cx, cy = pivot or self.pivot(ids)
        # around a grid point, so that everything stays on the grid
        cx, cy = (int(c // GRID) * GRID for c in (cx, cy))
        self._transform(ids, lambda x, y: (cx - (y - cy), cy + (x - cx)), rotated)

    def flip(self, ids: set[int], axis: str) -> None:
        """Flip around the x axis (upside down) or the y axis (left to right)."""
        cx, cy = self.pivot(ids)
        if axis == "y":
            self._transform(ids, lambda x, y: (int(2 * cx) - x, y), mirrored)
        else:
            self._transform(ids, lambda x, y: (x, int(2 * cy) - y),
                            lambda o: rotated(rotated(mirrored(o))))

    def _transform(self, ids: set[int], place: Callable[[int, int], Point],
                   orientation: Callable[[str], str]) -> None:
        for item in self.by_id(ids):
            if isinstance(item, Wire):
                item.a, item.b = place(*item.a), place(*item.b)
            else:
                item.x, item.y = place(item.x, item.y)
                if isinstance(item, Component):
                    item.orientation = orientation(item.orientation)
                    item.windows = {}

    # -- connections ----------------------------------------------------------------
    def tidy(self) -> None:
        """Merge wires in one line, and split them where something is connected."""
        old = {frozenset((w.a, w.b)): w for w in self.wires}
        wires = [w for w in old.values() if w.a != w.b]
        rows: dict[int, list[tuple[int, int]]] = defaultdict(list)
        columns: dict[int, list[tuple[int, int]]] = defaultdict(list)
        slanted = []
        directions: dict[Point, set[object]] = defaultdict(set)
        for w in wires:
            (ax, ay), (bx, by) = sorted((w.a, w.b))
            if ay == by:
                rows[ay].append((ax, bx))
                directions[ax, ay].add("right")
                directions[bx, by].add("left")
            elif ax == bx:
                columns[ax].append((ay, by))
                directions[ax, ay].add("down")
                directions[bx, by].add("up")
            else:
                slanted.append(w)
                directions[ax, ay].add(w.id)
                directions[bx, by].add(-w.id)
        for (x, y), found in directions.items():
            if any(a < x < b for a, b in rows.get(y, ())):
                found |= {"left", "right"}
            if any(a < y < b for a, b in columns.get(x, ())):
                found |= {"up", "down"}
        joints = {p for p, found in directions.items()
                  if len(found) > 2 or any(isinstance(d, int) for d in found)}
        joints |= self.pin_points() | {(f.x, f.y) for f in self.flags}
        in_row, in_column = defaultdict(list), defaultdict(list)
        for x, y in joints:
            in_row[y].append(x)
            in_column[x].append(y)
        pieces: list[tuple[Point, Point]] = []
        for lines, cuts, point in ((rows, in_row, lambda v, at: (v, at)),
                                   (columns, in_column, lambda v, at: (at, v))):
            for at, spans in lines.items():
                merged: list[list[int]] = []
                for low, high in sorted(spans):
                    if merged and low <= merged[-1][1]:
                        merged[-1][1] = max(merged[-1][1], high)
                    else:
                        merged.append([low, high])
                for low, high in merged:
                    ends = [low, *sorted(c for c in cuts.get(at, ()) if low < c < high), high]
                    pieces += [(point(a, at), point(b, at)) for a, b in zip(ends, ends[1:])]
        self.wires = [old.get(frozenset(p)) or Wire(*p) for p in pieces] + slanted

    def ends(self) -> dict[Point, int]:
        """How many wires, pins and labels meet at every point."""
        count: dict[Point, int] = defaultdict(int)
        for wire in self.wires:
            count[wire.a] += 1
            count[wire.b] += 1
        for comp in self.components:
            for pin in comp.pins():
                count[pin] += 1
        for flag in self.flags:
            count[flag.x, flag.y] += 1
        return count

    def nets(self) -> dict[Point, str]:
        """The name of the net at every end of a wire and every pin."""
        parent: dict[object, object] = {}

        def find(p):
            parent.setdefault(p, p)
            while parent[p] != p:
                parent[p] = parent[parent[p]]
                p = parent[p]
            return p

        def join(a, b):
            parent[find(a)] = find(b)

        points = self.pin_points() | {(f.x, f.y) for f in self.flags}
        points |= {p for w in self.wires for p in (w.a, w.b)}
        rows, columns = defaultdict(list), defaultdict(list)
        for p in points:
            find(p)
            rows[p[1]].append(p)
            columns[p[0]].append(p)
        for wire in self.wires:
            join(wire.a, wire.b)
            near = rows[wire.a[1]] if wire.a[1] == wire.b[1] else \
                columns[wire.a[0]] if wire.a[0] == wire.b[0] else points
            for p in near:
                if _on(p, wire):
                    join(p, wire.a)
        for flag in self.flags:
            join((flag.x, flag.y), "0" if flag.name.lower() in ("0", "gnd")
                 else "=" + flag.name.lower())
        names: dict[object, str] = {}
        if "0" in parent:
            names[find("0")] = "0"
        for flag in sorted(self.flags, key=lambda f: f.name):
            names.setdefault(find((flag.x, flag.y)), re.sub(r"\s+", "_", flag.name))
        used = {n.lower() for n in names.values()}
        numbers = (f"N{i:03d}" for i in itertools.count(1))
        result = {}
        for p in sorted(points, key=lambda p: (p[1], p[0])):
            root = find(p)
            if root not in names:
                names[root] = next(n for n in numbers if n.lower() not in used)
            result[p] = names[root]
        return result

    def net_at(self, x: float, y: float, reach: float = 0) -> str | None:
        """The net of the wire at a point."""
        for wire in self.wires:
            if distance(x, y, wire) <= reach:
                return self.nets()[wire.a]
        return None

    # -- netlist ----------------------------------------------------------------------
    def directives(self) -> list[str]:
        return [line.strip() for t in self.texts if t.directive for line in t.text.split("\n")
                if line.strip()[:1] not in ("", ";", "*") or line.strip()[:2] == "*@"]

    def analysis(self) -> Text | None:
        """The directive with the simulation, .tran or .ac."""
        return next((t for t in self.texts if t.directive
                     and re.search(r"^\s*\.(tran|ac)\b", t.text, re.I | re.M)), None)

    # -- coupled inductors ----------------------------------------------------------
    def inductors(self) -> list[Component]:
        return [c for c in self.components if c.definition
                and c.definition.prefix[:1].upper() == "L"]

    def couplings(self) -> list[Coupling]:
        found = []
        for text in self.texts:
            for line in text.text.split("\n") if text.directive else ():
                words = line.split()
                if len(words) > 3 and words[0][0] in "kK" and all(w[0] in "lL" for w in words[1:-1]):
                    found.append(Coupling(text, line, words[0], words[1:-1], words[-1]))
        return found

    def coupling_of(self, comp: Component) -> Coupling | None:
        name = spice_name(comp).lower()
        return next((k for k in self.couplings() if name in (c.lower() for c in k.coils)), None)

    def set_coupling(self, old: Coupling | None, coils: list[str], factor: str) -> None:
        """Change a coupling, add one (old is None), or remove it (less than two coils)."""
        if old is None:
            used = {k.name.lower() for k in self.couplings()}
            name = next(f"K{n}" for n in itertools.count(1) if f"k{n}" not in used)
            boxes = [c.box() for c in self.inductors() if spice_name(c) in coils]
            self.texts.append(Text(snap(min(b[0] for b in boxes)), snap(max(b[3] for b in boxes)) + 32,
                                   " ".join([name, *coils, factor]), True))
            return
        lines = old.text.text.split("\n")
        at = lines.index(old.line)
        lines[at:at + 1] = [" ".join([old.name, *coils, factor])] if len(coils) > 1 else []
        old.text.text = "\n".join(lines)
        if not old.text.text.strip():
            self.texts.remove(old.text)

    def rename_coil(self, before: str, after: str | None) -> None:
        """An inductor has another name, or is gone (None)."""
        for old in self.couplings():
            if before.lower() in (c.lower() for c in old.coils):
                coils = [after if c.lower() == before.lower() else c for c in old.coils]
                self.set_coupling(old, [c for c in coils if c], old.factor)

    # -- temperature: lines of the directives, see heat.py ---------------------------
    def _lines(self) -> list[str]:
        return [line.strip() for t in self.texts if t.directive for line in t.text.split("\n")]

    def _change_lines(self, wanted: Callable[[str], bool], new: list[str]) -> None:
        """Takes the lines out for which wanted is False, and adds the new ones."""
        for text in [t for t in self.texts if t.directive]:
            lines = text.text.split("\n")
            kept = [line for line in lines if wanted(line.strip())]
            if len(kept) < len(lines):
                text.text = "\n".join(kept)
                if not text.text.strip():
                    self.texts.remove(text)
        if new:
            home = self.analysis()
            if home is not None:
                home.text = "\n".join([home.text, *new])
            else:
                left = min((c.box()[0] for c in self.components), default=0)
                below = max((c.box()[3] for c in self.components), default=0)
                self.texts.append(Text(snap(left), snap(below) + 48, "\n".join(new), True))

    def temperature(self) -> str:
        """As it is written in the settings: "25 85" or "-50 to 150 step 25"."""
        return " ".join(filter(None, map(temperature_text, self._lines())))

    def set_temperature(self, line: str) -> None:
        """line: .temp or .step temp, or empty for the usual temperature."""
        self._change_lines(lambda old: not temperature_text(old), [line] if line else [])

    @property
    def heating(self) -> bool:
        return any(line.lower() == HEATING for line in self._lines())

    def set_heating(self, on: bool) -> None:
        if on != self.heating:
            self._change_lines(lambda old: old.lower() != HEATING, [HEATING] if on else [])

    # -- parameter sweeps: .param and .step, see sweepdialog.py -----------------------
    def sweeps(self) -> list[str]:
        return [line for line in self._lines() if is_step(line)]

    def parameters(self) -> dict[str, str]:
        """{name: value} of the .param lines."""
        return {name: value for line in self._lines() if line.lower().startswith(".param")
                for name, value in PARAMETER.findall(line)}

    def add_lines(self, new: list[str]) -> None:
        self._change_lines(lambda line: True, new)

    def remove_step(self, name: str) -> None:
        self._change_lines(lambda line: not (is_step(line) and re.match(
            rf"\.step\s+((lin|dec|oct)\s+)?param\s+{re.escape(name)}\b", line, re.I)), [])

    def remove_parameter(self, name: str) -> None:
        self._change_lines(lambda line: not re.fullmatch(
            rf"\.param\s+{re.escape(name)}\s*=\s*(\{{[^}}]*\}}|\S+)", line, re.I), [])

    def rename_sweep(self, comp: Component, before: str, after: str | None) -> None:
        """A part has another name, or is gone (None). Only for what the dialog has made."""
        values = " ".join(comp.attributes.values())
        for name in self.parameters():
            if not name.lower().startswith(before.lower() + "_") or "{" + name + "}" not in values \
                    or any("{" + name + "}" in " ".join(c.attributes.values())
                           for c in self.components if c is not comp):
                continue
            if after is None:
                self.remove_step(name)
                self.remove_parameter(name)
                continue
            new = after + name[len(before):]
            word = re.compile(rf"(?<!\w){re.escape(name)}(?!\w)")
            for text in self.texts:
                if text.directive:
                    text.text = word.sub(new, text.text)
            for key, value in comp.attributes.items():
                comp.attributes[key] = value.replace("{" + name + "}", "{" + new + "}")

    def part_lines(self, kind: str) -> dict[str, str]:
        """{part in lower case: text} of the lines *@heatsink, *@package or *@temperature"""
        return {m[1].lower(): m[2] for line in self._lines() if (m := PART_LINES[kind].match(line))}

    def set_part_line(self, kind: str, name: str, value: str | None) -> None:
        if value is not None or name.lower() in self.part_lines(kind):
            def others(line: str) -> bool:
                match = PART_LINES[kind].match(line)
                return match is None or match[1].lower() != name.lower()
            self._change_lines(others, [f"*@{kind} {name} {value}"] if value is not None else [])

    # -- tolerances and the worst case, see tolerance.py -----------------------------
    def tolerable(self, comp: Component) -> tuple[dict[str, Item], str | None]:
        """What can have a tolerance, by its name in lower case, and the one that the part is
        about: "" is the value of a resistor."""
        if comp.definition is None:
            return {}, None
        try:
            line, models = _spice_line(comp, spice_name(comp), self.nets(), self.ends(), [])
        except NetlistError:
            return {}, None
        usual = [text for text in self._lines() if text.lower().startswith(".param")]
        circuit = Circuit("\n".join(["*", *usual, line, library().models_for(models)]))
        if not circuit.devices:
            return {}, None
        found = circuit.find(circuit.devices[0])
        return found, circuit.main(circuit.devices[0], found)

    def tolerances(self, comp: Component) -> dict[str, str]:
        """{name of the value in lower case, "" for the main one: tolerance as it is written}"""
        text = self.part_lines("tolerance").get(shown_name(comp).lower(), "")
        pairs = (word.rpartition("=") for word in re.sub(r"\s*=\s*", "=", text).split())
        return {key.lower(): spec for key, _, spec in pairs}

    def set_tolerances(self, comp: Component, chosen: dict[str, str]) -> None:
        words = [f"{key}={spec}" if key else spec for key, spec in chosen.items() if spec]
        self.set_part_line("tolerance", shown_name(comp), " ".join(words) or None)

    def extremes(self) -> str:
        """The line of a worst case or Monte Carlo analysis, or ""."""
        return next((line for line in self._lines() if ANALYSIS.match(line)), "")

    def set_extremes(self, line: str) -> None:
        self._change_lines(lambda old: not ANALYSIS.match(old), [line] if line else [])

    def rename_part_lines(self, before: str, after: str | None) -> None:
        """A part has another name, or is gone (None)."""
        for kind in PART_LINES:
            value = self.part_lines(kind).get(before.lower())
            if value is not None:
                self.set_part_line(kind, before, None)
                if after is not None:
                    self.set_part_line(kind, after, value)

    def _model_files(self, wanted: set[str], directives: list[str]) -> list[str]:
        """Symbols beside the drawing can name the file with their model, as in LTspice."""
        folder, found = symbols().drawing_folder, []
        for comp in self.components:
            name = re.split(r"[\\/]+", comp.get("ModelFile"))[-1]
            model = (comp.get("SpiceModel") or comp.get("Value")).split(" ")[0]
            if name and folder is not None and (folder / name).is_file() and model in wanted \
                    and model.lower() not in library().models \
                    and not any(name.lower() in line.lower() for line in directives + found):
                found.append(f".lib {name}")
        return found

    def netlist(self, title: str = "SimpleSpice") -> Netlist:
        """The netlist in LTspice's syntax, with the models from the library."""
        warnings: list[str] = []
        nets = self.nets()
        if not self.components:
            raise NetlistError("The drawing is empty.")
        if "0" not in nets.values():
            raise NetlistError("The circuit has no ground. Connect one net to a ground symbol.")
        unknown = sorted({c.symbol for c in self.components if c.definition is None})
        if unknown:
            raise NetlistError("Unknown symbols: " + ", ".join(unknown) + ". Put their .asy files "
                               "next to the drawing, or replace them.")
        ends = self.ends()
        out, wanted, seen = [f"* {title}"], set(), {}
        for comp in self.components:
            name = spice_name(comp)
            if name.lower() in seen:
                raise NetlistError(f"The name {comp.name or name} is used twice.")
            seen[name.lower()] = comp
            line, models = _spice_line(comp, name, nets, ends, warnings)
            out.append(line)
            wanted |= models
        for k in self.couplings():
            for coil in k.coils:
                if coil.lower() not in seen:
                    raise NetlistError(f"{k.name} couples {coil}, which is not in the drawing.")
        directives = self.directives()
        directives, files = _files(directives + self._model_files(wanted, directives))
        defined = {m.lower() for text in ["\n".join(directives), *files]
                   for m in re.findall(r"^\s*\.(?:model|subckt)\s+(\S+)", text, re.I | re.M)}
        out += directives
        for name in sorted(wanted, key=str.lower):
            if not files and name.lower() not in defined and name.lower() not in library().models \
                    and re.fullmatch(r"[\w.+-]+", name):
                users = [c.name for c in self.components if name in
                         (c.get("Value").split(" ")[0], c.get("SpiceModel").split(" ")[0])]
                warnings.append(f"{', '.join(users)}: the model {name} is not in the library. Choose "
                                "another component, or add the model file.")
        models = library().models_for({m for m in wanted if m.lower() not in defined})
        if models:
            out.append(models)
        return Netlist("\n".join([*out, ".end"]) + "\n", warnings, nets)


def _files(directives: list[str]) -> tuple[list[str], list[str]]:
    """Check .lib and .include. Returns the directives and the contents of the files."""
    kept, contents = [], []
    folder = symbols().drawing_folder
    for line in directives:
        match = re.match(r"\s*\.(?:lib|include|inc)\s+\"?([^\"]+?)\"?\s*$", line, re.I)
        if match:
            path = Path(match[1])
            if not path.is_absolute() and folder is not None:
                path = folder / path
            if not path.is_file():
                if path.name.lower() == "opamp.sub":
                    continue                # LTspice's ideal op-amp is in our library
                raise NetlistError(f"File not found: {match[1]}")
            contents.append(read_text(path))
            line = f'.include "{match[1]}"'
        kept.append(line)
    return kept, contents


def new_component(part: Part, x: int, y: int, orientation: str = "R0") -> Component:
    """A component as it comes from the library, still without a name."""
    comp = Component(part.symbol, x, y, orientation)
    if part.value:
        comp.attributes["Value"] = part.value
        if part.params:
            comp.attributes["SpiceLine"] = part.params
    elif part.params:
        comp.attributes["Value"] = part.params
    return comp


def spice_name(comp: Component) -> str:
    letter = comp.definition.prefix[:1].upper()
    name = re.sub(r"\s+", "_", comp.name) or "?"
    return name if name[0].upper() == letter else letter + name


def shown_name(comp: Component) -> str:
    """As in the names of the signals, such as P(U1), where the netlist has XU1."""
    name = spice_name(comp)
    return name[1:] if name[0] in "xX" and name[1:2].isalpha() else name


def sweep_name(comp: Component) -> str:
    """What the names of its parameters start with."""
    return re.sub(r"\W", "_", shown_name(comp))


PARAMETER = re.compile(r"(\w+)\s*=\s*(\{[^{}]*\}|[^\s{}]+)")


def plain_value(text: str) -> str:
    """How people write values, for SPICE: 4k7, 4,7k, 10kΩ and 1µ."""
    text = text.strip().replace("µ", "u").replace("μ", "u").rstrip("Ωω\u2126").strip()
    if match := re.fullmatch(r"(\d+)(meg|[kmunprKMUNPRgG])(\d+)", text):
        unit = "" if match[2] in "rR" else match[2]
        return f"{match[1]}.{match[3]}{unit}"
    if re.fullmatch(r"\d+,\d+\s*[a-zA-Z]*", text):
        text = text.replace(",", ".")
    return re.sub(r"^([\d.]+)\s+([a-zA-Z]+)$", r"\1\2", text)


def _spice_line(comp: Component, name: str, nets: dict[Point, str], ends: dict[Point, int],
                warnings: list[str]) -> tuple[str, set[str]]:
    symbol, letter = comp.definition, name[0].upper()
    points = comp.pins()
    if letter == "A":                       # logic: open terminals belong to com
        by_number = {pin.order: p for pin, p in zip(symbol.pins, points) if ends[p] > 1}
        com = nets[by_number[8]] if 8 in by_number else "0"
        nodes = [nets[by_number[n]] if n in by_number else com for n in range(1, 9)]
        if not any(n in by_number for n in (6, 7)):
            warnings.append(f"{comp.name}: no output is connected.")
    else:
        for pin, p in zip(symbol.pins, points):
            if ends[p] < 2 and not comp.may_stay_open(pin):
                warnings.append(f"{comp.name}: pin {pin.name or pin.order} is not connected.")
        nodes = [nets[p] for p in points]
    first = (comp.get("SpiceModel") or comp.get("Value")).split(" ")[0]
    if letter in "DQMJ" and library().is_subckt(first):
        name = "X" + name                   # a transistor that is modelled as several parts
    elif symbol.prefix.upper() in ("QN", "QP") and len(nodes) == 3:
        nodes.append("0")
    elif symbol.prefix.upper() in ("MN", "MP") and len(nodes) == 3:
        nodes.append(nodes[2])
    model, value, value2 = (comp.get(n) for n in ("SpiceModel", "Value", "Value2"))
    if re.search(r"\.(lib|sub)$", model, re.I):         # a file, not a model
        model, value, value2 = "", value2 or value, ""
    if letter in "RCL":
        value = plain_value(value)
        if not value or value.upper() == letter:
            raise NetlistError(f"{comp.name} has no value.")
        if letter == "R" and re.match(r"-\s*[\d.]", value):
            raise NetlistError(f"{comp.name}: a resistance cannot be negative ({value}).")
        if letter == "R" and re.fullmatch(r"[\d.]+M", value):
            warnings.append(f"{comp.name}: {value} means milliohm in SPICE. Write "
                            f"{value[:-1]}Meg for megaohm.")
    elif letter in "VIEFGH":
        # but not in the name of a file or its column
        value = re.sub(r'"[^"]*"|\b(?:wave)?(?:file|col)\s*=\s*[^\s"]+|(?<=[\d.])[µμ]',
                       lambda m: "u" if len(m[0]) == 1 else m[0], value, flags=re.I)
    words = [w for w in (model, value, value2, comp.get("SpiceLine"), comp.get("SpiceLine2")) if w]
    models = set()
    if letter in "DQMJX" and words:
        first = words[0].split()[0]
        models = {first}
        _check_supply(comp, first, " ".join(words[1:]), warnings)
    return " ".join([name, *nodes, *words]), models


SUPPLY = {"74HC": (2, 6), "74HCT": (4.5, 5.5), "74LVC1G": (1.65, 5.5), "74LVC2G": (1.65, 5.5),
          "74LVC3G": (1.65, 5.5), "74LVC": (1.65, 3.6), "74LV": (2, 5.5), "74AHC": (2, 5.5),
          "74AHCT": (4.5, 5.5), "74AC": (2, 6), "74ACT": (4.5, 5.5), "74LS": (4.75, 5.25),
          "CD": (3, 18)}      # V


def _check_supply(comp: Component, model: str, params: str, warnings: list[str]) -> None:
    series = re.match(r"(74(?:A?HCT?|ACT?|LS|LVC[123]G|LVC|LV)|CD(?=4\d\d\d))\d", model, re.I)
    given = re.search(r"\bVCC\s*=\s*([^\s{}]+)", params, re.I)
    if series and given:
        try:
            volts = number(plain_value(given[1]))
        except ValueError:
            return
        low, high = SUPPLY[series[1].upper()]
        if not low <= volts <= high:
            warnings.append(f"{comp.name}: VCC = {volts:g} V, but a {model.upper()} needs "
                            f"{low} to {high} V.")


def distance(x: float, y: float, wire: Wire) -> float:
    """From a point to a wire."""
    (ax, ay), (bx, by) = wire.a, wire.b
    dx, dy = bx - ax, by - ay
    length = dx * dx + dy * dy
    t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / length)) if length else 0.0
    return ((x - ax - t * dx) ** 2 + (y - ay - t * dy) ** 2) ** 0.5
