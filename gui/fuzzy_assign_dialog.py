"""Guess AYON Folder, Task, Variant: one row per item that Guess Assign could not match exactly.

The rules at the top say how the folder, task and variant are guessed (logic/guess_assign.py):
  Folder   - from the file name, label, path or the Auto-Assign rules; which parts (groups)
  Tasks    - by task type or task name, a list of wanted values
  Variants - parsed, Variant User, or picked from the variants already used under the task
Changing a rule guesses all rows again (except rows picked by hand). Picking a folder by
hand ("Other folder..." lists every AYON folder) makes the window look for the folder rule
that agrees with the picks and guess the other rows again with it.
"""
import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QTableWidget,
                               QTableWidgetItem, QComboBox, QCheckBox, QPushButton, QHeaderView, QWidget,
                               QRadioButton, QButtonGroup, QLineEdit, QListWidget, QListWidgetItem,
                               QGroupBox, QAbstractItemView)

from logic import guess_assign as ga

COLS = ["Use", "File", "Label", "Parts", "AYON Folder", "Task", "Variant", "Score", "By"]
C_USE, C_FILE, C_LABEL, C_PARTS, C_FOLDER, C_TASK, C_VARIANT, C_SCORE, C_BY = range(len(COLS))
ROW_ROLE = Qt.UserRole + 7  # the item's index in dlg.items, kept on the (hidden) Use-cell item


class _RowAnchor(QTableWidgetItem):
    """Sits under the Use checkbox; sorting the table sorts these by the dialog's current keys."""

    def __init__(self, index, keys):
        super().__init__("")
        self.setData(ROW_ROLE, index)
        self.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        self._keys = keys

    def __lt__(self, other):
        a, b = self.data(ROW_ROLE), other.data(ROW_ROLE)
        return (self._keys.get(a), a) < (self._keys.get(b), b)
OTHER = "Other folder..."
FIELD_W = 220  # the Parts / Values / Value fields, one under the other


class FolderPicker(QDialog):
    """Every AYON folder that has tasks, with a filter."""

    def __init__(self, folders, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Pick AYON Folder")
        self.resize(520, 560)
        self.folder = None
        lay = QVBoxLayout(self)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filter folders...")
        self.filter.setToolTip("Show only folders whose path contains this text.")
        self.filter.textChanged.connect(self._apply)
        lay.addWidget(self.filter)
        self.list = QListWidget()
        self.list.setToolTip("Double-click a folder to pick it.")
        for f in sorted((f for f in folders if f.get("tasks")), key=lambda f: f.get("path") or ""):
            it = QListWidgetItem(f.get("path") or f.get("name"))
            it.setData(Qt.UserRole, f)
            self.list.addItem(it)
        self.list.itemDoubleClicked.connect(lambda it: self._done(it))
        lay.addWidget(self.list, 1)
        btns = QHBoxLayout()
        ok = QPushButton("Pick")
        ok.setToolTip("Use the selected folder.")
        ok.clicked.connect(lambda: self._done(self.list.currentItem()))
        cancel = QPushButton("Cancel")
        cancel.setToolTip("Close without picking.")
        cancel.clicked.connect(self.reject)
        btns.addStretch()
        btns.addWidget(ok)
        btns.addWidget(cancel)
        lay.addLayout(btns)
        self.filter.setFocus()

    def _apply(self, text):
        t = text.lower()
        for i in range(self.list.count()):
            it = self.list.item(i)
            it.setHidden(bool(t) and t not in it.text().lower())

    def _done(self, it):
        if it is not None:
            self.folder = it.data(Qt.UserRole)
            self.accept()


class FuzzyAssignDialog(QDialog):
    """items: the items to guess. folders: AYON folder dicts (with tasks).
    rule: logic.guess_assign.Rule to start with. model: for the parsed variant.
    products_for: callable(folder) -> AYON products of the folder (for picking variants).
    name_profiles: the project's product name templates (logic/product_names.py), so the
        variant is read back correctly ("renderLgtUtils" -> "Utils"); None = guess.

    After exec(): result_assignments() -> [(item, folder, task, variant, by)] for ticked rows,
    by = "user" for rows picked by hand, else "guess"."""

    def __init__(self, items, folders, rule=None, model=None, products_for=None, parent=None,
                 name_profiles=None):
        super().__init__(parent)
        self.setWindowTitle("Guess AYON Folder, Task, Variant")
        self.resize(1300, min(260 + 34 * max(len(items), 4), 820))
        self.items = list(items)
        self.folders = list(folders)
        self.model = model
        self.products_for = products_for
        self.name_profiles = name_profiles
        self.rule = rule or ga.Rule()
        self._products = {}       # folder path -> products (AYON, cached)
        self._picked = {}         # row -> folder chosen by hand
        self._hand_task = set()   # rows whose task / variant was changed by hand
        self._hand_variant = set()  # rows whose variant was picked by hand (kept when spreading)
        self._building = False

        lay = QVBoxLayout(self)
        lay.addWidget(self._rules_box())
        self.lbl_info = QLabel("")
        self.lbl_info.setWordWrap(True)
        self.lbl_info.setToolTip("What the guess is based on.")
        lay.addWidget(self.lbl_info)

        self.table = QTableWidget(len(self.items), len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.setToolTip("One row per item. Pick a folder by hand (or 'Other folder...') and the "
                              "other rows are guessed again the same way.")
        vh = self.table.verticalHeader()  # row numbers: click / Shift+click / Ctrl+click to select rows
        vh.setToolTip("Click, Shift+click or Ctrl+click to select rows, then Tick Selected.")
        vh.setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)  # click / Shift / Ctrl
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        hh = self.table.horizontalHeader()
        self._sort_keys = {}
        self._sort = None  # (column, Qt.SortOrder) last used
        hh.setSectionsClickable(True)
        hh.setSortIndicatorShown(False)
        hh.sectionClicked.connect(self._on_header_clicked)
        for c in (C_USE, C_SCORE, C_BY):
            hh.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        for c, w in ((C_FILE, 240), (C_LABEL, 180), (C_PARTS, 220), (C_TASK, 150), (C_VARIANT, 140)):
            hh.setSectionResizeMode(c, QHeaderView.Interactive)
            self.table.setColumnWidth(c, w)
        hh.setSectionResizeMode(C_FOLDER, QHeaderView.Stretch)
        self._checks, self._folder_combos, self._task_combos, self._variant_combos = [], [], [], []
        for r, item in enumerate(self.items):
            self._build_row(r, item)
        lay.addWidget(self.table, 1)

        btns = QHBoxLayout()
        self.btn_all = QPushButton("Tick All")
        self.btn_all.setToolTip("Tick every row.")
        self.btn_all.clicked.connect(lambda: self._set_all(True))
        self.btn_none = QPushButton("Untick All")
        self.btn_none.setToolTip("Untick every row.")
        self.btn_none.clicked.connect(lambda: self._set_all(False))
        self.btn_tick_sel = QPushButton("Tick Selected")
        self.btn_tick_sel.setToolTip("Tick the selected rows (select rows with click, Shift+click, Ctrl+click).")
        self.btn_tick_sel.clicked.connect(lambda: self._set_selected(True))
        self.btn_untick_sel = QPushButton("Untick Selected")
        self.btn_untick_sel.setToolTip("Untick the selected rows.")
        self.btn_untick_sel.clicked.connect(lambda: self._set_selected(False))
        self.btn_guess = QPushButton("Guess Again")
        self.btn_guess.setToolTip("Guess every row that was not picked by hand again with the rules above.")
        self.btn_guess.clicked.connect(self.regenerate)
        self.btn_assign = QPushButton("Assign")
        self.btn_assign.setObjectName("IngestButton")
        self.btn_assign.setToolTip("Assign the ticked rows to the chosen AYON folder and task (and variant).")
        self.btn_assign.setDefault(True)
        self.btn_assign.clicked.connect(self.accept)
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setToolTip("Leave these items as they are.")
        self.btn_cancel.clicked.connect(self.reject)
        btns.addWidget(self.btn_all)
        btns.addWidget(self.btn_none)
        btns.addSpacing(10)
        btns.addWidget(self.btn_tick_sel)
        btns.addWidget(self.btn_untick_sel)
        btns.addSpacing(10)
        btns.addWidget(self.btn_guess)
        btns.addStretch()
        btns.addWidget(self.btn_assign)
        btns.addWidget(self.btn_cancel)
        lay.addLayout(btns)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self.regenerate)
        self._load_rule_into_controls()
        self.regenerate()
        self._set_all(True)  # opens with every row ticked

    # ------------------------------------------------------------------ rules UI
    def _rule_row(self, grid, row, check, options, tip, extras=()):
        """One rules row: checkbox | radio buttons | field label | field - the fields line up."""
        grid.addWidget(check, row, 0)
        group = QButtonGroup(self)
        box = QHBoxLayout()
        box.setContentsMargins(0, 0, 0, 0)
        for key, text in options:
            rb = QRadioButton(text)
            rb.setProperty("key", key)
            rb.setToolTip(tip)
            group.addButton(rb)
            box.addWidget(rb)
        box.addStretch()
        holder = QWidget()
        holder.setLayout(box)
        grid.addWidget(holder, row, 1)
        for col, w in enumerate(extras, 2):  # (label, field)
            grid.addWidget(w, row, col)
        group.buttonToggled.connect(lambda *_: self._rule_changed())
        check.toggled.connect(lambda *_: self._rule_changed())
        return group

    def _field(self, placeholder, tip, width):
        ed = QLineEdit()
        ed.setPlaceholderText(placeholder)
        ed.setToolTip(tip)
        ed.setFixedWidth(width)
        ed.textChanged.connect(lambda *_: self._rule_changed())
        return ed

    def _rules_box(self):
        box = QGroupBox("Guess rules")
        grid = QGridLayout(box)
        grid.setHorizontalSpacing(12)

        self.chk_folder = QCheckBox("Folder")
        self.chk_folder.setToolTip("Guess the AYON folder. Off: keep the folder chosen in each row.")
        self.ed_groups = self._field(
            "all parts",
            "Which parts of the text to use, space separated: 1 = first, -1 = last; several are joined "
            "(2 3 -> sh010_comp). Empty = try every part.\nParts: file name / label are split at _ - . and "
            "at an uppercase letter between lowercase ones; the path is split at / and \\.", FIELD_W)
        self.grp_folder = self._rule_row(
            grid, 0, self.chk_folder,
            [("file", "File name"), ("label", "Label"), ("path", "Path"), ("rules", "Auto-Assign rules")],
            "Which text the folder name is looked for in.", (self._field_label("Parts:"), self.ed_groups))

        self.chk_task = QCheckBox("Task")
        self.chk_task.setToolTip("Prefer these tasks. Off (or no match): the folder's first task.")
        self.ed_tasks = self._field("e.g. compositing comp",
                                    "Wanted tasks, space separated, case-insensitive; the first one the "
                                    "folder has is used.", FIELD_W)
        self.grp_task = self._rule_row(
            grid, 1, self.chk_task, [("type", "Task type"), ("name", "Task name")],
            "Match the values against the task type or the task name.", (self._field_label("Values:"), self.ed_tasks))

        self.chk_variant = QCheckBox("Variant")
        self.chk_variant.setToolTip("Set the variant too (needed for a successful publish, not for the "
                                    "folder / task).")
        self.ed_variant_value = self._field("item's own", "With 'Variant User': the variant every row "
                                            "gets. Empty: each item's own Variant User (or its parsed variant).",
                                            FIELD_W)
        self.grp_variant = self._rule_row(
            grid, 2, self.chk_variant,
            [("parsed", "Parsed"), ("user", "Variant User"), ("pick", "Pick from AYON task")],
            "Parsed: the item's variant, or the Parts typed here. Variant User: the value typed here "
            "(or the item's own). Pick: the closest variant already published under the task.",
            (self._field_label("Value:"), self.ed_variant_value))
        self.lbl_variant_value = grid.itemAtPosition(2, 2).widget()
        # "Parsed": parts of the same text as the folder (shares the cell with Value)
        self.ed_variant_groups = self._field(
            "item's parsed variant",
            "Which parts of the folder's text make the variant, space separated: 1 = first, -1 = last; "
            "several are joined (2 3 -> plate_bg). The Parts column marks them as {n:...}. "
            "Empty: the item's parsed variant.", FIELD_W)
        self.lbl_variant_groups = self._field_label("Parts:")
        grid.addWidget(self.lbl_variant_groups, 2, 2)
        grid.addWidget(self.ed_variant_groups, 2, 3)
        self.grp_variant.buttonToggled.connect(lambda *_: self._update_variant_fields())

        self.ed_include = self._field("whole project, e.g. /assets/props",
                                      "Guess only folders under this AYON path, e.g. /assets/props "
                                      "(the leading / is added if you leave it out). Empty: the whole project.",
                                      240)
        self.ed_exclude = self._field("e.g. /edit /assets",
                                      "Never guess folders under these AYON paths, space separated.", 240)
        paths_row = QHBoxLayout()
        paths_row.setContentsMargins(0, 0, 0, 0)
        paths_row.addWidget(QLabel("Only under:"))
        paths_row.addWidget(self.ed_include)
        paths_row.addSpacing(16)
        paths_row.addWidget(QLabel("Skip:"))
        paths_row.addWidget(self.ed_exclude)
        paths_row.addStretch()
        paths_w = QWidget()
        paths_w.setLayout(paths_row)
        grid.addWidget(QLabel("AYON paths"), 3, 0)
        grid.addWidget(paths_w, 3, 1, 1, 4)
        grid.setColumnStretch(4, 1)
        return box

    @staticmethod
    def _field_label(text):
        lbl = QLabel(text)
        lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        return lbl

    def _load_rule_into_controls(self):
        self._building = True
        r = self.rule
        self.chk_folder.setChecked(bool(r.folder_on))
        self.chk_task.setChecked(bool(r.task_on))
        self.chk_variant.setChecked(bool(r.variant_on))
        for grp, val in ((self.grp_folder, r.folder_source), (self.grp_task, r.task_mode),
                         (self.grp_variant, r.variant_mode)):
            for b in grp.buttons():
                b.setChecked(b.property("key") == val)
            if grp.checkedButton() is None:
                grp.buttons()[0].setChecked(True)
        self.ed_groups.setText(str(r.folder_groups or ""))
        self.ed_tasks.setText(str(r.task_values or ""))
        self.ed_include.setText(str(r.include_path or ""))
        self.ed_variant_value.setText(str(getattr(r, "variant_value", "") or ""))
        self.ed_variant_groups.setText(str(getattr(r, "variant_groups", "") or ""))
        self._update_variant_fields()
        self.ed_exclude.setText(str(r.exclude_paths or ""))
        self._building = False

    def _rule_from_controls(self):
        key = lambda g: g.checkedButton().property("key") if g.checkedButton() else ""
        return ga.Rule(folder_on=self.chk_folder.isChecked(), folder_source=key(self.grp_folder) or "file",
                       folder_groups=self.ed_groups.text().strip(), task_on=self.chk_task.isChecked(),
                       task_mode=key(self.grp_task) or "type", task_values=self.ed_tasks.text().strip(),
                       variant_on=self.chk_variant.isChecked(), variant_mode=key(self.grp_variant) or "parsed",
                       include_path=self.ed_include.text().strip(), exclude_paths=self.ed_exclude.text().strip(),
                       variant_value=self.ed_variant_value.text().strip(),
                       variant_groups=self.ed_variant_groups.text().strip())

    def _update_variant_fields(self):
        """Parsed -> the Parts field, Variant User -> the Value field, Pick -> neither."""
        b = self.grp_variant.checkedButton()
        mode = b.property("key") if b is not None else "parsed"
        for w, show in ((self.lbl_variant_groups, mode == "parsed"), (self.ed_variant_groups, mode == "parsed"),
                        (self.lbl_variant_value, mode == "user"), (self.ed_variant_value, mode == "user")):
            w.setVisible(show)

    def _rule_changed(self):
        if self._building:
            return
        self.rule = self._rule_from_controls()
        self._timer.start()

    # ------------------------------------------------------------------ rows
    def _build_row(self, r, item):
        chk = QCheckBox()
        chk.setToolTip("Assign this row.")
        holder = QWidget()
        hl = QHBoxLayout(holder)
        hl.setContentsMargins(6, 0, 6, 0)
        hl.addWidget(chk)
        self.table.setItem(r, C_USE, _RowAnchor(r, self._sort_keys))
        self.table.setCellWidget(r, C_USE, holder)
        self._checks.append(chk)
        self._set_text(r, C_FILE, os.path.basename(getattr(item, "file_path", "") or item.label),
                       getattr(item, "file_path", ""))
        self._set_text(r, C_LABEL, str(getattr(item, "label", "") or ""))
        fc = QComboBox()
        fc.setToolTip("The AYON folder - best guess first. 'Other folder...' lists every folder.")
        fc.activated.connect(lambda _i, r=r: self._on_folder_activated(r))
        self.table.setCellWidget(r, C_FOLDER, fc)
        self._folder_combos.append(fc)
        tc = QComboBox()
        tc.setToolTip("The task in that folder.")
        tc.activated.connect(lambda _i, r=r: self._on_task_activated(r))
        self.table.setCellWidget(r, C_TASK, tc)
        self._task_combos.append(tc)
        vc = QComboBox()
        vc.setEditable(True)
        vc.setToolTip("The variant (editable). With 'Pick from AYON task': the variants already published "
                      "under the task.")
        vc.activated.connect(lambda _i, r=r: self._on_variant_activated(r))
        vc.lineEdit().editingFinished.connect(lambda r=r: self._on_variant_edited(r))
        self.table.setCellWidget(r, C_VARIANT, vc)
        self._variant_combos.append(vc)

    # ------------------------------------------------------------------ sorting
    def view_row(self, r):
        """The table row that shows self.items[r] (rows move when sorted)."""
        for v in range(self.table.rowCount()):
            it = self.table.item(v, C_USE)
            if it is not None and it.data(ROW_ROLE) == r:
                return v
        return r

    def item_index(self, v):
        """The index in self.items of table row v."""
        it = self.table.item(v, C_USE)
        return it.data(ROW_ROLE) if it is not None and it.data(ROW_ROLE) is not None else v

    def _sort_key(self, r, c):
        if c == C_USE:
            return (0 if self._checks[r].isChecked() else 1,)
        if c == C_SCORE:
            s, _f = self._current(r)
            return (-(s if s is not None else -1.0),)
        combos = {C_FOLDER: self._folder_combos, C_TASK: self._task_combos, C_VARIANT: self._variant_combos}
        if c in combos:
            text = combos[c][r].currentText()
        else:
            it = self.table.item(self.view_row(r), c)
            text = it.text() if it is not None else ""
        return (text.lower(),)

    def sort_by(self, column, order=Qt.AscendingOrder):
        self._sort_keys.clear()
        self._sort_keys.update({r: self._sort_key(r, column) for r in range(len(self.items))})
        self.table.sortItems(C_USE, order)
        self._sort = (column, order)
        hh = self.table.horizontalHeader()
        hh.setSortIndicatorShown(True)
        hh.setSortIndicator(column, order)

    def _on_header_clicked(self, column):
        order = Qt.AscendingOrder
        if self._sort and self._sort[0] == column and self._sort[1] == Qt.AscendingOrder:
            order = Qt.DescendingOrder
        self.sort_by(column, order)

    def _set_text(self, r, c, text, tip=None, color=None):
        r = self.view_row(r)
        it = QTableWidgetItem(text)
        it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)  # read-only, but rows can be selected
        if tip:
            it.setToolTip(tip)
        if color:
            it.setForeground(QColor(color))
        self.table.setItem(r, c, it)

    def _fill_folder_combo(self, r, guesses, keep=None):
        fc = self._folder_combos[r]
        fc.blockSignals(True)
        fc.clear()
        seen = set()
        if keep is not None:
            fc.addItem(f"{keep.get('path')}   (picked)", (None, keep))
            seen.add(keep.get("path"))
        for s, f in guesses:
            if f.get("path") in seen:
                continue
            seen.add(f.get("path"))
            fc.addItem(f"{f.get('path')}   ({int(round(s * 100))}%)", (s, f))
        fc.addItem(OTHER, None)
        fc.setCurrentIndex(0)
        fc.blockSignals(False)

    def _parts_text(self, item):
        src = self.rule.folder_source
        if src == "rules":
            return (getattr(item, "metadata", None) or {}).get("folder_name", "") or "(no parsed folder)"
        groups = ga.split_groups(ga.source_text(item, src), src)
        idx = set(ga.parse_groups(self.rule.folder_groups))
        vidx = set(ga.parse_groups(self.rule.variant_groups)) if (
            self.rule.variant_on and self.rule.variant_mode == "parsed") else set()
        n = len(groups)
        out = []
        for i, g in enumerate(groups, 1):
            used = i in idx or (i - n - 1) in idx
            var = i in vidx or (i - n - 1) in vidx
            if used and var:
                out.append(f"<{{{i}:{g}}}>")
            elif used:
                out.append(f"<{i}:{g}>")
            elif var:
                out.append(f"{{{i}:{g}}}")
            else:
                out.append(f"[{i}]{g}")
        return " ".join(out)

    def regenerate(self):
        """Guess every row again with the current rule (rows picked by hand keep their folder)."""
        self.rule = self._rule_from_controls()
        for r, item in enumerate(self.items):
            self._set_text(r, C_PARTS, self._parts_text(item),
                           "Parts of the text the folder is looked for in; <n:...> = used by 'Parts'.")
            picked = self._picked.get(r)
            if picked is not None:
                self._fill_folder_combo(r, ga.folder_guesses(item, self.rule, self.folders), keep=picked)
            elif self.rule.folder_on or self._folder_combos[r].count() == 0:
                guesses = ga.folder_guesses(item, self.rule, self.folders)
                self._fill_folder_combo(r, guesses)  # the ticks are the user's: left as they are
            self._refresh_task_and_variant(r)
        self._spread_variants()
        self._update_info()

    def _current(self, r):
        data = self._folder_combos[r].currentData()
        return data if isinstance(data, tuple) else (None, None)

    def _refresh_task_and_variant(self, r):
        s, folder = self._current(r)
        tc, vc = self._task_combos[r], self._variant_combos[r]
        if r not in self._hand_task:
            tc.blockSignals(True)
            tc.clear()
            tasks = (folder or {}).get("tasks") or []
            chosen = ga.pick_task(tasks, self.rule)
            for t in tasks:
                tc.addItem(f"{t.get('name')}  ({t.get('type')})", t)
            if chosen is not None:
                tc.setCurrentIndex([t.get("name") for t in tasks].index(chosen.get("name")))
            tc.blockSignals(False)
            vc.blockSignals(True)
            vc.clear()
            existing = self._existing_variants(folder, chosen) if self.rule.variant_mode == "pick" else []
            v = ga.pick_variant(self.items[r], self.rule, existing, self.model)
            for x in ([v] if v else []) + [e for e in existing if e != v]:
                vc.addItem(x)
            vc.setEnabled(self.rule.variant_on)
            vc.blockSignals(False)
        self._set_text(r, C_SCORE, "" if s is None else f"{int(round(s * 100))}%")
        self._mark_by(r)

    def _spread_variants(self):
        """'Pick from AYON task': the most probable variant per row, by the file name and
        path parts; rows with the same folder, task and version get different variants."""
        if not (self.rule.variant_on and self.rule.variant_mode == "pick"):
            return
        rows = []
        for r, item in enumerate(self.items):
            _s, folder = self._current(r)
            task = self._task_combos[r].currentData()
            if not folder or not isinstance(task, dict):
                continue
            existing = self._existing_variants(folder, task)
            if not existing:
                continue
            parsed = getattr(item, "effective_variant", "") or ""
            key = (folder.get("path"), task.get("name"), str(getattr(item, "effective_version", "")))
            fixed = self._variant_combos[r].currentText() if r in self._hand_variant else None
            rows.append((r, key, ga.variant_scores(item, existing, parsed), fixed))
        chosen = ga.spread_variants(rows)
        for r, key, scores, fixed in rows:
            if r not in chosen:
                continue
            vc = self._variant_combos[r]
            vc.blockSignals(True)
            vc.clear()
            first = chosen[r]
            vc.addItem(first)
            for v in sorted(scores, key=lambda v: (-scores[v], v.lower())):
                if v != first:
                    vc.addItem(v)
            vc.setCurrentIndex(0)
            vc.blockSignals(False)

    def _on_task_activated(self, r):
        """Task picked by hand: the variants of that task, then spread them again."""
        self._hand_task.add(r)
        _s, folder = self._current(r)
        task = self._task_combos[r].currentData()
        if r not in self._hand_variant:
            vc = self._variant_combos[r]
            existing = (self._existing_variants(folder, task)
                        if self.rule.variant_mode == "pick" and isinstance(task, dict) else [])
            v = ga.pick_variant(self.items[r], self.rule, existing, self.model)
            vc.blockSignals(True)
            vc.clear()
            for x in ([v] if v else []) + [e for e in existing if e != v]:
                vc.addItem(x)
            vc.blockSignals(False)
        self._spread_variants()
        self._mark_by(r)

    def _on_variant_activated(self, r):
        self._hand_task.add(r)
        self._hand_variant.add(r)
        self._spread_variants()  # the others of the group move away from this variant
        self._mark_by(r)

    def _on_variant_edited(self, r):
        vc = self._variant_combos[r]
        if vc.currentText() != (vc.itemText(0) if vc.count() else ""):
            self._on_variant_activated(r)

    def _existing_variants(self, folder, task):
        if not folder or not task or self.products_for is None:
            return []
        key = folder.get("path")
        if key not in self._products:
            try:
                self._products[key] = list(self.products_for(folder) or [])
            except Exception:
                self._products[key] = []
        return ga.task_variants(self._products[key], task, self.name_profiles)

    def _mark_by(self, r):
        hand = r in self._picked or r in self._hand_task
        self._set_text(r, C_BY, "picked" if hand else "guess", color="#8fd18f" if hand else "#e6b450")
        if hand:
            self._checks[r].setChecked(True)

    def _on_folder_activated(self, r):
        fc = self._folder_combos[r]
        if fc.currentText() == OTHER:
            dlg = FolderPicker(self.folders, self)
            if not dlg.exec() or dlg.folder is None:
                self.regenerate_row(r)
                return
            folder = dlg.folder
        else:
            folder = (fc.currentData() or (None, None))[1]
            if folder is None:
                return
        self._picked[r] = folder
        self._hand_task.discard(r)
        self._hand_variant.discard(r)
        self.learn_from_picks()

    def regenerate_row(self, r):
        guesses = ga.folder_guesses(self.items[r], self.rule, self.folders)
        self._fill_folder_combo(r, guesses, keep=self._picked.get(r))
        self._refresh_task_and_variant(r)
        self._spread_variants()

    def learn_from_picks(self):
        """Find the folder rule that agrees with the folders picked by hand and guess the rest again."""
        picked = [(self.items[r], f) for r, f in self._picked.items()]
        rule, hits = ga.learn_rule(picked, self.folders, self._rule_from_controls())
        if hits:
            self.rule = rule
            self._load_rule_into_controls()
            self._learned = (hits, len(picked))
        else:
            self._learned = (0, len(picked))
        self.regenerate()

    def _update_info(self):
        src = {"file": "the file name", "label": "the label", "path": "the folder path",
               "rules": "the Auto-Assign rules"}.get(self.rule.folder_source, "")
        parts = f", parts {self.rule.folder_groups}" if self.rule.folder_groups and self.rule.folder_source != "rules" else ""
        text = f"{len(self.items)} item(s) without an exact AYON match. Folder guessed from {src}{parts}."
        usable = ga.allowed_folders(self.folders, self.rule)
        inc = ga.norm_ayon_path(self.rule.include_path)
        if inc or (self.rule.exclude_paths or "").strip():
            text += f"  {sum(1 for f in usable if f.get('tasks'))} folder(s) with tasks to choose from"
            text += f" under {inc}." if inc else "."
            if not any(f.get("tasks") for f in usable):
                text += "  Nothing left - check 'Only under' / 'Skip'."
        learned = getattr(self, "_learned", None)
        if learned and learned[1]:
            text += (f"  The rule agrees with {learned[0]} of the {learned[1]} folder(s) you picked."
                     if learned[0] else "  No rule agrees with the folders you picked - the others keep the "
                                         "rules above.")
        self.lbl_info.setText(text)

    def selected_rows(self):
        return sorted({self.item_index(i.row()) for i in self.table.selectionModel().selectedRows()})

    def _set_selected(self, on):
        for r in self.selected_rows():
            self._checks[r].setChecked(on)

    def _set_all(self, on):
        for chk in self._checks:
            chk.setChecked(on)

    # ------------------------------------------------------------------ result
    def result_assignments(self):
        out = []
        for r, chk in enumerate(self._checks):
            if not chk.isChecked():
                continue
            _s, folder = self._current(r)
            task = self._task_combos[r].currentData()
            if not folder or not task:
                continue
            variant = self._variant_combos[r].currentText().strip() if self.rule.variant_on else None
            by = "user" if (r in self._picked or r in self._hand_task) else "guess"
            out.append((self.items[r], folder, task, variant, by))
        return out
