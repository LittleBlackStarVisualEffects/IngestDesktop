"""Conversion Queue: the review conversions of the scanned items.

One row per item that gets a review (items set to "do not convert" are not listed).
Columns: Thumbnail | Label | Category | Preset | Status | Details | Review File.
Thumbnails are drawn like in the spreadsheet (same picture, aspect kept, same delegate).
Details says what went wrong for failed items (logic/conversion_log.py); double-click a
row or use the context menu > Show Log... for the whole log (command, exit code, the
tool's output). The context menu also converts selected items again, and opens or
reveals the review / source file.
"""
import os

from PySide6.QtCore import Qt, QAbstractTableModel, QModelIndex, Signal, QItemSelection, QItemSelectionModel
from PySide6.QtGui import QColor, QFont, QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QTableView, QHeaderView,
                               QLabel, QCheckBox, QComboBox, QMenu, QPlainTextEdit, QApplication,
                               QAbstractItemView)

from logic import conversion_log

COLUMNS = ["Thumbnail", "Label", "Category", "Preset", "Status", "Details", "Review File"]
C_THUMB, C_LABEL, C_CAT, C_PRESET, C_STATUS, C_DETAILS, C_REVIEW = range(len(COLUMNS))
SOURCE_THUMB_COL = 1  # the spreadsheet's Thumbnail column (logic/image_model.py)

STATUS_COLORS = {  # text colour of the Status cell
    "waiting": "#b0b0b0", "processing": "#ffa02f", "done": "#6fd36f",
    "failed": "#ff6060", "submitted": "#8cc4ff",
}
FILTERS = ["All", "Failed", "Waiting", "Converting", "Done"]


def status_key(status):
    s = str(status or "")
    if s.startswith("processing"):
        return "processing"
    return s


def status_text(status):
    s = str(status or "")
    if s.startswith("processing"):
        pct = s[len("processing"):].strip()
        return f"Converting {pct}".strip()
    return {"waiting": "Waiting", "done": "Done", "failed": "Failed",
            "submitted": "On Deadline"}.get(s, s.capitalize())


class QueueModel(QAbstractTableModel):
    """The main model's items that get a review, as queue rows. Follows the main model."""

    def __init__(self, source, parent=None):
        super().__init__(parent)
        self.source = source
        self.selected_only = False
        self.selected_items = set()
        self.status_filter = "All"
        self.rows = []
        self.rebuild()
        for sig in (source.modelReset, source.layoutChanged, source.rowsInserted, source.rowsRemoved):
            sig.connect(self.rebuild)
        source.dataChanged.connect(self._on_source_changed)

    # -- rows --------------------------------------------------------------------
    def _accepts(self, item):
        if item.review_status == "do not convert":
            return False
        if getattr(item, "is_review", False):
            return False  # a review movie is the review of its footage, not a conversion job
        if self.selected_only and item not in self.selected_items:
            return False
        f = self.status_filter
        key = status_key(item.review_status)
        if f == "Failed":
            return key == "failed"
        if f == "Waiting":
            return key == "waiting"
        if f == "Converting":
            return key == "processing"
        if f == "Done":
            return key in ("done", "submitted")
        return True

    def rebuild(self, *args):
        rows = [it for it in getattr(self.source, "items", []) if self._accepts(it)]
        if rows == self.rows:
            if rows:
                self.dataChanged.emit(self.index(0, 0), self.index(len(rows) - 1, len(COLUMNS) - 1))
            return
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def _on_source_changed(self, *args):
        # a status change can move an item in or out of the filter
        self.rebuild()

    def item_at(self, row):
        return self.rows[row] if 0 <= row < len(self.rows) else None

    def row_of(self, item):
        try:
            return self.rows.index(item)
        except ValueError:
            return -1

    def counts(self):
        out = {"waiting": 0, "processing": 0, "done": 0, "failed": 0, "submitted": 0}
        for it in getattr(self.source, "items", []):
            if it.review_status == "do not convert":
                continue
            k = status_key(it.review_status)
            out[k] = out.get(k, 0) + 1
        return out

    # -- Qt model ----------------------------------------------------------------
    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return COLUMNS[section]
        return None

    def review_path(self, item):
        try:
            return self.source._get_prefs_review_path(item) or ""
        except Exception:
            return ""

    def data(self, index, role=Qt.DisplayRole):
        item = self.item_at(index.row()) if index.isValid() else None
        if item is None:
            return None
        col = index.column()
        if role == Qt.DecorationRole and col == C_THUMB:
            # exactly the spreadsheet's thumbnail (incl. AYON thumbnails)
            try:
                r = self.source.items.index(item)
                return self.source.data(self.source.index(r, SOURCE_THUMB_COL), Qt.DecorationRole)
            except ValueError:
                return getattr(item, "thumbnail", None)
        if role in (Qt.DisplayRole, Qt.EditRole):
            if col == C_LABEL:
                return item.label
            if col == C_CAT:
                return getattr(item, "category", "") or ""
            if col == C_PRESET:
                return getattr(item, "preset_name", "") or ""
            if col == C_STATUS:
                return status_text(item.review_status)
            if col == C_DETAILS:
                return self.details(item)
            if col == C_REVIEW:
                return self.review_path(item)
            return None
        if role == Qt.ForegroundRole and col == C_STATUS:
            return QColor(STATUS_COLORS.get(status_key(item.review_status), "#e0e0e0"))
        if role == Qt.FontRole and col == C_STATUS:
            f = QFont()
            f.setBold(True)
            return f
        if role == Qt.ForegroundRole and col == C_DETAILS and status_key(item.review_status) == "failed":
            return QColor("#ff9090")
        if role == Qt.ToolTipRole:
            if col == C_DETAILS or col == C_STATUS:
                entry = conversion_log.entry_for(item)
                if entry and not entry.get("ok"):
                    return "Double-click (or right-click > Show Log...) for the whole log.\n\n" + \
                        conversion_log.summary(entry)
            if col == C_REVIEW:
                return self.review_path(item)
            if col == C_LABEL:
                return getattr(item, "file_path", "") or ""
        if role == Qt.UserRole:
            return item
        return None

    @staticmethod
    def details(item):
        key = status_key(item.review_status)
        entry = conversion_log.entry_for(item)
        if key == "failed":
            return conversion_log.summary(entry) if entry else "Failed (no log - converted in an earlier session)."
        if key == "processing":
            return "Converting now..."
        if key == "waiting":
            return "Waiting for its turn."
        if key == "submitted":
            jid = getattr(item, "deadline_job_id", "") or ""
            return ("On the farm" + (f" - Deadline job {jid}" if jid else "")
                    + ". Checked every few seconds; Done when the review file is written.")
        if key == "done":
            return conversion_log.summary(entry) if entry else "Review exists."
        return ""


class LogDialog(QDialog):
    """The whole log of one item's last conversion, read-only, copyable."""

    def __init__(self, item, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Conversion Log - {getattr(item, 'label', '')}")
        self.resize(900, 560)
        lay = QVBoxLayout(self)
        entry = conversion_log.entry_for(item)
        head = QLabel()
        head.setWordWrap(True)
        head.setTextInteractionFlags(Qt.TextSelectableByMouse)
        if entry and not entry.get("ok"):
            text = f"<b style='color:#ff6060'>Failed:</b> {conversion_log.summary(entry)}"
            h = conversion_log.hint(entry)
            if h and h != conversion_log.summary(entry):
                text += f"<br><b>Likely cause:</b> {h}"
        elif entry:
            text = f"<b style='color:#6fd36f'>OK:</b> {conversion_log.summary(entry)}"
        else:
            text = "No conversion log for this item yet."
        head.setText(text)
        head.setToolTip("The result in short; the details are below.")
        lay.addWidget(head)
        self.text = QPlainTextEdit(conversion_log.as_text(item, entry))
        self.text.setReadOnly(True)
        self.text.setLineWrapMode(QPlainTextEdit.NoWrap)
        f = QFont("Consolas")
        f.setStyleHint(QFont.Monospace)
        self.text.setFont(f)
        self.text.setToolTip("The command that ran and the last lines the tool printed.")
        lay.addWidget(self.text, 1)
        btns = QHBoxLayout()
        self.btn_copy = QPushButton("Copy Log")
        self.btn_copy.setToolTip("Copy the whole log to the clipboard (e.g. to send to a TD).")
        self.btn_copy.clicked.connect(lambda: QApplication.clipboard().setText(self.text.toPlainText()))
        self.btn_copy_cmd = QPushButton("Copy Command")
        self.btn_copy_cmd.setToolTip("Copy only the command, to try it in a console.")
        self.btn_copy_cmd.setEnabled(bool(entry and entry.get("command")))
        self.btn_copy_cmd.clicked.connect(lambda: QApplication.clipboard().setText((entry or {}).get("command", "")))
        self.btn_close = QPushButton("Close")
        self.btn_close.setToolTip("Close the log.")
        self.btn_close.clicked.connect(self.close)
        btns.addWidget(self.btn_copy)
        btns.addWidget(self.btn_copy_cmd)
        btns.addStretch()
        btns.addWidget(self.btn_close)
        lay.addLayout(btns)


class ConversionQueueDialog(QDialog):
    convertReviewsRequested = Signal()
    convertThumbsRequested = Signal()
    forceConvertReviewsRequested = Signal()
    forceConvertThumbsRequested = Signal()
    convertAgainRequested = Signal(list)   # items
    revealRequested = Signal(list)         # paths
    deadlineRequested = Signal(list)       # items (the selected rows; [] = all)

    def __init__(self, main_model, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Conversion Queue")
        self.resize(1200, 600)
        self._selected_items = set()
        self._log_dialogs = []

        self.layout = QVBoxLayout(self)

        # Summary + filter
        top = QHBoxLayout()
        self.lbl_summary = QLabel("")
        self.lbl_summary.setToolTip("How many reviews are waiting, converting, done and failed.")
        self.combo_filter = QComboBox()
        self.combo_filter.addItems(FILTERS)
        self.combo_filter.setToolTip("Show only the rows with this status (e.g. Failed, to fix them).")
        self.combo_filter.currentTextChanged.connect(self._on_filter_changed)
        self.chk_selected_only = QCheckBox("Selected Only")
        self.chk_selected_only.setToolTip("Show only the items selected in the main window.")
        self.chk_selected_only.setChecked(False)
        self.chk_selected_only.toggled.connect(self._on_selected_only_toggled)
        top.addWidget(self.lbl_summary)
        top.addStretch()
        top.addWidget(QLabel("Show:"))
        top.addWidget(self.combo_filter)
        top.addWidget(self.chk_selected_only)
        self.layout.addLayout(top)

        # Table
        self.table = QTableView()
        self.queue = QueueModel(main_model, self)
        self.proxy = self.queue  # older name (tests, callers)
        self.table.setModel(self.queue)
        from gui.spreadsheet_panel import ScalingDelegate
        self.table.setItemDelegateForColumn(C_THUMB, ScalingDelegate(self.table, is_thumb_col=True))
        self.table.verticalHeader().setDefaultSectionSize(48)
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setWordWrap(False)
        self.table.setToolTip("Double-click a row (or right-click > Show Log...) to see what happened.")
        hh = self.table.horizontalHeader()
        # every column can be resized by hand; the last one takes the spare width
        hh.setSectionResizeMode(QHeaderView.Interactive)
        hh.setStretchLastSection(True)
        hh.setMinimumSectionSize(30)
        for c, w in ((C_THUMB, 90), (C_LABEL, 220), (C_CAT, 90), (C_PRESET, 120), (C_STATUS, 90),
                     (C_DETAILS, 260), (C_REVIEW, 260)):
            self.table.setColumnWidth(c, w)
        self._fitted_columns = False  # fitted to the content once, when rows first arrive
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._on_context_menu)
        self.table.doubleClicked.connect(lambda idx: self.show_log(self.queue.item_at(idx.row())))
        sc = QShortcut(QKeySequence.Copy, self.table)
        sc.setContext(Qt.WidgetWithChildrenShortcut)
        sc.activated.connect(self._copy_selected_logs)
        self.layout.addWidget(self.table, 1)

        # Controls
        self.controls = QHBoxLayout()
        self.btn_convert_reviews = QPushButton("Convert Reviews")
        self.btn_convert_reviews.setObjectName("IngestButton")
        self.btn_convert_reviews.setMinimumHeight(36)
        self.btn_convert_reviews.setToolTip("Convert the reviews that are waiting (existing ones are skipped).")
        self.btn_convert_reviews.clicked.connect(self.convertReviewsRequested.emit)
        self.btn_force_convert_reviews = QPushButton("Force convert Reviews")
        self.btn_force_convert_reviews.setMinimumHeight(36)
        self.btn_force_convert_reviews.setToolTip("Convert all reviews again, overwriting existing review files.")
        self.btn_force_convert_reviews.clicked.connect(self.forceConvertReviewsRequested.emit)
        self.btn_convert_thumbs = QPushButton("Convert Thumbnails")
        self.btn_convert_thumbs.setMinimumHeight(36)
        self.btn_convert_thumbs.setToolTip("Make the missing thumbnails.")
        self.btn_convert_thumbs.clicked.connect(self.convertThumbsRequested.emit)
        self.btn_force_convert_thumbs = QPushButton("Force convert Thumbnails")
        self.btn_force_convert_thumbs.setMinimumHeight(36)
        self.btn_force_convert_thumbs.setToolTip("Make all thumbnails again, overwriting existing ones.")
        self.btn_force_convert_thumbs.clicked.connect(self.forceConvertThumbsRequested.emit)
        self.btn_deadline = QPushButton("Process Reviews on Deadline")
        self.btn_deadline.setMinimumHeight(36)
        self.btn_deadline.setToolTip("Send the reviews of the selected rows (all rows when none is selected) "
                                     "to the Deadline farm. The farm is then checked every few seconds and "
                                     "finished reviews show up by themselves.")
        self.btn_deadline.clicked.connect(lambda: self.deadlineRequested.emit(self.selected_queue_items()))
        self.btn_check_existing = QPushButton("Check existing")
        self.btn_check_existing.setMinimumHeight(36)
        self.btn_check_existing.setToolTip("Mark items whose review file already exists on disk as Done "
                                           "(e.g. after a farm render).")
        self.btn_check_existing.clicked.connect(self.check_existing_reviews)
        self.btn_pause = QPushButton("Pause")
        self.btn_pause.setToolTip("Pause / resume the review conversions.")
        self.btn_restart = QPushButton("Restart")
        self.btn_restart.setToolTip("Set every listed review back to Waiting and convert again.")
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setToolTip("Stop the running conversions and close the queue.")
        self.btn_cancel.clicked.connect(self.reject)

        self.controls.addWidget(self.btn_convert_reviews)
        self.controls.addWidget(self.btn_force_convert_reviews)
        self.controls.addSpacing(10)
        self.controls.addWidget(self.btn_convert_thumbs)
        self.controls.addWidget(self.btn_force_convert_thumbs)
        self.controls.addSpacing(10)
        self.controls.addWidget(self.btn_deadline)
        self.controls.addSpacing(10)
        self.controls.addWidget(self.btn_check_existing)
        self.controls.addStretch()
        self.controls.addWidget(self.btn_pause)
        self.controls.addWidget(self.btn_restart)
        self.controls.addWidget(self.btn_cancel)
        self.layout.addLayout(self.controls)

        self.lbl_status = QLabel("Status: Waiting")
        self.lbl_status.setToolTip("What the queue is doing now.")
        self.layout.addWidget(self.lbl_status)

        self._keep_selection = []
        self.queue.modelAboutToBeReset.connect(
            lambda: setattr(self, "_keep_selection", self.selected_queue_items()))
        self.queue.modelReset.connect(self._after_change)
        self.queue.dataChanged.connect(lambda *a: self._update_summary())
        self._after_change()

    # -- state -------------------------------------------------------------------
    def _after_change(self):
        self._update_summary()
        if not getattr(self, "_fitted_columns", True) and self.queue.rowCount() > 0:
            # once: narrow columns fit their content; after that the user's widths stay
            self._fitted_columns = True
            for c in (C_THUMB, C_CAT, C_PRESET, C_STATUS):
                self.table.resizeColumnToContents(c)
        keep = [it for it in getattr(self, "_keep_selection", []) if it in self.queue.rows]
        if keep:  # the rows changed (filter, new items): keep what the user had selected
            selection = QItemSelection()
            for it in keep:
                r = self.queue.row_of(it)
                selection.select(self.queue.index(r, 0), self.queue.index(r, len(COLUMNS) - 1))
            self.table.selectionModel().select(selection, QItemSelectionModel.ClearAndSelect)
        else:
            self.update_table_selection()

    def _update_summary(self):
        c = self.queue.counts()
        parts = [f"<span style='color:{STATUS_COLORS['waiting']}'>{c.get('waiting', 0)} waiting</span>",
                 f"<span style='color:{STATUS_COLORS['processing']}'>{c.get('processing', 0)} converting</span>",
                 f"<span style='color:{STATUS_COLORS['done']}'>{c.get('done', 0)} done</span>",
                 f"<span style='color:{STATUS_COLORS['failed']}'><b>{c.get('failed', 0)} failed</b></span>"]
        if c.get("submitted"):
            parts.append(f"<span style='color:{STATUS_COLORS['submitted']}'>{c['submitted']} on Deadline</span>")
        self.lbl_summary.setText("  ·  ".join(parts))

    def _on_filter_changed(self, text):
        self.queue.status_filter = text
        self.queue.rebuild()

    def set_selected_items(self, selected_items):
        self._selected_items = set(selected_items) if selected_items else set()
        self.queue.selected_items = self._selected_items
        self.queue.selected_only = self.chk_selected_only.isChecked()
        self.queue.rebuild()
        self.update_table_selection()

    def _on_selected_only_toggled(self, checked):
        self.queue.selected_only = checked
        self.queue.selected_items = self._selected_items
        self.queue.rebuild()

    def update_table_selection(self):
        sel_model = self.table.selectionModel()
        if not self._selected_items or not sel_model:
            return
        selection = QItemSelection()
        for r, item in enumerate(self.queue.rows):
            if item in self._selected_items:
                selection.select(self.queue.index(r, 0), self.queue.index(r, len(COLUMNS) - 1))
        sel_model.select(selection, QItemSelectionModel.ClearAndSelect)

    def selected_queue_items(self):
        sm = self.table.selectionModel() if hasattr(self, "table") else None
        if sm is None:
            return []
        rows = sorted({i.row() for i in sm.selectedRows()})
        return [self.queue.item_at(r) for r in rows if self.queue.item_at(r) is not None]

    def set_queue_status(self, text):
        self.lbl_status.setText(f"Status: {text}")

    def set_pause_text(self, is_paused):
        self.btn_pause.setText("Resume" if is_paused else "Pause")

    # -- context menu / log ------------------------------------------------------
    def _on_context_menu(self, pos):
        idx = self.table.indexAt(pos)
        if idx.isValid() and not self.table.selectionModel().isRowSelected(idx.row(), QModelIndex()):
            self.table.selectRow(idx.row())
        items = self.selected_queue_items()
        menu = QMenu(self)
        act_log = QAction("Show Log...", self)
        act_log.setEnabled(len(items) == 1)
        act_log.triggered.connect(lambda: self.show_log(items[0]))
        menu.addAction(act_log)
        act_copy = QAction("Copy Log\tCtrl+C", self)
        act_copy.setEnabled(bool(items))
        act_copy.triggered.connect(self._copy_selected_logs)
        menu.addAction(act_copy)
        menu.addSeparator()
        act_again = QAction("Convert Again" if len(items) != 1 else "Convert Again (this item)", self)
        act_again.setEnabled(bool(items))
        act_again.triggered.connect(lambda: self.convertAgainRequested.emit(items))
        menu.addAction(act_again)
        menu.addSeparator()
        reviews = [p for p in (self.queue.review_path(it) for it in items) if p]
        act_open = QAction("Open Review File", self)
        act_open.setEnabled(any(os.path.isfile(p) for p in reviews))
        act_open.triggered.connect(lambda: self._open_first(reviews))
        menu.addAction(act_open)
        act_rev_review = QAction("Reveal Review File", self)
        act_rev_review.setEnabled(bool(reviews))
        act_rev_review.triggered.connect(lambda: self.revealRequested.emit(reviews))
        menu.addAction(act_rev_review)
        sources = [getattr(it, "file_path", "") for it in items if getattr(it, "file_path", "")]
        act_rev_src = QAction("Reveal Source File", self)
        act_rev_src.setEnabled(bool(sources))
        act_rev_src.triggered.connect(lambda: self.revealRequested.emit(sources))
        menu.addAction(act_rev_src)
        self._exec_menu(menu, self.table.viewport().mapToGlobal(pos))

    def _exec_menu(self, menu, global_pos):
        """Separate so tests can capture the menu without a popup."""
        menu.exec(global_pos)

    @staticmethod
    def _open_first(paths):
        for p in paths:
            if os.path.isfile(p):
                os.startfile(p)
                return

    def show_log(self, item):
        if item is None:
            return None
        dlg = LogDialog(item, self)
        self._log_dialogs = [d for d in self._log_dialogs if d.isVisible()] + [dlg]
        dlg.show()
        return dlg

    def _copy_selected_logs(self):
        items = self.selected_queue_items()
        if items:
            QApplication.clipboard().setText(("\n\n" + "-" * 60 + "\n\n").join(
                conversion_log.as_text(it) for it in items))

    # -- actions -----------------------------------------------------------------
    def check_existing_reviews(self):
        source_model = self.queue.source
        count = 0
        for item in source_model.items:
            if item.review_status != "do not convert":
                review_path = self.queue.review_path(item)
                if review_path and os.path.exists(review_path) and item.review_status != "done":
                    item.review_status = "done"
                    count += 1
        if count > 0:
            source_model.layoutChanged.emit()
        self.set_queue_status(f"Checked existing. Updated {count} review(s) to 'done'.")
