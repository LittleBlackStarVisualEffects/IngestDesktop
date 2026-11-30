"""Inspector: a popup listing every key and value of one item, with search.

Tokens ({label}, {variant}...), metadata ({metadata.width}...) and a few item
fields. Type in Search to filter by key or value (all words must match).
Ctrl+C copies the selected rows as key=value lines. The data is in logic/inspector.py.
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut, QColor
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QCheckBox,
                               QPushButton, QTableWidget, QTableWidgetItem, QHeaderView,
                               QAbstractItemView, QApplication)

from logic.inspector import item_rows, matches

GROUP_COLORS = {"Token": "#e0e0e0", "Metadata": "#8fc7ff", "Item": "#ffa02f"}


class InspectorDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Inspector")
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.resize(760, 640)
        self.item, self.settings, self.rows = None, None, []

        lay = QVBoxLayout(self)
        self.lbl_item = QLabel("")
        self.lbl_item.setWordWrap(True)
        self.lbl_item.setToolTip("The item shown. Select another single item and open the Inspector again "
                                 "to switch.")
        lay.addWidget(self.lbl_item)

        top = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search key or value...")
        self.search.setToolTip("Filter rows: every word must appear in the key or the value (case-insensitive).")
        self.search.textChanged.connect(self._apply_filter)
        self.chk_hide_empty = QCheckBox("Hide empty")
        self.chk_hide_empty.setToolTip("Hide keys without a value.")
        self.chk_hide_empty.toggled.connect(self._apply_filter)
        self.lbl_count = QLabel("")
        self.lbl_count.setToolTip("Rows shown / all rows.")
        top.addWidget(self.search, 1)
        top.addWidget(self.chk_hide_empty)
        top.addWidget(self.lbl_count)
        lay.addLayout(top)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Group", "Key", "Value"])
        self.table.setToolTip("Keys and values of the item. Token keys can be used in templates as written. "
                              "Ctrl+C copies the selected rows.")
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setWordWrap(False)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Interactive)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.setColumnWidth(1, 240)
        lay.addWidget(self.table, 1)

        btns = QHBoxLayout()
        self.btn_copy = QPushButton("Copy Selected")
        self.btn_copy.setToolTip("Copy the selected rows as key=value lines (Ctrl+C).")
        self.btn_copy.clicked.connect(self.copy_selected)
        self.btn_refresh = QPushButton("Refresh")
        self.btn_refresh.setToolTip("Read the item's values again (after edits, AYON assignment, metadata...).")
        self.btn_refresh.clicked.connect(self.refresh)
        self.btn_close = QPushButton("Close")
        self.btn_close.setToolTip("Close the Inspector.")
        self.btn_close.clicked.connect(self.close)
        btns.addWidget(self.btn_copy)
        btns.addWidget(self.btn_refresh)
        btns.addStretch()
        btns.addWidget(self.btn_close)
        lay.addLayout(btns)

        sc = QShortcut(QKeySequence.Copy, self.table)
        sc.setContext(Qt.WidgetWithChildrenShortcut)
        sc.activated.connect(self.copy_selected)

    # ------------------------------------------------------------------
    def show_item(self, item, settings=None):
        self.item, self.settings = item, settings
        self.refresh()
        self.search.setFocus()
        self.search.selectAll()

    def refresh(self):
        if self.item is None:
            return
        label = getattr(self.item, "label", "") or ""
        self.setWindowTitle(f"Inspector - {label}")
        self.lbl_item.setText(f"<b>{label}</b><br><span style='color:#999999'>"
                              f"{getattr(self.item, 'file_path', '') or ''}</span>")
        self.rows = item_rows(self.item, self.settings)
        self.table.setRowCount(len(self.rows))
        for r, (group, key, value) in enumerate(self.rows):
            for c, text in enumerate((group, key, value)):
                cell = QTableWidgetItem(text)
                if c == 0:
                    cell.setForeground(QColor(GROUP_COLORS.get(group, "#e0e0e0")))
                if c == 2:
                    cell.setToolTip(text)
                self.table.setItem(r, c, cell)
        self._apply_filter()

    def _apply_filter(self, *_):
        text, hide = self.search.text(), self.chk_hide_empty.isChecked()
        shown = 0
        for r, row in enumerate(self.rows):
            ok = matches(row, text, hide)
            self.table.setRowHidden(r, not ok)
            shown += ok
        self.lbl_count.setText(f"{shown} / {len(self.rows)}")

    def visible_rows(self):
        return [self.rows[r] for r in range(len(self.rows)) if not self.table.isRowHidden(r)]

    def copy_selected(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes() if not self.table.isRowHidden(i.row())})
        if not rows:
            return
        QApplication.clipboard().setText("\n".join(f"{self.rows[r][1]}={self.rows[r][2]}" for r in rows))
