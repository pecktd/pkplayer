import sys

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from .icon import app_icon
from .window import PlayerWindow


def _dark_palette(app):
    app.setStyle("Fusion")
    pal = QPalette()
    for role, c in [
        (QPalette.Window, (45, 45, 45)),
        (QPalette.WindowText, (220, 220, 220)),
        (QPalette.Base, (30, 30, 30)),
        (QPalette.AlternateBase, (45, 45, 45)),
        (QPalette.Text, (220, 220, 220)),
        (QPalette.Button, (50, 50, 50)),
        (QPalette.ButtonText, (220, 220, 220)),
        (QPalette.Highlight, (235, 90, 60)),
        (QPalette.HighlightedText, (255, 255, 255)),
        (QPalette.ToolTipBase, (30, 30, 30)),
        (QPalette.ToolTipText, (220, 220, 220)),
    ]:
        pal.setColor(role, QColor(*c))
    app.setPalette(pal)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("PK Player")
    app.setWindowIcon(app_icon())
    _dark_palette(app)
    win = PlayerWindow()
    win.show()
    if len(sys.argv) > 1:
        win.open_path(sys.argv[1])
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
