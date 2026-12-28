"""Draws the icon of the app: a sine that becomes a digital signal.

    python tools/make_icon.py

Writes app.ico (Windows, all sizes) and app.png (Linux) into src/simplespice/icons.
"""

import math
import os
import struct
from pathlib import Path

from PyQt5.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt
from PyQt5.QtGui import (
    QBrush,
    QColor,
    QGuiApplication,
    QImage,
    QLinearGradient,
    QPainter,
    QPen,
    QPolygonF,
)

ICONS = Path(__file__).resolve().parents[1] / "src" / "simplespice" / "icons"
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def draw(size: int) -> QImage:
    image = QImage(size, size, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 64, size / 64)
    small = size < 40
    edge = 64 / size                            # one pixel

    ground = QLinearGradient(0, 0, 0, 64)
    ground.setColorAt(0, QColor("#1f2b3a"))
    ground.setColorAt(1, QColor("#0b0f15"))
    border = 1.5 if not small else edge
    p.setPen(QPen(QColor("#4b6078"), border))
    p.setBrush(QBrush(ground))
    p.drawRoundedRect(QRectF(border / 2, border / 2, 64 - border, 64 - border), 12, 12)
    if not small:
        p.setPen(QPen(QColor(255, 255, 255, 26), 0.8))
        for i in range(1, 6):
            p.drawLine(QPointF(i * 64 / 6, 4), QPointF(i * 64 / 6, 60))
            p.drawLine(QPointF(4, i * 64 / 6), QPointF(60, i * 64 / 6))

    left, middle, right, height = (6, 32, 58, 15) if not small else (5, 32, 59, 17)
    wave = [QPointF(left + (middle - left) * i / 40, 32 - height * math.sin(math.tau * i / 40))
            for i in range(41)]
    half = (right - middle) / 2
    pulse = [QPointF(middle, 32), QPointF(middle, 32 - height), QPointF(middle + half, 32 - height),
             QPointF(middle + half, 32 + height), QPointF(right, 32 + height), QPointF(right, 32)]
    color = QLinearGradient(left, 0, right, 0)
    color.setColorAt(0.35, QColor("#3ddc62"))
    color.setColorAt(0.6, QColor("#1fc4ff"))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QBrush(color), 4.6 if not small else max(6.5, 1.9 * edge), Qt.SolidLine,
                  Qt.RoundCap, Qt.RoundJoin))
    p.drawPolyline(QPolygonF(wave + pulse))
    p.end()
    return image


def png(image: QImage) -> bytes:
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data())


def ico(images: list[QImage]) -> bytes:
    """An icon file with a PNG for every size, which Windows reads since Vista."""
    data = [png(image) for image in images]
    head, at = struct.pack("<HHH", 0, 1, len(images)), 6 + 16 * len(images)
    for image, content in zip(images, data):
        side = image.width() % 256              # 0 means 256
        head += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(content), at)
        at += len(content)
    return head + b"".join(data)


def main() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QGuiApplication([])
    (ICONS / "app.ico").write_bytes(ico([draw(size) for size in SIZES]))
    (ICONS / "app.png").write_bytes(png(draw(256)))
    del app


if __name__ == "__main__":
    main()
