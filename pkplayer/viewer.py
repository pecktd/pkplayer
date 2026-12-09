"""Image viewport: fit/zoom/pan, drag-to-jog, drag & drop."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtWidgets import QWidget

JOG_PIXELS_PER_FRAME = 6


class Viewer(QWidget):
    jogged = Signal(int)  # relative frame steps from mouse drag
    files_dropped = Signal(list)
    double_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAcceptDrops(True)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setMinimumSize(320, 180)
        self._arr = None
        self._qimg = None
        self.message = "Drop a movie or image sequence here  (Ctrl+O to open)"
        self.fit = True
        self.zoom = 1.0
        self.pan = QPointF(0, 0)
        self._mode = None
        self._last = QPointF()
        self._jog_accum = 0.0

    # ----------------------------------------------------------------- image
    def set_image(self, arr, message=""):
        self._arr = arr  # keep the buffer alive for the QImage
        if arr is not None:
            h, w = arr.shape[:2]
            self._qimg = QImage(arr.data, w, h, arr.strides[0], QImage.Format_RGB888)
        else:
            self._qimg = None
        self.message = message
        self.update()

    def fit_view(self):
        self.fit = True
        self.pan = QPointF(0, 0)
        self.update()

    def actual_size(self):
        self.fit = False
        self.zoom = 1.0
        self.pan = QPointF(0, 0)
        self.update()

    def scale(self):
        if self._qimg is None:
            return 1.0
        if self.fit:
            return min(self.width() / self._qimg.width(), self.height() / self._qimg.height())
        return self.zoom

    def _image_rect(self):
        s = self.scale()
        w, h = self._qimg.width() * s, self._qimg.height() * s
        cx = self.width() / 2 + self.pan.x()
        cy = self.height() / 2 + self.pan.y()
        return QRectF(cx - w / 2, cy - h / 2, w, h)

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(28, 28, 28))
        if self._qimg is not None:
            s = self.scale()
            p.setRenderHint(QPainter.SmoothPixmapTransform, s < 1.0)
            p.drawImage(self._image_rect(), self._qimg)
            if not self.fit and abs(s - 1.0) > 1e-3:
                p.setPen(QColor(200, 200, 200))
                p.drawText(10, 20, f"{s * 100:.0f}%")
        if self.message:
            p.setPen(
                QColor(220, 90, 70) if self.message.startswith("Missing") else QColor(150, 150, 150)
            )
            f = QFont(self.font())
            f.setPointSize(13)
            p.setFont(f)
            p.drawText(self.rect(), Qt.AlignCenter, self.message)
        p.end()

    # ----------------------------------------------------------------- mouse
    def mousePressEvent(self, e):
        self._last = e.position()
        if e.button() == Qt.MiddleButton or (
            e.button() == Qt.LeftButton and e.modifiers() & Qt.AltModifier
        ):
            self._mode = "pan"
        elif e.button() == Qt.LeftButton:
            self._mode = "jog"
            self._jog_accum = 0.0
        e.accept()

    def mouseMoveEvent(self, e):
        pos = e.position()
        d = pos - self._last
        self._last = pos
        if self._mode == "pan" and self._qimg is not None:
            if self.fit:
                self.zoom = self.scale()
                self.fit = False
            self.pan += d
            self.update()
        elif self._mode == "jog":
            self._jog_accum += d.x()
            steps = int(self._jog_accum / JOG_PIXELS_PER_FRAME)
            if steps:
                self._jog_accum -= steps * JOG_PIXELS_PER_FRAME
                self.jogged.emit(steps)

    def mouseReleaseEvent(self, e):
        self._mode = None

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.double_clicked.emit()

    def wheelEvent(self, e):
        if self._qimg is None:
            return
        notches = e.angleDelta().y() / 120.0
        if not notches:
            return
        old = self.scale()
        new = max(0.02, min(64.0, old * (1.25**notches)))
        rect = self._image_rect()
        pos = e.position()
        ip = (pos - rect.topLeft()) / old  # image point under cursor
        top_left = pos - ip * new
        center = top_left + QPointF(self._qimg.width() * new / 2, self._qimg.height() * new / 2)
        self.pan = center - QPointF(self.width() / 2, self.height() / 2)
        self.zoom = new
        self.fit = False
        self.update()

    # ------------------------------------------------------------ drag/drop
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.files_dropped.emit(paths)
