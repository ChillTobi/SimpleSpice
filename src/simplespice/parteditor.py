"""The part editor: draw the shape of a part, place its pins, and connect them to a netlist."""

from __future__ import annotations

import itertools
import math
import re
import time
from dataclasses import replace
from datetime import date
from pathlib import Path

from PyQt5.QtCore import QPointF, QRectF, QSettings, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QFontDatabase, QIcon, QKeySequence, QPainter, QPen, QTextCursor
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QShortcut,
    QSplitter,
    QTableWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .canvas import BACKGROUND, BODY, DOTS, FILL, SELECTED, VALUE, outline, tool_icon
from .library import KINDS, Design, library
from .library.design import export, import_symbol, is_complete, nets
from .library.modelfile import ModelFileError, unpack
from .simulate import SimulationProcess
from .symbols import Pin, Shape, Symbol
from .theme import icon

PIN = "#ef4b4b"
STEP = 16                               # pins, as in the drawing: wires must reach them
FINE = 4                                # lines and other shapes
NO_NET = "(not connected)"
GROUND = "ground (0)"
TOOLS = (("select", "Select", "Click selects, drag moves. The squares change the size"),
         ("line", "Line", "Drag from one end to the other"),
         ("rect", "Rectangle", "Drag from corner to corner"),
         ("circle", "Circle", "Drag from corner to corner of the box around it"),
         ("arc", "Arc", "Drag from end to end, then click where the arc shall pass"),
         ("text", "Text", "Click where the text shall be"),
         ("pin", "Pin", "Click where a wire shall be connected. Outside of a rectangle or circle "
                        "the pin gets a line to it"))


def _snap(value: float, step: int) -> int:
    return math.floor(value / step + 0.5) * step


def arc_through(a: tuple[int, int], b: tuple[int, int], m: tuple[float, float]) -> Shape | None:
    """The arc from a to b that passes through m; None if they are in one line."""
    (ax, ay), (bx, by), (mx, my) = a, b, m
    d = 2 * (ax * (by - my) + bx * (my - ay) + mx * (ay - by))
    if abs(d) < 1e-6:
        return None
    sa, sb, sm = ax * ax + ay * ay, bx * bx + by * by, mx * mx + my * my
    cx = (sa * (by - my) + sb * (my - ay) + sm * (ay - by)) / d
    cy = (sa * (mx - bx) + sb * (ax - mx) + sm * (bx - ax)) / d
    r = math.hypot(ax - cx, ay - cy)
    if r > 5000:
        return None
    box = (round(cx - r), round(cy - r), round(cx + r), round(cy + r))
    return Shape("arc", (*box, *(b + a if d > 0 else a + b)))   # counterclockwise on the screen


def picture(name: str) -> QIcon:
    """The symbol of a button: that of the main window, or one drawn for the part editor."""
    return icon(name) if name in KNOWN else tool_icon(name)


def _widen(button: QPushButton) -> None:
    """Qt cuts off the end of the text of a button with both a symbol and a menu: let that be spaces."""
    button.setText(button.text() + "\u00a0" * 4)


# Symbols that the main window has, too
KNOWN = {"select", "text", "undo", "redo", "delete_selected", "fit", "open", "new_file",
         "export", "save", "exit"}


class PartCanvas(QWidget):
    """Draws a symbol. Selected things are ("shape", index) or ("pin", index)."""

    changed = pyqtSignal()
    selection_changed = pyqtSignal()
    tool_changed = pyqtSignal(str)
    pin_requested = pyqtSignal(int)             # double-click on a pin

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(420, 320)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.shapes: list[Shape] = []
        self.pins: list[Pin] = []
        self.nets: list[str] = []
        self.selection: set[tuple[str, int]] = set()
        self.tool = "select"
        self.scale, self.origin = 2.0, QPointF(0, 0)
        self._new: tuple | None = None          # (kind, start, end), while something is drawn
        self._chord: tuple | None = None        # the ends of an arc, before its third point
        self._pressed: QPointF | None = None
        self._drag: tuple | None = None         # (what, start, shapes, pins) before the move
        self._pan: QPointF | None = None
        self._band: QRectF | None = None
        self._mouse = QPointF()
        self._fitted = False
        self._history: list[tuple] = [self._state()]
        self._place = 0

    # -- content ----------------------------------------------------------------------
    def _state(self) -> tuple:
        return tuple(self.shapes), tuple(self.pins), tuple(self.nets)

    def load(self, symbol: Symbol, connected: list[str]) -> None:
        self.shapes, self.pins = list(symbol.shapes), list(symbol.pins)
        self.nets = (list(connected) + [""] * len(self.pins))[:len(self.pins)]
        self._history, self._place = [self._state()], 0
        self._select(set())
        self.fit()
        self.changed.emit()

    def commit(self) -> None:
        state = self._state()
        if state != self._history[self._place]:
            self._history[self._place + 1:] = [state]
            self._place += 1
            self.changed.emit()
        self.update()

    def undo(self, step: int = -1) -> None:
        place = self._place + step
        if 0 <= place < len(self._history):
            self._place = place
            self.shapes, self.pins, self.nets = (list(v) for v in self._history[place])
            self._select(set())
            self.changed.emit()

    def symbol(self) -> Symbol:
        """The pins get their numbers and the side on which the name is written."""
        found = Symbol("", list(self.shapes))
        found.pins = [replace(p, order=i) for i, p in enumerate(self.pins, 1)]
        left, top, right, _ = found.box()
        found.windows = {0: (left, top - 16, "Left"), 3: (left, found.box()[3] + 16, "Left")}
        return found

    def body(self, x: float, y: float) -> QRectF | None:
        """The closed shape that is closest to a pin."""
        boxes = [QRectF(QPointF(*s.points[:2]), QPointF(*s.points[2:4])).normalized()
                 for s in self.shapes if s.kind in ("rect", "circle")]

        def far(box: QRectF) -> float:
            return max(box.left() - x, x - box.right(), box.top() - y, y - box.bottom(), 0)
        boxes = [b for b in boxes if min(b.width(), b.height()) >= 24]     # not an inversion circle
        return min(boxes, key=far, default=None)

    def _beside(self, pin: Pin) -> tuple[Pin, Shape | None]:
        """The pin with the side of its name, and the line from it to the body."""
        box = self.body(pin.x, pin.y)
        if box is None:
            return pin, None
        inside_x, inside_y = box.left() <= pin.x <= box.right(), box.top() <= pin.y <= box.bottom()
        for label, gap, end, fits in (
                ("LEFT", box.left() - pin.x, (box.left(), pin.y), inside_y),
                ("RIGHT", pin.x - box.right(), (box.right(), pin.y), inside_y),
                ("TOP", box.top() - pin.y, (pin.x, box.top()), inside_x),
                ("BOTTOM", pin.y - box.bottom(), (pin.x, box.bottom()), inside_x)):
            if fits and gap >= 0:
                shown = "NONE" if pin.label == "NONE" else label
                line = Shape("line", (int(end[0]), int(end[1]), pin.x, pin.y)) if gap else None
                return replace(pin, label=shown, offset=int(gap) + 6), line
        return pin, None

    def _lead(self, pin: Pin, shapes: list[Shape] | None = None) -> int | None:
        """The line that belongs to a pin."""
        for i, s in enumerate(shapes or self.shapes):
            if s.kind == "line" and (s.points[0] == s.points[2] or s.points[1] == s.points[3]) and (
                    pin.x, pin.y) in (s.points[:2], s.points[2:4]):
                return i
        return None

    def add_pin(self, x: int, y: int, name: str = "", net: str = "") -> None:
        if any((p.x, p.y) == (x, y) for p in self.pins):
            return
        used = {p.name for p in self.pins}
        number = next(n for n in range(1, 1000) if str(n) not in used)
        pin, line = self._beside(Pin(x, y, name or str(number), len(self.pins) + 1, "LEFT"))
        if self.body(x, y) is None:
            pin = replace(pin, label="NONE")
        self.pins.append(pin)
        self.nets.append(net)
        if line:
            self.shapes.append(line)

    def make_box(self, ports: list[str]) -> None:
        """A rectangle with a pin for every net: the first half on the left, the rest on the right."""
        self.shapes, self.pins, self.nets = [], [], []
        half = (len(ports) + 1) // 2
        width = 48 + 8 * _snap(max((len(p) for p in ports), default=0) / 2, 2)
        bottom = 32 * half - 16
        self.shapes.append(Shape("rect", (-width, -32, width, bottom)))
        out = _snap(width + 16, STEP)
        for i, port in enumerate(ports):
            x, row = (-out, i) if i < half else (out, i - half)
            self.add_pin(x, 32 * row - 16 if half % 2 else 32 * row, port, port)
        self._select(set())
        self.fit()
        self.commit()

    def remove(self, chosen: set[tuple[str, int]]) -> None:
        lines = {self._lead(self.pins[i]) for kind, i in chosen if kind == "pin"}
        lines |= {i for kind, i in chosen if kind == "shape"}
        gone = {i for kind, i in chosen if kind == "pin"}
        self.shapes = [s for i, s in enumerate(self.shapes) if i not in lines]
        self.nets = [n for i, n in enumerate(self.nets) if i not in gone]
        self.pins = [p for i, p in enumerate(self.pins) if i not in gone]
        self._select(set())
        self.commit()

    def reorder(self, index: int, step: int) -> None:
        other = index + step
        if 0 <= index < len(self.pins) and 0 <= other < len(self.pins):
            for items in (self.pins, self.nets):
                items[index], items[other] = items[other], items[index]
            self._select({("pin", other)})
            self.commit()

    def rotate(self) -> None:
        """A quarter turn clockwise of what is selected, around its middle."""
        shapes = [i for kind, i in self.selection if kind == "shape"]
        pins = [i for kind, i in self.selection if kind == "pin"]
        if not shapes and not pins:
            return
        places = [(self.pins[i].x, self.pins[i].y) for i in pins]
        for i in shapes:
            points = self.shapes[i].points[:4]
            places += list(zip(points[0::2], points[1::2]))
        step = STEP if pins else FINE
        cx = _snap((min(p[0] for p in places) + max(p[0] for p in places)) / 2, step)
        cy = _snap((min(p[1] for p in places) + max(p[1] for p in places)) / 2, step)

        def turned(points: tuple[int, ...]) -> tuple[int, ...]:
            return tuple(v for x, y in zip(points[0::2], points[1::2])
                         for v in (cx - (y - cy), cy + (x - cx)))
        for i in shapes:
            self.shapes[i] = replace(self.shapes[i], points=turned(self.shapes[i].points))
        for i in pins:
            x, y = turned((self.pins[i].x, self.pins[i].y))
            self.pins[i] = self._beside(replace(self.pins[i], x=x, y=y))[0]
        self.commit()

    # -- view -----------------------------------------------------------------------
    def fit(self) -> None:
        left, top, right, bottom = Symbol("", self.shapes, self.pins).box()
        room = max(self.width() - 60, 100) / max(right - left + 48, 96)
        self.scale = min(room, max(self.height() - 60, 100) / max(bottom - top + 48, 96), 4.0)
        self.origin = QPointF(self.width() / 2 - self.scale * (left + right) / 2,
                              self.height() / 2 - self.scale * (top + bottom) / 2)
        self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if not self._fitted:
            self.fit()

    def _at(self, position) -> QPointF:
        return (QPointF(position) - self.origin) / self.scale

    def _snapped(self, point: QPointF, step: int | None = None) -> tuple[int, int]:
        step = step or (STEP if self.tool == "pin" else FINE)
        return _snap(point.x(), step), _snap(point.y(), step)

    def set_tool(self, name: str) -> None:
        self._new = self._chord = None
        self.tool = name
        self.setCursor(Qt.ArrowCursor if name == "select" else Qt.CrossCursor)
        self.tool_changed.emit(name)
        self.update()

    def _select(self, chosen: set[tuple[str, int]]) -> None:
        self.selection = chosen
        self.selection_changed.emit()
        self.update()

    # -- mouse ------------------------------------------------------------------------
    def _handles(self) -> list[tuple[int, tuple[int, int], QPointF]]:
        """(shape, which of its points, place) of the squares that change a size."""
        if len(self.selection) != 1:
            return []
        kind, i = next(iter(self.selection))
        if kind != "shape" or self.shapes[i].kind not in ("line", "rect", "circle"):
            return []
        p = self.shapes[i].points
        corners = ((0, 1), (2, 3))
        if self.shapes[i].kind != "line":
            corners += ((2, 1), (0, 3))
        return [(i, c, QPointF(p[c[0]], p[c[1]])) for c in corners]

    def hit(self, point: QPointF) -> tuple[str, int] | None:
        near = max(4.0, 6 / self.scale)
        for i, pin in enumerate(self.pins):
            if math.hypot(pin.x - point.x(), pin.y - point.y()) <= near:
                return "pin", i
        spot = QRectF(point.x() - near / 2, point.y() - near / 2, near, near)
        filled = None
        for i in reversed(range(len(self.shapes))):
            shape = self.shapes[i]
            if shape.kind == "text":
                if self._text_box(shape).contains(point):
                    return "shape", i
                continue
            lines, bodies = outline([shape])
            if lines.intersects(spot) and not lines.contains(spot) and self._on_line(shape, point, near):
                return "shape", i
            if bodies.contains(point) or bodies.intersects(spot):
                if not bodies.contains(spot):
                    return "shape", i
                filled = filled if filled is not None else ("shape", i)
        return filled

    @staticmethod
    def _on_line(shape: Shape, point: QPointF, near: float) -> bool:
        x0, y0, x1, y1 = shape.points[:4]
        if shape.kind != "line":            # an arc: somewhere on its circle
            rx, ry = abs(x1 - x0) / 2 or 1, abs(y1 - y0) / 2 or 1
            r = math.hypot((point.x() - (x0 + x1) / 2) / rx, (point.y() - (y0 + y1) / 2) / ry)
            return abs(r - 1) * min(rx, ry) <= near
        dx, dy = x1 - x0, y1 - y0
        length = dx * dx + dy * dy
        t = 0 if not length else max(0, min(1, ((point.x() - x0) * dx + (point.y() - y0) * dy) / length))
        return math.hypot(point.x() - x0 - t * dx, point.y() - y0 - t * dy) <= near

    def mousePressEvent(self, event) -> None:
        self._fitted = True
        point = self._at(event.pos())
        if event.button() == Qt.MiddleButton:
            self._pan = QPointF(event.pos())
            return
        if event.button() == Qt.RightButton:        # ends what is going on, then the tool
            if self._new or self._chord:
                self._new = self._chord = None
                self.update()
            elif self.tool != "select":
                self.set_tool("select")
            else:
                self._select(set())
            return
        if event.button() != Qt.LeftButton:
            return
        if self._chord:
            arc = arc_through(*self._chord, (point.x(), point.y()))
            if arc:
                self._add(arc)
            self._chord = None
        elif self._new:                             # the second click of a shape
            self._finish(point)
        elif self.tool == "pin":
            self.add_pin(*self._snapped(point))
            self._select({("pin", len(self.pins) - 1)})
            self.commit()
        elif self.tool == "text":
            text, ok = QInputDialog.getText(self, "Text", "Text of the symbol:")
            if ok and text.strip():
                self._add(Shape("text", self._snapped(point), text.strip(), "Center"))
        elif self.tool != "select":
            place = self._snapped(point)
            self._new = self.tool, place, place
            self._pressed = point
        else:
            self._press_select(event, point)

    def _press_select(self, event, point: QPointF) -> None:
        for handle in self._handles():
            if math.hypot(handle[2].x() - point.x(), handle[2].y() - point.y()) * self.scale <= 7:
                self._drag = handle, point, list(self.shapes), list(self.pins)
                return
        found = self.hit(point)
        more = event.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier)
        if found is None:
            if not more:
                self._select(set())
            self._band = QRectF(point, point)
            return
        if more:
            self._select(self.selection ^ {found})
        elif found not in self.selection:
            self._select({found})
        self._drag = None, point, list(self.shapes), list(self.pins)

    def mouseMoveEvent(self, event) -> None:
        self._mouse = point = self._at(event.pos())
        if self._pan is not None:
            self.origin += QPointF(event.pos()) - self._pan
            self._pan = QPointF(event.pos())
        elif self._new:
            self._new = (*self._new[:2], self._snapped(point))
        elif self._drag:
            self._move(point)
        elif self._band is not None:
            self._band.setBottomRight(point)
        self.update()

    def _move(self, point: QPointF) -> None:
        handle, start, shapes, pins = self._drag
        self.shapes, self.pins = list(shapes), list(pins)
        if handle:
            i, (a, b), _ = handle
            points = list(shapes[i].points)
            points[a], points[b] = self._snapped(point, FINE)
            self.shapes[i] = replace(shapes[i], points=tuple(points))
            return
        moved = [i for kind, i in self.selection if kind == "pin"]
        step = STEP if moved else FINE
        dx, dy = _snap(point.x() - start.x(), step), _snap(point.y() - start.y(), step)
        if not dx and not dy:
            return
        for kind, i in self.selection:
            if kind == "shape":
                points = shapes[i].points
                self.shapes[i] = replace(shapes[i], points=tuple(
                    v + (dy if k % 2 else dx) for k, v in enumerate(points)))
        for i in moved:
            old = pins[i]
            pin, line = self._beside(replace(old, x=old.x + dx, y=old.y + dy))
            self.pins[i] = pin
            lead = self._lead(old, shapes)
            if lead is not None and ("shape", lead) not in self.selection:
                self.shapes[lead] = line or Shape("line", (pin.x, pin.y, pin.x, pin.y))

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MiddleButton:
            self._pan = None
        if event.button() != Qt.LeftButton:
            return
        point = self._at(event.pos())
        if self._new and self._pressed is not None:
            away = point - self._pressed
            if math.hypot(away.x(), away.y()) * self.scale > 6:     # otherwise a second click ends it
                self._finish(point)
            self._pressed = None
        elif self._drag:
            self._move(point)
            self._drag = None
            flat = [i for i, s in enumerate(self.shapes)
                    if s.kind != "text" and s.points[:2] == s.points[2:4]]
            if flat:
                self.shapes = [s for i, s in enumerate(self.shapes) if i not in flat]
                self._select({c for c in self.selection if c[0] == "pin"})
            self.commit()
        elif self._band is not None:
            box, self._band = self._band.normalized(), None
            found = {("pin", i) for i, p in enumerate(self.pins) if box.contains(p.x, p.y)}
            found |= {("shape", i) for i, s in enumerate(self.shapes) if all(
                box.contains(x, y) for x, y in zip(s.points[0:4:2], s.points[1:4:2]))}
            self._select(self.selection | found)

    def _finish(self, point: QPointF) -> None:
        kind, start, _ = self._new
        end = self._snapped(point)
        self._new = None
        if start == end or kind in ("rect", "circle") and (start[0] == end[0] or start[1] == end[1]):
            self.update()
        elif kind == "arc":
            self._chord = start, end
        else:
            self._add(Shape(kind, (*start, *end)))

    def _add(self, shape: Shape) -> None:
        self.shapes.append(shape)
        self._select({("shape", len(self.shapes) - 1)})
        self.commit()

    def mouseDoubleClickEvent(self, event) -> None:
        found = self.hit(self._at(event.pos()))
        if self.tool != "select" or found is None:
            self.mousePressEvent(event)
            return
        kind, i = found
        if kind == "pin":
            self.pin_requested.emit(i)
        elif self.shapes[i].kind == "text":
            text, ok = QInputDialog.getText(self, "Text", "Text of the symbol:",
                                            text=self.shapes[i].text)
            if ok and text.strip():
                self.shapes[i] = replace(self.shapes[i], text=text.strip())
                self.commit()

    def wheelEvent(self, event) -> None:
        self._fitted = True
        factor = 1.2 ** (event.angleDelta().y() / 120)
        new = max(0.3, min(16.0, self.scale * factor))
        place = QPointF(event.pos())
        self.origin = place - (place - self.origin) * (new / self.scale)
        self.scale = new
        self.update()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape and (self.tool != "select" or self.selection):
            self.set_tool("select")
            self._select(set())
        elif event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            if self.selection:
                self.remove(self.selection)
        elif event.key() == Qt.Key_R and not event.modifiers():
            self.rotate()
        else:
            super().keyPressEvent(event)

    # -- painting ---------------------------------------------------------------------
    @staticmethod
    def _text_box(shape: Shape) -> QRectF:
        width = 8 * len(shape.text) + 8
        return QRectF(shape.points[0] - width / 2, shape.points[1] - 9, width, 18)

    def _pen(self, color: str, width: float = 1.6) -> QPen:
        return QPen(QColor(color), width / min(self.scale, 1.5), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(BACKGROUND))
        p.translate(self.origin)
        p.scale(self.scale, self.scale)
        self._paint_grid(p)
        font = QFont("Segoe UI")
        font.setPixelSize(13)
        p.setFont(font)
        for i, shape in enumerate(self.shapes):
            color = SELECTED if ("shape", i) in self.selection else BODY
            self._paint_shape(p, shape, color)
        for i, pin in enumerate(self.pins):
            self._paint_pin(p, pin, self.nets[i], ("pin", i) in self.selection)
        if self._new and self._new[1] != self._new[2]:
            kind = "line" if self._new[0] == "arc" else self._new[0]
            self._paint_shape(p, Shape(kind, (*self._new[1], *self._new[2])), SELECTED)
        if self._chord:
            shape = arc_through(*self._chord, (self._mouse.x(), self._mouse.y()))
            self._paint_shape(p, shape or Shape("line", (*self._chord[0], *self._chord[1])), SELECTED)
        if self.tool == "pin" and self.underMouse():
            p.setPen(self._pen(PIN))
            p.drawEllipse(QPointF(*self._snapped(self._mouse)), 5, 5)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(SELECTED))
        half = 3.5 / self.scale
        for _, _, place in self._handles():
            p.drawRect(QRectF(place.x() - half, place.y() - half, 2 * half, 2 * half))
        if self._band is not None:
            p.setPen(self._pen(SELECTED, 1))
            p.setBrush(Qt.NoBrush)
            p.drawRect(self._band.normalized())

    def _paint_grid(self, p: QPainter) -> None:
        corner, other = self._at(self.rect().topLeft()), self._at(self.rect().bottomRight())
        p.setPen(QPen(QColor(DOTS), 1.6 / self.scale, Qt.SolidLine, Qt.RoundCap))
        step = STEP if self.scale >= 0.6 else 4 * STEP
        for x in range(_snap(corner.x(), step), int(other.x()) + step, step):
            for y in range(_snap(corner.y(), step), int(other.y()) + step, step):
                p.drawPoint(x, y)

    def _paint_shape(self, p: QPainter, shape: Shape, color: str) -> None:
        p.setPen(self._pen(color, 2.2 if color == SELECTED else 1.6))
        if shape.kind == "text":
            p.setPen(QColor(SELECTED if color == SELECTED else VALUE))
            p.drawText(self._text_box(shape), Qt.AlignCenter, shape.text)
            return
        lines, bodies = outline([shape])
        p.setBrush(QColor(FILL))
        p.drawPath(bodies)
        p.setBrush(Qt.NoBrush)
        p.drawPath(lines)

    def _paint_pin(self, p: QPainter, pin: Pin, net: str, chosen: bool) -> None:
        p.setPen(self._pen(SELECTED if chosen else PIN, 1.8))
        p.setBrush(QColor(SELECTED if chosen else PIN) if net else Qt.NoBrush)     # filled: connected
        p.drawEllipse(QPointF(pin.x, pin.y), 4, 4)
        p.setBrush(Qt.NoBrush)
        dx, dy = {"LEFT": (1, 0), "RIGHT": (-1, 0), "TOP": (0, 1), "BOTTOM": (0, -1)}.get(
            pin.label, (0, 0))
        if pin.label == "NONE":             # shown here only, so that the pin can be told
            p.setPen(QColor("#6b7480"))
            p.drawText(QRectF(pin.x + 6, pin.y - 20, 120, 18), Qt.AlignLeft | Qt.AlignVCenter, pin.name)
            return
        p.setPen(QColor(VALUE))
        x, y = pin.x + dx * (pin.offset + 2), pin.y + dy * (pin.offset + 2)
        align = {1: Qt.AlignLeft, -1: Qt.AlignRight, 0: Qt.AlignHCenter}[dx]
        p.drawText(QRectF(x - 60 + 60 * dx, y - 10 + 8 * dy, 120, 20), align | Qt.AlignVCenter,
                   pin.name[1:] if pin.name.startswith("_") else pin.name)


# The pins of LTspice's logic parts: five inputs, the inverted output, the output, ground
LOGIC = {
    "AND": "in1 in2 0 0 0 0 out 0 AND Vhigh=5 Td=10n",
    "NAND": "in1 in2 0 0 0 out 0 0 AND Vhigh=5 Td=10n",
    "OR": "in1 in2 0 0 0 0 out 0 OR Vhigh=5 Td=10n",
    "NOR": "in1 in2 0 0 0 out 0 0 OR Vhigh=5 Td=10n",
    "XOR": "in1 in2 0 0 0 0 out 0 XOR Vhigh=5 Td=10n",
    "Buffer": "in 0 0 0 0 0 out 0 BUF Vhigh=5 Td=10n",
    "Inverter": "in 0 0 0 0 out 0 0 BUF Vhigh=5 Td=10n",
    "Schmitt trigger": "in 0 0 0 0 0 out 0 SCHMITT Vt=2.5 Vh=0.5 Vhigh=5 Td=10n",
    "SR flip-flop": "s r 0 0 0 nq q 0 SRFLOP Vhigh=5 Td=10n",
    "D flip-flop": "d 0 clk 0 0 nq q 0 DFLOP Vhigh=5 Td=10n",
}


class PartEditor(QDialog):
    """``saved`` is sent with every part that is stored in the library."""

    saved = pyqtSignal(object, object)          # the part, and its symbol before

    def __init__(self, parent: QWidget | None = None, key: str = "") -> None:
        super().__init__(parent, Qt.Window | Qt.WindowMinMaxButtonsHint | Qt.WindowCloseButtonHint)
        self.setWindowTitle("Part Editor")
        self.resize(1240, 860)
        self.settings = QSettings("SimpleSpice", "SimpleSpice")
        self.key = ""                           # of the part that is changed
        self.process: SimulationProcess | None = None
        self._then = None
        self._busy = False
        self.timer = QTimer(self)
        self.timer.setInterval(50)
        self.timer.timeout.connect(self._poll)
        self.canvas = PartCanvas()
        box = QVBoxLayout(self)
        box.addLayout(self._tools())
        split = QSplitter(Qt.Horizontal)
        split.addWidget(self.canvas)
        side = QSplitter(Qt.Vertical)
        for widget in (self._parameters(), self._pins(), self._netlist()):
            side.addWidget(widget)
        side.setSizes([280, 260, 240])
        side.setStretchFactor(0, 0)
        side.setStretchFactor(1, 1)
        side.setStretchFactor(2, 1)
        split.addWidget(side)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setSizes([680, 480])
        box.addWidget(split, 1)
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setMinimumHeight(34)
        box.addWidget(self.message)
        box.addLayout(self._buttons())
        self.canvas.changed.connect(self._show_pins)
        self.canvas.selection_changed.connect(self._show_selection)
        self.canvas.tool_changed.connect(self._show_tool)
        self.canvas.pin_requested.connect(self._name_pin)
        for keys, slot in (("Ctrl+Z", self.canvas.undo), ("Ctrl+Y", lambda: self.canvas.undo(1)),
                           ("Ctrl+S", self.save)):
            QShortcut(QKeySequence(keys), self, slot)
        self.canvas.set_tool("select")
        self.table.verticalHeader().setDefaultSectionSize(32)
        if key:
            self.open(key)
        else:
            self.new()

    # -- building -----------------------------------------------------------------------
    def _button(self, text: str, slot, tip: str = "", *, symbol: str) -> QPushButton:
        button = QPushButton(picture(symbol), text)
        button.setAutoDefault(False)
        button.setToolTip(tip)
        button.clicked.connect(lambda: slot())
        return button

    def _tools(self) -> QHBoxLayout:
        row = QHBoxLayout()
        self.tools = QButtonGroup(self)
        self.tool_buttons: dict[str, QToolButton] = {}
        for name, text, tip in TOOLS:
            button = QToolButton()
            button.setText(text)
            button.setIcon(picture(name))
            button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            button.setToolTip(tip)
            button.setCheckable(True)
            button.setMinimumHeight(28)
            button.clicked.connect(lambda _on, name=name: self.canvas.set_tool(name))
            self.tools.addButton(button)
            self.tool_buttons[name] = button
            row.addWidget(button)
        row.addSpacing(16)
        row.addWidget(self._button("Undo", self.canvas.undo, "Ctrl+Z", symbol="undo"))
        row.addWidget(self._button("Redo", lambda: self.canvas.undo(1), "Ctrl+Y", symbol="redo"))
        row.addWidget(self._button("Rotate", self.canvas.rotate, "R", symbol="rotate"))
        row.addWidget(self._button("Delete", lambda: self.canvas.remove(self.canvas.selection), "Del",
                                   symbol="delete_selected"))
        row.addWidget(self._button("Fit", self.canvas.fit, "Show the whole part", symbol="fit"))
        row.addStretch()
        return row

    def _parameters(self) -> QWidget:
        group = QGroupBox("Part")
        form = QFormLayout(group)
        self.title, self.author, self.info, self.values = (QLineEdit() for _ in range(4))
        self.date, self.letter = QLineEdit(), QLineEdit()
        self.type, self.group = QComboBox(), QComboBox()
        self.type.addItems([*KINDS, "IC", "Module", "Sensor", "Connector", "Other"])
        self.group.addItems(["My parts", *library().categories])
        for combo in (self.type, self.group):
            combo.setEditable(True)
            combo.setInsertPolicy(QComboBox.NoInsert)
        self.group.setToolTip("Where the part is in the list of parts. A new name makes a new library")
        self.values.setPlaceholderText("such as R=1k C=100n, used as {R} and {C} in the netlist")
        self.values.setToolTip("Values that can be changed for every component in a drawing")
        self.letter.setMaxLength(3)
        self.letter.setMaximumWidth(60)
        short = QHBoxLayout()
        short.addWidget(self.date)
        short.addWidget(QLabel("Reference:"))
        short.addWidget(self.letter)
        self.letter.setToolTip("The letter before the number: U gives U1, U2, ...")
        for label, field in (("Name:", self.title), ("Type:", self.type), ("Library:", self.group),
                             ("Author:", self.author), ("Date:", short), ("Description:", self.info),
                             ("Parameters:", self.values)):
            form.addRow(label, field)
        return group

    def _pins(self) -> QWidget:
        group = QGroupBox("Pins, and the net of the netlist behind each")
        box = QVBoxLayout(group)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Name", "Net", "Show name"])
        head = self.table.horizontalHeader()
        head.setSectionResizeMode(QHeaderView.Stretch)
        head.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.itemSelectionChanged.connect(self._row_selected)
        box.addWidget(self.table)
        row = QHBoxLayout()
        row.addWidget(self._button("Up", lambda: self._shift(-1), "The order of the pins, as in SPICE",
                                   symbol="up"))
        row.addWidget(self._button("Down", lambda: self._shift(1), symbol="down"))
        row.addWidget(self._button("Connect by Name", self.connect_by_name,
                                   "Connects every pin to the net of the same name", symbol="connect"))
        row.addStretch()
        box.addLayout(row)
        return group

    def _netlist(self) -> QWidget:
        group = QGroupBox("Netlist")
        box = QVBoxLayout(group)
        self.netlist = QPlainTextEdit()
        font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        self.netlist.setFont(font)
        self.netlist.setPlaceholderText("R1 in out {R}\nC1 out 0 {C}\n\nor a complete .subckt ... .ends")
        self.netlist.textChanged.connect(self._netlist_changed)
        box.addWidget(self.netlist)
        row = QHBoxLayout()
        row.addWidget(self._button("Load File...", self.load_netlist, "A .lib, .sub or .cir file",
                                   symbol="open"))
        insert = QPushButton(picture("logic"), "Insert Logic")
        insert.setAutoDefault(False)
        insert.setToolTip("Writes a gate, a flip-flop or a logic chip of the library into the netlist")
        self.logic_menu = QMenu(self)
        self.logic_menu.aboutToShow.connect(self._fill_logic)
        insert.setMenu(self.logic_menu)
        _widen(insert)
        row.addWidget(insert)
        row.addWidget(self._button("Box from Netlist", self.box_from_netlist,
                                   "Draws a rectangle with a pin for every net", symbol="box"))
        row.addStretch()
        box.addLayout(row)
        return group

    def _buttons(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.addWidget(self._button("New", self.ask_new, symbol="new_file"))
        self.open_button = QPushButton(picture("open"), "Open")
        self.open_button.setAutoDefault(False)
        self.menu = QMenu(self)
        self.menu.aboutToShow.connect(self._fill_menu)
        self.open_button.setMenu(self.menu)
        _widen(self.open_button)
        row.addWidget(self.open_button)
        row.addWidget(self._button("Import...", self.import_file, "A symbol of LTspice (.asy), with the "
                                   "model beside it", symbol="import"))
        row.addWidget(self._button("Export...", self.export_files, "Writes the part as .asy and .lib, "
                                   "for LTspice or to pass it on", symbol="export"))
        row.addStretch()
        self.test_button = self._button("Test", self.test, "Lets ngspice read the part", symbol="test")
        self.save_button = self._button("Save to Library", self.save, "Ctrl+S", symbol="save")
        row.addWidget(self.test_button)
        row.addWidget(self.save_button)
        row.addWidget(self._button("Close", self.close, symbol="exit"))
        return row

    # -- the part --------------------------------------------------------------------------
    def new(self) -> None:
        self.set_design(Design(type="IC", date=date.today().isoformat(),
                               author=self.settings.value("author", "", str)))
        self._tell("Draw the part or enter its netlist first and let the box be drawn from it.")

    def open(self, key: str) -> None:
        self.set_design(library().designs[key], key)
        self._tell(f"{library().parts[key].title} is open. Drawings use the new version once it "
                   "is saved.")

    def set_design(self, design: Design, key: str = "") -> None:
        self.key = key
        for field, text in ((self.title, design.title), (self.author, design.author),
                            (self.date, design.date), (self.info, design.info),
                            (self.values, design.params), (self.letter, design.letter)):
            field.setText(text)
        self.type.setEditText(design.type)
        self.group.setEditText(design.group)
        self.netlist.setPlainText(design.netlist)
        self.canvas.load(design.symbol, design.nets)
        self.clean = self.design()

    def design(self) -> Design:
        return Design(self.title.text().strip(), self.type.currentText().strip(),
                      self.group.currentText().strip(), self.author.text().strip(),
                      self.date.text().strip(), self.info.text().strip(),
                      self.letter.text().strip() or "U", self.values.text().strip(),
                      self.netlist.toPlainText(), self.canvas.symbol(), list(self.canvas.nets))

    def _may_discard(self) -> bool:
        return self.design() == self.clean or QMessageBox.question(
            self, "Part Editor", "The part has changes that are not saved. Discard them?",
            QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Cancel) == QMessageBox.Discard

    def ask_new(self) -> None:
        if self._may_discard():
            self.new()

    def _fill_menu(self) -> None:
        self.menu.clear()
        for key in sorted(library().designs, key=str.lower):
            self.menu.addAction(library().parts[key].title, lambda key=key: self._may_discard()
                                and self.open(key))
        if self.menu.isEmpty():
            self.menu.addAction("No parts of your own yet").setEnabled(False)

    def closeEvent(self, event) -> None:
        if not self._may_discard():
            event.ignore()
            return
        self._stop()
        event.accept()

    def reject(self) -> None:               # Esc must not close the window
        pass

    def _tell(self, text: str, color: str = "#aab2bd") -> None:
        self.message.setStyleSheet(f"color: {color};")
        self.message.setText(text)

    # -- pins ----------------------------------------------------------------------------
    def _choices(self) -> list[tuple[str, str]]:
        """(text, net) that a pin can be connected to."""
        text = self.netlist.toPlainText()
        found = [(n, n) for n in nets(text, library().models)]
        ground = [] if is_complete(text) else [(GROUND, "0")]
        return [(NO_NET, ""), *found, *ground]

    def _show_pins(self) -> None:
        if self._busy:
            return
        self._busy = True
        choices = self._choices()
        self.table.setRowCount(len(self.canvas.pins))
        self.table.setVerticalHeaderLabels([str(i + 1) for i in range(len(self.canvas.pins))])
        for i, pin in enumerate(self.canvas.pins):
            name = QLineEdit(pin.name)
            name.editingFinished.connect(lambda i=i, field=name: self._renamed(i, field.text()))
            self.table.setCellWidget(i, 0, name)
            combo = QComboBox()
            net = self.canvas.nets[i]
            here = choices if net.lower() in [n.lower() for _, n in choices] else [
                *choices, (f"{net} (not in the netlist)", net)]
            for text, value in here:
                combo.addItem(text, value)
            combo.setCurrentIndex([n.lower() for _, n in here].index(net.lower()))
            combo.activated.connect(
                lambda _k, i=i, combo=combo: self.connect_pin(i, combo.currentData()))
            self.table.setCellWidget(i, 1, combo)
            shown = QComboBox()
            shown.addItems(["yes", "no"])
            shown.setCurrentIndex(pin.label == "NONE")
            shown.activated.connect(lambda k, i=i: self._show_name(i, not k))
            self.table.setCellWidget(i, 2, shown)
        self._busy = False
        self._show_selection()

    def _show_selection(self) -> None:
        if self._busy:
            return
        self._busy = True
        chosen = [i for kind, i in self.canvas.selection if kind == "pin"]
        if len(chosen) == 1 and chosen[0] < self.table.rowCount():
            self.table.selectRow(chosen[0])
        else:
            self.table.clearSelection()
        self._busy = False

    def _row_selected(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        if not self._busy and rows:
            self.canvas._select({("pin", rows[0].row())})

    def _show_tool(self, name: str) -> None:
        self.tool_buttons[name].setChecked(True)
        self._tell(next(tip for key, _, tip in TOOLS if key == name)
                   + ". Right-click or Esc ends the tool" * (name != "select"))

    def _shift(self, step: int) -> None:
        rows = self.table.selectionModel().selectedRows()
        if rows:
            self.canvas.reorder(rows[0].row(), step)

    def _name_pin(self, index: int) -> None:
        field = self.table.cellWidget(index, 0)
        field.setFocus()
        field.selectAll()

    def _renamed(self, index: int, name: str) -> None:
        name = "".join(name.split())
        if index < len(self.canvas.pins) and name and name != self.canvas.pins[index].name:
            self.canvas.pins[index] = replace(self.canvas.pins[index], name=name)
            QTimer.singleShot(0, self.canvas.commit)        # not while the field is still in use

    def connect_pin(self, index: int, net: str) -> None:
        self.canvas.nets[index] = net
        QTimer.singleShot(0, self.canvas.commit)

    def _show_name(self, index: int, on: bool) -> None:
        pin = replace(self.canvas.pins[index], label="LEFT" if on else "NONE")
        self.canvas.pins[index] = self.canvas._beside(pin)[0]
        QTimer.singleShot(0, self.canvas.commit)

    def connect_by_name(self) -> None:
        known = {n.lower(): n for n in nets(self.netlist.toPlainText(), library().models)}
        before = sum(map(bool, self.canvas.nets))
        for i, pin in enumerate(self.canvas.pins):
            self.canvas.nets[i] = self.canvas.nets[i] or known.get(pin.name.lower().lstrip("_"), "")
        self.canvas.commit()
        self._tell(f"{sum(map(bool, self.canvas.nets)) - before} pins connected.")

    # -- netlist -------------------------------------------------------------------------
    def _netlist_changed(self) -> None:
        complete = is_complete(self.netlist.toPlainText())
        self.values.setEnabled(not complete)
        self.values.setToolTip("The .subckt has its own" if complete else
                               "Values that can be changed for every component in a drawing")
        self._show_pins()

    def load_netlist(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Load a netlist", self._folder(),
            "SPICE files (*.lib *.sub *.mod *.cir *.ckt *.net *.spi *.txt *.zip);;All files (*)")
        if not path:
            return
        try:
            texts = list(unpack(Path(path).read_bytes(), Path(path).name).values())
        except (OSError, ModelFileError) as error:
            QMessageBox.warning(self, "Part Editor", f"The file cannot be read:\n{error}")
            return
        self.netlist.setPlainText("\n".join(texts))
        self._tell("The netlist is loaded. Connect the pins, or let the box be drawn from it.")

    def _fill_logic(self) -> None:
        self.logic_menu.clear()
        for title, line in LOGIC.items():
            self.logic_menu.addAction(title, lambda line=line: self.insert_line("A", line))
        known = library()
        for category, parts in known.categories.items():
            chips = [p for p in parts if p.value and category.endswith("logic")
                     and known.is_subckt(p.value)]
            if chips:
                menu = self.logic_menu.addMenu(category)
                for part in chips:
                    menu.addAction(part.title, lambda part=part: self.insert_chip(part.value))

    def insert_chip(self, model: str) -> None:
        pins = [w for w in library().header(model)[2:] if w != "params:" and "=" not in w]
        values = [f"{k}={v}" for k, v in library().parameters(model).items()]
        self.insert_line("X", " ".join([*pins, model, *values]))

    def insert_line(self, letter: str, rest: str) -> None:
        """A line of its own behind the one of the cursor, with the next free name. If the netlist
        is a whole .subckt, it goes inside."""
        text = self.netlist.toPlainText()
        taken = {w.lower() for w in re.findall(r"^\s*(\S+)", text, re.M)}
        name = next(n for i in itertools.count(1) if (n := f"{letter}{i}").lower() not in taken)
        lines = text.split("\n")
        at = self.netlist.textCursor().blockNumber() + 1
        ends = [i for i, line in enumerate(lines) if line.strip().lower().startswith(".ends")]
        if ends:
            start = next((i for i, line in enumerate(lines)
                          if line.strip().lower().startswith(".subckt")), 0)
            at = min(max(at, start + 1), ends[-1])
        if at == len(lines) and not lines[-1].strip():
            at -= 1                             # the empty line at the end stays there
        cursor = self.netlist.textCursor()      # so that Ctrl+Z takes it back
        place = self.netlist.document().findBlockByNumber(at)
        if at < len(lines):
            cursor.setPosition(place.position())
            cursor.insertText(f"{name} {rest}\n")
        else:
            cursor.movePosition(QTextCursor.End)
            cursor.insertText(f"\n{name} {rest}")
        self.netlist.setTextCursor(cursor)
        self.netlist.setFocus()
        self._tell("Now write your own nets in place of the names of the pins. 0 is ground, and for "
                   "logic parts also an input that is not used.")

    def box_from_netlist(self) -> None:
        found = nets(self.netlist.toPlainText(), library().models)
        if not found:
            self._tell("There are no nets in the netlist.", PIN)
            return
        if len(found) > 40:
            self._tell(f"The netlist has {len(found)} nets, that is too many for a box. Enter a .subckt "
                       "line with the ones that are pins.", PIN)
            return
        if (self.canvas.shapes or self.canvas.pins) and QMessageBox.question(
                self, "Part Editor", "Replace the drawing by a box with a pin for every net?"
                ) != QMessageBox.Yes:
            return
        self.canvas.make_box(found)
        self._tell("Delete the pins of nets that stay inside of the part, and drag the others to "
                   "where you want them.")

    # -- testing and saving ------------------------------------------------------------------
    def _check(self) -> str | None:
        """A netlist to try the part, or None after telling what is missing."""
        try:
            return library().trial(self.design())
        except ValueError as error:             # DesignError, ModelFileError
            self._tell(str(error), PIN)
            return None

    def _stop(self) -> None:
        self.timer.stop()
        if self.process is not None:
            self.process.stop()
            self.process = None
        self.test_button.setEnabled(True)
        self.save_button.setEnabled(True)

    def test(self, then=None) -> None:
        netlist = self._check()
        if netlist is None:
            return
        self._stop()
        self._then = then
        self._tell("ngspice reads the part ...")
        self.test_button.setEnabled(False)
        self.save_button.setEnabled(False)
        self.process = SimulationProcess(netlist)
        self._until = time.monotonic() + 30
        self.timer.start()

    def _poll(self) -> None:
        while self.process is not None:
            message = self.process.poll()
            if message is None:
                if time.monotonic() < self._until:
                    return
                message = "error", "The simulation of the part takes too long."
            kind, value = message
            if kind == "progress":
                continue
            self._stop()
            then, self._then = self._then, None
            if kind == "done":
                self._tell("The part works in ngspice.", "#43d675")
            else:
                value = re.sub(r"^Line \d+: ", "", str(value))     # of the netlist of the test
                self._tell(f"ngspice does not accept the part: {value}", PIN)
            if then:
                then(kind == "done", value)

    def save(self) -> None:
        if self.save_button.isEnabled():
            self.test(self._tested)

    def _tested(self, good: bool, problem) -> None:
        if not good and QMessageBox.question(
                self, "Part Editor", f"The test of the part failed:\n{problem}\n\nSave it anyway?",
                QMessageBox.Save | QMessageBox.Cancel, QMessageBox.Cancel) != QMessageBox.Save:
            return
        design = self.design()
        key = library().design_id(design.title)
        if key in library().designs and key != self.key and QMessageBox.question(
                self, "Part Editor", f"Replace your part {design.title}?") != QMessageBox.Yes:
            return
        before = library().designs[key].symbol if key in library().designs else None
        try:
            part = library().add_design(design)
        except (ValueError, OSError) as error:
            self._tell(f"The part could not be saved: {error}", PIN)
            return
        self.settings.setValue("author", design.author)
        self.key, self.clean = part.id, design
        self._tell(f"{part.title} is now in the library {part.category}." + (
            "" if good else " Its test failed."), "#43d675")
        self.saved.emit(part, before)

    # -- files ----------------------------------------------------------------------------------
    def _folder(self) -> str:
        return self.settings.value("part_folder", str(Path.home()), str)

    def import_file(self) -> None:
        if not self._may_discard():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Import a symbol", self._folder(), "Symbols (*.asy)")
        if path:
            self.import_from(Path(path))

    def import_from(self, path: Path) -> None:
        try:
            design = import_symbol(path)
        except (OSError, ValueError, IndexError) as error:
            QMessageBox.warning(self, "Part Editor", f"The symbol cannot be used:\n{error}")
            return
        self.settings.setValue("part_folder", str(path.parent))
        self.set_design(replace(design, type=design.type or "IC"))
        self.clean = Design()                   # it is not in the library yet
        self._tell("The symbol is here with its model." if design.netlist else
                   "The symbol is here. There was no model file beside it, so enter its netlist.")

    def export_files(self) -> None:
        design = self.design()
        if self._check() is None:
            return
        folder = QFileDialog.getExistingDirectory(self, "Folder for the .asy and the .lib file",
                                                  self._folder())
        if folder:
            self.export_to(design, Path(folder))

    def export_to(self, design: Design, folder: Path) -> None:
        key = library().design_id(design.title)
        there = [n for n in (f"{key}.asy", f"{key}.lib") if (folder / n).exists()]
        if there and QMessageBox.question(self, "Part Editor", f"Replace {' and '.join(there)}?"
                                          ) != QMessageBox.Yes:
            return
        try:
            export(design, key, library().design_text(design), folder)
        except (ValueError, OSError) as error:
            self._tell(f"The files could not be written: {error}", PIN)
            return
        self.settings.setValue("part_folder", str(folder))
        self._tell(f"{key}.asy and {key}.lib are in {folder}.", "#43d675")


__all__ = ["PartCanvas", "PartEditor", "arc_through"]
