"""Naming-convention wizard (Preferences > Auto-Assign > 'Set up from an example name...').

Pick or type one file name, tick which parts are the AYON folder, task, version...,
check the preview on the scanned files, Apply. The regexes are written into the
Auto-Assign fields of the open Preferences dialog (saved with Save, as usual).
Logic: logic/naming.py.
"""
import os

from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QComboBox,
                               QCheckBox, QPushButton, QTableWidget, QTableWidgetItem, QHeaderView,
                               QWidget)
from PySide6.QtCore import Qt

from logic import naming
from gui.tooltips import tip

PREVIEW_LIMIT = 300
_PREVIEW_COLS = [("Folder", "folder_name"), ("Task", "task_name"), ("Variant", "variant_parsed"),
                 ("Sequence", "sequence"), ("Episode", "episode"), ("Version", "version")]


class NamingWizard(QDialog):
    def __init__(self, prefs_dialog, file_names=None, parent=None):
        super().__init__(parent or prefs_dialog)
        self.setWindowTitle("Naming convention from an example")
        self.resize(900, 640)
        self.prefs = prefs_dialog
        self.file_names = list(dict.fromkeys(file_names or []))[:PREVIEW_LIMIT]
        self.result_config = {}

        lay = QVBoxLayout(self)
        intro = QLabel("1. Pick (or type) a typical file name.  2. Tick what each part is - a role can "
                       "span parts next to each other (e.g. sq010 + sh020 = the AYON folder).  "
                       "3. Check the preview, then Apply.")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        row = QHBoxLayout()
        row.addWidget(QLabel("Example:"))
        self.combo_example = QComboBox()
        self.combo_example.setEditable(True)
        self.combo_example.addItems(self.file_names or ["sq010_sh020_comp_v003.1001.exr"])
        self.combo_example.setToolTip(tip("A typical file name. The list holds the scanned files; you can also "
                                          "type a name."))
        row.addWidget(self.combo_example, 1)
        lay.addLayout(row)

        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 6, 0, 6)
        lay.addWidget(self.grid_host)
        self.checks = {}  # (role, part index) -> QCheckBox

        self.chk_clear = QCheckBox("Roles without a tick are not parsed (clear their regex)")
        self.chk_clear.setChecked(True)
        self.chk_clear.setToolTip(tip("On: Episode, Sequence, Variant... without a ticked part get an empty "
                                      "regex, so old rules can't fill them. The version keeps its regex."))
        lay.addWidget(self.chk_clear)

        self.lbl_status = QLabel("")
        lay.addWidget(self.lbl_status)

        self.table = QTableWidget(0, 1 + len(_PREVIEW_COLS))
        self.table.setHorizontalHeaderLabels(["File"] + [c for c, _k in _PREVIEW_COLS])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setToolTip(tip("What Auto-Assign would read from each scanned file with these rules."))
        lay.addWidget(self.table, 1)

        btns = QHBoxLayout()
        btns.addStretch()
        self.btn_apply = QPushButton("Apply to Preferences")
        self.btn_apply.setToolTip(tip("Write the rules into the Auto-Assign fields (Save in Preferences "
                                      "keeps them)."))
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setToolTip(tip("Close without changing anything."))
        btns.addWidget(self.btn_apply)
        btns.addWidget(self.btn_cancel)
        lay.addLayout(btns)

        self.combo_example.currentTextChanged.connect(self._rebuild_grid)
        self.chk_clear.toggled.connect(self._update_preview)
        self.btn_apply.clicked.connect(self._apply)
        self.btn_cancel.clicked.connect(self.reject)
        self._rebuild_grid(self.combo_example.currentText())

    # -- parts grid -------------------------------------------------------------
    def _rebuild_grid(self, text):
        old = {k: c.isChecked() for k, c in self.checks.items()}
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        self.checks = {}
        self.parts, self.seps = naming.split_example(os.path.basename(text or ""))
        for i, part in enumerate(self.parts):
            lbl = QLabel(part)
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setStyleSheet("font-weight: bold;")
            self.grid.addWidget(lbl, 0, i + 1)
        for r, role in enumerate(naming.ROLES):
            self.grid.addWidget(QLabel(naming.ROLE_LABELS[role]), r + 1, 0)
            for i, part in enumerate(self.parts):
                cb = QCheckBox()
                cb.setToolTip(tip(f"'{part}' is (part of) the {naming.ROLE_LABELS[role]}."))
                cb.setChecked(old.get((role, i), False))
                cb.toggled.connect(self._update_preview)
                self.grid.addWidget(cb, r + 1, i + 1, alignment=Qt.AlignCenter)
                self.checks[(role, i)] = cb
        self._update_preview()

    def roles(self):
        out = {}
        for (role, i), cb in self.checks.items():
            if cb.isChecked():
                out.setdefault(role, []).append(i)
        return out

    # -- preview ------------------------------------------------------------------
    def _update_preview(self, *_):
        try:
            cfg = naming.build_config(self.parts, self.roles(), self.seps, clear_unused=self.chk_clear.isChecked())
        except ValueError as e:
            self.lbl_status.setText(str(e))
            self.btn_apply.setEnabled(False)
            return
        self.result_config = cfg
        self.btn_apply.setEnabled(bool(self.roles()))
        full = dict(getattr(self.prefs, "config", {}) or {})
        full.update(cfg)
        names = self.file_names or [self.combo_example.currentText()]
        rows = naming.preview(names, full)
        self.table.setRowCount(len(rows))
        unmatched = 0
        for r, (fn, vals) in enumerate(rows):
            self.table.setItem(r, 0, QTableWidgetItem(fn))
            if "folder" in self.roles() and not vals.get("folder_name"):
                unmatched += 1
            for c, (_title, key) in enumerate(_PREVIEW_COLS):
                self.table.setItem(r, c + 1, QTableWidgetItem(str(vals.get(key, ""))))
        msg = f"{len(rows)} file(s) in the preview."
        if unmatched:
            msg += f" {unmatched} without an AYON folder."
        self.lbl_status.setText(msg)

    # -- apply ------------------------------------------------------------------------
    def _apply(self):
        apply_to_dialog(self.prefs, self.result_config)
        self.accept()


def apply_to_dialog(prefs, cfg):
    """Write {key: value} into the Preferences dialog's fields (found through logic/schema.py)."""
    from logic import schema
    for key, value in cfg.items():
        try:
            widget = getattr(prefs, schema.get(key).widget or "", None)
        except KeyError:
            widget = None
        if widget is None:
            continue
        if isinstance(value, bool) and hasattr(widget, "setChecked"):
            widget.setChecked(value)
        elif hasattr(widget, "setCurrentText") and not hasattr(widget, "setText"):
            widget.setCurrentText(str(value))
        elif hasattr(widget, "setText"):
            widget.setText(str(value))
