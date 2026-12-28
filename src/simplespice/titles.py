"""The title of the drawing and of the plot, with buttons to minimize and maximize them."""

from __future__ import annotations

from PyQt5.QtCore import QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import QBoxLayout, QLabel, QSizePolicy, QToolButton, QWidget

THICK = 26                      # of the bar

# {button: (tooltip, tooltip while it is the way back)}
BUTTONS = {"minimize": ("Minimize", "Restore"), "maximize": ("Maximize", "Restore"),
           "float": ("Own window", "Back beside the drawing"), "close": ("Close", "Close")}


def _icon(name: str) -> QIcon:
    pixmap = QPixmap(32, 32)
    pixmap.fill(Qt.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#d5dae1"), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.MiterJoin))
    if name == "minimize":
        p.drawLine(QPointF(7, 24), QPointF(25, 24))
    elif name == "maximize":
        p.drawRect(QRectF(7, 7, 18, 18))
    elif name == "restore":
        p.drawRect(QRectF(6, 12, 14, 14))
        p.drawPolyline(QPointF(12, 12), QPointF(12, 6), QPointF(26, 6), QPointF(26, 20),
                       QPointF(20, 20))
    elif name == "float":
        p.drawPolyline(QPointF(14, 7), QPointF(7, 7), QPointF(7, 25), QPointF(25, 25),
                       QPointF(25, 18))
        p.drawPolyline(QPointF(18, 7), QPointF(25, 7), QPointF(25, 14))
        p.drawLine(QPointF(25, 7), QPointF(14, 18))
    else:
        p.drawLine(QPointF(8, 8), QPointF(24, 24))
        p.drawLine(QPointF(24, 8), QPointF(8, 24))
    p.end()
    return QIcon(pixmap)


class TitleBar(QWidget):
    """Mouse events that hit no button go on to the parent: a dock is dragged with them."""

    pressed = pyqtSignal(str)           # one of BUTTONS
    double_clicked = pyqtSignal()

    def __init__(self, title: str, buttons: tuple[str, ...]) -> None:
        super().__init__()
        self.setObjectName("title")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setStyleSheet("#title { background-color: #292e36; border-bottom: 1px solid #3b424d; }")
        self.label = QLabel(title)
        self.label.setStyleSheet("background: transparent;")
        self.narrow = False
        self.row = QBoxLayout(QBoxLayout.LeftToRight, self)
        self.row.setContentsMargins(8, 2, 4, 2)
        self.row.setSpacing(2)
        self.row.addWidget(self.label)
        self.row.addStretch(1)
        self.buttons: dict[str, QToolButton] = {}
        for name in buttons:
            button = QToolButton()
            button.setAutoRaise(True)
            button.setFixedSize(QSize(22, 22))
            button.setIconSize(QSize(14, 14))
            button.setFocusPolicy(Qt.NoFocus)
            button.setStyleSheet("QToolButton { padding: 0; border: 0; background: transparent; }"
                                 "QToolButton:hover { background: #3b4656; border-radius: 3px; }")
            button.clicked.connect(lambda _c=False, n=name: self.pressed.emit(n))
            self.row.addWidget(button)
            self.buttons[name] = button
        self.show_state(None)

    def show_state(self, active: str | None, narrow: bool = False) -> None:
        """active: "minimize" or "maximize" if that is how it is now. narrow: on its side."""
        for name, button in self.buttons.items():
            back = name == active
            button.setIcon(_icon("restore" if back else name))
            button.setToolTip(BUTTONS[name][back])
        self.narrow = narrow
        self.label.setVisible(not narrow)           # see paintEvent
        self.setToolTip(self.label.text() if narrow else "")
        self.row.setDirection(QBoxLayout.BottomToTop if narrow else QBoxLayout.LeftToRight)
        self.row.setContentsMargins(*(2, 4, 2, 4) if narrow else (8, 2, 4, 2))
        if narrow:
            self.setFixedWidth(THICK)
            self.setMinimumHeight(0)
            self.setMaximumHeight(16777215)
            self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        else:
            self.setMinimumWidth(0)
            self.setMaximumWidth(16777215)
            self.setFixedHeight(THICK)
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self.narrow:                             # the name on its side, below the buttons
            p = QPainter(self)
            p.setPen(self.palette().windowText().color())
            p.translate(0, max(b.geometry().bottom() for b in self.buttons.values()) + 10)
            p.rotate(90)
            p.drawText(QRectF(0, -self.width(), 200, self.width()),
                       Qt.AlignLeft | Qt.AlignVCenter, self.label.text())

    def mouseDoubleClickEvent(self, event) -> None:
        self.double_clicked.emit()
        event.accept()
