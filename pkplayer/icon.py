"""App icon: Windows 95 style pixel art of a play button on a film frame.

The artwork is embedded in icon_data.py (made by tools_make_icon.py from
assets/pkplayer_source.png), so the app needs no image files at runtime.
"""

import base64

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap

from .icon_data import ICON_PNG_256


def app_icon():
    base = QPixmap()
    base.loadFromData(base64.b64decode(ICON_PNG_256), "PNG")
    icon = QIcon()
    for size in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        icon.addPixmap(base.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    return icon
