"""Application entry point."""
import sys

from PyQt6.QtWidgets import QApplication

from .config import CONFIG
from .ui.main_window import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("PostureGuard")
    # keep running in tray when the window is closed
    app.setQuitOnLastWindowClosed(True)
    win = MainWindow(CONFIG)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
