"""The look of SimpleCAD and SimpleLog: dark theme, icons and drawing helpers.

Copied from SimpleLog (SimpleLog.py, commit ef208a2),
Copyright (C) the SimpleLog authors, GPL-3.0. Changes: only the icons
used here, and the names of a few constants. The files in icons/ are SimpleCAD's
(commit 2d16830), apart from app.ico and app.png (see tools/make_icon.py).
"""

import ctypes
import os
import platform
import re

import numpy as np
from PyQt5.QtCore import QDir, QEvent, QObject, QPointF, QRectF, Qt
from PyQt5.QtGui import (
    QColor,
    QIcon,
    QPainter,
    QPalette,
    QPen,
    QPixmap,
    QPolygonF,
)
from PyQt5.QtWidgets import QWidget

try:
    import qt_modern_style
except ImportError:
    qt_modern_style = None

ICON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")
ICON_BG, ICON_LINE, ICON_FILL, ICON_ACCENT = "#1e2430", "#dbe6f0", "#2a3a50", "#1ec8ff"
# yellow, blue, green, red, orange, cyan, pink, lime
COLORS = ("#ffe14d", "#3fa7ff", "#3ddc5a", "#ff4d4d",
          "#ff9a3c", "#3fe6e0", "#ff70c8", "#b4f05a")
_ICONS = {}


def apply_dark_theme(app):
    stylesheet = ""
    if qt_modern_style is not None:
        stylesheet = qt_modern_style.get_stylesheet()
        stylesheet = re.sub(r"(?<![\w-])((?:selection-)?color\s*:\s*)#ffffff\b",
                            r"\g<1>#f2f4f7", stylesheet, flags=re.IGNORECASE)
        dark_colors = {
            "#ffffff": "#202329", "#f3f6fa": "#292e36", "#eaf0f7": "#363d47",
            "#f6f8fb": "#252930", "#dcebff": "#315f94", "#c9d3df": "#3b424d",
            "#aebbcd": "#596473", "#d7dee8": "#343a43", "#d3d9e2": "#3b424d",
            "#2b3442": "#e2e5e9", "#3a4758": "#aab2bd", "#16202f": "#f2f4f7",
            "#1f2a3a": "#e2e5e9", "#98a6b8": "#858b95", "#90ddd8": "#315f94",
        }
        stylesheet = re.sub(r"#[0-9a-fA-F]{6}\b",
                            lambda m: dark_colors.get(m.group().lower(), m.group()), stylesheet)
        for prefix, category in ((":/BASE/base/", "base"), (":/ASSETS/assets/", "assets")):
            icon_dir = os.path.join(qt_modern_style.get_package_dir(), "icons", category)
            stylesheet = stylesheet.replace(prefix, QDir.fromNativeSeparators(icon_dir) + "/")
    palette = QPalette()
    for role, color in ((QPalette.Window, "#202329"), (QPalette.WindowText, "#e2e5e9"),
                        (QPalette.Base, "#171a1f"), (QPalette.AlternateBase, "#252a31"),
                        (QPalette.ToolTipBase, "#303640"), (QPalette.ToolTipText, "#f2f4f7"),
                        (QPalette.Text, "#e2e5e9"), (QPalette.Button, "#2b3038"),
                        (QPalette.ButtonText, "#e2e5e9"), (QPalette.BrightText, "#ffffff"),
                        (QPalette.Link, "#80b7ff"), (QPalette.Highlight, "#315f94"),
                        (QPalette.HighlightedText, "#ffffff")):
        palette.setColor(role, QColor(color))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        palette.setColor(QPalette.Disabled, role, QColor("#858b95"))
    app.setPalette(palette)
    app.setStyleSheet(stylesheet + """
        QWidget { color: #e2e5e9; }
        QMainWindow, QDialog, QMenuBar, QMenu, QToolBar, QDockWidget,
        QStatusBar, QFrame, QScrollArea, QGroupBox { background-color: #202329; }
        QMenuBar::item { padding: 4px 8px; background: transparent; }
        QMenuBar::item:selected, QMenu::item:selected { background-color: #35485f; }
        QMenu { border: 1px solid #3b424d; }
        QMenu::item { padding: 5px 24px 5px 8px; }
        QMenu::separator { height: 1px; background: #3b424d; margin: 4px 6px; }
        QToolBar { spacing: 4px; border: 0; }
        QToolBar::separator { background: #3b424d; width: 1px; margin: 4px; }
        QDockWidget::title {
            background-color: #292e36; padding: 5px; border-bottom: 1px solid #3b424d;
        }
        QGroupBox { border: 1px solid #3b424d; border-radius: 4px; margin-top: 14px;
                    padding: 6px 4px 4px 4px; }
        QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 4px;
                           color: #aab2bd; }
        QLineEdit, QPlainTextEdit, QTextEdit, QAbstractSpinBox, QComboBox {
            background-color: #171a1f; border: 1px solid #3b424d;
            border-radius: 3px; selection-background-color: #315f94; selection-color: #ffffff;
        }
        QLineEdit:focus, QAbstractSpinBox:focus, QComboBox:focus { border-color: #548ac2; }
        QLineEdit:disabled, QAbstractSpinBox:disabled, QComboBox:disabled {
            color: #858b95; background-color: #1c1f24; border-color: #30353d;
        }
        QAbstractSpinBox { padding: 2px 2px 2px 5px; min-height: 22px; }
        QLineEdit { padding: 2px 5px; min-height: 22px; }
        QAbstractSpinBox QLineEdit, QComboBox QLineEdit {
            padding: 0; min-height: 0; border: 0; background: transparent;
        }
        QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {
            subcontrol-origin: border; width: 16px;
            background-color: #2b3038; border-left: 1px solid #3b424d;
        }
        QAbstractSpinBox::up-button { subcontrol-position: top right; }
        QAbstractSpinBox::down-button { subcontrol-position: bottom right; }
        QAbstractSpinBox::up-arrow { image: url(@ICONS@/arrow_up.png); width: 9px; height: 6px; }
        QAbstractSpinBox::down-arrow { image: url(@ICONS@/arrow_down.png); width: 9px; height: 6px; }
        QComboBox { padding: 2px 6px; min-height: 22px; }
        QComboBox::drop-down { border: 0; width: 18px; }
        QComboBox::down-arrow { image: url(@ICONS@/arrow_down.png); width: 9px; height: 6px; }
        QTreeView::branch:has-children:closed { image: url(@ICONS@/arrow_right.png); }
        QTreeView::branch:has-children:open { image: url(@ICONS@/arrow_down.png); }
        QToolButton::menu-button { border: 0; width: 14px; }
        QToolButton::menu-arrow { image: url(@ICONS@/arrow_down.png); width: 9px; height: 6px; }
        QComboBox QAbstractItemView {
            background-color: #202329; border: 1px solid #3b424d;
            selection-background-color: #315f94;
        }
        QPushButton, QToolButton {
            background-color: #2b3038; border: 1px solid #424a56;
            border-radius: 3px; padding: 4px 7px;
        }
        QToolButton[popupMode="1"] { padding-right: 18px; }
        QPushButton:hover, QToolButton:hover { background-color: #363d47; }
        QPushButton:pressed, QToolButton:pressed { background-color: #252a31; }
        QPushButton:checked, QToolButton:checked {
            background-color: #315f94; border-color: #548ac2;
        }
        QPushButton:disabled, QToolButton:disabled {
            color: #858b95; background-color: #252930; border-color: #343a43;
        }
        QCheckBox::indicator, QCheckBox::indicator:unchecked, QCheckBox::indicator:hover {
            width: 15px; height: 15px; border: 2px solid rgb(28, 198, 251);
            border-radius: 3px; background-color: #171a1f; image: none;
        }
        QCheckBox::indicator:checked { background-color: rgb(28, 198, 251); image: none; }
        QCheckBox::indicator:unchecked:hover { background-color: #263744; }
        QCheckBox::indicator:disabled, QCheckBox::indicator:unchecked:disabled {
            border-color: #3b5866; background-color: #1c1f24; image: none;
        }
        QCheckBox::indicator:checked:disabled { background-color: #3b5866; image: none; }
        QScrollBar:vertical { background: #202329; width: 12px; margin: 0; }
        QScrollBar:horizontal { background: #202329; height: 12px; margin: 0; }
        QScrollBar::handle { background: #454d58; border-radius: 5px; min-height: 20px; }
        QScrollBar::handle:hover { background: #596473; }
        QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
        QToolTip {
            color: #f2f4f7; background-color: #303640; border: 1px solid #596473; padding: 2px;
        }
    """.replace("@ICONS@", QDir.fromNativeSeparators(ICON_DIR)))


def _set_dark_title_bar(window):
    if platform.system() != "Windows":
        return
    try:
        dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
        set_attribute = dwmapi.DwmSetWindowAttribute
        set_attribute.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
        set_attribute.restype = ctypes.c_long
        enabled = ctypes.c_int(1)
        hwnd = ctypes.c_void_p(int(window.winId()))
        for attribute in (20, 19):
            if set_attribute(hwnd, attribute, ctypes.byref(enabled), ctypes.sizeof(enabled)) == 0:
                break
    except (OSError, AttributeError):
        pass


class _DarkTitleBarFilter(QObject):
    """Every window and dialog gets the dark Windows title bar (before it appears)."""

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Show and isinstance(obj, QWidget) and obj.isWindow() \
                and obj.windowType() in (Qt.Window, Qt.Dialog):
            _set_dark_title_bar(obj)
        return False


def draw_icon(name, s=64):
    """Toolbar icons in SimpleCAD's style (dark square, light outline, cyan accent)."""
    pm = QPixmap(s, s)
    pm.fill(QColor(ICON_BG))
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    k = s / 64.0
    p.scale(k, k)
    line = QPen(QColor(ICON_LINE), 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    accent = QPen(QColor(ICON_ACCENT), 5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    if name == "start":
        p.setPen(line); p.setBrush(QColor("#3ddc5a"))
        p.drawPolygon(QPolygonF([QPointF(20, 12), QPointF(52, 32), QPointF(20, 52)]))
    elif name == "stop":
        p.setPen(line); p.setBrush(QColor("#ff4d4d"))
        p.drawRoundedRect(QRectF(15, 15, 34, 34), 4, 4)
    elif name == "fit":
        p.setPen(line)
        p.drawLine(QPointF(10, 14), QPointF(10, 50)); p.drawLine(QPointF(54, 14), QPointF(54, 50))
        p.setPen(accent)
        p.drawLine(QPointF(17, 32), QPointF(47, 32))
        p.drawPolyline(QPolygonF([QPointF(25, 24), QPointF(17, 32), QPointF(25, 40)]))
        p.drawPolyline(QPolygonF([QPointF(39, 24), QPointF(47, 32), QPointF(39, 40)]))
    elif name in ("cursor_t", "cursor_v"):
        if name == "cursor_v":              # the same picture turned: two level lines
            p.translate(0, 64)
            p.rotate(-90)
        p.setPen(QPen(QColor(ICON_ACCENT), 4, Qt.DashLine, Qt.FlatCap))
        p.drawLine(QPointF(19, 9), QPointF(19, 55))
        p.drawLine(QPointF(45, 9), QPointF(45, 55))
        p.setPen(line)
        p.drawLine(QPointF(23, 32), QPointF(41, 32))
        p.drawPolyline(QPolygonF([QPointF(28, 26), QPointF(22, 32), QPointF(28, 38)]))
        p.drawPolyline(QPolygonF([QPointF(36, 26), QPointF(42, 32), QPointF(36, 38)]))
    elif name == "fft":                         # lines of a spectrum
        p.setPen(line)
        p.drawPolyline(QPolygonF([QPointF(10, 10), QPointF(10, 53), QPointF(55, 53)]))
        p.setPen(accent)
        for x, y in ((20, 16), (29, 34), (38, 26), (47, 42)):
            p.drawLine(QPointF(x, 46), QPointF(x, y))
    elif name == "math":                        # f(x), as a sum sign
        p.setPen(line)
        p.drawPolyline(QPolygonF([QPointF(38, 14), QPointF(12, 14), QPointF(25, 32),
                                  QPointF(12, 50), QPointF(38, 50)]))
        p.setPen(accent)
        p.drawLine(QPointF(43, 27), QPointF(55, 41))
        p.drawLine(QPointF(55, 27), QPointF(43, 41))
    elif name == "power":                       # a part that gives off heat
        p.setPen(line)
        p.setBrush(QColor(ICON_FILL))
        p.drawRect(QRectF(14, 38, 36, 14))
        p.setBrush(Qt.NoBrush)
        p.setPen(accent)
        for x in (22, 32, 42):
            p.drawPolyline(QPolygonF([QPointF(x, 32), QPointF(x - 4, 26), QPointF(x + 4, 18),
                                      QPointF(x, 11)]))
    elif name == "net_names":                   # a wire with a name in grey
        p.setPen(accent)
        p.drawLine(QPointF(8, 48), QPointF(56, 48))
        p.setPen(QPen(QColor("#8a93a0"), 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline(QPolygonF([QPointF(16, 36), QPointF(16, 14), QPointF(30, 36),
                                  QPointF(30, 14)]))
        p.drawPolyline(QPolygonF([QPointF(39, 19), QPointF(46, 14), QPointF(46, 36)]))
    elif name == "temperature":                 # a thermometer
        p.setPen(line)
        p.setBrush(QColor(ICON_FILL))
        p.drawRoundedRect(QRectF(23, 8, 14, 38), 7, 7)
        p.drawEllipse(QPointF(30, 47), 10, 10)
        p.setPen(accent)
        p.drawLine(QPointF(30, 26), QPointF(30, 47))
        for y in (14, 22, 30):
            p.drawLine(QPointF(44, y), QPointF(51, y))
    elif name in ("zoom_in", "zoom_out"):
        p.setPen(line); p.setBrush(QColor(ICON_FILL))
        p.drawEllipse(QPointF(27, 27), 16, 16)
        p.drawLine(QPointF(39, 39), QPointF(54, 54))
        p.setPen(accent)
        p.drawLine(QPointF(20, 27), QPointF(34, 27))
        if name == "zoom_in":
            p.drawLine(QPointF(27, 20), QPointF(27, 34))
    elif name == "screenshot":                  # camera
        p.setPen(line); p.setBrush(QColor(ICON_FILL))
        p.drawRoundedRect(QRectF(23, 12, 18, 10), 2, 2)
        p.drawRoundedRect(QRectF(8, 19, 48, 34), 5, 5)
        p.setPen(accent); p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(32, 36), 10, 10)
        p.setPen(Qt.NoPen); p.setBrush(QColor(ICON_ACCENT))
        p.drawEllipse(QPointF(48, 26), 2.5, 2.5)
    p.end()
    return pm


def icon(name):
    """File from icons/ when it exists (SimpleCAD's file icons), else a drawn one."""
    if name not in _ICONS:
        # the icon of the app has a drawing of its own for every size
        path = os.path.join(ICON_DIR, name + (".ico" if name == "app" else ".png"))
        if os.path.exists(path):
            _ICONS[name] = QIcon(path)
        else:
            ic = QIcon()
            for sz in (16, 24, 32, 48, 64, 128):
                ic.addPixmap(draw_icon(name, sz))
            _ICONS[name] = ic
    return _ICONS[name]


def fast_polygon(xs, ys):
    n = len(xs)
    poly = QPolygonF()
    poly.fill(QPointF(), n)
    try:
        ptr = poly.data()
        ptr.setsize(n * 16)
        a = np.frombuffer(ptr, dtype=np.float64).reshape(n, 2)
        a[:, 0] = xs
        a[:, 1] = ys
    except Exception:
        poly = QPolygonF([QPointF(float(x), float(y)) for x, y in zip(xs, ys)])
    return poly


def runs(mask):
    """[(a, b)] index ranges where mask is True."""
    if not len(mask):
        return []
    d = np.diff(np.r_[0, mask.astype(np.int8), 0])
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))


def rainbow(at: int, count: int) -> str:
    """Colours for the values of a sweep."""
    share = at / max(1, count - 1)
    return QColor.fromHsvF((1 - share) * 0.58, 0.72, 1.0).name()
