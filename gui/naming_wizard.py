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
_RULE_COLS = ["Parse", "Regex", "Repl", "Capitalization"]


class _Tick:
    """One tick of the parts table (a checkable cell), with the QCheckBox calls."""

    def __init__(self, item):
        self.item = item

    def isChecked(self):
        return self.item.checkState() == Qt.Checked

    def setChecked(self, on):
        self.item.setCheckState(Qt.Checked if on else Qt.Unchecked)

    def isEnabled(self):
        return bool(self.item.flags() & Qt.ItemIsEnabled)


class NamingWizard(QDialog):
    def __init__(self, prefs_dialog, file_names=None, parent=None, scan_folder=""):
        super().__init__(parent or prefs_dialog)
        self.setWindowTitle("Naming convention from an example")
        self.resize(1000, 700)
        self.prefs = prefs_dialog
        self.scan_folder = scan_folder or ""
        self.file_names = list(dict.fromkeys(file_names or []))[:PREVIEW_LIMIT]
        self.result_config = {}
        self._building = False

        lay = QVBoxLayout(self)
        intro = QLabel("1. Pick (or type) a typical file.  2. Tick what each part is - a role can span "
                       "parts next to each other (e.g. sq010 + sh020 = the AYON folder), or be one whole "
                       "folder of the path (Folder +1 = first folder below the scanned folder, "
                       "Folder -1 = the file's own folder).  3. Check the preview, then Apply.")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        row = QHBoxLayout()
        row.addWidget(QLabel("Example:"))
        self.combo_example = QComboBox()
        self.combo_example.setEditable(True)
        for fn in self.file_names or ["sq010_sh020_comp_v003.1001.exr"]:
            self.combo_example.addItem(self._shown(fn), fn)
        self.combo_example.setToolTip(tip("A typical file. The list holds the scanned files (shown relative "
                                          "to the scanned folder); you can also type a name."))
        row.addWidget(self.combo_example, 1)
        lay.addLayout(row)

        # parts of the example (columns) x roles (rows); scrolls sideways for long names
        self.parts_table = QTableWidget(len(naming.ROLES), 0)
        self.parts_table.setVerticalHeaderLabels([naming.ROLE_LABELS[r] for r in naming.ROLES])
        self.parts_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.parts_table.setSelectionMode(QTableWidget.NoSelection)
        self.parts_table.setHorizontalScrollMode(QTableWidget.ScrollPerPixel)
        self.parts_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.parts_table.setToolTip(tip("Tick what each part of the name (or each folder) is."))
        hdr_h = self.parts_table.horizontalHeader().sizeHint().height() * 2
        rows_h = sum(self.parts_table.verticalHeader().sectionSize(r) for r in range(len(naming.ROLES)))
        self.parts_table.setFixedHeight(hdr_h + rows_h + self.parts_table.horizontalScrollBar().sizeHint().height() + 6)
        self.parts_table.itemChanged.connect(self._on_tick)
        lay.addWidget(self.parts_table)
        self.checks = {}  # (role, part index | "Folder +1"...) -> _Tick
        self.columns = []  # column -> part index or folder key

        self.chk_clear = QCheckBox("Roles without a tick are not parsed (clear their regex)")
        self.chk_clear.setChecked(True)
        self.chk_clear.setToolTip(tip("On: Episode, Sequence, Variant... without a ticked part get an empty "
                                      "regex, so old rules can't fill them. The version keeps its regex."))
        lay.addWidget(self.chk_clear)

        view_row = QHBoxLayout()
        self.lbl_status = QLabel("")
        view_row.addWidget(self.lbl_status, 1)
        view_row.addWidget(QLabel("Show:"))
        self.btn_results = QPushButton("Results")
        self.btn_rules = QPushButton("Rules")
        for b in (self.btn_results, self.btn_rules):
            b.setCheckable(True)
            b.setAutoExclusive(True)
            view_row.addWidget(b)
        self.btn_results.setChecked(True)
        self.btn_results.setToolTip(tip("What Auto-Assign would read from each scanned file."))
        self.btn_rules.setToolTip(tip("The rules these ticks make: Parse, Regex, Repl and Capitalization "
                                      "of every role."))
        lay.addLayout(view_row)

        self.table = QTableWidget(0, 1 + len(_PREVIEW_COLS))
        self.table.setHorizontalHeaderLabels(["File"] + [c for c, _k in _PREVIEW_COLS])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setToolTip(tip("What Auto-Assign would read from each scanned file with these rules."))
        lay.addWidget(self.table, 1)

        self.rules_table = QTableWidget(len(naming.ROLES), len(_RULE_COLS))
        self.rules_table.setHorizontalHeaderLabels(_RULE_COLS)
        self.rules_table.setVerticalHeaderLabels([naming.ROLE_LABELS[r] for r in naming.ROLES])
        self.rules_table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.rules_table.horizontalHeader().setStretchLastSection(True)
        self.rules_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.rules_table.setToolTip(tip("The Auto-Assign rules Apply writes (and the current ones for roles "
                                        "the ticks don't change)."))
        lay.addWidget(self.rules_table, 1)
        self.rules_table.hide()
        self.btn_results.toggled.connect(self._show_view)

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

    # -- example ------------------------------------------------------------------
    def _shown(self, path):
        """A path as shown: relative to the scanned folder when it is under it."""
        p = (path or "").replace("\\", "/")
        root = self.scan_folder.replace("\\", "/").rstrip("/")
        if root and p.lower().startswith(root.lower() + "/"):
            return p[len(root) + 1:]
        return p

    def _example_path(self, text):
        """The full path of the example (the picked scanned file, or the typed text)."""
        i = self.combo_example.currentIndex()
        if i >= 0 and self.combo_example.itemText(i) == text:
            return self.combo_example.itemData(i) or text
        if self.scan_folder and text and not os.path.isabs(text):
            return os.path.join(self.scan_folder, text).replace("\\", "/")
        return text

    def _show_view(self, results):
        self.table.setVisible(results)
        self.rules_table.setVisible(not results)

    # -- parts table ---------------------------------------------------------------
    def _rebuild_grid(self, text):
        old = {k: c.isChecked() for k, c in self.checks.items()}
        path = self._example_path(text or "")
        self.parts, self.seps = naming.split_example(os.path.basename(path))
        folders = naming.folder_parts(path, self.scan_folder)
        self.columns = list(range(len(self.parts))) + list(naming.FOLDER_KEYS)
        self._building = True
        t = self.parts_table
        t.clear()
        t.setColumnCount(len(self.columns))
        t.setVerticalHeaderLabels([naming.ROLE_LABELS[r] for r in naming.ROLES])
        labels = [p for p in self.parts] + [f"{k}\n{folders[k] or '-'}" for k in naming.FOLDER_KEYS]
        t.setHorizontalHeaderLabels(labels)
        self.checks = {}
        for c, key in enumerate(self.columns):
            available = isinstance(key, int) or bool(folders.get(key))
            name = self.parts[key] if isinstance(key, int) else folders.get(key, "")
            for r, role in enumerate(naming.ROLES):
                it = QTableWidgetItem()
                flags = Qt.ItemIsUserCheckable | (Qt.ItemIsEnabled if available else Qt.NoItemFlags)
                it.setFlags(flags)
                it.setCheckState(Qt.Checked if available and old.get((role, key)) else Qt.Unchecked)
                it.setToolTip(f"'{name}' is (part of) the {naming.ROLE_LABELS[role]}." if available
                              else f"The example has no {key} folder.")
                t.setItem(r, c, it)
                self.checks[(role, key)] = _Tick(it)
        self._building = False
        self._update_preview()

    def _on_tick(self, _item):
        if not self._building:
            self._update_preview()

    def roles(self):
        out = {}
        for role in naming.ROLES:
            for key in self.columns:
                tick = self.checks.get((role, key))
                if tick is not None and tick.isChecked():
                    out.setdefault(role, []).append(key)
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
        names = self.file_names or [self._example_path(self.combo_example.currentText())]
        rows = naming.preview(names, full, self.scan_folder)
        self.table.setRowCount(len(rows))
        unmatched = 0
        for r, (fn, vals) in enumerate(rows):
            self.table.setItem(r, 0, QTableWidgetItem(self._shown(fn)))
            if "folder" in self.roles() and not vals.get("folder_name"):
                unmatched += 1
            for c, (_title, key) in enumerate(_PREVIEW_COLS):
                self.table.setItem(r, c + 1, QTableWidgetItem(str(vals.get(key, ""))))
        for r, (_role, parse, regex, repl, caps) in enumerate(naming.rules(full)):
            for c, val in enumerate((parse, regex, repl, caps)):
                self.rules_table.setItem(r, c, QTableWidgetItem(str(val or "")))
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
