"""Checks list of a category preset (Preferences > Presets): any number of checks,
each with an If condition, a Check condition, a mode and a message. The logic is in
logic/checks.py."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QRadioButton,
                               QVBoxLayout, QWidget)

from logic import checks as ck

TOKEN_TIP = "Text with {tokens}, e.g. {extension}, {metadata.codec_name}, {metadata.width}x{metadata.height}."
LIST_TIP = "For 'in' / 'not in': values separated by commas, e.g. mov, mp4."
OP_TIP = ("equals / not equals / contains / starts with / ends with ignore case. "
          "in / not in: the right side is a comma separated list. matches: a regular expression. "
          "< <= > >=: numbers. is empty / is not empty: the left side only.")


class ClauseEdit(QWidget):
    """left  [operator]  right"""
    changed = Signal()

    def __init__(self, placeholder_left="", parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.left = QLineEdit()
        self.left.setPlaceholderText(placeholder_left)
        self.left.setToolTip(TOKEN_TIP)
        self.op = QComboBox()
        self.op.addItems(ck.OPS)
        self.op.setToolTip(OP_TIP)
        self.right = QLineEdit()
        self.right.setToolTip(TOKEN_TIP + " " + LIST_TIP)
        lay.addWidget(self.left, 3)
        lay.addWidget(self.op, 0)
        lay.addWidget(self.right, 3)
        self.op.currentTextChanged.connect(self._sync)
        for w in (self.left, self.right):
            w.textChanged.connect(self.changed)
        self.op.currentTextChanged.connect(self.changed)
        self._sync()

    def _sync(self, *_):
        self.right.setVisible(self.op.currentText() not in ck.UNARY)

    def get_data(self):
        return ck.clause(self.left.text(), self.op.currentText(), self.right.text())

    def set_data(self, cl):
        cl = cl or {}
        self.left.setText(cl.get("left", ""))
        self.op.setCurrentText(cl.get("op", "equals"))
        self.right.setText(cl.get("right", ""))
        self._sync()


class CheckRow(QFrame):
    remove_requested = Signal(object)

    def __init__(self, data=None, parent=None):
        super().__init__(parent)
        self.setObjectName("CheckRow")
        self.setFrameShape(QFrame.StyledPanel)
        grid = QGridLayout(self)
        grid.setContentsMargins(6, 4, 6, 4)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(3)

        top = QHBoxLayout()
        top.setSpacing(8)
        self.enabled = QCheckBox("Enabled")
        self.enabled.setChecked(True)
        top.addWidget(self.enabled)
        self.mode_group = QButtonGroup(self)
        self.mode_buttons = {}
        tips = {"error": "Red: the item breaks the spec when the Check is not met; it is not exported.",
                "warning": "Orange: the item is flagged when the Check is not met; it is still exported.",
                "required": "The item gets this preset only when the Check is met "
                            "(otherwise the next preset of the category is tried).",
                "remove": "The item does not get this preset when the Check is met."}
        for mode in ck.MODES:
            rb = QRadioButton(ck.MODE_LABELS[mode])
            rb.setToolTip(tips[mode])
            self.mode_group.addButton(rb)
            self.mode_buttons[mode] = rb
            top.addWidget(rb)
        self.mode_buttons["error"].setChecked(True)
        top.addStretch()
        self.btn_remove = QPushButton("Remove")
        self.btn_remove.setToolTip("Remove this check")
        self.btn_remove.clicked.connect(lambda: self.remove_requested.emit(self))
        top.addWidget(self.btn_remove)
        grid.addLayout(top, 0, 0, 1, 2)

        self.if_edit = ClauseEdit("empty = every item of the preset")
        self.if_edit.setToolTip("When to run the check. Empty: always.")
        self.check_edit = ClauseEdit("{metadata.codec_name}")
        self.check_edit.setToolTip("What must be true.")
        self.message = QLineEdit()
        self.message.setPlaceholderText("e.g. {label}: codec {metadata.codec_name}, expected ProRes")
        self.message.setToolTip("Shown for Error / Warning. " + TOKEN_TIP + " Empty: the check is described.")
        for r, (text, w) in enumerate((("If:", self.if_edit), ("Check:", self.check_edit),
                                       ("Message:", self.message)), start=1):
            lbl = QLabel(text)
            lbl.setFixedWidth(60)
            grid.addWidget(lbl, r, 0)
            grid.addWidget(w, r, 1)
        grid.setColumnStretch(1, 1)
        self.mode_group.buttonToggled.connect(self._sync_mode)
        self.set_data(data)

    def mode(self):
        for m, rb in self.mode_buttons.items():
            if rb.isChecked():
                return m
        return "error"

    def _sync_mode(self, *_):
        self.message.setEnabled(self.mode() in ck.FLAG_MODES)

    def get_data(self):
        return {"enabled": self.enabled.isChecked(), "if": self.if_edit.get_data(),
                "check": self.check_edit.get_data(), "mode": self.mode(),
                "message": self.message.text()}

    def set_data(self, data):
        c = ck.normalize(data or {})
        self.enabled.setChecked(c["enabled"])
        self.if_edit.set_data(c["if"])
        self.check_edit.set_data(c["check"])
        self.mode_buttons[c["mode"]].setChecked(True)
        self.message.setText(c["message"])
        self._sync_mode()


class ChecksEditor(QWidget):
    """The checks of one preset: rows + Add Check."""

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.rows_layout = QVBoxLayout()
        self.rows_layout.setSpacing(4)
        lay.addLayout(self.rows_layout)
        bar = QHBoxLayout()
        self.btn_add = QPushButton("Add Check")
        self.btn_add.setToolTip("Add a check to this preset: flag items that break a spec (Error / Warning), "
                                "or decide more precisely which files get this preset "
                                "(Required for preset / Remove from preset).")
        self.btn_add.clicked.connect(lambda: self.add_row())
        self.lbl_count = QLabel("")
        bar.addWidget(self.btn_add)
        bar.addWidget(self.lbl_count)
        bar.addStretch()
        lay.addLayout(bar)
        self.rows = []
        self._update_count()

    def add_row(self, data=None):
        row = CheckRow(data)
        row.remove_requested.connect(self.remove_row)
        self.rows.append(row)
        self.rows_layout.addWidget(row)
        self._update_count()
        return row

    def remove_row(self, row):
        if row in self.rows:
            self.rows.remove(row)
            self.rows_layout.removeWidget(row)
            row.deleteLater()
        self._update_count()

    def _update_count(self):
        self.lbl_count.setText(f"{len(self.rows)} check(s)" if self.rows else "no checks")

    def get_data(self):
        return [r.get_data() for r in self.rows]

    def set_data(self, checks):
        for r in list(self.rows):
            self.remove_row(r)
        for c in checks or []:
            if isinstance(c, dict):
                self.add_row(c)
