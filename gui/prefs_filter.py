"""Show only some Preferences: by level (Basic / Advanced / All), by search text,
or only what was changed from the default. Rows are found through logic/schema.py.

Added at the top of the Preferences dialog (gui/prefs_dialog.py). Nothing here
changes a value; it only hides form rows and tabs. Labels of settings that differ
from their default are drawn in orange (QLabel[changed="true"] in style.qss); labels
of Advanced settings are blue (QLabel[level="advanced"]) - orange wins when both apply.
"""
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QLabel, QComboBox, QLineEdit, QCheckBox,
                               QFormLayout, QLayout)

from logic import schema
from gui.tooltips import tip

LEVELS = ("Basic", "Advanced", "All")
_RANK = {"basic": 0, "advanced": 1, "studio": 2}
_MODE_MAX = {"Basic": 0, "Advanced": 1, "All": 2}
# Tabs without schema rows of their own (category presets, grouping definitions)
TAB_LEVEL = {"Stills": "advanced", "File Sequences": "advanced", "Video Containers": "advanced",
             "Other": "advanced", "Grouping": "studio"}


def _widgets_in(item):
    """Every widget inside a layout item (the item may hold a widget or a nested layout)."""
    if item is None:
        return []
    w = item.widget()
    if w is not None:
        return [w]
    lay = item.layout()
    out = []
    if lay is not None:
        for i in range(lay.count()):
            out += _widgets_in(lay.itemAt(i))
    return out


class _Row:
    __slots__ = ("tab", "form", "row", "label", "prefs", "text")

    def __init__(self, tab, form, row, label, prefs, text):
        self.tab, self.form, self.row, self.label, self.prefs, self.text = tab, form, row, label, prefs, text


class PrefsFilter(QWidget):
    def __init__(self, dialog, initial="All", parent=None):
        super().__init__(parent)
        self.dlg = dialog
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 4)
        lay.addWidget(QLabel("Show:"))
        self.combo_level = QComboBox()
        self.combo_level.addItems(LEVELS)
        self.combo_level.setCurrentText(initial if initial in LEVELS else "All")
        lay.addWidget(self.combo_level)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search settings (name, key or help text)...")
        lay.addWidget(self.search, 1)
        self.chk_changed = QCheckBox("Changed only")
        lay.addWidget(self.chk_changed)
        self.lbl_count = QLabel("")
        lay.addWidget(self.lbl_count)
        self.combo_level.setToolTip(tip(
            "Which settings are shown:\nBasic - what artists usually set (project, statuses, folders, "
            "what runs after a scan)\nAdvanced - plus parsing, pairing, thumbnails, AYON items, GUI details\n"
            "All - plus pipeline settings (commands, CSV columns, grouping, tool paths, farm).\n"
            "Hidden settings keep their values.\n"
            "Names of Advanced settings are blue; changed settings are orange."))
        self.search.setToolTip(tip("Show only settings whose name, key or help text contains this text, "
                                   "on every tab."))
        self.chk_changed.setToolTip(tip("Show only settings that differ from their default. Their names are "
                                        "orange everywhere in Preferences."))

        self.rows = self._index()
        self.mark_levels()
        self.mark_changed()
        self.combo_level.currentTextChanged.connect(self.apply)
        self.search.textChanged.connect(self.apply)
        self.chk_changed.toggled.connect(self.apply)
        self.apply()

    # -- index ----------------------------------------------------------------
    def _index(self):
        by_widget = {}
        for p in schema.SCHEMA:
            w = getattr(self.dlg, p.widget, None) if p.widget else None
            if isinstance(w, QWidget):
                by_widget[id(w)] = p
        rows = []
        tabs = self.dlg.tabs
        for t in range(tabs.count()):
            page = tabs.widget(t)
            for form in page.findChildren(QFormLayout):
                for r in range(form.rowCount()):
                    label_item = form.itemAt(r, QFormLayout.LabelRole)
                    field_item = form.itemAt(r, QFormLayout.FieldRole)
                    span_item = form.itemAt(r, QFormLayout.SpanningRole)
                    widgets = _widgets_in(label_item) + _widgets_in(field_item) + _widgets_in(span_item)
                    prefs = []
                    for w in widgets:
                        p = by_widget.get(id(w))
                        if p is not None and p not in prefs:
                            prefs.append(p)
                    label = label_item.widget() if label_item is not None else None
                    words = [getattr(label, "text", lambda: "")() if label else ""]
                    for w in widgets:
                        if hasattr(w, "text") and isinstance(getattr(w, "text")(), str) and not isinstance(w, QLineEdit):
                            words.append(w.text())
                    for p in prefs:
                        words += [p.label, p.key, p.help]
                    rows.append(_Row(t, form, r, label, prefs, " ".join(words).lower()))
        return rows

    # -- level colour ---------------------------------------------------------
    def mark_levels(self):
        """Labels of Advanced settings get level="advanced" (blue in style.qss)."""
        for row in self.rows:
            if row.label is None or not row.prefs:
                continue
            level = min((p.level for p in row.prefs), key=lambda lv: _RANK.get(lv, 1))
            if row.label.property("level") != level:
                row.label.setProperty("level", level)
                row.label.style().unpolish(row.label)
                row.label.style().polish(row.label)

    # -- changed from default ------------------------------------------------
    def mark_changed(self):
        cfg = self.dlg.config or {}
        sec = self.dlg.secrets or {}
        for row in self.rows:
            changed = any(self._is_changed(p, cfg, sec) for p in row.prefs)
            for w in ([row.label] if row.label is not None else []):
                if w.property("changed") != changed:
                    w.setProperty("changed", changed)
                    w.style().unpolish(w)
                    w.style().polish(w)

    @staticmethod
    def _is_changed(p, cfg, sec):
        src = sec if p.section == "Install" else cfg
        if p.key not in src:
            return False
        return src.get(p.key) != p.default

    # -- filtering --------------------------------------------------------------
    def apply(self, *_):
        text = self.search.text().strip().lower()
        max_rank = _MODE_MAX.get(self.combo_level.currentText(), 2)
        changed_only = self.chk_changed.isChecked()
        cfg, sec = self.dlg.config or {}, self.dlg.secrets or {}
        tabs = self.dlg.tabs
        tab_has_rows = {}
        tab_visible_rows = {}
        shown = 0
        for row in self.rows:
            tab_has_rows[row.tab] = True
            if row.prefs:
                rank = min(_RANK.get(p.level, 2) for p in row.prefs)
                ok = rank <= max_rank
                if changed_only:
                    ok = ok and any(self._is_changed(p, cfg, sec) for p in row.prefs)
            else:
                ok = not changed_only  # rows that are not a setting (notes, buttons)
            if text:
                ok = text in row.text and (bool(row.prefs) or not changed_only)
            row.form.setRowVisible(row.row, ok)
            if ok and row.prefs:
                tab_visible_rows[row.tab] = tab_visible_rows.get(row.tab, 0) + 1
                shown += 1
        first_visible = None
        for t in range(tabs.count()):
            name = tabs.tabText(t)
            if t in tab_has_rows and any(r.prefs for r in self.rows if r.tab == t):
                visible = tab_visible_rows.get(t, 0) > 0
            else:
                level = TAB_LEVEL.get(name, "advanced")
                visible = (_RANK[level] <= max_rank) and not text and not changed_only
            tabs.setTabVisible(t, visible)
            if visible and first_visible is None:
                first_visible = t
        if first_visible is not None and not tabs.isTabVisible(tabs.currentIndex()):
            tabs.setCurrentIndex(first_visible)
        self.lbl_count.setText(f"{shown} settings")
