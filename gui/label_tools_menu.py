"""'Label Tools' submenu shared by the canvas and spreadsheet context menus."""
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu

# (text, label action) - None = separator
LABEL_TOOLS = (
    ("Reset Label", "reset"),
    ("Add Prefix...", "prefix"),
    ("Add Suffix...", "suffix"),
    ("Search and Replace...", "search_replace"),
    None,
    ("Trim to Length...", "trim_length"),
    ("Trim Right...", "trim_right"),
    ("Trim Left...", "trim_left"),
)


def add_label_tools(menu, emit, parent, sequence_rename=None, enabled=True):
    """Add the 'Label Tools' submenu to `menu`.

    emit(action, data): the panel's label_action_requested.emit.
    sequence_rename: callable for 'Sequence Rename...' (canvas only), listed first."""
    # an explicit QMenu owned by `menu` (and referenced from the panel): a submenu made by
    # menu.addMenu("...") can lose its C++ object while the menu is still in use
    sub = QMenu("Label Tools", menu)
    menu.addMenu(sub)
    parent._label_tools_menu = sub
    sub.setEnabled(enabled)
    if sequence_rename is not None:
        act = QAction("Sequence Rename...", parent)
        act.triggered.connect(sequence_rename)
        sub.addAction(act)
        sub.addSeparator()
    for entry in LABEL_TOOLS:
        if entry is None:
            sub.addSeparator()
            continue
        text, action = entry
        act = QAction(text, parent)
        act.triggered.connect(lambda checked=False, a=action: emit(a, None))
        sub.addAction(act)
    return sub
