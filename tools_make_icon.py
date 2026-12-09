"""Render the PK Player icon to assets/pkplayer.ico and assets/pkplayer.png."""

import sys
from io import BytesIO
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pkplayer.icon import app_icon  # noqa: E402


def main():
    app = QApplication(sys.argv)  # noqa: F841
    out = Path(__file__).resolve().parent / "assets"
    out.mkdir(exist_ok=True)
    icon = app_icon()
    icon.pixmap(256, 256).save(str(out / "pkplayer.png"))
    from PIL import Image

    images = []
    for size in (16, 24, 32, 48, 64, 128, 256):
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        icon.pixmap(size, size).save(buf, "PNG")
        images.append(Image.open(BytesIO(bytes(buf.data()))).convert("RGBA"))
    images[-1].save(
        out / "pkplayer.ico", sizes=[im.size for im in images], append_images=images[:-1]
    )
    print("wrote", out / "pkplayer.ico")


if __name__ == "__main__":
    main()
