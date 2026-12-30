"""The drawing area for circuits."""

from __future__ import annotations

import math
import re

from PyQt5.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import (
    QColor,
    QCursor,
    QFont,
    QFontMetricsF,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QTransform,
)
from PyQt5.QtWidgets import QApplication, QSizePolicy, QWidget

from .library import Part, symbols
from .logic import NetlistError
from .schematic import (
    GRID,
    Component,
    Flag,
    Schematic,
    Text,
    Wire,
    distance,
    labels,
    new_component,
    shown_name,
    snap,
)
from .symbols import Shape, Symbol, mirrored, rotated, turn

BACKGROUND, DOTS = "#08090b", "#2b323c"
BODY, FILL, WIRE = "#dbe6f0", "#141a22", "#3ddc5a"
NAME, VALUE, NOTE, DIRECTIVE = "#ffd75e", "#aab2bd", "#8a929d", "#3fa7ff"
LOSS, HOT = "#ff9f43", "#ff4d4d"  # the power loss of a part
NET_NAME = "#8a93a0"
SELECTED, OPEN_PIN = "#1ec8ff", "#ff9a3c"
TEXT_HEIGHT = 17                # of size 2, in drawing units
UNDO_STEPS = 200
_paths: dict[int, tuple[Symbol, QPainterPath, QPainterPath]] = {}


def _outline(symbol: Symbol) -> tuple[QPainterPath, QPainterPath]:
    """The lines of a symbol, and its closed shapes that are filled."""
    if id(symbol) not in _paths:
        _paths[id(symbol)] = symbol, *outline(symbol.shapes)
    return _paths[id(symbol)][1:]


def outline(shapes: list[Shape]) -> tuple[QPainterPath, QPainterPath]:
    lines, bodies = QPainterPath(), QPainterPath()
    end = None
    for shape in shapes:
        if shape.kind == "text":
            continue
        x0, y0, x1, y1 = shape.points[:4]
        rect = QRectF(QPointF(x0, y0), QPointF(x1, y1)).normalized()
        if shape.kind == "line":
            if end != (x0, y0):
                lines.moveTo(x0, y0)
            lines.lineTo(x1, y1)
            end = (x1, y1)
            continue
        end = None
        if shape.kind == "rect":
            bodies.addRect(rect)
        elif shape.kind == "circle":
            bodies.addEllipse(rect)
        else:
            c = rect.center()
            angles = [math.degrees(math.atan2(-(y - c.y()) * rect.width(),
                                              (x - c.x()) * rect.height()))
                      for x, y in (shape.points[4:6], shape.points[6:8])]
            lines.arcMoveTo(rect, angles[0])
            lines.arcTo(rect, angles[0], (angles[1] - angles[0]) % 360 or 360)
    return lines, bodies


def _transform(comp: Component) -> QTransform:
    (a, b), (c, d) = turn(1, 0, comp.orientation), turn(0, 1, comp.orientation)
    return QTransform(a, b, c, d, comp.x, comp.y)


def symbol_icon(name: str) -> QIcon:
    """A picture of a symbol, for lists and buttons."""
    symbol = symbols().get(name)
    left, top, right, bottom = symbol.box()
    icon = QIcon()
    for size in (24, 48, 96):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.transparent)
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.Antialiasing)
        scale = size * 0.92 / max(right - left, bottom - top, 1)
        p.translate(size / 2, size / 2)
        p.scale(scale, scale)
        p.translate(-(left + right) / 2, -(top + bottom) / 2)
        pen = QPen(QColor(BODY), max(1.2, size / 20) / scale, Qt.SolidLine, Qt.RoundCap,
                   Qt.RoundJoin)
        p.setPen(pen)
        lines, bodies = _outline(symbol)
        p.drawPath(bodies)
        p.drawPath(lines)
        p.end()
        icon.addPixmap(pixmap)
    return icon


def _dots(p: QPainter, pen: QPen, *places: tuple[int, int]) -> None:
    p.setPen(pen)
    p.setBrush(pen.color())
    for x, y in places:
        p.drawEllipse(QPointF(x, y), 3, 3)


def tool_icon(name: str) -> QIcon:
    """The tools that have no picture in SimpleCAD, in its style."""
    icon = QIcon()
    for size in (24, 48, 96):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.transparent)
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(size / 64, size / 64)
        line = QPen(QColor(BODY), 3.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        accent = QPen(QColor(SELECTED), 3.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        path = QPainterPath()
        p.setPen(line)
        if name == "wire":
            path.moveTo(10, 14)
            path.lineTo(34, 14)
            path.lineTo(34, 50)
            path.lineTo(54, 50)
            p.drawPath(path)
            p.setPen(accent)
            p.drawEllipse(QPointF(10, 14), 4, 4)
            p.drawEllipse(QPointF(54, 50), 4, 4)
        elif name == "smith":
            p.drawEllipse(QPointF(32, 32), 25, 25)
            p.drawLine(7, 32, 57, 32)
            p.setPen(accent)
            p.drawEllipse(QPointF(44.5, 32), 12.5, 12.5)
            path.arcMoveTo(32, -18, 50, 50, 180)
            path.arcTo(32, -18, 50, 50, 180, 90)
            path.arcMoveTo(32, 32, 50, 50, 90)
            path.arcTo(32, 32, 50, 50, 90, 90)
            p.drawPath(path)
        elif name == "sweep":
            p.drawLine(8, 8, 8, 56)
            p.drawLine(8, 56, 58, 56)
            p.setPen(accent)
            for top in (12, 26, 40):
                path.moveTo(9, 55)
                path.cubicTo(18, top, 30, top, 56, top)
            p.drawPath(path)
        elif name == "extremes":                # a curve between its limits
            p.drawLine(8, 8, 8, 56)
            p.drawLine(8, 56, 58, 56)
            path.moveTo(9, 50)
            path.cubicTo(20, 28, 34, 26, 58, 26)
            p.drawPath(path)
            p.setPen(QPen(QColor(SELECTED), 3.0, Qt.DashLine, Qt.FlatCap))
            for start, top in ((44, 12), (55, 40)):
                path = QPainterPath()
                path.moveTo(11, start)
                path.cubicTo(20, top, 34, top, 58, top)
                p.drawPath(path)
        elif name == "ground":
            p.drawLine(32, 8, 32, 32)
            p.setPen(accent)
            for i, half in enumerate((20, 12, 5)):
                p.drawLine(32 - half, 32 + 9 * i, 32 + half, 32 + 9 * i)
        elif name == "label":
            p.drawLine(6, 50, 58, 50)
            p.setPen(accent)
            p.drawRoundedRect(QRectF(10, 12, 44, 24), 5, 5)
            font = QFont("Segoe UI")
            font.setPixelSize(17)
            font.setBold(True)
            p.setFont(font)
            p.drawText(QRectF(10, 12, 44, 24), Qt.AlignCenter, "net")
        elif name == "command":
            p.drawRoundedRect(QRectF(6, 12, 52, 40), 5, 5)
            p.setPen(accent)
            font = QFont("Segoe UI")
            font.setPixelSize(20)
            font.setBold(True)
            p.setFont(font)
            p.drawText(QRectF(6, 10, 52, 40), Qt.AlignCenter, ".cmd")
        elif name == "rotate":
            p.drawRect(QRectF(23, 27, 18, 18))
            p.setPen(accent)
            p.drawArc(QRectF(10, 14, 44, 44), 30 * 16, 230 * 16)
            path.moveTo(41, 21)
            path.lineTo(52, 25)
            path.lineTo(54, 13)
            p.drawPath(path)
        elif name == "couple":                  # two windings on a core
            for x, side in ((8, 1), (56, -1)):
                path.moveTo(x, 8)
                for k in range(3):
                    y = 11 + 14 * k
                    path.lineTo(x, y)
                    path.cubicTo(x + 18 * side, y, x + 18 * side, y + 14, x, y + 14)
                path.lineTo(x, 56)
            p.drawPath(path)
            p.setPen(accent)
            p.drawLine(QPointF(28, 10), QPointF(28, 54))
            p.drawLine(QPointF(36, 10), QPointF(36, 54))
        elif name == "part":                    # a box with pins, and a pencil
            p.drawRect(QRectF(16, 10, 28, 40))
            for y in (20, 40):
                p.drawLine(QPointF(6, y), QPointF(16, y))
                p.drawLine(QPointF(44, y), QPointF(54, y))
            p.setPen(accent)
            p.setBrush(QColor(BACKGROUND))
            p.drawPolygon(QPointF(24, 56), QPointF(27, 45), QPointF(52, 20), QPointF(60, 28),
                          QPointF(35, 53))
        elif name == "probe":
            path.moveTo(8, 56)
            path.lineTo(20, 44)
            p.drawPath(path)
            p.setPen(accent)
            p.drawPolygon(QPointF(18, 38), QPointF(26, 46), QPointF(56, 20), QPointF(44, 8))
        # those of the part editor: the dots are the places to click
        elif name == "line":
            p.drawLine(12, 52, 52, 12)
            _dots(p, accent, (12, 52), (52, 12))
        elif name == "rect":
            p.drawRect(QRectF(10, 16, 44, 32))
            _dots(p, accent, (10, 16), (54, 48))
        elif name == "circle":
            p.drawEllipse(QRectF(11, 11, 42, 42))
            _dots(p, accent, (32, 11), (32, 53))
        elif name == "arc":
            p.drawArc(QRectF(10, 16, 44, 60), 0, 180 * 16)
            _dots(p, accent, (10, 46), (32, 16), (54, 46))
        elif name == "pin":
            p.drawPolyline(QPointF(58, 10), QPointF(32, 10), QPointF(32, 54), QPointF(58, 54))
            p.drawLine(14, 32, 32, 32)
            _dots(p, accent, (12, 32))
        elif name == "box":                     # a box with pins all around
            p.drawRect(QRectF(18, 10, 28, 44))
            p.setPen(accent)
            for y in (20, 32, 44):
                p.drawLine(6, y, 18, y)
                p.drawLine(46, y, 58, y)
        elif name == "logic":                   # an AND gate
            path.moveTo(18, 12)
            path.lineTo(30, 12)
            path.arcTo(QRectF(10, 12, 40, 40), 90, -180)
            path.lineTo(18, 52)
            path.closeSubpath()
            p.drawPath(path)
            p.setPen(accent)
            for y in (22, 42):
                p.drawLine(6, y, 18, y)
            p.drawLine(50, 32, 60, 32)
        elif name == "connect":                 # a pin and a net that find each other
            p.drawEllipse(QPointF(14, 32), 7, 7)
            p.drawEllipse(QPointF(50, 32), 7, 7)
            p.setPen(accent)
            p.drawLine(23, 32, 41, 32)
        elif name == "import":                  # into the tray
            p.drawPolyline(QPointF(10, 38), QPointF(10, 54), QPointF(54, 54), QPointF(54, 38))
            p.setPen(accent)
            p.drawLine(32, 8, 32, 40)
            p.drawPolyline(QPointF(20, 29), QPointF(32, 41), QPointF(44, 29))
        elif name in ("up", "down"):
            if name == "down":
                p.translate(64, 64)
                p.rotate(180)
            p.drawLine(32, 14, 32, 54)
            p.setPen(accent)
            p.drawPolyline(QPointF(18, 26), QPointF(32, 12), QPointF(46, 26))
        elif name == "test":
            p.drawEllipse(QRectF(9, 9, 46, 46))
            p.setPen(accent)
            p.drawPolyline(QPointF(21, 33), QPointF(29, 41), QPointF(44, 24))
        p.end()
        icon.addPixmap(pixmap)
    return icon


def cut_cursor() -> QCursor:
    """Scissors. They point with the tip of the blades, at the upper left."""
    pixmap = QPixmap(26, 26)
    pixmap.fill(Qt.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.Antialiasing)
    for color, width in (("#08090b", 5.0), ("#ffffff", 2.2)):   # seen on every ground
        p.setPen(QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(4, 9), QPointF(18, 16))
        p.drawLine(QPointF(9, 4), QPointF(16, 18))
        p.drawEllipse(QPointF(20.5, 17), 2.8, 2.8)
        p.drawEllipse(QPointF(17, 20.5), 2.8, 2.8)
    p.end()
    return QCursor(pixmap, 6, 6)


def _shift(items: list, dx: int, dy: int) -> None:
    """Move everything, without stretching a wire."""
    for item in items:
        if isinstance(item, Wire):
            item.a = (item.a[0] + dx, item.a[1] + dy)
            item.b = (item.b[0] + dx, item.b[1] + dy)
        else:
            item.x += dx
            item.y += dy


def pin_name_place(comp: Component, pin) -> tuple[float, float, int, int, bool] | None:
    """Where the name of a pin starts, its direction as seen by the reader, and if it is written upwards.

    The names turn with the symbol, so that they have as much room as in the upright one."""
    inward = {"LEFT": (1, 0), "RIGHT": (-1, 0), "TOP": (0, 1), "BOTTOM": (0, -1)}.get(pin.label)
    if inward is None:
        return None
    x, y = comp.at(pin.x + inward[0] * (pin.offset + 2), pin.y + inward[1] * (pin.offset + 2))
    dx, dy = (int(v) for v in turn(*inward, comp.orientation))
    if comp.orientation[1:] in ("90", "270"):
        return x, y, -dy, dx, True
    return x, y, dx, dy, False


class SchematicView(QWidget):
    changed = pyqtSignal()                  # the drawing
    selection_changed = pyqtSignal()
    tool_changed = pyqtSignal(str)
    hint = pyqtSignal(str)
    edit_requested = pyqtSignal(object)     # double-click on an item
    details_requested = pyqtSignal(object)  # right-click on a part
    probed = pyqtSignal(str, str)           # "net", "part" or "power", and its name

    HINTS = {
        "select": "Click selects, drag moves, right-click deselects, or shows the "
                  "parasitic values of a part. R turns, X and Y flip, Del deletes",
        "wire": "Click where the wire starts and at every corner. It ends at a pin or a wire, "
                "or with a right-click, which keeps what you have clicked",
        "place": "Click places the part. R turns, X and Y flip. Right-click ends",
        "flag": "Click places it on a wire or pin. Right-click ends",
        "text": "Click places the text",
        "paste": "Click places the copy. Esc or a right-click ends",
        "copy": "Click a part to copy it, then click where the copies go. "
                "Esc or a right-click ends",
        "cut": "Click a part to take it off its wires. Esc or a right-click ends",
        "probe": "Click a wire for its voltage, or a part for its current. Right-click ends",
    }

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(280, 200)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.document = Schematic()
        self.selection: set[int] = set()
        self.scale, self.origin = 1.4, QPointF(80, 60)
        self.tool = "select"
        self._ghost: Schematic | None = None        # follows the mouse: a part or a copy
        self._part: Part | None = None
        self._flag = "0"
        self._text: Text | None = None
        self._wire: list[tuple[int, int]] = []      # corners so far
        self._mouse = QPointF()
        self._drag: tuple | None = None
        self._used_sides: dict | None = None        # see _label_side
        self.losses: dict[str, tuple[str, bool]] = {}   # {part: (text, too hot?)}, see show_losses
        self.net_names = False                          # shows the automatic ones, in grey
        self._net_labels: tuple = (None, [])
        self._loss_sides: dict[int, tuple[int, int]] | None = None
        self._undo: list[str] = [self.document.to_text()]
        self._step = 0
        self._saved: str | None = self._undo[0]

    # -- document -----------------------------------------------------------
    def set_document(self, document: Schematic) -> None:
        self._wire = []
        self.document = document
        self._used_sides = self._loss_sides = None
        self._undo, self._step = [document.to_text()], 0
        self._saved = self._undo[0]
        self.selection.clear()
        self.set_tool("select")
        self.fit()
        self.selection_changed.emit()
        self.changed.emit()

    @property
    def modified(self) -> bool:
        return self._undo[self._step] != self._saved

    def set_saved(self) -> None:
        self._saved = self._undo[self._step]

    def commit(self) -> None:
        """Record a finished change, for undo."""
        self._used_sides = self._loss_sides = None
        text = self.document.to_text()
        if text != self._undo[self._step]:
            self._undo = self._undo[max(0, self._step + 2 - UNDO_STEPS):self._step + 1] + [text]
            self._step = len(self._undo) - 1
            self.changed.emit()
        self.update()

    def undo(self) -> None:
        self._restore(self._step - 1)

    def redo(self) -> None:
        self._restore(self._step + 1)

    def _restore(self, step: int) -> None:
        if not 0 <= step < len(self._undo):
            return
        if self.tool == "cut":
            self.set_tool("select")
        self._step = step
        self._drag = None
        self.document = Schematic.parse(self._undo[step])
        self._used_sides = self._loss_sides = None
        self.selection.clear()
        self.selection_changed.emit()
        self.changed.emit()
        self.update()

    # -- selection ------------------------------------------------------------
    def select(self, ids: set[int]) -> None:
        if ids != self.selection:
            self.selection = set(ids)
            self.selection_changed.emit()
        self.update()

    def selected(self) -> list:
        return self.document.by_id(self.selection)

    def select_all(self) -> None:
        self.set_tool("select")
        self.select({i.id for i in self.document.items()})

    def _text_rect(self, item: Text | Flag) -> QRectF:
        """In drawing units."""
        if isinstance(item, Flag):
            if item.name == "0":
                return QRectF(item.x - 14, item.y, 28, 22)
            w = QFontMetricsF(self._font(2, 1.0)).horizontalAdvance(item.name) + 10
            dx, dy = self._label_side(item)
            return QRectF(item.x + (dx - 1) * w / 2 + dx * 3, item.y + (dy - 1) * 11 + dy * 3, w, 22)
        fm = QFontMetricsF(self._font(item.size, 1.0))
        lines = item.text.split("\n")
        w = max(fm.horizontalAdvance(line) for line in lines)
        h = fm.lineSpacing() * len(lines)
        x = item.x - {"Center": w / 2, "Top": w / 2, "Bottom": w / 2, "Right": w}.get(item.align, 0)
        return QRectF(x, item.y - fm.lineSpacing() / 2, w, h)

    def _label_side(self, flag: Flag) -> tuple[int, int]:
        """The side of a net label that is free: away from the wires and parts."""
        if self._used_sides is None:
            self._used_sides = self._find_used_sides()
        used = self._used_sides.get((flag.x, flag.y), set())
        if len(used) == 1:
            (dx, dy), = used
            return -dx, -dy
        return next((side for side in ((0, -1), (0, 1), (1, 0)) if side not in used), (-1, 0))

    def _find_used_sides(self) -> dict[tuple[int, int], set[tuple[int, int]]]:
        used = {(f.x, f.y): set() for f in self.document.flags}
        for wire in self.document.wires:
            for end, other in ((wire.a, wire.b), (wire.b, wire.a)):
                if end in used:
                    dx, dy = other[0] - end[0], other[1] - end[1]
                    used[end].add(((dx > 0) - (dx < 0), 0) if abs(dx) >= abs(dy)
                                  else (0, (dy > 0) - (dy < 0)))
        for comp in self.document.components:
            for x, y in comp.pins():
                if (x, y) in used:
                    left, top, right, bottom = comp.box()
                    dx, dy = 2 * x - left - right, 2 * y - top - bottom
                    across = abs(dy) * (right - left) < abs(dx) * (bottom - top)
                    used[x, y].add((-1 if dx > 0 else 1, 0) if across
                                   else (0, -1 if dy > 0 else 1))
        return used

    def item_at(self, pos: QPointF) -> object | None:
        """The topmost item at a point of the drawing."""
        reach = 7 / self.scale
        for comp in reversed(self.document.components):
            left, top, right, bottom = comp.box()
            if QRectF(left, top, right - left, bottom - top).adjusted(
                    -reach, -reach, reach, reach).contains(pos):
                # wires may run through the empty edges of the box
                inner = QRectF(left, top, right - left, bottom - top).adjusted(6, 6, -6, -6)
                if inner.contains(pos) or not self._wire_at(pos, reach / 2):
                    return comp
        for item in (*reversed(self.document.texts), *reversed(self.document.flags)):
            if self._text_rect(item).adjusted(-reach, -reach, reach, reach).contains(pos):
                return item
        return self._wire_at(pos, reach)

    def _wire_at(self, pos: QPointF, reach: float) -> Wire | None:
        near = [(distance(pos.x(), pos.y(), w), i, w) for i, w in enumerate(self.document.wires)]
        best = min(near, default=None)
        return best[2] if best and best[0] <= reach else None

    # -- editing ----------------------------------------------------------------
    def rotate(self) -> None:
        self._turn(lambda d, ids: d.rotate(ids), rotated)

    def flip_x(self) -> None:
        self._turn(lambda d, ids: d.flip(ids, "x"), lambda o: rotated(rotated(mirrored(o))))

    def flip_y(self) -> None:
        self._turn(lambda d, ids: d.flip(ids, "y"), mirrored)

    def _turn(self, change, orientation) -> None:
        if self._ghost is not None:
            if self.tool == "place":        # keep it for the next part
                comp = self._ghost.components[0]
                self._set_ghost_part(orientation(comp.orientation))
            else:
                change(self._ghost, {i.id for i in self._ghost.items()})
            self.update()
        elif self.selection and self._drag is None:
            change(self.document, self.selection)
            self._finish_change()

    def delete(self) -> None:
        if self.selection and self._drag is None:
            self.document.remove(self.selection)
            self.select(set())
            self.commit()

    def nudge(self, dx: int, dy: int) -> None:
        if self.selection and self._drag is None:
            self.document.move(self.selection, dx * GRID, dy * GRID)
            self._finish_change()

    def _finish_change(self) -> None:
        """Clean up the wires after a change, and keep the selection."""
        kept = {(w.a, w.b) for w in self.document.wires if w.id in self.selection}
        two_pins = [set(i.pins()) for i in self.selected()
                    if isinstance(i, Component) and len(i.pins()) == 2]
        self.document.tidy()
        # a part that was put on a wire goes into the wire
        self.document.wires = [w for w in self.document.wires if {w.a, w.b} not in two_pins]
        ids = {i.id for i in self.document.items()} & self.selection
        ids |= {w.id for w in self.document.wires if (w.a, w.b) in kept}
        self.select(ids)
        self.commit()

    def copy(self) -> None:
        """What is selected follows the mouse, and every click places a copy. If nothing is
        selected, the first click chooses the part."""
        chosen = self._to_clipboard()
        self.set_tool("copy")
        self._ghost = chosen
        if chosen:
            self.hint.emit(self.HINTS["paste"])
        self.setFocus()

    def _to_clipboard(self) -> Schematic | None:
        if not self.selection:
            return None
        chosen = self.document.part_of(self.selection)
        QApplication.clipboard().setText(chosen.to_text())
        return chosen

    def cut(self) -> None:
        """What is selected comes off its wires, which stay, and follows the mouse to a new place.
        If nothing is selected, the first click chooses the part, and then the next one."""
        if self._drag is not None or self.tool == "cut" and self._ghost is not None:
            return                                  # first put down what is at the mouse
        again = self.tool == "cut"
        before, chosen = self.document.copy(), self._to_clipboard()
        self.delete()
        self.set_tool("cut")
        self._ghost, self._before, self._cut_again = chosen, before, again or not chosen
        if chosen:
            self.hint.emit("Click puts it down. R turns, X and Y flip. Esc or a right-click puts "
                           "it back, Ctrl+V pastes it")
        self.setFocus()

    def _put_down(self) -> None:
        """The end of cut(): one step for undo, and the part keeps its name and its couplings."""
        dx, dy = self._ghost_shift()
        _shift(list(self._ghost.items()), dx, dy)
        moved = {item.id: item for item in self._ghost.items()}
        self.document, again = self._before, self._cut_again
        for name in ("components", "wires", "flags", "texts"):
            items = getattr(self.document, name)
            old = {item.id for item in items}
            items[:] = [moved.get(item.id, item) for item in items] + \
                [item for item in getattr(self._ghost, name) if item.id not in old]
        self._step -= 1                             # replaces the step without the part
        self.selection = set(moved)
        self._finish_change()
        self.selection_changed.emit()
        if again:
            self.select(set())
        self.set_tool("cut" if again else "select")

    def _end_tool(self) -> None:
        """Esc or a right-click."""
        if self.tool == "cut" and self._ghost is not None:
            self.undo()                             # back to where it was
            del self._undo[self._step + 1:]
        self.set_tool("select")

    def paste(self) -> None:
        try:
            ghost = Schematic.parse(QApplication.clipboard().text())
        except NetlistError:
            return
        if any(True for _ in ghost.items()):
            self.set_tool("paste")
            self._ghost = ghost
            self.update()

    # -- tools --------------------------------------------------------------------
    def set_tool(self, tool: str) -> None:
        self._end_wire()
        self.tool = tool
        self._ghost, self._wire, self._drag = None, [], None
        self.setCursor(cut_cursor() if tool == "cut" else Qt.ArrowCursor if tool == "select"
                       else Qt.DragCopyCursor if tool == "copy" else Qt.CrossCursor)
        self.tool_changed.emit(tool)
        self.hint.emit(self.HINTS[tool])
        self.update()

    def place(self, part: Part) -> None:
        self.set_tool("place")
        self._part = part
        self._set_ghost_part("R0")
        self.setFocus()

    def _set_ghost_part(self, orientation: str) -> None:
        self._ghost = Schematic()
        self._ghost.components.append(new_component(self._part, 0, 0, orientation))

    def place_flag(self, name: str) -> None:
        self.set_tool("flag")
        self._flag = name
        self.setFocus()

    def place_text(self, text: str, directive: bool) -> None:
        self.set_tool("text")
        self._text = Text(0, 0, text, directive)
        self.setFocus()

    def _ghost_shift(self) -> tuple[int, int]:
        cx, cy = self._ghost.pivot({i.id for i in self._ghost.items()})
        mouse = self.to_drawing(self._mouse)
        return snap(mouse.x() - cx), snap(mouse.y() - cy)

    def _placed(self) -> None:
        """Insert what follows the mouse."""
        if self.tool in ("copy", "cut") and self._ghost is None:
            item = self.item_at(self.to_drawing(self._mouse))
            if item is not None:
                self.select({item.id})
                self.copy() if self.tool == "copy" else self.cut()
            return
        if self.tool == "cut":
            self._put_down()
            return
        if self.tool == "place":
            comp = self._ghost.components[0]
            dx, dy = self._ghost_shift()
            new = self.document.add_part(self._part, comp.x + dx, comp.y + dy, comp.orientation)
            self.selection = {new.id}
            self._finish_change()
            self.selection_changed.emit()
        elif self.tool in ("paste", "copy"):
            dx, dy = self._ghost_shift()
            ids = self.document.add(self._ghost)
            _shift(self.document.by_id(ids), dx, dy)
            self.selection = ids
            self._finish_change()
        elif self.tool == "flag":
            x, y = self._grid_point()
            self.document.flags = [f for f in self.document.flags if (f.x, f.y) != (x, y)]
            self.document.flags.append(Flag(x, y, self._flag))
            self.document.tidy()
        elif self.tool == "text":
            self._text.x, self._text.y = self._grid_point()
            self.document.texts.append(self._text)
            self.commit()
            self.set_tool("select")
        self.commit()

    def _route(self) -> list[tuple[int, int]]:
        """From the last corner to the mouse, with one right angle."""
        start, end = self._wire[-1], self._grid_point()
        if start[0] == end[0] or start[1] == end[1]:
            return [start, end]
        if len(self._wire) > 1:         # go on at a right angle to the last piece
            across = self._wire[-2][0] == start[0]
        else:
            across = abs(end[0] - start[0]) >= abs(end[1] - start[1])
        corners = [(end[0], start[1]), (start[0], end[1])]
        if not across:
            corners.reverse()
        return [start, min(corners, key=lambda c: self._touched([start, c, end])), end]

    def _touched(self, points: list[tuple[int, int]]) -> int:
        """How many other connections and parts a new wire would run over."""
        pieces = [Wire(a, b) for a, b in zip(points, points[1:])]
        others = [p for p in self.document.ends() if p not in (points[0], points[-1])]
        count = sum(distance(*p, w) == 0 for p in others for w in pieces)
        for comp in self.document.components:
            left, top, right, bottom = comp.box()
            body = QRectF(left, top, right - left, bottom - top).adjusted(2, 2, -2, -2)
            count += sum(body.intersects(QRectF(QPointF(*w.a), QPointF(*w.b)).normalized()
                                         .adjusted(-1, -1, 1, 1)) for w in pieces)
        return count

    def _wire_click(self, finish: bool = False) -> None:
        point = self._grid_point()
        if not self._wire:
            self._wire = [point]
            return
        self._wire += self._route()[1:]
        ends = self.document.ends()
        if finish or point in ends or self._wire_at(QPointF(*point), 0.5) is not None:
            self._end_wire()

    def _end_wire(self) -> None:
        """Keep what was drawn with clicks, without the piece that still follows the mouse."""
        points, self._wire = self._wire, []
        if len(points) > 1:
            for piece in self.document.drawn(points):
                self.document.wires.append(Wire(*piece))
            self.document.tidy()
            self.commit()

    # -- view -----------------------------------------------------------------------
    def to_drawing(self, pos: QPointF) -> QPointF:
        return (pos - self.origin) / self.scale

    def to_screen(self, x: float, y: float) -> QPointF:
        return QPointF(x, y) * self.scale + self.origin

    def _grid_point(self) -> tuple[int, int]:
        pos = self.to_drawing(self._mouse)
        return snap(pos.x()), snap(pos.y())

    def zoom(self, factor: float, at: QPointF | None = None) -> None:
        at = QPointF(self.width() / 2, self.height() / 2) if at is None else at
        new = min(max(self.scale * factor, 0.1), 8.0)
        self.origin = at - (at - self.origin) * (new / self.scale)
        self.scale = new
        self.update()

    def contents(self) -> QRectF:
        rect, fm = QRectF(), QFontMetricsF(self._font(2, 1.0))
        for comp in self.document.components:
            left, top, right, bottom = comp.box()
            rect |= QRectF(left, top, right - left, bottom - top)
            for label in labels(comp):
                w = fm.horizontalAdvance(label.text[:42])
                rect |= QRectF(label.x - w * (label.horizontal + 1) / 2,
                               label.y - 11 * (label.vertical + 1), w, 22)
        for wire in self.document.wires:
            rect |= QRectF(QPointF(*wire.a), QPointF(*wire.b)).normalized().adjusted(-8, -8, 8, 8)
        for item in (*self.document.flags, *self.document.texts):
            rect |= self._text_rect(item)
        return rect

    def fit(self) -> None:
        rect = self.contents()
        if rect.isEmpty():
            self.scale, self.origin = 1.4, QPointF(80, 60)
        else:
            self.scale = min(max(min((self.width() - 40) / rect.width(),
                                     (self.height() - 40) / rect.height()), 0.1), 2.0)
            self.origin = QPointF(self.width() / 2, self.height() / 2) - rect.center() * self.scale
        self.update()

    # -- painting -------------------------------------------------------------------
    def _font(self, size: int, scale: float, bold: bool = False) -> QFont:
        font = QFont("Segoe UI")
        factor = {0: 0.625, 1: 0.8, 2: 1, 3: 1.4, 4: 1.8, 5: 2.3, 6: 3, 7: 4.5}.get(size, 1)
        font.setPixelSize(max(1, round(TEXT_HEIGHT * factor * scale)))
        font.setBold(bold)
        return font

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(BACKGROUND))
        p.setRenderHint(QPainter.Antialiasing)
        self._paint_grid(p)
        doc = self.document
        p.save()
        p.translate(self.origin)
        p.scale(self.scale, self.scale)
        for shape in doc.shapes:
            path = outline([shape])
            p.setPen(QPen(QColor(NOTE), 1.2 / self.scale))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path[0])
            p.drawPath(path[1])
        for wire in doc.wires:
            chosen = wire.id in self.selection
            p.setPen(self._pen(SELECTED if chosen else WIRE, 2.6 if chosen else 1.6))
            p.drawLine(QPointF(*wire.a), QPointF(*wire.b))
        for comp in doc.components:
            self._paint_component(p, comp, comp.id in self.selection)
        coupled = {coil.lower() for k in doc.couplings() for coil in k.coils}
        for comp in doc.inductors() if coupled else ():
            if comp.name.lower() in coupled:
                self._paint_dot(p, comp)
        ends = doc.ends()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(WIRE))
        joints = {point for w in doc.wires for point in (w.a, w.b)}
        for point, count in ends.items():
            if count > 2 and point in joints:
                p.drawEllipse(QPointF(*point), 3.6, 3.6)
        p.setBrush(Qt.NoBrush)
        for comp in doc.components:
            symbol_pins = comp.definition.pins if comp.definition else []
            for pin, (x, y) in zip(symbol_pins, comp.pins()):
                if ends[x, y] < 2:
                    free = comp.may_stay_open(pin)
                    p.setPen(self._pen("#5a6472" if free else OPEN_PIN, 1.2))
                    p.drawRect(QRectF(x - 3, y - 3, 6, 6))
        for flag in doc.flags:
            self._paint_flag(p, flag, flag.id in self.selection)
        self._paint_tool(p)
        p.restore()
        for comp in doc.components:
            self._paint_labels(p, comp, comp.id in self.selection)
        if self.losses:
            self._paint_losses(p)
        if self.net_names:
            self._paint_net_names(p)
        for text in doc.texts:
            self._paint_text(p, text, text.id in self.selection)
        if self.tool == "text":
            text = Text(*self._grid_point(), self._text.text, self._text.directive)
            self._paint_text(p, text, True)
        if self._drag is not None and self._drag[0] == "box":
            p.setPen(QPen(QColor(SELECTED), 1, Qt.DashLine))
            p.setBrush(QColor(30, 200, 255, 30))
            p.drawRect(QRectF(self._drag[1], self._mouse).normalized())
        if not any(True for _ in doc.items()) and self.tool == "select":
            p.setPen(QColor(NOTE))
            p.setFont(QFont("Segoe UI", 11))
            p.drawText(QRectF(self.rect()), Qt.AlignCenter,
                       "Choose a part in the toolbar or the list to place it")

    def _pen(self, color: str, width: float) -> QPen:
        """A line whose width grows a little with the zoom."""
        return QPen(QColor(color), width * max(1.0, self.scale ** 0.5) / self.scale, Qt.SolidLine,
                    Qt.RoundCap, Qt.RoundJoin)

    def _paint_grid(self, p: QPainter) -> None:
        step = GRID * self.scale
        while step < 14:
            step *= 4
        p.setPen(QPen(QColor(DOTS), 1.4))
        points = []
        x0, y0 = self.origin.x() % step, self.origin.y() % step
        for i in range(int(self.width() / step) + 2):
            for k in range(int(self.height() / step) + 2):
                points.append(QPointF(x0 + i * step, y0 + k * step))
        p.drawPoints(*points)

    def _paint_component(self, p: QPainter, comp: Component, chosen: bool) -> None:
        symbol = comp.definition
        p.setPen(self._pen(SELECTED if chosen else BODY, 2.2 if chosen else 1.6))
        p.setBrush(Qt.NoBrush)
        if symbol is None:
            p.setPen(self._pen(OPEN_PIN, 1.6))
            left, top, right, bottom = comp.box()
            p.drawRect(QRectF(left, top, right - left, bottom - top))
            return
        lines, bodies = _outline(symbol)
        p.save()
        p.setTransform(_transform(comp), True)
        p.setBrush(QColor(FILL))
        p.drawPath(bodies)
        p.setBrush(Qt.NoBrush)
        p.drawPath(lines)
        p.restore()
        p.setPen(QColor(SELECTED if chosen else VALUE))
        p.setFont(self._small(1.0))
        for shape in symbol.shapes:
            if shape.kind == "text":
                p.drawText(QRectF(*(v - 40 for v in comp.at(*shape.points)), 80, 80),
                           Qt.AlignCenter, shape.text)
        for pin in symbol.pins:
            if pin.label not in ("NONE", "") and pin.name:
                self._paint_pin_name(p, comp, pin)

    @staticmethod
    def _paint_dot(p: QPainter, comp: Component) -> None:
        """Marks the start of a winding, beside the first pin."""
        one, two = comp.definition.pins[:2]
        length = max(1.0, math.hypot(two.x - one.x, two.y - one.y))
        dx, dy = (two.x - one.x) / length, (two.y - one.y) / length
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(SELECTED))
        p.drawEllipse(QPointF(*comp.at(one.x + 14 * dx - 11 * dy, one.y + 14 * dy + 11 * dx)), 4, 4)
        p.setBrush(Qt.NoBrush)

    @staticmethod
    def _small(scale: float) -> QFont:
        font = QFont("Segoe UI")
        font.setPixelSize(max(1, round(13 * scale)))
        return font

    @staticmethod
    def _paint_pin_name(p: QPainter, comp: Component, pin) -> None:
        place = pin_name_place(comp, pin)
        if place is None:
            return
        x, y, dx, dy, turned = place
        p.save()
        p.translate(x, y)
        if turned:
            p.rotate(-90)
        box = QRectF(-60 + 60 * dx, -10 + 8 * dy, 120, 20)
        align = {1: Qt.AlignLeft, -1: Qt.AlignRight, 0: Qt.AlignHCenter}[dx]
        name = pin.name[1:] if pin.name.startswith("_") else pin.name
        p.drawText(box, align | Qt.AlignVCenter, name)
        if pin.name.startswith("_"):            # inverted: a line above the name
            w = p.fontMetrics().horizontalAdvance(name)
            left = box.left() if dx > 0 else box.right() - w if dx < 0 else -w / 2
            p.drawLine(QPointF(left, box.top() + 2), QPointF(left + w, box.top() + 2))
        p.restore()

    def _paint_flag(self, p: QPainter, flag: Flag, chosen: bool) -> None:
        p.setPen(self._pen(SELECTED if chosen else BODY, 1.6))
        p.setBrush(Qt.NoBrush)
        x, y = flag.x, flag.y
        if flag.name == "0":
            p.drawLine(QPointF(x, y), QPointF(x, y + 8))
            for i, half in enumerate((13, 8, 3)):
                p.drawLine(QPointF(x - half, y + 8 + 5 * i), QPointF(x + half, y + 8 + 5 * i))
            return
        rect = self._text_rect(flag)
        p.setPen(self._pen(SELECTED if chosen else DIRECTIVE, 1.2))
        p.setBrush(QColor(FILL))
        p.drawRoundedRect(rect, 4, 4)
        p.setFont(self._font(2, 1.0))
        p.drawText(rect, Qt.AlignCenter, flag.name)

    def _paint_labels(self, p: QPainter, comp: Component, chosen: bool) -> None:
        if TEXT_HEIGHT * self.scale < 6:
            return
        for label in labels(comp):
            p.setFont(self._font(2, self.scale))
            p.setPen(QColor(SELECTED if chosen else NAME if label.attribute == "InstName"
                            else VALUE))
            text = label.text if len(label.text) <= 42 else label.text[:40] + "..."
            at = self.to_screen(label.x, label.y)
            gap = 3 * self.scale
            box = QRectF(at.x() - 1000 * (label.horizontal + 1) , at.y() - 500 * (label.vertical + 1),
                         2000, 1000)
            align = {-1: Qt.AlignLeft, 0: Qt.AlignHCenter, 1: Qt.AlignRight}[label.horizontal]
            align |= {-1: Qt.AlignTop, 0: Qt.AlignVCenter, 1: Qt.AlignBottom}[label.vertical]
            p.drawText(box.adjusted(0, gap if label.vertical < 0 else 0,
                                    0, -gap if label.vertical > 0 else 0), align, text)

    # -- the power loss beside the parts ----------------------------------------------
    def show_losses(self, losses: dict[str, tuple[str, bool]]) -> None:
        """losses: {name of the part in lower case: (text, too hot?)}"""
        if losses != self.losses:
            self.losses, self._loss_sides = losses, None
            self.update()

    def _paint_losses(self, p: QPainter) -> None:
        if TEXT_HEIGHT * self.scale < 6:
            return
        comps = [c for c in self.document.components if shown_name(c).lower() in self.losses]
        if self._loss_sides is None:
            self._loss_sides = {}
            self._loss_sides = self._find_loss_sides(comps)
        p.setFont(self._font(1, self.scale))
        for comp in comps:
            text, hot = self.losses[shown_name(comp).lower()]
            rect = self._loss_rect(comp, text, self._loss_sides.get(comp.id, (0, 1)))
            at = self.to_screen(rect.left(), rect.top())
            box = QRectF(at.x(), at.y(), rect.width() * self.scale, rect.height() * self.scale)
            p.setPen(QPen(QColor(HOT if hot else LOSS), 1))
            p.setBrush(QColor(BACKGROUND))
            p.drawRoundedRect(box, 3, 3)
            p.drawText(box, Qt.AlignCenter, text)
        p.setBrush(Qt.NoBrush)

    def _loss_rect(self, comp: Component, text: str, side: tuple[int, int]) -> QRectF:
        fm = QFontMetricsF(self._font(1, 1.0))
        w, h = fm.horizontalAdvance(text) * 1.06 + 10, fm.height() + 2
        left, top, right, bottom = comp.box()
        dx, dy = side
        x = right + 6 if dx > 0 else left - 6 - w if dx < 0 else (left + right - w) / 2
        y = bottom + 6 if dy > 0 else top - 6 - h if dy < 0 else (top + bottom - h) / 2
        return QRectF(x, y, w, h)

    def _blocks(self) -> list[tuple[QRectF, float]]:
        """What a label in the drawing should not cover, and how bad it would be."""
        doc = self.document
        blocks = [(QRectF(x0, y0, x1 - x0, y1 - y0), 1.0) for x0, y0, x1, y1 in
                  (c.box() for c in doc.components)]
        blocks += [(self._text_rect(t), 1.0) for t in doc.texts]
        blocks += [(QRectF(QPointF(*w.a), QPointF(*w.b)).normalized().adjusted(-3, -3, 3, 3), 0.7)
                   for w in doc.wires]
        blocks += [(QRectF(f.x - 24, f.y - 20, 48, 40), 1.0) for f in doc.flags]
        fm = QFontMetricsF(self._font(2, 1.0))
        for comp in doc.components:
            for label in labels(comp):
                w, h = fm.horizontalAdvance(label.text[:42]), fm.height()
                blocks.append((QRectF(label.x - w * (label.horizontal + 1) / 2,
                                      label.y - h * (label.vertical + 1) / 2, w, h), 1.5))
        return blocks

    # -- automatic net names --------------------------------------------------------
    def show_net_names(self, on: bool) -> None:
        self.net_names = on
        self.update()

    def net_labels(self) -> list[tuple[str, QRectF]]:
        """Where the names stand that a net gets if it has no label: next to its wires."""
        doc = self.document
        key = ([(c.id, c.x, c.y, c.orientation, c.name) for c in doc.components],
               [(w.a, w.b) for w in doc.wires], [(f.name, f.x, f.y) for f in doc.flags],
               [(t.x, t.y, t.text) for t in doc.texts], str(self._loss_sides), self.losses)
        if self._net_labels[0] == key:
            return self._net_labels[1]
        given = {re.sub(r"\s+", "_", f.name).lower() for f in doc.flags} | {"0"}
        nets, ends = doc.nets(), doc.ends()
        wires: dict[str, list[Wire]] = {}
        for wire in doc.wires:
            wires.setdefault(nets[wire.a], []).append(wire)
        blocks = self._blocks()
        for comp in doc.components if self.losses and self._loss_sides else ():
            if comp.id in self._loss_sides:
                text = self.losses[shown_name(comp).lower()][0]
                blocks.append((self._loss_rect(comp, text, self._loss_sides[comp.id]), 1.5))
        fm = QFontMetricsF(self._font(1, 1.0))
        found = []
        for name in dict.fromkeys(nets.values()):
            if name.lower() in given:
                continue
            w, h = fm.horizontalAdvance(name) * 1.06 + 2, fm.height()
            places = []
            for wire in wires.get(name, ()):
                (x0, y0), (x1, y1) = sorted((wire.a, wire.b))
                for part in (0.5, 0.25, 0.75):
                    x, y = x0 + (x1 - x0) * part, y0 + (y1 - y0) * part
                    places += [(x - w / 2, y - h - 1), (x - w / 2, y + 2)] if y0 == y1 else \
                        [(x + 4, y - h / 2), (x - 4 - w, y - h / 2)]
            if not places:                      # pins that touch each other
                places = [(x + 5, y - h - 1) for (x, y), net in nets.items()
                          if net == name and ends[x, y] > 1][:1]
            best = None
            for x, y in places:
                rect = QRectF(x, y, w, h)
                covered = 0.0
                for block, weight in blocks:
                    common = rect.intersected(block)
                    covered += weight * max(0.0, common.width()) * max(0.0, common.height())
                if best is None or covered < best[0] - 1e-6:
                    best = covered, rect
            if best:
                found.append((name, best[1]))
                blocks.append((best[1], 1.5))
        self._net_labels = key, found
        return found

    def _paint_net_names(self, p: QPainter) -> None:
        if TEXT_HEIGHT * self.scale < 6:
            return
        p.setFont(self._font(1, self.scale))
        p.setPen(QColor(NET_NAME))
        for name, rect in self.net_labels():
            at = self.to_screen(rect.left(), rect.top())
            p.drawText(QRectF(at.x(), at.y(), rect.width() * self.scale, rect.height() * self.scale),
                       Qt.AlignCenter | Qt.TextDontClip, name)

    def _find_loss_sides(self, comps: list[Component]) -> dict[int, tuple[int, int]]:
        """For every label the side of the part where it covers the least."""
        blocks = self._blocks()
        found = {}
        for comp in comps:
            text, _ = self.losses[shown_name(comp).lower()]
            best = None
            for side in ((0, 1), (-1, 0), (1, 0), (0, -1), (-1, 1), (1, 1), (-1, -1), (1, -1)):
                rect = self._loss_rect(comp, text, side)
                covered = 0.0
                for block, weight in blocks:
                    common = rect & block
                    covered += weight * max(0.0, common.width()) * max(0.0, common.height())
                if best is None or covered < best[0] - 1:
                    best = covered, side, rect
                if covered == 0:
                    break
            found[comp.id] = best[1]
            blocks.append((best[2], 2.0))
        return found

    def _paint_text(self, p: QPainter, text: Text, chosen: bool) -> None:
        if TEXT_HEIGHT * self.scale < 6:
            return
        rect = self._text_rect(text)
        p.setFont(self._font(text.size, self.scale))
        p.setPen(QColor(SELECTED if chosen else DIRECTIVE if text.directive else NOTE))
        at = self.to_screen(rect.left(), rect.top())
        p.drawText(QRectF(at.x(), at.y(), 5000, 5000), Qt.AlignLeft | Qt.AlignTop, text.text)

    def _paint_tool(self, p: QPainter) -> None:
        """What follows the mouse."""
        if not self.underMouse() and not self._wire:
            return
        if self._ghost is not None:
            dx, dy = self._ghost_shift()
            p.save()
            p.translate(dx, dy)
            p.setOpacity(0.75)
            for wire in self._ghost.wires:
                p.setPen(self._pen(SELECTED, 1.6))
                p.drawLine(QPointF(*wire.a), QPointF(*wire.b))
            for comp in self._ghost.components:
                self._paint_component(p, comp, True)
            for flag in self._ghost.flags:
                self._paint_flag(p, flag, True)
            p.restore()
        elif self.tool == "flag":
            self._paint_flag(p, Flag(*self._grid_point(), self._flag), True)
        elif self.tool == "wire":
            p.setPen(self._pen(SELECTED, 2.0))
            if self._wire:
                for a, b in self.document.drawn(self._wire[:-1] + self._route()):
                    p.drawLine(QPointF(*a), QPointF(*b))
            x, y = self._grid_point()
            p.drawEllipse(QPointF(x, y), 4, 4)

    # -- mouse and keys ---------------------------------------------------------------
    def mousePressEvent(self, e) -> None:
        self._mouse = e.localPos()
        if e.button() == Qt.MiddleButton:
            self._drag = ("pan", e.localPos(), QPointF(self.origin))
        elif e.button() == Qt.RightButton:
            self._right_click()
        elif e.button() == Qt.LeftButton:
            if self.tool == "wire":
                self._wire_click()
            elif self.tool == "probe":
                self._probe()
            elif self.tool != "select":
                self._placed()
            else:
                self._press(e)
        self.update()

    def _right_click(self) -> None:
        if self._drag is not None and self._drag[0] == "move":
            self.document = self._drag[2]           # back to where it was
            self._used_sides = None
            self._drag = None
        elif self._wire:
            self._end_wire()
        elif self.tool != "select":
            self._end_tool()
        else:
            item = self.item_at(self.to_drawing(self._mouse))
            if isinstance(item, Component):
                self.select({item.id})
                # after this mouse event, as it opens a dialog
                QTimer.singleShot(0, lambda: self.details_requested.emit(item))
            else:
                self.select(set())

    def _press(self, e) -> None:
        item = self.item_at(self.to_drawing(e.localPos()))
        more = e.modifiers() & (Qt.ShiftModifier | Qt.ControlModifier)
        if item is None:
            if not more:
                self.select(set())
            self._drag = ("box", e.localPos(), set(self.selection))
        elif more:
            self.select(self.selection ^ {item.id})
        else:
            if item.id not in self.selection:
                self.select({item.id})
            self._drag = ("press", e.localPos())

    def _probe(self) -> None:
        pos = self.to_drawing(self._mouse)
        wire = self._wire_at(pos, 7 / self.scale)
        item = wire or self.item_at(pos)
        if isinstance(item, Wire):
            self.probed.emit("net", self.document.nets()[item.a])
        elif isinstance(item, Flag):
            self.probed.emit("net", self.document.nets()[item.x, item.y])
        elif isinstance(item, Component):
            shift = QApplication.keyboardModifiers() & Qt.ShiftModifier
            self.probed.emit("power" if shift else "part", item.name)

    def mouseMoveEvent(self, e) -> None:
        self._mouse = e.localPos()
        if self._drag is not None:
            kind = self._drag[0]
            if kind == "pan":
                self.origin = self._drag[2] + e.localPos() - self._drag[1]
            elif kind == "press" and (e.localPos() - self._drag[1]).manhattanLength() > 4:
                self._drag = ("move", self._drag[1], self.document)
            if self._drag[0] == "move":
                _, start, before = self._drag
                shift = (e.localPos() - start) / self.scale
                self.document = before.copy()
                self._used_sides = None
                self.document.move(self.selection, snap(shift.x()), snap(shift.y()))
        elif self.tool == "select":
            over = self.item_at(self.to_drawing(e.localPos()))
            self.setCursor(Qt.SizeAllCursor if over is not None and over.id in self.selection
                           else Qt.PointingHandCursor if over is not None else Qt.ArrowCursor)
        self.update()

    def mouseReleaseEvent(self, e) -> None:
        drag, self._drag = self._drag, None
        if drag is None:
            return
        if drag[0] == "move":
            self._finish_change()
        elif drag[0] == "box":
            box = QRectF(self.to_drawing(drag[1]), self.to_drawing(e.localPos())).normalized()
            if box.width() * self.scale > 4 or box.height() * self.scale > 4:
                self.select(drag[2] | {i.id for i in self.document.items() if self._inside(i, box)})
        self.update()

    def _inside(self, item: object, box: QRectF) -> bool:
        if isinstance(item, Component):
            left, top, right, bottom = item.box()
            return box.contains(QRectF(left, top, right - left, bottom - top))
        if isinstance(item, Wire):
            return box.contains(QPointF(*item.a)) and box.contains(QPointF(*item.b))
        return box.contains(self._text_rect(item))

    def mouseDoubleClickEvent(self, e) -> None:
        if e.button() != Qt.LeftButton:
            self.mousePressEvent(e)
        elif self.tool == "wire":
            if self._wire:
                self._wire_click(finish=True)
        elif self.tool == "select":
            item = self.item_at(self.to_drawing(e.localPos()))
            if item is not None:
                self.edit_requested.emit(item)
        else:
            self.mousePressEvent(e)

    def leaveEvent(self, _event) -> None:
        self.update()

    def wheelEvent(self, e) -> None:
        steps = e.angleDelta().y() / 120
        if steps:
            self.zoom(1.2 ** steps, e.position())

    def keyPressEvent(self, e) -> None:
        arrows = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, -1),
                  Qt.Key_Down: (0, 1)}
        if e.key() == Qt.Key_Escape:
            if self._wire or self._drag is not None and self._drag[0] == "move":
                self._right_click()
            elif self.tool != "select":
                self._end_tool()
            else:
                self.select(set())
        elif e.key() in arrows:
            self.nudge(*arrows[e.key()])
        else:
            super().keyPressEvent(e)
            return
        self.update()
