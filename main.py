import sys
import os
from PySide6.QtWidgets import QApplication
from gui.main_window import MainWindow

def resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    try:
        # PyInstaller creates a temp folder and stores path in _MEIPASS
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(os.path.dirname(__file__))
    return os.path.join(base_path, relative_path)

def main():
    app = QApplication(sys.argv)

    # Tooltips on every control, shown after a 2 s rest so they don't get in the way
    # (set before the style sheet, which wraps the app style).
    # Fusion underneath: it draws every control from the palette, so the look is the
    # same on every machine and nothing falls back to light native widgets.
    from gui import tooltips, theme
    app.setStyle(tooltips.TooltipDelayStyle("Fusion"))
    tooltips.install_all()

    # Colours (tinylib palette) and the style sheet with its icons - gui/theme.py
    theme.apply(app)

    window = MainWindow()
    window.show()
    
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
