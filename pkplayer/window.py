"""Main window: playback engine, play range, transport controls, shortcuts."""

from __future__ import annotations

import ctypes
import os
import time
from collections import deque

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QKeySequence, QPixmap, QTransform
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QSpinBox,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .icon import app_icon
from .media import IMAGE_EXTS, MOVIE_EXTS, Cacher, FrameCache, open_media
from .timeline import Timeline
from .viewer import Viewer

GB = 1024**3
FPS_PRESETS = ["12", "23.976", "24", "25", "29.97", "30", "48", "50", "59.94", "60"]
LOOP_MODES = [("Loop", "loop"), ("Ping-Pong", "pingpong"), ("Play Once", "once")]

SHORTCUT_HELP = """
<table cellspacing=4>
<tr><td><b>Space</b></td><td>Play / pause</td></tr>
<tr><td><b>L / J / K</b></td><td>Play forward / play backward / stop</td></tr>
<tr><td><b>Right / Left</b></td><td>Step 1 frame (hold to jog)</td></tr>
<tr><td><b>Shift+Right / Left</b></td><td>Step 10 frames</td></tr>
<tr><td><b>Drag in viewer</b></td><td>Jog frames back and forth</td></tr>
<tr><td><b>Click/drag timeline</b></td><td>Scrub &nbsp;(mouse wheel = step)</td></tr>
<tr><td><b>[ &nbsp;/ &nbsp;]</b></td><td>Set in / out at current frame</td></tr>
<tr><td><b>\\</b></td><td>Clear play range</td></tr>
<tr><td><b>Home / End</b></td><td>Go to in / out</td></tr>
<tr><td><b>Ctrl+Home / End</b></td><td>Go to first / last frame</td></tr>
<tr><td><b>Wheel in viewer</b></td><td>Zoom &nbsp;(middle-drag or Alt+drag = pan)</td></tr>
<tr><td><b>F / 1</b></td><td>Fit to window / 100%</td></tr>
<tr><td><b>F11, ` or double-click</b></td><td>Fullscreen (Esc exits)</td></tr>
<tr><td><b>Ctrl+O</b></td><td>Open (or drag &amp; drop)</td></tr>
</table>
"""


def _total_ram():
    class MEMSTAT(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    try:
        st = MEMSTAT()
        st.dwLength = ctypes.sizeof(MEMSTAT)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
        return st.ullTotalPhys
    except Exception:
        return 8 * GB


class PlayerWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PK Player")
        self.setWindowIcon(app_icon())
        self.resize(1280, 820)
        self.settings = QSettings("pk", "pkplayer")

        default_gb = max(1, min(16, int(_total_ram() * 0.4 / GB)))
        self.cache = FrameCache(int(self.settings.value("cache_gb", default_gb)) * GB)
        self.source = None
        self.reader = None
        self.cacher = None
        self.frame = 1
        self.in_ = self.out = 1
        self.fps = 24.0
        self.direction = 0
        self.last_direction = 1
        self.loop_mode = "loop"
        self._next_t = 0.0
        self._tick_times = deque(maxlen=24)
        self._target_key = None
        self._cache_version = -1

        self._build_ui()
        self._build_actions()

        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._tick)

        self.cache_timer = QTimer(self)
        self.cache_timer.timeout.connect(self._refresh_cache_ui)
        self.cache_timer.start(250)

    # ================================================================== UI
    def _build_ui(self):
        self.viewer = Viewer()
        self.viewer.jogged.connect(self.jog)
        self.viewer.files_dropped.connect(lambda paths: self.open_path(paths[0]))
        self.viewer.double_clicked.connect(self.toggle_fullscreen)

        self.timeline = Timeline()
        self.timeline.scrubbed.connect(self._scrub)

        st = self.style()

        def btn(icon, tip, slot, text=None):
            b = QToolButton()
            if text:
                b.setText(text)
            else:
                b.setIcon(icon)
            b.setToolTip(tip)
            b.setFocusPolicy(Qt.NoFocus)
            b.setAutoRaise(True)
            b.clicked.connect(slot)
            return b

        play_pm = st.standardIcon(QStyle.SP_MediaPlay).pixmap(32, 32)
        self._icon_play = st.standardIcon(QStyle.SP_MediaPlay)
        self._icon_pause = st.standardIcon(QStyle.SP_MediaPause)
        self._icon_play_back = QPixmap(play_pm.transformed(QTransform().scale(-1, 1)))

        self.b_start = btn(
            st.standardIcon(QStyle.SP_MediaSkipBackward), "Go to in (Home)", self.go_in
        )
        self.b_stepb = btn(
            st.standardIcon(QStyle.SP_MediaSeekBackward), "Step back (Left)", lambda: self.step(-1)
        )
        self.b_back = btn(
            self._icon_play_back,
            "Play backward (J)",
            lambda: self.stop() if self.direction < 0 else self.play(-1),
        )
        self.b_play = btn(
            self._icon_play,
            "Play forward / pause (Space)",
            lambda: self.stop() if self.direction > 0 else self.play(1),
        )
        self.b_stepf = btn(
            st.standardIcon(QStyle.SP_MediaSeekForward),
            "Step forward (Right)",
            lambda: self.step(1),
        )
        self.b_end = btn(
            st.standardIcon(QStyle.SP_MediaSkipForward), "Go to out (End)", self.go_out
        )

        self.sp_frame = self._spin("Current frame")
        self.sp_frame.editingFinished.connect(lambda: self._spin_done(self.sp_frame, self._scrub))
        self.sp_in = self._spin("In frame")
        self.sp_in.editingFinished.connect(
            lambda: self._spin_done(self.sp_in, lambda v: self.set_range(v, max(v, self.out)))
        )
        self.sp_out = self._spin("Out frame")
        self.sp_out.editingFinished.connect(
            lambda: self._spin_done(self.sp_out, lambda v: self.set_range(min(v, self.in_), v))
        )

        self.b_set_in = btn(None, "Set in at current frame ([)", self.set_in, "[")
        self.b_set_out = btn(None, "Set out at current frame (])", self.set_out, "]")
        self.b_clear = btn(None, "Clear play range (\\)", self.clear_range, "Clear")

        self.cb_fps = QComboBox()
        self.cb_fps.setEditable(True)
        self.cb_fps.addItems(FPS_PRESETS)
        self.cb_fps.setCurrentText("24")
        self.cb_fps.setFixedWidth(72)
        self.cb_fps.setToolTip("Playback fps")
        self.cb_fps.currentTextChanged.connect(self._fps_changed)

        self.cb_loop = QComboBox()
        for label, _ in LOOP_MODES:
            self.cb_loop.addItem(label)
        self.cb_loop.setFocusPolicy(Qt.NoFocus)
        self.cb_loop.currentIndexChanged.connect(lambda i: self.set_loop_mode(LOOP_MODES[i][1]))

        self.lbl_actual = QLabel("")
        self.lbl_actual.setMinimumWidth(80)
        self.lbl_actual.setStyleSheet("color:#8c8;")

        row = QHBoxLayout()
        row.setContentsMargins(6, 2, 6, 4)
        row.setSpacing(4)
        for w in (self.b_start, self.b_stepb, self.b_back, self.b_play, self.b_stepf, self.b_end):
            row.addWidget(w)
        row.addSpacing(10)
        row.addWidget(QLabel("Frame"))
        row.addWidget(self.sp_frame)
        row.addStretch(1)
        row.addWidget(QLabel("In"))
        row.addWidget(self.sp_in)
        row.addWidget(self.b_set_in)
        row.addWidget(QLabel("Out"))
        row.addWidget(self.sp_out)
        row.addWidget(self.b_set_out)
        row.addWidget(self.b_clear)
        row.addStretch(1)
        row.addWidget(self.cb_loop)
        row.addWidget(QLabel("fps"))
        row.addWidget(self.cb_fps)
        row.addWidget(self.lbl_actual)
        self.controls = QWidget()
        self.controls.setLayout(row)

        lay = QVBoxLayout()
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.viewer, 1)
        lay.addWidget(self.timeline)
        lay.addWidget(self.controls)
        central = QWidget()
        central.setLayout(lay)
        self.setCentralWidget(central)

        self.lbl_info = QLabel("")
        self.lbl_cache = QLabel("")
        self.statusBar().addWidget(self.lbl_info, 1)
        self.statusBar().addPermanentWidget(self.lbl_cache)
        self.setAcceptDrops(True)
        self.viewer.setFocus()

    def _spin(self, tip):
        s = QSpinBox()
        s.setRange(0, 0)
        s.setKeyboardTracking(False)
        s.setButtonSymbols(QSpinBox.NoButtons)
        s.setFixedWidth(64)
        s.setAlignment(Qt.AlignCenter)
        s.setToolTip(tip)
        s.setFocusPolicy(Qt.ClickFocus)
        return s

    def _spin_done(self, spin, fn):
        if self.source:
            fn(spin.value())
        self.viewer.setFocus()

    def _build_actions(self):
        mb = self.menuBar()

        def act(menu, text, keys, slot, checkable=False):
            a = QAction(text, self)
            if keys:
                a.setShortcuts(
                    [QKeySequence(k) for k in (keys if isinstance(keys, list) else [keys])]
                )
            a.setCheckable(checkable)
            a.triggered.connect(slot)
            menu.addAction(a)
            self.addAction(a)  # keep shortcuts alive when the menubar is hidden
            return a

        m = mb.addMenu("&File")
        act(m, "&Open...", "Ctrl+O", self.open_dialog)
        m.addSeparator()
        act(m, "E&xit", "Ctrl+Q", self.close)

        m = mb.addMenu("&Playback")
        act(m, "Play / Pause", "Space", self.toggle_play)
        act(m, "Play Forward", "L", lambda: self.play(1))
        act(m, "Play Backward", "J", lambda: self.play(-1))
        act(m, "Stop", "K", self.stop)
        m.addSeparator()
        act(m, "Step Forward", ["Right", "."], lambda: self.step(1))
        act(m, "Step Backward", ["Left", ","], lambda: self.step(-1))
        act(m, "Step Forward 10", "Shift+Right", lambda: self.step(10))
        act(m, "Step Backward 10", "Shift+Left", lambda: self.step(-10))
        m.addSeparator()
        act(m, "Go to In", ["Home", "Up"], self.go_in)
        act(m, "Go to Out", ["End", "Down"], self.go_out)
        act(
            m,
            "Go to First Frame",
            "Ctrl+Home",
            lambda: self._scrub(self.source.first if self.source else 1),
        )
        act(
            m,
            "Go to Last Frame",
            "Ctrl+End",
            lambda: self._scrub(self.source.last if self.source else 1),
        )
        m.addSeparator()
        act(m, "Set In", ["[", "I"], self.set_in)
        act(m, "Set Out", ["]", "O"], self.set_out)
        act(m, "Clear Range", "\\", self.clear_range)
        m.addSeparator()
        lm = m.addMenu("Loop Mode")
        grp = QActionGroup(self)
        self._loop_actions = {}
        for label, mode in LOOP_MODES:
            a = act(lm, label, None, lambda _=False, md=mode: self.set_loop_mode(md), True)
            grp.addAction(a)
            self._loop_actions[mode] = a
        self._loop_actions["loop"].setChecked(True)

        m = mb.addMenu("&View")
        act(m, "Fit to Window", "F", self.viewer.fit_view)
        act(m, "Actual Size (100%)", "1", self.viewer.actual_size)
        m.addSeparator()
        act(m, "Fullscreen", ["F11", "`"], self.toggle_fullscreen)
        act(m, "Exit Fullscreen", "Esc", self.exit_fullscreen)

        m = mb.addMenu("&Cache")
        grp = QActionGroup(self)
        cur_gb = self.cache.budget // GB
        for gb in (1, 2, 4, 8, 16, 32):
            a = act(m, f"{gb} GB", None, lambda _=False, g=gb: self.set_cache_gb(g), True)
            grp.addAction(a)
            a.setChecked(gb == cur_gb)
        m.addSeparator()
        act(m, "Clear Cache", None, self.clear_cache)

        m = mb.addMenu("&Help")
        act(m, "Shortcuts", "F1", lambda: QMessageBox.information(self, "Shortcuts", SHORTCUT_HELP))
        act(m, "About PK Player", None, self.show_about)

    def show_about(self):
        QMessageBox.about(
            self,
            "About PK Player",
            f"<b>PK Player</b> {__version__}<br>"
            "Lightweight frame-accurate player for movies and image sequences.<br><br>"
            '<a href="https://github.com/pecktd/pkplayer">github.com/pecktd/pkplayer</a><br>'
            "MIT License. Bundles Qt / PySide6 (LGPL v3), OpenCV (Apache 2.0, with FFmpeg under the LGPL), "
            "NumPy (BSD) and Python (PSF); see THIRD_PARTY_NOTICES.txt.",
        )

    # ============================================================ loading
    def open_dialog(self):
        exts = " ".join(f"*{e}" for e in sorted(MOVIE_EXTS | IMAGE_EXTS))
        start = self.settings.value("last_dir", "")
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open movie or image sequence (pick any frame)",
            start,
            f"Media ({exts});;All files (*)",
        )
        if path:
            self.open_path(path)

    def open_path(self, path):
        path = os.path.normpath(path)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        QApplication.processEvents()
        try:
            src = open_media(path)
        except Exception as e:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "PK Player", str(e))
            return
        QApplication.restoreOverrideCursor()

        self.stop()
        self._shutdown_media()
        self.settings.setValue("last_dir", os.path.dirname(path))

        self.source = src
        self.reader = src.open_reader()
        self.cache.clear()
        self.cacher = Cacher(src, self.cache)
        self.cacher.start()
        self._target_key = None

        self.in_, self.out = src.first, src.last
        for s in (self.sp_frame, self.sp_in, self.sp_out):
            s.setRange(src.first, src.last)
        self.sp_in.setValue(self.in_)
        self.sp_out.setValue(self.out)
        self.timeline.set_range(src.first, src.last)
        self.timeline.set_inout(self.in_, self.out)
        self.timeline.set_cached([])
        self.cb_fps.setCurrentText(f"{src.fps:.3f}".rstrip("0").rstrip("."))
        self.fps = src.fps

        self.setWindowTitle(f"PK Player - {src.name}")
        info = (
            f"{src.name}    {src.width}x{src.height}    "
            f"frames {src.first}-{src.last} ({src.last - src.first + 1})    {src.fps:g} fps"
        )
        if getattr(src, "missing", 0):
            info += f"    {src.missing} missing"
        self.lbl_info.setText(info)
        self.lbl_info.setToolTip(src.path)

        self.viewer.fit_view()
        self.show_frame(src.first)
        self.viewer.setFocus()

    def _shutdown_media(self):
        if self.cacher:
            self.cacher.stop()
            self.cacher.join(2.0)
            self.cacher = None
        if self.reader:
            self.reader.close()
            self.reader = None

    def closeEvent(self, e):
        self.stop()
        self._shutdown_media()
        super().closeEvent(e)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        urls = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if urls:
            self.open_path(urls[0])

    # ============================================================ display
    def show_frame(self, f):
        if not self.source:
            return
        f = max(self.source.first, min(self.source.last, f))
        img = self.cache.get(f)
        if img is None:
            img = self.reader.read(f)
            if img is not None:
                self.cache.put(f, img)
        self.frame = f
        self.viewer.set_image(img, "" if img is not None else f"Missing frame {f}")
        self.timeline.set_frame(f)
        self.sp_frame.blockSignals(True)
        self.sp_frame.setValue(f)
        self.sp_frame.blockSignals(False)
        self._update_cache_targets()

    def _update_cache_targets(self):
        if not self.cacher or not self.source:
            return
        frame_bytes = self.source.width * self.source.height * 3
        cap = max(1, self.cache.budget // max(1, frame_bytes))
        n = self.out - self.in_ + 1
        if n <= cap:
            key = (self.in_, self.out, cap)
            if key == self._target_key:
                return  # whole range already targeted; nothing to reshuffle
            self._target_key = key
        else:
            self._target_key = None
        start = self.frame if self.in_ <= self.frame <= self.out else self.in_
        d = -1 if self.direction < 0 else 1
        lo = self.in_
        self.cacher.set_targets([lo + ((start - lo + d * k) % n) for k in range(min(n, cap))])

    def _refresh_cache_ui(self):
        if self.cache.version == self._cache_version:
            return
        self._cache_version = self.cache.version
        frames = self.cache.frames()
        self.timeline.set_cached(frames)
        self.lbl_cache.setText(
            f"cache {len(frames)} frames  {self.cache.used_bytes() / GB:.2f}/{self.cache.budget / GB:.0f} GB"
        )

    # =========================================================== playback
    def play(self, direction):
        if not self.source:
            return
        if self.direction == direction:
            return
        self.direction = direction
        self.last_direction = direction
        if not (self.in_ <= self.frame <= self.out):
            self.show_frame(self.in_ if direction > 0 else self.out)
        elif self.loop_mode == "once" and self.frame == (self.out if direction > 0 else self.in_):
            self.show_frame(self.in_ if direction > 0 else self.out)
        self._target_key = None
        self._update_cache_targets()
        self._tick_times.clear()
        self._next_t = time.perf_counter() + 1.0 / self.fps
        self.timer.start(int(1000 / self.fps))
        self._update_play_icon()

    def stop(self):
        if self.direction == 0:
            return
        self.direction = 0
        self.timer.stop()
        self.lbl_actual.setText("")
        self._update_play_icon()

    def toggle_play(self):
        if self.direction:
            self.stop()
        else:
            self.play(self.last_direction)

    def _update_play_icon(self):
        self.b_play.setIcon(self._icon_pause if self.direction > 0 else self._icon_play)
        self.b_back.setIcon(self._icon_pause if self.direction < 0 else self._icon_play_back)

    def _next_frame(self):
        f = self.frame + self.direction
        if self.in_ <= f <= self.out:
            return f
        if self.loop_mode == "loop":
            return self.in_ if self.direction > 0 else self.out
        if self.loop_mode == "pingpong":
            self.direction = -self.direction
            self.last_direction = self.direction
            self._update_play_icon()
            return max(self.in_, min(self.out, self.frame + self.direction))
        return None

    def _tick(self):
        if not self.direction:
            return
        f = self._next_frame()
        if f is None:
            self.stop()
            return
        self.show_frame(f)

        now = time.perf_counter()
        self._tick_times.append(now)
        if len(self._tick_times) >= 2 and len(self._tick_times) % 6 == 0:
            span = self._tick_times[-1] - self._tick_times[0]
            if span > 0:
                self.lbl_actual.setText(f"{(len(self._tick_times) - 1) / span:.1f} fps")

        period = 1.0 / self.fps
        self._next_t += period
        if self._next_t < now - period:  # fell behind (slow decode): don't sprint
            self._next_t = now
        self.timer.start(max(0, round((self._next_t - now) * 1000)))

    def _fps_changed(self, text):
        try:
            v = float(text)
        except ValueError:
            return
        if 0.1 <= v <= 1000:
            self.fps = v
            self._next_t = time.perf_counter()

    def set_loop_mode(self, mode):
        self.loop_mode = mode
        self._loop_actions[mode].setChecked(True)
        idx = [m for _, m in LOOP_MODES].index(mode)
        if self.cb_loop.currentIndex() != idx:
            self.cb_loop.setCurrentIndex(idx)

    # ======================================================= navigation
    def step(self, n):
        if not self.source:
            return
        self.stop()
        self.show_frame(self.frame + n)

    def jog(self, n):
        self.step(n)

    def _scrub(self, f):
        if not self.source:
            return
        self.stop()
        self.show_frame(f)

    def go_in(self):
        self._scrub(self.in_)

    def go_out(self):
        self._scrub(self.out)

    # ======================================================== play range
    def set_range(self, i, o):
        if not self.source:
            return
        i = max(self.source.first, min(self.source.last, i))
        o = max(i, min(self.source.last, o))
        self.in_, self.out = i, o
        for s, v in ((self.sp_in, i), (self.sp_out, o)):
            s.blockSignals(True)
            s.setValue(v)
            s.blockSignals(False)
        self.timeline.set_inout(i, o)
        self._target_key = None
        self._update_cache_targets()

    def set_in(self):
        self.set_range(self.frame, max(self.frame, self.out))

    def set_out(self):
        self.set_range(min(self.frame, self.in_), self.frame)

    def clear_range(self):
        if self.source:
            self.set_range(self.source.first, self.source.last)

    # ============================================================ cache
    def set_cache_gb(self, gb):
        self.cache.set_budget(gb * GB)
        self.settings.setValue("cache_gb", gb)
        self._target_key = None
        self._update_cache_targets()

    def clear_cache(self):
        if not self.source:
            self.cache.clear()
            return
        # Restart the cacher so it can't write stale-generation frames.
        if self.cacher:
            self.cacher.stop()
            self.cacher.join(2.0)
        self.cache.clear()
        self.cacher = Cacher(self.source, self.cache)
        self.cacher.start()
        self._target_key = None
        self._update_cache_targets()

    # ======================================================= fullscreen
    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.exit_fullscreen()
        else:
            self._was_maximized = self.isMaximized()
            self.menuBar().hide()
            self.statusBar().hide()
            self.controls.hide()
            self.showFullScreen()

    def exit_fullscreen(self):
        if not self.isFullScreen():
            return
        self.menuBar().show()
        self.statusBar().show()
        self.controls.show()
        if getattr(self, "_was_maximized", False):
            self.showMaximized()
        else:
            self.showNormal()
