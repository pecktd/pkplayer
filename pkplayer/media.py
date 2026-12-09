"""Media sources (movies, image sequences), frame cache and background cacher."""

from __future__ import annotations

import os
import re
import threading
from collections import OrderedDict

os.environ.setdefault("OPENCV_IO_ENABLE_OPENEXR", "1")
import cv2  # noqa: E402
import numpy as np  # noqa: E402

MOVIE_EXTS = {
    ".mov",
    ".mp4",
    ".m4v",
    ".avi",
    ".mkv",
    ".webm",
    ".mxf",
    ".mpg",
    ".mpeg",
    ".wmv",
    ".flv",
    ".gif",
}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".exr", ".bmp", ".hdr", ".webp", ".jp2"}

_SEQ_RE = re.compile(r"^(.*?)(\d+)(\.[^.]+)$")


def to_rgb8(img):
    """Convert any cv2-decoded image to a contiguous RGB uint8 array."""
    if img is None:
        return None
    if img.ndim == 3 and img.shape[2] == 1:
        img = img[:, :, 0]
    if img.dtype == np.uint16:
        img = (img >> 8).astype(np.uint8)
    elif img.dtype in (np.float16, np.float32, np.float64):
        # Linear float (EXR/HDR) -> simple 2.2 display gamma.
        img = np.clip(img.astype(np.float32), 0.0, 1.0)
        img = (np.power(img, 1.0 / 2.2) * 255.0 + 0.5).astype(np.uint8)
    elif img.dtype != np.uint8:
        img = cv2.normalize(img, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    if img.ndim == 2:
        return cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
    if img.shape[2] == 4:
        return cv2.cvtColor(img, cv2.COLOR_BGRA2RGB)
    return cv2.cvtColor(img, cv2.COLOR_BGR2RGB)


def _imread(path):
    # np.fromfile + imdecode handles non-ASCII Windows paths.
    try:
        data = np.fromfile(path, dtype=np.uint8)
    except OSError:
        return None
    if data.size == 0:
        return None
    return cv2.imdecode(data, cv2.IMREAD_UNCHANGED)


# --------------------------------------------------------------------- movies
class MovieSource:
    kind = "movie"

    def __init__(self, path):
        self.path = path
        self.name = os.path.basename(path)
        cap = cv2.VideoCapture(path, cv2.CAP_FFMPEG)
        if not cap.isOpened():
            raise IOError(f"Cannot open movie:\n{path}")
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        self.width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self.height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        if n <= 0:  # container without a frame count: count by grabbing
            n = 0
            while cap.grab():
                n += 1
        cap.release()
        if n <= 0:
            raise IOError(f"No frames found in:\n{path}")
        self.first, self.last = 1, n
        self.fps = fps if 1.0 <= fps <= 240.0 else 24.0

    def open_reader(self):
        return _MovieReader(self)


class _MovieReader:
    def __init__(self, src):
        self.src = src
        self.cap = cv2.VideoCapture(src.path, cv2.CAP_FFMPEG)
        self.next = 0  # 0-based index of the frame cap.read() returns next

    def read(self, frame):
        idx = frame - self.src.first
        if idx < 0 or idx > self.src.last - self.src.first:
            return None
        if idx != self.next:
            if self.next < idx <= self.next + 48:
                # Short forward hop: grabbing is cheaper than a keyframe seek.
                while self.next < idx:
                    if not self.cap.grab():
                        self.next = -1
                        return None
                    self.next += 1
            else:
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, img = self.cap.read()
        if not ok:
            self.next = -1
            return None
        self.next = idx + 1
        return to_rgb8(img)

    def close(self):
        self.cap.release()


# ------------------------------------------------------------ image sequences
class SequenceSource:
    kind = "sequence"

    def __init__(self, path):
        path = os.path.abspath(path)
        folder, base = os.path.split(path)
        self.frames = {}
        m = _SEQ_RE.match(base)
        if m:
            prefix, digits, ext = m.groups()
            pat = re.compile(re.escape(prefix) + r"(\d+)" + re.escape(ext) + r"$", re.IGNORECASE)
            for fn in sorted(os.listdir(folder)):
                mm = pat.match(fn)
                if mm:
                    self.frames.setdefault(int(mm.group(1)), os.path.join(folder, fn))
            self.name = f"{prefix}{'#' * len(digits)}{ext}"
        if not self.frames:
            self.frames = {1: path}
            self.name = base
        self.path = path
        self.first, self.last = min(self.frames), max(self.frames)
        self.missing = (self.last - self.first + 1) - len(self.frames)
        img = _imread(self.frames[self.first])
        if img is None:
            raise IOError(f"Cannot read image:\n{self.frames[self.first]}")
        self.height, self.width = img.shape[:2]
        self.fps = 24.0

    def open_reader(self):
        return _SequenceReader(self)


class _SequenceReader:
    def __init__(self, src):
        self.src = src

    def read(self, frame):
        p = self.src.frames.get(frame)
        return to_rgb8(_imread(p)) if p else None

    def close(self):
        pass


def open_media(path):
    if os.path.isdir(path):
        for fn in sorted(os.listdir(path)):
            if os.path.splitext(fn)[1].lower() in IMAGE_EXTS:
                return SequenceSource(os.path.join(path, fn))
        raise IOError(f"No images found in folder:\n{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext in IMAGE_EXTS:
        return SequenceSource(path)
    return MovieSource(path)


# ---------------------------------------------------------------------- cache
class FrameCache:
    """Thread-safe frame cache with a byte budget.

    Frames in `keep` (the cacher's current targets) are only evicted after
    everything else, so frames ahead of the playhead aren't thrown away.
    """

    def __init__(self, budget_bytes):
        self.budget = int(budget_bytes)
        self.gen = 0
        self.version = 0
        self._d = OrderedDict()
        self._bytes = 0
        self._keep = frozenset()
        self._lock = threading.Lock()

    def get(self, f):
        with self._lock:
            img = self._d.get(f)
            if img is not None:
                self._d.move_to_end(f)
            return img

    def contains(self, f):
        with self._lock:
            return f in self._d

    def put(self, f, img, gen=None):
        with self._lock:
            if gen is not None and gen != self.gen:
                return False
            if f in self._d:
                self._d.move_to_end(f)
                return True
            need = img.nbytes
            if need > self.budget:
                return False
            while self._bytes + need > self.budget:
                victim = next((k for k in self._d if k not in self._keep), None)
                if victim is None:
                    return False
                self._bytes -= self._d.pop(victim).nbytes
            self._d[f] = img
            self._bytes += need
            self.version += 1
            return True

    def set_keep(self, frames):
        with self._lock:
            self._keep = frozenset(frames)

    def set_budget(self, budget_bytes):
        with self._lock:
            self.budget = int(budget_bytes)
            while self._bytes > self.budget and self._d:
                _, img = self._d.popitem(last=False)
                self._bytes -= img.nbytes
            self.version += 1

    def frames(self):
        with self._lock:
            return list(self._d.keys())

    def used_bytes(self):
        return self._bytes

    def clear(self):
        with self._lock:
            self._d.clear()
            self._bytes = 0
            self._keep = frozenset()
            self.gen += 1
            self.version += 1


class Cacher(threading.Thread):
    """Background thread that decodes target frames into the cache."""

    def __init__(self, source, cache):
        super().__init__(daemon=True)
        self.source = source
        self.cache = cache
        self.gen = cache.gen
        self._targets = []
        self._idx = 0
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stop_flag = False

    def set_targets(self, frames):
        with self._lock:
            self._targets = frames
            self._idx = 0
        self.cache.set_keep(frames)
        self._wake.set()

    def stop(self):
        self._stop_flag = True
        self._wake.set()

    def run(self):
        reader = self.source.open_reader()
        try:
            while not self._stop_flag:
                with self._lock:
                    if self._idx < len(self._targets):
                        f = self._targets[self._idx]
                        self._idx += 1
                    else:
                        f = None
                if f is None:
                    self._wake.wait(0.25)
                    self._wake.clear()
                    continue
                if self.cache.contains(f):
                    continue
                img = reader.read(f)
                if self._stop_flag:
                    break
                if img is not None:
                    self.cache.put(f, img, gen=self.gen)
        finally:
            reader.close()
