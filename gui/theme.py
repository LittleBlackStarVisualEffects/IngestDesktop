"""Colours of the IngestDesktop interface - one place to change them.

The palette follows tinylib (github.com/jrsndl/tinylib, standalone.qss): mid-grey
panels, light-grey text, orange (#ffa02f) for selection, hover and focus. It is
drawn flat (no gradients, square corners), as the original design asked.

`apply(app)` sets the Fusion style (so every control is drawn from the palette,
also the parts a style sheet doesn't reach: native-looking dialogs, item check
boxes, menus), the QPalette, and the style sheet `gui/style.qss` with
`@ICONS@` replaced by the absolute path of `gui/icons`.

Status colours (enabled / disabled items, publish OK / failed, review states)
are meanings, not theme, and stay where they are drawn.
"""
import os
import sys

from PySide6.QtGui import QColor, QPalette

# ---------------------------------------------------------------- palette (tinylib)
BG = "#323232"            # windows, panels, dialogs
BG_DARK = "#242424"       # text areas, log, header sections
BG_DARKER = "#1c1c1c"     # canvas, splitter handles, behind panels
# Lists, trees and tables stay darker than tinylib's #4d4d4d: the spreadsheet's
# group tints (#1b2430...), the disabled row (#3e1f1f) and the dark-red / grey
# file names were chosen for a dark background and would get lost on mid-grey.
VIEW = "#262626"
VIEW_ALT = "#2c2c2c"
FIELD = "#5d5d5d"         # line edits, spin boxes
BUTTON = "#4e4e4e"        # buttons, combo boxes
BUTTON_PRESSED = "#292929"
BUTTON_CHECKED = "#885a20"  # toggled buttons (Flat, Sequences, Player...)
BORDER = "#1e1e1e"        # around fields and buttons
BORDER_SOFT = "#4a4a4a"   # around panels, tabs, group boxes
TEXT = "#b1b1b1"
TEXT_BRIGHT = "#ffffff"
TEXT_DIM = "#808080"
TEXT_DISABLED = "#6a6a6a"  # tinylib uses #404040; a little lighter so it stays readable
ACCENT = "#ffa02f"        # selection, hover, focus, checked boxes
ACCENT_DARK = "#d7801a"   # pressed / progress
ACCENT_BRIGHT = "#ffaa00"  # radio dot, small highlights
ON_ACCENT = "#202020"     # text on orange
TOOLTIP_BG = ACCENT
TOOLTIP_TEXT = ON_ACCENT

CANVAS = BG_DARKER        # thumbnail view background


def app_dir():
    """Folder of the application (also inside a PyInstaller build)."""
    base = getattr(sys, "_MEIPASS", None)
    return base or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def icons_dir():
    return os.path.join(app_dir(), "gui", "icons").replace("\\", "/")


def palette():
    """QPalette with the theme colours, for everything the style sheet doesn't style."""
    p = QPalette()
    c = QColor
    for group in (QPalette.Active, QPalette.Inactive):
        p.setColor(group, QPalette.Window, c(BG))
        p.setColor(group, QPalette.WindowText, c(TEXT))
        p.setColor(group, QPalette.Base, c(VIEW))
        p.setColor(group, QPalette.AlternateBase, c(VIEW_ALT))
        p.setColor(group, QPalette.Text, c(TEXT))
        p.setColor(group, QPalette.Button, c(BUTTON))
        p.setColor(group, QPalette.ButtonText, c(TEXT))
        p.setColor(group, QPalette.BrightText, c(TEXT_BRIGHT))
        p.setColor(group, QPalette.Highlight, c(ACCENT))
        p.setColor(group, QPalette.HighlightedText, c(ON_ACCENT))
        p.setColor(group, QPalette.ToolTipBase, c(TOOLTIP_BG))
        p.setColor(group, QPalette.ToolTipText, c(TOOLTIP_TEXT))
        p.setColor(group, QPalette.PlaceholderText, c(TEXT_DIM))
        p.setColor(group, QPalette.Link, c(ACCENT))
        p.setColor(group, QPalette.Light, c("#5a5a5a"))
        p.setColor(group, QPalette.Midlight, c("#454545"))
        p.setColor(group, QPalette.Mid, c("#3a3a3a"))
        p.setColor(group, QPalette.Dark, c(BG_DARK))
        p.setColor(group, QPalette.Shadow, c("#000000"))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText, QPalette.HighlightedText):
        p.setColor(QPalette.Disabled, role, c(TEXT_DISABLED))
    p.setColor(QPalette.Disabled, QPalette.Window, c(BG))
    p.setColor(QPalette.Disabled, QPalette.Base, c(BG))
    p.setColor(QPalette.Disabled, QPalette.Button, c(BG))
    p.setColor(QPalette.Disabled, QPalette.Highlight, c("#5a5a5a"))
    return p


def style_sheet():
    """gui/style.qss with @ICONS@ pointing at gui/icons (Qt needs an absolute path)."""
    path = os.path.join(app_dir(), "gui", "style.qss")
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return ""
    return text.replace("@ICONS@", icons_dir())


def apply(app):
    """Palette + style sheet. The app style must already be Fusion-based (main.py)."""
    app.setPalette(palette())
    app.setStyleSheet(style_sheet())
