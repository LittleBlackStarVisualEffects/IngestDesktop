"""The window shown after a publish: the summary, and the written files (Ingest Log CSV,
PDF report) each with Open and Reveal buttons. The buttons do not close the window."""
import os
import subprocess
import sys

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QLineEdit,
                               QPushButton, QStyle, QDialogButtonBox)


def open_path(path):
    """Open the file with its default application. False when it does not exist."""
    if not path or not os.path.exists(path):
        return False
    return QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.abspath(path)))


def reveal_path(path):
    """Show the file selected in Explorer / Finder (other systems: open its folder)."""
    if not path or not os.path.exists(path):
        return False
    path = os.path.normpath(os.path.abspath(path))
    try:
        if sys.platform.startswith("win"):
            subprocess.Popen(["explorer", "/select,", path])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", path])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))
    except Exception:
        return QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))
    return True


class PublishResultDialog(QDialog):
    """files: [(label, path)], e.g. [("Ingest log", csv), ("PDF report", pdf)].

    open_file / reveal_file: callables(path) used by the buttons (default open_path /
    reveal_path). self.buttons[(label, "open" | "reveal")] are the buttons.
    """

    def __init__(self, title, html, files, icon=QStyle.SP_MessageBoxInformation, parent=None,
                 open_file=None, reveal_file=None, default_open=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.open_file = open_file or open_path
        self.reveal_file = reveal_file or reveal_path
        self.buttons = {}

        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        if icon is not None:
            pic = QLabel()
            pic.setPixmap(self.style().standardIcon(icon).pixmap(48, 48))
            pic.setAlignment(Qt.AlignTop)
            top.addWidget(pic)
        self.text = QLabel(html)
        self.text.setTextFormat(Qt.RichText)
        self.text.setWordWrap(True)
        self.text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        top.addWidget(self.text, 1)
        layout.addLayout(top)

        grid = QGridLayout()
        for row, (label, path) in enumerate((l, p) for l, p in files if p):
            exists = os.path.exists(path)
            grid.addWidget(QLabel(f"<b>{label}:</b>"), row, 0)
            edit = QLineEdit(os.path.normpath(path))
            edit.setReadOnly(True)
            edit.setMinimumWidth(420)
            edit.setCursorPosition(0)
            grid.addWidget(edit, row, 1)
            b_open = QPushButton("Open")
            b_open.setToolTip("Open the file with its default application.")
            b_reveal = QPushButton("Reveal")
            b_reveal.setToolTip("Show the file in the file manager (Explorer / Finder).")
            for b in (b_open, b_reveal):
                b.setEnabled(exists)
                b.setAutoDefault(False)
                if not exists:
                    b.setToolTip("The file does not exist.")
            b_open.clicked.connect(lambda _=False, p=path: self.open_file(p))
            b_reveal.clicked.connect(lambda _=False, p=path: self.reveal_file(p))
            grid.addWidget(b_open, row, 2)
            grid.addWidget(b_reveal, row, 3)
            self.buttons[(label, "open")] = b_open
            self.buttons[(label, "reveal")] = b_reveal
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)

        box = QDialogButtonBox(QDialogButtonBox.Close)
        box.rejected.connect(self.reject)
        layout.addWidget(box)
        self.btn_close = box.button(QDialogButtonBox.Close)
        default = self.buttons.get((default_open, "open")) if default_open else None
        if default is not None and default.isEnabled():
            default.setDefault(True)
            default.setFocus()
        else:
            self.btn_close.setDefault(True)
