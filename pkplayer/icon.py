"""App icon: a play button on a film frame, drawn with QPainter (no image files needed).

Styled to match the pk tool family (the PK cap of pkcap): thick near-black outline and soft
top-to-bottom gradients, drawn in a 64-unit box and scaled to each icon size.
"""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)

INK = QColor("#0A0D18")  # outline colour shared by the pk icons
OUTLINE = 3.6  # outline width in the 64-unit box


def _grad(y0, y1, c0, c1):
    g = QLinearGradient(0, y0, 0, y1)
    g.setColorAt(0, QColor(c0))
    g.setColorAt(1, QColor(c1))
    return g


def _pen(width):
    return QPen(INK, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)


def _paint(p):
    # film frame with sprocket columns on the left and right
    top, bot = 10, 54
    p.setPen(_pen(OUTLINE))
    p.setBrush(_grad(top, bot, "#2C303B", "#14161D"))
    p.drawRoundedRect(QRectF(3, top, 58, bot - top), 6, 6)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#D9DBE1"))
    step = (bot - top - 8) / 4
    for k in range(4):
        y = top + 4 + k * step + (step - 5) / 2
        p.drawRoundedRect(QRectF(6.2, y, 5, 5), 1.2, 1.2)
        p.drawRoundedRect(QRectF(52.8, y, 5, 5), 1.2, 1.2)
    # picture area
    p.setPen(_pen(2.4))
    p.setBrush(_grad(16, 48, "#FF7A45", "#E2391C"))
    p.drawRoundedRect(QRectF(13, 16, 38, 32), 3, 3)
    # play triangle
    path = QPainterPath()
    path.addPolygon(QPolygonF([QPointF(26, 23), QPointF(26, 41), QPointF(41, 32)]))
    path.closeSubpath()
    p.setPen(_pen(2.2))
    p.setBrush(QColor("white"))
    p.drawPath(path)


def _render(size):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 64.0, size / 64.0)
    _paint(p)
    p.end()
    return pm


def app_icon():
    icon = QIcon()
    for size in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        icon.addPixmap(_render(size))
    return icon
