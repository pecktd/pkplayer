"""App icon: a play triangle on a film frame, drawn with QPainter (no image files needed)."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QPolygonF


def _render(size):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    s = size / 64.0
    # Film frame
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(28, 28, 30))
    p.drawRoundedRect(QRectF(2 * s, 8 * s, 60 * s, 48 * s), 6 * s, 6 * s)
    # Sprocket holes
    p.setBrush(QColor(200, 200, 200))
    for i in range(6):
        x = (7 + i * 9.4) * s
        p.drawRect(QRectF(x, 11 * s, 4.5 * s, 4 * s))
        p.drawRect(QRectF(x, 49 * s, 4.5 * s, 4 * s))
    # Picture area
    p.setBrush(QColor(235, 90, 60))
    p.drawRect(QRectF(6 * s, 18 * s, 52 * s, 28 * s))
    # Play triangle
    p.setBrush(QColor(255, 255, 255))
    p.drawPolygon(
        QPolygonF([QPointF(26 * s, 22 * s), QPointF(42 * s, 32 * s), QPointF(26 * s, 42 * s)])
    )
    p.end()
    return pm


def app_icon():
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(_render(size))
    return icon
