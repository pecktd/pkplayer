"""Timeline: frame ruler, in/out range, cached-frame bar, scrubbable playhead."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

_STEPS = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000, 10000]


class Timeline(QWidget):
    scrubbed = Signal(int)

    MARGIN = 14

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.NoFocus)
        self.setMinimumHeight(48)
        self.setMaximumHeight(48)
        self.first, self.last = 1, 100
        self.in_, self.out = 1, 100
        self.frame = 1
        self._cached = []
        self._dragging = False

    def set_range(self, first, last):
        self.first, self.last = first, max(first, last)
        self.update()

    def set_inout(self, i, o):
        self.in_, self.out = i, o
        self.update()

    def set_frame(self, f):
        self.frame = f
        self.update()

    def set_cached(self, frames):
        self._cached = sorted(frames)
        self.update()

    # ------------------------------------------------------------ geometry
    def _cell(self):
        n = self.last - self.first + 1
        return (self.width() - 2 * self.MARGIN) / n

    def _x(self, f):
        return self.MARGIN + (f - self.first) * self._cell()

    def _frame_at(self, x):
        f = self.first + int((x - self.MARGIN) // self._cell())
        return max(self.first, min(self.last, f))

    # --------------------------------------------------------------- paint
    def paintEvent(self, _):
        p = QPainter(self)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(38, 38, 38))
        cell = self._cell()
        top, bot = 20, h - 6
        x0, x1 = self._x(self.first), self._x(self.last + 1)

        # track, play range, outside-range dimming
        p.fillRect(QRectF(x0, top, x1 - x0, bot - top), QColor(52, 52, 52))
        ri, ro = self._x(self.in_), self._x(self.out + 1)
        p.fillRect(QRectF(ri, top, ro - ri, bot - top), QColor(78, 78, 84))

        # cached frames (contiguous runs)
        if self._cached:
            p.setPen(Qt.NoPen)
            run_s = prev = self._cached[0]
            for f in self._cached[1:] + [None]:
                if f is not None and f == prev + 1:
                    prev = f
                    continue
                a, b = self._x(run_s), self._x(prev + 1)
                p.fillRect(QRectF(a, bot - 4, max(1.0, b - a), 4), QColor(70, 170, 90))
                if f is not None:
                    run_s = prev = f

        # ticks + labels
        step = next((s for s in _STEPS if s * cell >= 48), _STEPS[-1])
        p.setPen(QColor(120, 120, 120))
        fm = p.fontMetrics()
        start = ((self.first + step - 1) // step) * step
        for f in range(start, self.last + 1, step):
            x = self._x(f) + cell / 2
            p.drawLine(int(x), top - 4, int(x), top)
            label = str(f)
            p.drawText(int(x - fm.horizontalAdvance(label) / 2), 13, label)
        if cell >= 4:  # per-frame minor ticks when zoomed in enough
            p.setPen(QColor(70, 70, 70))
            for f in range(self.first, self.last + 1):
                x = int(self._x(f) + cell / 2)
                p.drawLine(x, top, x, top + 3)

        # in / out brackets
        pen = QPen(QColor(230, 190, 70), 2)
        p.setPen(pen)
        if self.in_ != self.first or self.out != self.last:
            p.drawLine(int(ri), top, int(ri), bot)
            p.drawLine(int(ri), top, int(ri) + 5, top)
            p.drawLine(int(ri), bot, int(ri) + 5, bot)
            p.drawLine(int(ro), top, int(ro), bot)
            p.drawLine(int(ro), top, int(ro) - 5, top)
            p.drawLine(int(ro), bot, int(ro) - 5, bot)

        # playhead
        px = self._x(self.frame)
        pw = max(2.0, cell)
        p.fillRect(QRectF(px, top, pw, bot - top), QColor(235, 90, 60, 170))
        label = str(self.frame)
        tw = fm.horizontalAdvance(label) + 10
        lx = max(0, min(w - tw, px + pw / 2 - tw / 2))
        p.fillRect(QRectF(lx, 0, tw, 17), QColor(235, 90, 60))
        p.setPen(QColor(255, 255, 255))
        p.drawText(QRectF(lx, 0, tw, 17), Qt.AlignCenter, label)
        p.end()

    # --------------------------------------------------------------- mouse
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._dragging = True
            self.scrubbed.emit(self._frame_at(e.position().x()))

    def mouseMoveEvent(self, e):
        if self._dragging:
            f = self._frame_at(e.position().x())
            if f != self.frame:
                self.scrubbed.emit(f)

    def mouseReleaseEvent(self, e):
        self._dragging = False

    def wheelEvent(self, e):
        d = e.angleDelta().y()
        if d:
            self.scrubbed.emit(max(self.first, min(self.last, self.frame + (1 if d > 0 else -1))))
