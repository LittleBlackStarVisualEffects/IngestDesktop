"""Hotkeys shown in the context menus, in one place.

Menu items are labelled "Text<TAB>Key" - Qt draws the key right-aligned in the menu.
The keys themselves are handled elsewhere (QShortcut in gui/main_window.py, the
canvas key filter in gui/thumbnail_area.py, the file tree in gui/filter_panel.py);
the menu label only shows them, so a key never fires twice.
"""

RENAME = "F2"
INSPECTOR = "Ctrl+I"
ENABLE = "Ctrl+D"
SELECT_ALL = "Ctrl+A"
OS_OPEN = "Ctrl+O"
ARRANGE = "Alt+A"
ADD_NOTE = "Ctrl+N"
ADD_BACKDROP = "Alt+N"
DELETE = "Del"
DRAW = "D"
FRAME_ALL = "Z"
FRAME_SELECTION = "F"
MAXIMIZE = "Space"
GET_REPRE = "Ctrl+G"  # AYON panel: Get Repre of the lowest selected level


def label(text, key):
    """'Rename...' + 'F2' -> 'Rename...\\tF2' (the menu shows the key on the right)."""
    return f"{text}\t{key}" if key else text
