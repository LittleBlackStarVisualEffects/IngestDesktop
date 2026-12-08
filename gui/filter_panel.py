import os
import re
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QPushButton, QLineEdit, 
                             QHBoxLayout, QLabel, QSpinBox, QTreeView, QFileSystemModel, 
                             QButtonGroup, QComboBox, QAbstractItemView, QCheckBox,
                             QStyledItemDelegate, QStyleOptionViewItem, QStyle, QApplication)
from PySide6.QtCore import Signal, Qt, QDir, QSortFilterProxyModel, QItemSelectionModel, QModelIndex, QRect, QTimer
from PySide6.QtGui import QColor, QStandardItemModel, QStandardItem, QPalette, QFont, QPen, QIcon, QPixmap, QPainter, QShortcut, QKeySequence
from utils import strip_sequence_counter, get_version_from_name, get_sequence_counter
from logic.image_model import parse_version_folder
from gui.qt_compat import refilter

def get_review_icon(review_status, ingest_status="unknown"):
    cache_key = (review_status, ingest_status)
    if not hasattr(get_review_icon, "_cache"):
        get_review_icon._cache = {}
    if cache_key in get_review_icon._cache:
        return get_review_icon._cache[cache_key]
        
    color_map = {
        "done": QColor("#44ff44"), # green
        "failed": QColor("#ff4444"), # red
        "processing": QColor("#ffaa00"), # orange
        "waiting": QColor("#ffaa00"), # orange
    }
    r_color = QColor("#888888") # default gray
    for status, color in color_map.items():
        if review_status == status or (isinstance(review_status, str) and review_status.startswith(status)):
            r_color = color
            break
            
    has_indicator = ingest_status in ["OK", "Failed"]
    w = 28 if has_indicator else 16
    
    pixmap = QPixmap(w, 16)
    pixmap.fill(Qt.transparent)
    
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.TextAntialiasing)
    
    x_offset = 0
    if has_indicator:
        painter.save()
        if ingest_status == "OK":
            pen = QPen(QColor("#4caf50"), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            painter.setPen(pen)
            painter.drawLine(2, 8, 5, 11)
            painter.drawLine(5, 11, 10, 4)
        else:
            pen = QPen(QColor("#f44336"), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            painter.setPen(pen)
            painter.drawLine(2, 4, 10, 12)
            painter.drawLine(2, 12, 10, 4)
        painter.restore()
        x_offset = 12
        
    font = QFont("Arial", 11, QFont.Bold)
    painter.setFont(font)
    painter.setPen(r_color)
    painter.drawText(x_offset, 0, 16, 16, Qt.AlignCenter, "R")
    painter.end()
    
    icon = QIcon(pixmap)
    get_review_icon._cache[cache_key] = icon
    return icon

CHECK_ROLE = Qt.UserRole + 50  # "error" / "warning" / None: failed preset checks of the file
CHECK_COLORS = {"error": "#ff3b30", "warning": "#ff9800"}


class CheckFrameDelegate(QStyledItemDelegate):
    """A thin red / orange frame around the name of a file whose checks failed (Error /
    Warning) - only while the row is not selected (the selection colour shows then)."""

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        state = index.data(CHECK_ROLE) if index.column() == 0 else None
        if not state or (option.state & QStyle.State_Selected):
            return
        painter.save()
        painter.setPen(QPen(QColor(CHECK_COLORS[state]), 1))
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(option.rect.adjusted(0, 0, -1, -1))
        painter.restore()


class TagColorProxyModel(QSortFilterProxyModel):
    def __init__(self, main_model, parent=None):
        super().__init__(parent)
        self.main_model = main_model
        
        # Ignore filter state
        self._ignore_enabled = True
        self._ignore_text = ""
        self._ignore_patterns = []

        # Current filter state for coloring
        self._search_text = ""
        self._age_limit = 0
        self.show_thumbs = True        # "Display Thumbnails": small pictures next to the files
        self.show_thumb_files = False  # "Thumbs" toggle: list the thumbnail files themselves
        self._thumb_icons = {}
        self._thumb_files = {}         # abs path of a thumbnail file -> its item
        self._age_enabled = False
        
        # Sequence settings
        self.detect_sequences = True
        self.version_regex = r"([._]v|v)(\d+)"
        
        # Extra filters
        self.files_only = True
        self.v_stack = False
        self.show_reviews = False  # "Reviews" toggle at the bottom of the panel (off by default)
        
        # Fast lookup: normalized_abs_path -> (is_tagged, age_minutes, label)
        self._path_info = {}
        self._sequence_map = {} # (dir, base, ext, ver) -> item
        self._path_to_item = {} # abs_path -> ImageItem
        self._rebuild_cache()
        
        self.main_model.dataChanged.connect(self._on_model_data_changed)
        self.main_model.modelReset.connect(self._rebuild_cache)
        self.main_model.rowsInserted.connect(self._rebuild_cache)
        self.main_model.rowsRemoved.connect(self._rebuild_cache)
        self.main_model.layoutChanged.connect(self._rebuild_cache)

    def set_ignore_filter(self, ignore_text, ignore_enabled=True):
        self._ignore_enabled = ignore_enabled
        self._ignore_text = ignore_text
        self._ignore_patterns = [p.strip().lower() for p in ignore_text.split() if p.strip()]
        refilter(self)

    def set_filters(self, search_text, age_limit, age_enabled):
        self._search_text = search_text.lower()
        self._age_limit = age_limit
        self._age_enabled = age_enabled
        refilter(self) # Triggers data redraw

    def _thumb_icon(self, abs_path):
        """Thumbnail of the item at abs_path, aspect kept in a 64x36 box, with the review
        status 'R' (and ingest mark) in the corner. None when the item has no thumbnail."""
        item = self._path_to_item.get(abs_path) or self._thumb_files.get(abs_path)
        pix = getattr(item, "thumbnail", None) if item is not None else None
        if pix is None or pix.isNull():
            return None
        info = self._path_info.get(abs_path) or ()
        review = info[3] if len(info) > 3 else ""
        ingest = info[5] if len(info) > 5 else "unknown"
        key = (pix.cacheKey(), review, ingest)
        icon = self._thumb_icons.get(abs_path)
        if icon is not None and icon[0] == key:
            return icon[1]
        w, h = FilterPanel.THUMB_ICON
        canvas = QPixmap(w, h)
        canvas.fill(Qt.transparent)
        p = QPainter(canvas)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        scaled = pix.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        p.drawPixmap((w - scaled.width()) // 2, (h - scaled.height()) // 2, scaled)
        if review and review != "do not convert":
            badge = get_review_icon(review, ingest).pixmap(28, 16)
            p.fillRect(0, 0, badge.width(), badge.height(), QColor(0, 0, 0, 150))
            p.drawPixmap(0, 0, badge)
        p.end()
        result = QIcon(canvas)
        self._thumb_icons[abs_path] = (key, result)
        return result

    def set_extra_filters(self, files_only=True, v_stack=False, sequences=True, show_reviews=None,
                          show_thumb_files=None):
        self.files_only = files_only
        self.v_stack = v_stack
        self.detect_sequences = sequences
        if show_reviews is not None:
            self.show_reviews = show_reviews
        if show_thumb_files is not None:
            self.show_thumb_files = show_thumb_files
        self._rebuild_cache()

    def hides_item(self, item):
        """Review movies are listed only while the Reviews toggle is on; categories switched
        off by the category toggles are not listed (reviews never by category)."""
        if not self.show_reviews and getattr(item, "is_review", False):
            return True
        hidden = getattr(self.main_model, "hidden_by_category", None)
        return bool(hidden and hidden(item))

    def _rebuild_cache(self):
        self._path_info = {}
        self._sequence_map = {}
        self._max_version_map = {} # (dir, base, ext) -> max_version
        self._path_to_item = {} # abs_path -> ImageItem
        self._thumb_files = {}  # filled below only while the Thumbs toggle is on
        
        for item in self.main_model.items:
            if self.hides_item(item):
                continue  # review movie (incl. ones paired with footage) while Reviews is off
            abs_path = os.path.normpath(os.path.abspath(item.file_path))
            self._path_to_item[abs_path] = item
            if getattr(self, "show_thumb_files", False):
                for t in {getattr(item, "conversion_thumb_path", "") or "",
                          (item.metadata or {}).get("paired_thumbnail") or ""}:
                    if t and os.path.isfile(t):
                        self._thumb_files[os.path.normpath(os.path.abspath(t))] = item
            self._path_info[abs_path] = (item.is_tagged, item.age_minutes, item.label, item.review_status, item.filename, getattr(item, "ingest_status", "unknown"))
            
            directory = os.path.dirname(abs_path)
            filename = os.path.basename(abs_path)
            version = get_version_from_name(filename, self.version_regex)
            name_no_ver = re.sub(self.version_regex, "", filename, flags=re.IGNORECASE)
            ext = os.path.splitext(filename)[1].lower()
            
            parent_dir, folder_ver = parse_version_folder(directory, self.version_regex)
            directory_key = parent_dir if parent_dir is not None else directory
            
            # For Version Stack
            if version is not None:
                base_key = (directory_key, name_no_ver, ext)
                if base_key not in self._max_version_map or version > self._max_version_map[base_key]:
                    self._max_version_map[base_key] = version
            
            if self.detect_sequences and item.is_sequence:
                if get_sequence_counter(name_no_ver):
                    base_name = strip_sequence_counter(name_no_ver)
                    key = (directory_key, base_name, ext, version)
                    self._sequence_map[key] = item
                
        refilter(self)

    def _get_item_info(self, source_index):
        """Returns (abs_path, is_dir, is_scene) for an index."""
        model = self.sourceModel()
        if hasattr(model, "filePath"):
            return os.path.normpath(os.path.abspath(model.filePath(source_index))), model.isDir(source_index), False
        
        # QStandardItemModel (Flat view)
        is_scene = source_index.data(Qt.UserRole + 1)
        if is_scene:
            return None, False, True
            
        path = source_index.data(Qt.UserRole)
        return (os.path.normpath(os.path.abspath(path)) if path else None), False, False

    def _on_model_data_changed(self, tl, br):
        self._rebuild_cache()

    def filterAcceptsRow(self, source_row, source_parent):
        source_model = self.sourceModel()
        idx = source_model.index(source_row, 0, source_parent)
        abs_path, is_dir, is_scene = self._get_item_info(idx)
        
        # When Files Only is OFF, display ONLY non-file scene items (backdrops, text notes)
        if not self.files_only:
            return is_scene
            
        # Files Only is ON: hide all scene items
        if is_scene:
            return False
            
        # thumbnail files of items: listed only while the Thumbs toggle is on
        if abs_path and not is_dir and abs_path in self._thumb_files:
            return not (self._ignore_enabled and self._ignore_patterns
                        and any(pat in abs_path.lower() for pat in self._ignore_patterns))
        file_name = source_model.fileName(idx) if hasattr(source_model, "fileName") else source_model.data(idx)
        if file_name and str(file_name).lower().endswith(("_thumbnail.png", "_thumbnail.jpg")):
            return False

        if self._ignore_enabled and self._ignore_patterns and abs_path:
            abs_path_lower = os.path.normpath(os.path.abspath(abs_path)).lower()
            if any(pat in abs_path_lower for pat in self._ignore_patterns):
                return False

        # Files Only logic
        if self.files_only and not is_dir:
            if not abs_path or abs_path not in self._path_info:
                return False
            
        if is_dir and abs_path:
            parent_dir, folder_ver = parse_version_folder(abs_path, self.version_regex)
            if parent_dir is not None:
                if self.v_stack:
                    parent_dir_lower = parent_dir.lower()
                    has_active_stack = False
                    should_show = False
                    for key, stack in self.main_model.version_stacks.items():
                        for it in stack["items"]:
                            it_dir = os.path.dirname(os.path.abspath(it.file_path))
                            it_parent = os.path.dirname(it_dir)
                            if os.path.normpath(it_parent).lower() == parent_dir_lower:
                                has_active_stack = True
                                if folder_ver == stack["picked"]:
                                    should_show = True
                                    break
                        if should_show:
                            break
                    if has_active_stack and not should_show:
                        return False

        if not is_dir and abs_path:
            directory = os.path.dirname(abs_path)
            filename = os.path.basename(abs_path)
            version = get_version_from_name(filename, self.version_regex)
            name_no_ver = re.sub(self.version_regex, "", filename, flags=re.IGNORECASE)
            ext = os.path.splitext(filename)[1].lower()
 
            # Version Stack logic
            if self.v_stack:
                item = self._path_to_item.get(abs_path)
                if item:
                    if not self.main_model.is_item_visible_by_v_stack(item, True):
                        return False
 
            # Sequence logic
            if self.detect_sequences:
                if get_sequence_counter(name_no_ver):
                    base_name = strip_sequence_counter(name_no_ver)
                    key = (directory, base_name, ext, version)
                    if key in self._sequence_map:
                        item = self._sequence_map[key]
                        item_abs_path = os.path.normpath(os.path.abspath(item.file_path))
                        if abs_path != item_abs_path:
                            return False
                    
        return super().filterAcceptsRow(source_row, source_parent)

    PARTNER_COLOR = "#64d8cb"  # files paired with the one selected file

    def data(self, index, role=Qt.DisplayRole):
        """Base data, plus the pairing marks: with one file selected its paired thumbnail
        and review files get a dot and a teal name (FilterPanel._update_pair_indicator)."""
        partners = getattr(self, "_partners", None)
        if partners and role in (Qt.DisplayRole, Qt.ForegroundRole, Qt.ToolTipRole, Qt.FontRole):
            abs_path, is_dir, is_scene = self._get_item_info(self.mapToSource(index))
            kind = partners.get(abs_path) if (abs_path and not is_dir and not is_scene) else None
            if kind:
                paired = kind in ("thumbnail", "review", "group review")
                if role == Qt.DisplayRole:
                    return ("\u25cf " if paired else "\u25cb ") + str(self._base_data(index, role) or "")
                if role == Qt.ForegroundRole:
                    return QColor(self.PARTNER_COLOR if paired else "#8fb3ad")
                if role == Qt.ToolTipRole:
                    return {"thumbnail": "Thumbnail paired by name with the selected file (Unpair Thumbnail)",
                            "review": "Review paired by name with the selected file (Unpair Review)",
                            "generated thumbnail": "Thumbnail made for the selected file",
                            "generated review": "Review made for the selected file",
                            "group review": "Review movie of the selected file's group (same Group By) "
                                            "(Unpair Review)",
                            }.get(kind, kind)
                if role == Qt.FontRole:
                    f = QFont()
                    f.setBold(True)
                    return f
        if role in (Qt.ToolTipRole, CHECK_ROLE) and index.column() == 0:
            state, tip = self._check_state(index)
            if role == CHECK_ROLE:
                return state
            if tip:
                return tip
        return self._base_data(index, role)

    def _check_state(self, index):
        """("error" / "warning" / None, tooltip) of the file's item - failed preset checks
        (logic/checks.py)."""
        abs_path, is_dir, is_scene = self._get_item_info(self.mapToSource(index))
        if not abs_path or is_dir or is_scene:
            return None, ""
        item = self._path_to_item.get(abs_path)
        if item is None:
            return None, ""
        from logic.image_model import check_messages
        if getattr(item, "check_errors", None):
            return "error", check_messages(item)
        if getattr(item, "check_warnings", None):
            return "warning", check_messages(item)
        return None, ""

    def _base_data(self, index, role=Qt.DisplayRole):
        if role == Qt.DisplayRole:
            source_index = self.mapToSource(index)
            abs_path, is_dir, is_scene = self._get_item_info(source_index)
            
            if not is_dir and abs_path:
                item = self._path_to_item.get(abs_path)
                if item:
                    if getattr(item, "is_ayon_item", False):
                        return item.label or item.filename
                        
                    key = self.main_model.get_version_stack_key(item)
                    stack = self.main_model.version_stacks.get(key)
                    
                    if self.v_stack and stack and len(stack["items"]) > 1:
                        filename = os.path.basename(abs_path)
                        name_no_ver = re.sub(self.version_regex, "", filename, flags=re.IGNORECASE)
                        ext = os.path.splitext(filename)[1].lower()
                        
                        display_name = ""
                        if self.detect_sequences and item.is_sequence:
                            if get_sequence_counter(name_no_ver):
                                base_name = strip_sequence_counter(name_no_ver)
                                display_name = f"{base_name}[{item.frame_start}-{item.frame_end}]{ext}"
                        
                        if not display_name:
                            display_name = name_no_ver
                            
                        return f"{display_name} <{stack['min']}-{stack['max']}>@{stack['picked']}"
                    
                    elif self.detect_sequences and item.is_sequence:
                        filename = os.path.basename(abs_path)
                        name_no_ver = re.sub(self.version_regex, "", filename, flags=re.IGNORECASE)
                        ext = os.path.splitext(filename)[1].lower()
                        if get_sequence_counter(name_no_ver):
                            display_name = strip_sequence_counter(filename)
                            return f"{display_name}[{item.frame_start}-{item.frame_end}]{ext}"

        if role == Qt.DecorationRole:
            source_index = self.mapToSource(index)
            abs_path, is_dir, is_scene = self._get_item_info(source_index)
            if self.show_thumbs and abs_path and not is_dir and not is_scene:
                icon = self._thumb_icon(abs_path)
                if icon is not None:
                    return icon
            if abs_path and not is_dir and not is_scene:
                info = self._path_info.get(abs_path)
                if info and len(info) >= 4:
                    review_status = info[3]
                    ingest_status = info[5] if len(info) > 5 else "unknown"
                    if review_status and review_status != "do not convert":
                        return get_review_icon(review_status, ingest_status)

        if role == Qt.ForegroundRole:
            source_index = self.mapToSource(index)
            abs_path, is_dir, is_scene = self._get_item_info(source_index)
            if abs_path and abs_path in self._thumb_files:
                return QColor("#9e9e9e")  # a thumbnail file (Thumbs toggle): muted
            
            if is_scene:
                return QColor("#00bcd4") # Cyan for scene items
            
            if abs_path and abs_path in self._path_info:
                item = self._path_to_item.get(abs_path)
                if item and getattr(item, "is_ayon_item", False):
                    return QColor("#00bcd4") # Cyan for AYON items
                if item and getattr(item, "pair_main", None) is not None and item.is_tagged:
                    return QColor("#ff00ff") # Magenta for paired reviews

                info = self._path_info[abs_path]
                is_tagged, age_min, label, review_status, filename = info[0], info[1], info[2], info[3], info[4]
                
                # Check filter match: search label or whole file name (including extension)
                matches_search = (not self._search_text or 
                                  self._search_text in label.lower() or 
                                  self._search_text in filename.lower())
                # live age from the item (the cache is built before ages are refreshed)
                if item is not None:
                    age_min = item.age_minutes
                matches_age = not self._age_enabled or (age_min < self._age_limit)
                matches_filters = matches_search and matches_age
                
                if matches_filters:
                    if is_tagged:
                        return QColor("#ffffff") # White
                    else:
                        return QColor("#ff4444") # Red
                else:
                    if is_tagged:
                        return QColor("#888888") # Gray
                    else:
                        return QColor("#800000") # Dark Red
            else:
                # Default for folders or items not in model
                return QColor("#aaaaaa")
        
        return super().data(index, role)



class FilterPanel(QWidget):
    search_changed = Signal(str)
    ignore_changed = Signal(str, bool) # text, enabled
    age_changed = Signal(int, str, bool) # value, units, enabled
    folder_selected = Signal(str)
    rename_to_label_requested = Signal(list) # list of paths
    sequences_toggled = Signal(bool)
    toggles_changed = Signal()
    selection_changed = Signal(object, object)
    delete_scene_items_requested = Signal(list) # list of UUIDs
    edit_scene_item_requested = Signal(str) # UUID
    move_front_back_requested = Signal(str, list) # direction ("front"/"back"), list of paths
    change_version_requested = Signal(object, int) # item, new_version
    unpair_requested = Signal(object)  # list of (main item, review item)
    reset_pairing_requested = Signal(list)  # file paths ([] = every file of the source folder)
    pair_requested = Signal(object)  # list of (main item, review item) to pair again
    unpair_thumbnail_requested = Signal(object)  # list of items whose paired thumbnail is dropped
    categories_changed = Signal(list)  # category kinds switched off
    set_review_requested = Signal(object, object)  # main item, review item (two clicked files)
    set_thumbnail_requested = Signal(object, str)  # main item, thumbnail file path

    def __init__(self, main_model, parent=None):
        super().__init__(parent)
        self.main_model = main_model
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)

        # Search Filter
        search_layout = QHBoxLayout()
        self.chk_search = QCheckBox("Search:")
        self.chk_search.setChecked(True)
        self.chk_search.toggled.connect(self._on_search_change)
        search_layout.addWidget(self.chk_search)
        
        self.search_bar = QLineEdit()
        self.search_bar.setPlaceholderText("filter by file name")
        self.search_bar.setMaxLength(20)
        self.search_bar.textChanged.connect(self._on_search_change)
        search_layout.addWidget(self.search_bar)
        self.layout.addLayout(search_layout)

        # Ignore Filter
        ignore_layout = QHBoxLayout()
        self.chk_ignore = QCheckBox("Ignore:")
        self.chk_ignore.setChecked(True)
        self.chk_ignore.toggled.connect(self._on_ignore_change)
        ignore_layout.addWidget(self.chk_ignore)
        
        self.ignore_bar = QLineEdit()
        self.ignore_bar.setPlaceholderText("ignore strings (space separated)")
        self.ignore_bar.textChanged.connect(self._on_ignore_change)
        ignore_layout.addWidget(self.ignore_bar)
        self.layout.addLayout(ignore_layout)

        # Age Filter
        age_layout = QHBoxLayout()
        self.chk_age = QCheckBox("Age:")
        self.chk_age.setChecked(False)
        self.chk_age.toggled.connect(self._on_age_change)
        age_layout.addWidget(self.chk_age)
        
        self.spin_age = QSpinBox()
        self.spin_age.setRange(1, 100000)
        self.spin_age.valueChanged.connect(self._on_age_change)
        self.combo_units = QComboBox()
        self.combo_units.addItems(["minutes", "hours", "days"])
        self.combo_units.currentTextChanged.connect(self._on_age_change)
        age_layout.addWidget(self.spin_age)
        age_layout.addWidget(self.combo_units)
        self.layout.addLayout(age_layout)

        # category toggles: switch a category off to filter its files out (all panels, ingest)
        cat_layout = QHBoxLayout()
        cat_layout.setSpacing(4)
        self.category_buttons = {}
        tips = {"stills": "single images", "sequences": "image sequences",
                "containers": "movie files (.mov, .mp4, .mxf ...)", "other": "everything else"}
        for kind, text in (("stills", "Stills"), ("sequences", "Sequences"),
                           ("containers", "Containers"), ("other", "Other")):
            b = QPushButton(text)
            b.setCheckable(True)
            b.setChecked(True)
            b.setToolTip(f"Show {tips[kind]}. Off: they are filtered out of every panel and not "
                         "ingested. Paired thumbnails and reviews are never filtered by category.")
            b.toggled.connect(self._on_categories_toggled)
            cat_layout.addWidget(b)
            self.category_buttons[kind] = b
        self.layout.addLayout(cat_layout)

        # small thumbnails next to the files (on by default)
        self.chk_display_thumbs = QCheckBox("Display Thumbnails")
        self.chk_display_thumbs.setChecked(True)
        self.chk_display_thumbs.toggled.connect(self._on_display_thumbs_toggled)
        self.layout.addWidget(self.chk_display_thumbs)

        # Folder Tree
        self._is_unfolding = False
        self.fs_model = QFileSystemModel()
        self.fs_model.setFilter(QDir.Dirs | QDir.Files | QDir.NoDotAndDotDot)
        self.fs_model.directoryLoaded.connect(self._on_directory_loaded)
        
        # Proxy for coloring
        self.proxy = TagColorProxyModel(self.main_model)
        self.proxy.setSourceModel(self.fs_model)
        
        self.tree = QTreeView()
        self.tree.setModel(self.proxy)
        self.tree.setItemDelegate(CheckFrameDelegate(self.tree))  # failed checks: red / orange frame
        self._reconnect_selection_signal()
        self.tree.setHeaderHidden(True)
        for i in range(1, self.fs_model.columnCount()):
            self.tree.hideColumn(i)
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tree.clicked.connect(self._on_folder_click)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._on_context_menu)
        self._click_order = []  # files in the order the user clicked them (Set as Review / Thumbnail)
        self.tree.clicked.connect(self._on_tree_clicked)
        
        # These shortcuts must only work while the tree has focus. Qt's default
        # (WindowShortcut) made Delete/Backspace fire anywhere in the window - e.g.
        # while typing in a text note, which then deleted the note being edited.
        self.shortcut_open = QShortcut(QKeySequence("Ctrl+O"), self.tree)
        self.shortcut_open.setContext(Qt.WidgetWithChildrenShortcut)
        self.shortcut_open.activated.connect(self._on_shortcut_open)
        
        self.shortcut_delete = QShortcut(QKeySequence(Qt.Key_Delete), self.tree)
        self.shortcut_delete.setContext(Qt.WidgetWithChildrenShortcut)
        self.shortcut_delete.activated.connect(self._on_shortcut_delete)
        self.shortcut_backspace = QShortcut(QKeySequence(Qt.Key_Backspace), self.tree)
        self.shortcut_backspace.setContext(Qt.WidgetWithChildrenShortcut)
        self.shortcut_backspace.activated.connect(self._on_shortcut_delete)
        
        # Connect main model signals to automatically refresh views when items change
        self.main_model.rowsInserted.connect(self.refresh_views_if_active)
        self.main_model.rowsRemoved.connect(self.refresh_views_if_active)
        self.main_model.modelReset.connect(self.refresh_views_if_active)
        self.main_model.layoutChanged.connect(self.refresh_views_if_active)
        
        self.layout.addWidget(self.tree)

        # one file selected: what it is paired with (the rows are also marked in the tree)
        self.lbl_pairing = QLabel("")
        self.lbl_pairing.setWordWrap(True)
        self.lbl_pairing.setStyleSheet(f"color: {TagColorProxyModel.PARTNER_COLOR};")
        self.lbl_pairing.setToolTip("Files paired with the selected file - marked with a dot in the list. "
                                    "Turn on Thumbs / Reviews below to list them.")
        self.lbl_pairing.hide()
        self.layout.addWidget(self.lbl_pairing)

        self._scene_items = [] # List of dicts with {name, label, type, etc}

        # Toggle Buttons Row
        toggles_layout = QHBoxLayout()
        self.btn_files_only = QPushButton("Files")
        self.btn_files_only.setCheckable(True)
        self.btn_files_only.setChecked(True)
        self.btn_files_only.toggled.connect(self._on_toggles_changed)
        
        self.btn_flat = QPushButton("Flat")
        self.btn_flat.setCheckable(True)
        self.btn_flat.setChecked(False)
        self.btn_flat.toggled.connect(self._on_toggles_changed)
        
        # Toggle: while on, the tree stays unfolded - new files (rescan, conversions)
        # unfold their folders too. Off folds the tree back.
        self.btn_unfold = QPushButton("Unfold")
        self.btn_unfold.setCheckable(True)
        self.btn_unfold.setChecked(False)
        self.btn_unfold.toggled.connect(self._on_unfold_toggled)
        self._unfold_timer = QTimer(self)
        self._unfold_timer.setSingleShot(True)
        self._unfold_timer.setInterval(150)
        self._unfold_timer.timeout.connect(self._auto_unfold)
        
        self.btn_v_stack = QPushButton("Version Stack")
        self.btn_v_stack.setCheckable(True)
        self.btn_v_stack.setChecked(False)
        self.btn_v_stack.toggled.connect(self._on_toggles_changed)
        
        self.btn_sequences = QPushButton("Sequences")
        self.btn_sequences.setCheckable(True)
        self.btn_sequences.setChecked(True)
        self.btn_sequences.toggled.connect(self._on_toggles_changed)

        # Review movies (incl. ones paired with footage by name); off by default
        self.btn_show_reviews = QPushButton("Reviews")
        self.btn_show_reviews.setCheckable(True)
        self.btn_show_reviews.setChecked(False)
        self.btn_show_reviews.setToolTip("Show review movies (also those paired with footage by name)")
        self.btn_show_reviews.toggled.connect(self._on_toggles_changed)
        
        # Thumbnail files (made by conversions or paired at scan) listed as rows, like Reviews
        self.btn_thumbs = QPushButton("Thumbs")
        self.btn_thumbs.setCheckable(True)
        self.btn_thumbs.setChecked(False)
        self.btn_thumbs.toggled.connect(self._on_toggles_changed)

        # two rows: how the list is built / what is shown in it
        toggles_layout.addWidget(self.btn_files_only)
        toggles_layout.addWidget(self.btn_flat)
        toggles_layout.addWidget(self.btn_unfold)
        toggles_layout.addWidget(self.btn_v_stack)
        self.layout.addLayout(toggles_layout)
        toggles_layout2 = QHBoxLayout()
        toggles_layout2.addWidget(self.btn_sequences)
        toggles_layout2.addWidget(self.btn_show_reviews)
        toggles_layout2.addWidget(self.btn_thumbs)
        self.layout.addLayout(toggles_layout2)
        self._default_icon_size = self.tree.iconSize()
        # thumbnails made after the scan (conversions) show up without a click
        self.main_model.dataChanged.connect(
            lambda *a: self.tree.viewport().update() if self.chk_display_thumbs.isChecked() else None)
        self._on_display_thumbs_toggled(self.chk_display_thumbs.isChecked())

        # new rows (rescan, files written by conversions) unfold while Unfold is on
        for m in (self.main_model, self.proxy):
            m.rowsInserted.connect(self._schedule_unfold)
            m.modelReset.connect(self._schedule_unfold)
            m.layoutChanged.connect(self._schedule_unfold)
        self.proxy.sourceModelChanged.connect(self._schedule_unfold)

        self._update_unfold_state()

    def unfold_on(self):
        return self.btn_unfold.isChecked() and self.btn_unfold.isEnabled()

    def _on_unfold_toggled(self, checked):
        if checked:
            self._on_unfold_clicked()
        else:
            self._is_unfolding = False
            self._unfold_timer.stop()
            self.tree.collapseAll()

    def _schedule_unfold(self, *args):
        """Debounced: many rows arriving at once give one unfold."""
        if self.unfold_on():
            self._unfold_timer.start()

    def _auto_unfold(self):
        if self.unfold_on():
            self._on_unfold_clicked()

    def _on_unfold_clicked(self):
        """Unwrap every folder shown in the file panel tree."""
        self._is_unfolding = True
        self.tree.expandAll()
        
        # Force fetch and expansion for all items in main_model
        model = self.proxy.sourceModel()
        if hasattr(self, "main_model") and self.main_model and self.main_model.items:
            for item in self.main_model.items:
                dir_path = os.path.dirname(os.path.abspath(item.file_path))
                if hasattr(model, "index"):
                    source_idx = model.index(dir_path)
                    if source_idx.isValid():
                        proxy_idx = self.proxy.mapFromSource(source_idx)
                        p_idx = proxy_idx
                        while p_idx.isValid():
                            self.tree.expand(p_idx)
                            p_idx = p_idx.parent()

        # Scheduled passes to catch delayed filesystem loading
        QTimer.singleShot(100, self._unfold_pass)
        QTimer.singleShot(300, self._unfold_pass)
        QTimer.singleShot(600, self._finish_unfold)

    def _on_directory_loaded(self, path):
        if getattr(self, "_is_unfolding", False) or self.unfold_on():
            self.tree.expandAll()
            if hasattr(self, "fs_model"):
                source_idx = self.fs_model.index(path)
                if source_idx.isValid():
                    proxy_idx = self.proxy.mapFromSource(source_idx)
                    p_idx = proxy_idx
                    while p_idx.isValid():
                        self.tree.expand(p_idx)
                        p_idx = p_idx.parent()

    def _unfold_pass(self):
        if getattr(self, "_is_unfolding", False):
            self.tree.expandAll()

    def _finish_unfold(self):
        self.tree.expandAll()
        self._is_unfolding = False

    def _update_unfold_state(self):
        """Unfold is only active if 'Files' toggle is on and 'Flat' toggle is off."""
        enabled = self.btn_files_only.isChecked() and not self.btn_flat.isChecked()
        was = self.btn_unfold.isEnabled()
        self.btn_unfold.setEnabled(enabled)
        if enabled and not was:
            self._schedule_unfold()   # back to the file tree: unfold it again
        elif not enabled:
            self._unfold_timer.stop()

    def refresh_views_if_active(self):
        """Rebuild/refresh the active flat or hierarchical scene view models."""
        if self.btn_flat.isChecked():
            self._enable_flat_view()
        elif not self.btn_files_only.isChecked():
            self._enable_hierarchical_scene_view()

    def _on_toggles_changed(self):
        # Check if sequence toggle changed to trigger global rescan if needed
        new_seq = self.btn_sequences.isChecked()
        if new_seq != self.proxy.detect_sequences:
            self.sequences_toggled.emit(new_seq)
            
        self.proxy.set_extra_filters(
            files_only=self.btn_files_only.isChecked(),
            v_stack=self.btn_v_stack.isChecked(),
            sequences=new_seq,
            show_reviews=self.btn_show_reviews.isChecked(),
            show_thumb_files=self.btn_thumbs.isChecked(),
        )
        if self.btn_flat.isChecked():
            self._enable_flat_view()
        elif not self.btn_files_only.isChecked():
            self._enable_hierarchical_scene_view()
        else:
            self._disable_flat_view()
            
        self._update_unfold_state()
        self.toggles_changed.emit()

    THUMB_ICON = (64, 36)  # icon size in the list while Thumbs is on

    def _on_display_thumbs_toggled(self, checked):
        from PySide6.QtCore import QSize
        self.proxy.show_thumbs = bool(checked)
        self.tree.setIconSize(QSize(*self.THUMB_ICON) if checked else self._default_icon_size)
        self.tree.doItemsLayout()  # row heights follow the icon size
        self.tree.viewport().update()
        self.toggles_changed.emit()

    def get_toggle_states(self):
        return {
            "files_only": self.btn_files_only.isChecked(),
            "flat": self.btn_flat.isChecked(),
            "v_stack": self.btn_v_stack.isChecked(),
            "sequences": self.btn_sequences.isChecked(),
            "thumbs": self.btn_thumbs.isChecked(),
            "display_thumbs": self.chk_display_thumbs.isChecked(),
        }

    def set_toggle_states(self, states):
        if not states: return
        self.btn_files_only.blockSignals(True)
        self.btn_flat.blockSignals(True)
        self.btn_v_stack.blockSignals(True)
        self.btn_sequences.blockSignals(True)
        
        self.btn_files_only.setChecked(states.get("files_only", True))
        self.btn_flat.setChecked(states.get("flat", False))
        self.btn_v_stack.setChecked(states.get("v_stack", False))
        self.btn_sequences.setChecked(states.get("sequences", True))
        if bool(states.get("thumbs", False)) != self.btn_thumbs.isChecked():
            self.btn_thumbs.setChecked(bool(states.get("thumbs", False)))  # runs its handler
        if bool(states.get("display_thumbs", True)) != self.chk_display_thumbs.isChecked():
            self.chk_display_thumbs.setChecked(bool(states.get("display_thumbs", True)))
        
        self.btn_files_only.blockSignals(False)
        self.btn_flat.blockSignals(False)
        self.btn_v_stack.blockSignals(False)
        self.btn_sequences.blockSignals(False)
        
        # Trigger one refresh
        self._on_toggles_changed()

    def _enable_flat_view(self):
        """Switch to a flat list of all project items."""
        if not hasattr(self, "flat_model"):
            self.flat_model = QStandardItemModel()
        
        self.flat_model.clear()
        
        # Populate from main_model.items
        for item in self.main_model.items:
            if self.proxy.hides_item(item):
                continue
            std_item = QStandardItem(item.filename)
            std_item.setData(item.file_path, Qt.UserRole)
            std_item.setData(False, Qt.UserRole + 1)
            self.flat_model.appendRow(std_item)
        # thumbnail files (Thumbs toggle)
        for t_path in sorted(self.proxy._thumb_files):
            std_item = QStandardItem(os.path.basename(t_path))
            std_item.setData(t_path, Qt.UserRole)
            std_item.setData(False, Qt.UserRole + 1)
            self.flat_model.appendRow(std_item)
            
        # Add notes/backdrops and AYON items if not files_only
        if not self.btn_files_only.isChecked():
            for s_item in self._scene_items:
                name = s_item.get("name", "")
                label = s_item.get("label", "Note")
                display = f"{label} ({name})" if name else label
                std_item = QStandardItem(display)
                std_item.setData(s_item.get("id"), Qt.UserRole)
                std_item.setData(True, Qt.UserRole + 1) # Is scene item flag
                self.flat_model.appendRow(std_item)

            all_items = getattr(self.main_model, "all_items", getattr(self.main_model, "items", []))
            for item in all_items:
                if getattr(item, "is_ayon_item", False):
                    lbl = item.label or item.filename
                    std_item = QStandardItem(lbl)
                    path_val = item.file_path if item.file_path else (getattr(item, "ayon_path", "") or lbl)
                    std_item.setData(path_val, Qt.UserRole)
                    std_item.setData(True, Qt.UserRole + 1)
                    self.flat_model.appendRow(std_item)

        self.proxy.setSourceModel(self.flat_model)
        self._update_column_visibility()

    def _reconnect_selection_signal(self):
        # The tree gets a new selection model whenever its model changes; connect each one once.
        sel_model = self.tree.selectionModel()
        if sel_model and sel_model is not getattr(self, "_connected_sel_model", None):
            sel_model.selectionChanged.connect(self._on_tree_selection_changed)
            self._connected_sel_model = sel_model

    def _on_tree_selection_changed(self, selected, deselected):
        if getattr(self, "_pair_sel_busy", False):
            return  # select_paths() below is extending the selection; emit once at the end
        try:
            self._update_pair_indicator()
        except Exception as e:  # a marker must never break selecting
            print(f"[FilePanel] pairing indicator: {e}")
        if self._select_pair_partners():
            from PySide6.QtCore import QItemSelection
            self.selection_changed.emit(QItemSelection(), QItemSelection())
            return
        self.selection_changed.emit(selected, deselected)

    # kinds of partner files: paired by name (can be unpaired) and the others
    PAIRED_KINDS = ("thumbnail", "review", "group review")
    KIND_TEXT = {"thumbnail": "thumbnail", "review": "review",
                 "generated thumbnail": "generated thumbnail", "generated review": "generated review",
                 "group review": "group review (same Group By)"}

    def pair_partners(self, item):
        """{abs path: kind} of the files that belong to item:
        "thumbnail" / "review"  - paired by name at the scan (or by hand): can be unpaired
        "generated thumbnail" / "generated review" - made by the conversions for this item
        "group review" - the review movie of the item's group (Preferences > Grouping)."""
        out = {}
        n = lambda p: os.path.normpath(os.path.abspath(p))
        own = n(item.file_path or "")
        paired_thumb = (item.metadata or {}).get("paired_thumbnail") or ""
        if paired_thumb and os.path.isfile(paired_thumb):
            out[n(paired_thumb)] = "thumbnail"
        gen_thumb = getattr(item, "conversion_thumb_path", "") or ""
        if gen_thumb and os.path.isfile(gen_thumb) and n(gen_thumb) not in out:
            out[n(gen_thumb)] = "generated thumbnail"
        for r in getattr(item, "paired_reviews", []) or []:
            rp = getattr(r, "file_path", "") or ""
            if rp and os.path.isfile(rp) and n(rp) != own:
                out[n(rp)] = "review"
        # a review path that is another scanned file = the movie of the item's group
        scanned = {n(getattr(x, "file_path", "") or "") for x in getattr(self.main_model, "items", []) or []}
        rf = getattr(item, "review_file_path", "") or ""
        if rf and os.path.isfile(rf) and n(rf) != own and n(rf) not in out and n(rf) in scanned:
            out[n(rf)] = "group review"
        try:
            gen = self.main_model._get_prefs_review_path(item)
        except Exception:
            gen = ""
        for g in (gen, rf):
            if g and os.path.isfile(g) and n(g) != own and n(g) not in out:
                out[n(g)] = "generated review"
        return out

    def _group_review_pairs(self, items):
        """(footage, movie) pairs made by the grouping (the movie is the review of its group)
        touching the selected items - Unpair Review undoes them too."""
        n = lambda p: os.path.normcase(os.path.normpath(os.path.abspath(p or "")))
        all_items = list(getattr(self.main_model, "items", []) or [])
        by_path = {n(it.file_path): it for it in all_items}
        out = []
        for it in items:
            for p, kind in self.pair_partners(it).items():
                movie = by_path.get(n(p))
                if kind == "group review" and movie is not None:
                    out.append((it, movie))
            # a selected group movie: the footage using it
            if getattr(it, "is_review", False) and getattr(it, "pair_main", None) is None:
                for other in all_items:
                    if other is it or getattr(other, "group_key", None) != getattr(it, "group_key", None):
                        continue
                    if n(getattr(other, "review_file_path", "")) == n(it.file_path):
                        out.append((other, it))
        seen, uniq = set(), []
        for a, b in out:
            if (id(a), id(b)) not in seen:
                seen.add((id(a), id(b)))
                uniq.append((a, b))
        return uniq

    def _update_pair_indicator(self):
        """Exactly one file selected (not a thumbnail or review): mark the files it is paired
        with in the list and name them under it. Otherwise nothing is marked."""
        mains = []
        for p in self._selected_paths():
            n = os.path.normpath(os.path.abspath(p))
            item = self.proxy._path_to_item.get(n)
            if item is None or getattr(item, "is_review", False) or n in self.proxy._thumb_files:
                continue
            if item not in mains:
                mains.append(item)
        partners = self.pair_partners(mains[0]) if len(mains) == 1 else {}
        self.proxy._partners = partners
        if partners:
            order = ["thumbnail", "review", "generated thumbnail", "generated review", "group review"]
            items = sorted(partners.items(), key=lambda kv: order.index(kv[1]) if kv[1] in order else 9)
            dot = lambda kind: "\u25cf" if kind in self.PAIRED_KINDS else "\u25cb"
            names = [f"{dot(kind)} {self.KIND_TEXT.get(kind, kind)}: {os.path.basename(p)}" for p, kind in items]
            self.lbl_pairing.setText("   ".join(names))
            self.lbl_pairing.setToolTip("\u25cf paired (by name or by group) - Unpair Thumbnail / Unpair Review "
                                        "undo it.\n\u25cb made by the app for this item - nothing to unpair.")
            self.lbl_pairing.show()
        else:
            self.lbl_pairing.hide()
        self.tree.viewport().update()

    def _selected_paths(self):
        out = []
        sel = self.tree.selectionModel()
        if not sel:
            return out
        model = self.proxy.sourceModel()
        for idx in sel.selectedIndexes():
            if idx.column() != 0:
                continue
            src = self.proxy.mapToSource(idx)
            if hasattr(model, "filePath"):
                p = model.filePath(src)
            else:
                if src.data(Qt.UserRole + 1):
                    continue  # note / backdrop
                p = src.data(Qt.UserRole)
            if p and isinstance(p, str):
                out.append(p)
        return out

    def _select_pair_partners(self):
        """With "Reviews" on, selecting a main file also selects its paired reviews,
        and selecting a review selects its main file. Returns True if it changed
        the selection."""
        if not self.proxy.show_reviews:
            return False
        paths = self._selected_paths()
        if not paths:
            return False
        norm = lambda p: os.path.normpath(os.path.abspath(p))
        have = {norm(p) for p in paths}
        extra = []
        for p in paths:
            item = self.proxy._path_to_item.get(norm(p))
            if item is None or not hasattr(item, "pair_members"):
                continue
            for m in item.pair_members():
                mp = norm(m.file_path) if m.file_path else ""
                if mp and mp not in have and mp in self.proxy._path_to_item:
                    have.add(mp)
                    extra.append(m.file_path)
        if not extra:
            return False
        self._pair_sel_busy = True
        try:
            self.select_paths(paths + extra)
        finally:
            self._pair_sel_busy = False
        return True

    def _update_column_visibility(self):
        """Ensure only the first column is visible and reconnect selection signal."""
        for i in range(1, self.proxy.columnCount()):
            self.tree.hideColumn(i)
        self._reconnect_selection_signal()

    def _disable_flat_view(self):
        """Switch back to hierarchical folder tree."""
        self.proxy.setSourceModel(self.fs_model)
        root_path = self.fs_model.rootPath()
        if root_path:
            self.set_root_folder(root_path)
        self._update_column_visibility()

    def _enable_hierarchical_scene_view(self):
        """Build a hierarchical model with scene items at the top."""
        if not hasattr(self, "scene_hier_model"):
            self.scene_hier_model = QStandardItemModel()
        
        self.scene_hier_model.clear()
        
        # 1. Add Scene Items & AYON items at the very top when files_only is False
        for s_item in self._scene_items:
            label = s_item.get("name") or s_item.get("label", "Note")
            std_item = QStandardItem(label)
            std_item.setData(s_item.get("id"), Qt.UserRole)
            std_item.setData(True, Qt.UserRole + 1)
            self.scene_hier_model.appendRow(std_item)

        if not self.btn_files_only.isChecked():
            all_items = getattr(self.main_model, "all_items", getattr(self.main_model, "items", []))
            for item in all_items:
                if getattr(item, "is_ayon_item", False):
                    lbl = item.label or item.filename
                    std_item = QStandardItem(lbl)
                    path_val = item.file_path if item.file_path else (getattr(item, "ayon_path", "") or lbl)
                    std_item.setData(path_val, Qt.UserRole)
                    std_item.setData(True, Qt.UserRole + 1)
                    self.scene_hier_model.appendRow(std_item)
            
        # 2. Add Project Structure
        # To avoid building the entire filesystem, we'll only add items from main_model.items
        # and build the folder tree for them.
        root_path = self.fs_model.rootPath()
        if not root_path:
            self.proxy.setSourceModel(self.scene_hier_model)
            return
            
        root_path = os.path.normpath(root_path)
        folders = {} # path -> QStandardItem
        
        # Helper to get/create folder item
        def get_folder_item(path):
            path = os.path.normpath(path)
            if path == root_path:
                return self.scene_hier_model
            if path in folders:
                return folders[path]
                
            parent_path = os.path.dirname(path)
            parent_item = get_folder_item(parent_path)
            
            folder_item = QStandardItem(os.path.basename(path))
            folder_item.setData(path, Qt.UserRole)
            folder_item.setData(False, Qt.UserRole + 1)
            # Generic folder icon? (Optional)
            
            parent_item.appendRow(folder_item)
            folders[path] = folder_item
            return folder_item

        for item in self.main_model.items:
            path = os.path.normpath(item.file_path)
            if not path.startswith(root_path): continue
            
            dir_path = os.path.dirname(path)
            parent_item = get_folder_item(dir_path)
            
            file_item = QStandardItem(item.filename)
            file_item.setData(path, Qt.UserRole)
            file_item.setData(False, Qt.UserRole + 1)
            parent_item.appendRow(file_item)
            
        self.proxy.setSourceModel(self.scene_hier_model)
        self.tree.expandAll() # Expand virtual tree by default
        self._update_column_visibility()

    def set_scene_items(self, items):
        """Update the list of scene items (notes, backdrops) and refresh if needed."""
        self._scene_items = items
        if self.btn_flat.isChecked() or not self.btn_files_only.isChecked():
            self._on_toggles_changed()

    def set_sequence_detection(self, enabled, regex):
        """Update sequence detection settings and rebuild cache."""
        self.proxy.detect_sequences = enabled
        self.proxy.version_regex = regex
        self.proxy._rebuild_cache()

    def set_root_folder(self, path):
        self._root_path = path
        self.fs_model.setRootPath(path)
        if self.proxy.sourceModel() == self.fs_model:
            source_idx = self.fs_model.index(path)
            proxy_idx = self.proxy.mapFromSource(source_idx)
            self.tree.setRootIndex(proxy_idx)
            # Expand the root folder contents
            self.tree.expand(proxy_idx)
        else:
            # For virtual models, the root is always index(0,0) or similar
            self.tree.setRootIndex(QModelIndex())

    def select_paths(self, paths):
        selection = self.tree.selectionModel()
        selection.clear()
        
        if not paths: return
        
        # Use QItemSelection for multiple items efficiently
        from PySide6.QtCore import QItemSelection
        tree_selection = QItemSelection()
        
        first_idx = None
        model = self.proxy.sourceModel()
        
        for p in paths:
            is_ayon = isinstance(p, str) and (p.startswith("ayon://") or "ayon" in p.lower())
            is_path = isinstance(p, str) and not is_ayon and (os.sep in p or "/" in p or os.path.exists(p))
            norm_p = os.path.normpath(os.path.abspath(p)) if is_path else p
            source_idx = QModelIndex()
            
            if hasattr(model, "rootPath"): # QFileSystemModel
                source_idx = model.index(norm_p)
                if not source_idx.isValid():
                    all_items = getattr(self.main_model, "all_items", getattr(self.main_model, "items", []))
                    for item in all_items:
                        p_val = item.file_path if item.file_path else (getattr(item, "ayon_path", "") or item.label or item.filename)
                        if p in (p_val, item.label, item.filename, getattr(item, "repre_id", "")) or (isinstance(p, str) and str(p).lower() in (p_val.lower(), (item.label or "").lower(), (item.filename or "").lower())):
                            if item.file_path and (os.path.isabs(item.file_path) or os.path.exists(item.file_path)):
                                source_idx = model.index(os.path.normpath(os.path.abspath(item.file_path)))
                                if source_idx.isValid():
                                    break
            else: # QStandardItemModel
                norm_p_lower = norm_p.lower() if isinstance(norm_p, str) else norm_p
                
                def find_item_by_val(parent_item):
                    for row in range(parent_item.rowCount()):
                        item = parent_item.child(row, 0)
                        if not item:
                            continue
                        idx = item.index()
                        val = idx.data(Qt.UserRole)
                        is_scene_item = idx.data(Qt.UserRole + 1)
                        
                        if is_scene_item:
                            if isinstance(val, str) and (val.lower() == norm_p_lower or str(val) == str(p)):
                                return idx
                            elif val == norm_p:
                                return idx
                        else:
                            if isinstance(val, str):
                                val_norm = os.path.normpath(os.path.abspath(val)).lower() if (os.sep in val or "/" in val or os.path.exists(val)) and not val.startswith("ayon://") else val.lower()
                                if val_norm == norm_p_lower:
                                    return idx
                            elif val == norm_p:
                                return idx
                                
                        if item.rowCount() > 0:
                            found = find_item_by_val(item)
                            if found.isValid():
                                return found
                    return QModelIndex()
                    
                source_idx = find_item_by_val(model.invisibleRootItem())
                        
            if source_idx.isValid():
                proxy_idx = self.proxy.mapFromSource(source_idx)
                tree_selection.select(proxy_idx, proxy_idx)
                if first_idx is None: first_idx = proxy_idx
                
                # Ensure parent is expanded
                p_idx = proxy_idx.parent()
                while p_idx.isValid():
                    self.tree.expand(p_idx)
                    p_idx = p_idx.parent()
        
        if not tree_selection.isEmpty():
            selection.select(tree_selection, QItemSelectionModel.Select | QItemSelectionModel.Rows)
        
        if first_idx:
            self.tree.scrollTo(first_idx)

    def _on_folder_click(self, index):
        source_index = self.proxy.mapToSource(index)
        model = self.proxy.sourceModel()
        if hasattr(model, "filePath"):
            path = model.filePath(source_index)
            self.folder_selected.emit(path)
        else:
            path = source_index.data(Qt.UserRole)
            is_scene = source_index.data(Qt.UserRole + 1)
            if not is_scene and isinstance(path, str):
                self.folder_selected.emit(path)

    def _on_search_change(self, _=None):
        text = self.search_bar.text() if self.chk_search.isChecked() else ""
        self.search_changed.emit(text)
        self._update_proxy_filters()

    def _on_ignore_change(self, _=None):
        text = self.ignore_bar.text()
        enabled = self.chk_ignore.isChecked()
        self.ignore_changed.emit(text, enabled)
        self._update_proxy_filters()

    def hidden_categories(self):
        return {k for k, b in self.category_buttons.items() if not b.isChecked()}

    def set_hidden_categories(self, kinds):
        kinds = set(kinds or [])
        for k, b in self.category_buttons.items():
            b.blockSignals(True)
            b.setChecked(k not in kinds)
            b.blockSignals(False)
        self._on_categories_toggled()

    def _on_categories_toggled(self, *_):
        self.main_model.hidden_categories = self.hidden_categories()
        self.proxy._rebuild_cache()
        self._update_proxy_filters()  # refilters the list with the new categories
        self.categories_changed.emit(sorted(self.main_model.hidden_categories))

    def _on_age_change(self, _=None):
        val = self.spin_age.value()
        units = self.combo_units.currentText()
        enabled = self.chk_age.isChecked()
        self.age_changed.emit(val, units, enabled)
        self._update_proxy_filters()

    def get_tree_expansion_state(self):
        expanded_paths = set()
        model = self.proxy.sourceModel()
        if not model:
            return expanded_paths

        def _recurse(parent_proxy_idx):
            row_count = self.proxy.rowCount(parent_proxy_idx)
            for r in range(row_count):
                proxy_idx = self.proxy.index(r, 0, parent_proxy_idx)
                if not proxy_idx.isValid():
                    continue
                if self.tree.isExpanded(proxy_idx):
                    source_idx = self.proxy.mapToSource(proxy_idx)
                    path = None
                    if hasattr(model, "filePath"):
                        path = model.filePath(source_idx)
                    else:
                        path = source_idx.data(Qt.UserRole)
                    if path and isinstance(path, str):
                        expanded_paths.add(os.path.normpath(path).lower())
                    _recurse(proxy_idx)

        _recurse(QModelIndex())
        return expanded_paths

    def restore_tree_expansion_state(self, expanded_paths):
        if not expanded_paths:
            return
        model = self.proxy.sourceModel()
        if not model:
            return

        def _recurse(parent_proxy_idx):
            row_count = self.proxy.rowCount(parent_proxy_idx)
            for r in range(row_count):
                proxy_idx = self.proxy.index(r, 0, parent_proxy_idx)
                if not proxy_idx.isValid():
                    continue
                source_idx = self.proxy.mapToSource(proxy_idx)
                path = None
                if hasattr(model, "filePath"):
                    path = model.filePath(source_idx)
                else:
                    path = source_idx.data(Qt.UserRole)
                if path and isinstance(path, str):
                    norm_path = os.path.normpath(path).lower()
                    if norm_path in expanded_paths:
                        self.tree.setExpanded(proxy_idx, True)
                _recurse(proxy_idx)

        _recurse(QModelIndex())

    def _update_proxy_filters(self):
        expanded_paths = self.get_tree_expansion_state()

        search_text = self.search_bar.text() if self.chk_search.isChecked() else ""
        
        # Calculate age limit in minutes
        val = self.spin_age.value()
        units = self.combo_units.currentText()
        enabled = self.chk_age.isChecked()
        
        from logic.image_model import age_limit_minutes
        minutes = age_limit_minutes(val, units)
        
        self.proxy.set_ignore_filter(self.ignore_bar.text(), self.chk_ignore.isChecked())
        self.proxy.set_filters(search_text, minutes, enabled)

        if self.proxy.sourceModel() == self.fs_model:
            root_path = getattr(self, "_root_path", None) or self.fs_model.rootPath()
            if root_path:
                source_idx = self.fs_model.index(root_path)
                proxy_idx = self.proxy.mapFromSource(source_idx)
                if proxy_idx.isValid():
                    self.tree.setRootIndex(proxy_idx)

        self.restore_tree_expansion_state(expanded_paths)

    def _on_tree_clicked(self, index):
        """Remember the order of clicked files: plain click starts over, Ctrl/Shift+click adds."""
        from PySide6.QtWidgets import QApplication
        src = self.proxy.mapToSource(index.siblingAtColumn(0))
        model = self.proxy.sourceModel()
        path = model.filePath(src) if hasattr(model, "filePath") else src.data(Qt.UserRole)
        if not path or not isinstance(path, str):
            return
        n = os.path.normpath(os.path.abspath(path))
        mods = QApplication.keyboardModifiers()
        if not (mods & (Qt.ControlModifier | Qt.ShiftModifier)):
            self._click_order = [n]
            return
        self._click_order = [p for p in self._click_order if p != n]
        selected = {os.path.normpath(os.path.abspath(p)) for p in self._selected_paths()}
        if n in selected:
            self._click_order.append(n)
        self._click_order = [p for p in self._click_order if p in selected]

    def manual_pair_choice(self):
        """Exactly two files clicked: (main item, second path, second item or None, can_review,
        can_thumbnail). None otherwise. The first clicked file is the main one."""
        selected = {os.path.normpath(os.path.abspath(p)) for p in self._selected_paths()}
        order = [p for p in self._click_order if p in selected]
        if len(order) != 2:
            return None
        main = self.proxy._path_to_item.get(order[0])
        if main is None:
            return None
        second = order[1]
        other = self.proxy._path_to_item.get(second)
        if other is main:
            return None
        ext = os.path.splitext(second)[1].lower().lstrip(".")
        from logic.grouping_engine import review_extensions
        getter = getattr(self, "get_config", None)  # set by the main window
        cfg = (getter() if callable(getter) else None) or {}
        rev_exts = review_extensions(cfg)
        thumb_exts = {"jpg", "jpeg", "png"}
        fmt = str((cfg or {}).get("thumb_format", ".jpg") or "").lower().lstrip(".")
        if fmt:
            thumb_exts.add(fmt)
        can_review = other is not None and ext in rev_exts and other.pair_main is not main
        can_thumb = ext in thumb_exts
        return main, second, other, can_review, can_thumb

    def _add_reset_pairing_actions(self, menu):
        """Reset Pairing: forget the remembered pairing decisions of the selected files (or
        of the whole source folder) - pairing by name / preset locations applies again."""
        from PySide6.QtGui import QAction
        from logic.pairing import remembered_pairing
        getter = getattr(self, "get_config", None)
        cfg = (getter() if callable(getter) else None) or {}
        paths = self._selected_paths()
        folder = getattr(self.main_model, "source_folder", "") or ""
        n_sel = remembered_pairing(cfg, paths) if paths else 0
        n_all = remembered_pairing(cfg, folder=folder) if folder else 0
        menu.addSeparator()
        act = QAction("Reset Pairing" + (f" ({n_sel})" if n_sel else ""), self)
        act.setEnabled(bool(n_sel))
        act.setToolTip("Forget what was unpaired, paired or set by hand for the selected files; "
                       "they are paired again as a scan finds them.")
        act.triggered.connect(lambda: self.reset_pairing_requested.emit(list(paths)))
        menu.addAction(act)
        act_all = QAction("Reset Pairing in Folder" + (f" ({n_all})" if n_all else ""), self)
        act_all.setEnabled(bool(n_all))
        act_all.setToolTip("Forget every pairing decision made by hand for files of this source folder.")
        act_all.triggered.connect(lambda: self.reset_pairing_requested.emit([]))
        menu.addAction(act_all)

    def _add_manual_pair_actions(self, menu):
        from PySide6.QtGui import QAction
        choice = self.manual_pair_choice()
        if not choice:
            return
        main, second, other, can_review, can_thumb = choice
        name = os.path.basename(main.file_path)
        if can_review:
            act = QAction(f"Set as Review of {name}", self)
            act.setToolTip("The second clicked file becomes the review of the first one (remembered).")
            act.triggered.connect(lambda: self.set_review_requested.emit(main, other))
            menu.addAction(act)
        if can_thumb:
            act = QAction(f"Set as Thumbnail of {name}", self)
            act.setToolTip("The second clicked file becomes the thumbnail of the first one (remembered).")
            act.triggered.connect(lambda: self.set_thumbnail_requested.emit(main, second))
            menu.addAction(act)

    def _on_context_menu(self, pos):
        from PySide6.QtWidgets import QMenu
        from PySide6.QtGui import QAction
        
        indexes = self.tree.selectionModel().selectedIndexes()
        if not indexes: return
        
        # Check if the selection consists of scene items (notes/backdrops)
        scene_ids = []
        for idx in indexes:
            if idx.column() == 0:
                source_idx = self.proxy.mapToSource(idx)
                is_scene = source_idx.data(Qt.UserRole + 1)
                if is_scene:
                    scene_id = source_idx.data(Qt.UserRole)
                    if scene_id:
                        scene_ids.append(scene_id)
                        
        if scene_ids:
            menu = QMenu(self.window())
            
            act_edit = QAction("Edit", self)
            act_edit.setEnabled(len(scene_ids) == 1)
            act_edit.triggered.connect(lambda: self.edit_scene_item_requested.emit(scene_ids[0]))
            menu.addAction(act_edit)
            
            from gui import hotkeys as hk
            act_delete = QAction(hk.label("Delete", hk.DELETE), self)
            act_delete.triggered.connect(lambda: self.delete_scene_items_requested.emit(scene_ids))
            menu.addAction(act_delete)
            
            self._exec_context_menu(menu, self.tree.viewport().mapToGlobal(pos))
            return
            
        # Get unique paths
        paths = []
        for idx in indexes:
            if idx.column() == 0:
                source_idx = self.proxy.mapToSource(idx)
                model = self.proxy.sourceModel()
                if hasattr(model, "filePath"):
                    path = model.filePath(source_idx)
                else:
                    is_scene = source_idx.data(Qt.UserRole + 1)
                    path = source_idx.data(Qt.UserRole) if not is_scene else None
                if path and isinstance(path, str):
                    paths.append(path)
        
        if not paths: return
        
        menu = QMenu(self.window())

        # Pairing of the selected files (gui/pair_menu.py); a selected thumbnail file
        # (Thumbs toggle) stands for the item it belongs to
        from gui.pair_menu import add_pair_actions, unpaired_keys_of, pairs_of
        sel_items = []
        for p in paths:
            n = os.path.normpath(os.path.abspath(p))
            it = self.proxy._path_to_item.get(n) or self.proxy._thumb_files.get(n)
            if it is None:
                it = next((x for x in self.main_model.items
                           if os.path.normpath(os.path.abspath(x.file_path)) == n), None)
            if it is not None and it not in sel_items:
                sel_items.append(it)
        review_pairs = pairs_of(sel_items) + self._group_review_pairs(sel_items)
        thumb_items = [it for it in sel_items if (it.metadata or {}).get("paired_thumbnail")]
        act_unpair_thumb = QAction("Unpair Thumbnail" + (f" ({len(thumb_items)})" if len(thumb_items) > 1 else ""), self)
        act_unpair_thumb.setEnabled(bool(thumb_items))
        act_unpair_thumb.setToolTip("Stop using the thumbnail file found next to the footage; the item gets "
                                    "its own thumbnail. Remembered - a rescan does not pair them again.")
        act_unpair_thumb.triggered.connect(lambda: self.unpair_thumbnail_requested.emit(thumb_items))
        menu.addAction(act_unpair_thumb)
        act_unpair_rev = QAction("Unpair Review" + (f" ({len(review_pairs)})" if len(review_pairs) > 1 else ""), self)
        act_unpair_rev.setEnabled(bool(review_pairs))
        act_unpair_rev.setToolTip("Unpair the review movies of the selected files (or the selected reviews from "
                                  "their files). Remembered - a rescan does not pair them again.")
        act_unpair_rev.triggered.connect(lambda: self.unpair_requested.emit(review_pairs))
        menu.addAction(act_unpair_rev)
        self._add_manual_pair_actions(menu)
        self._add_reset_pairing_actions(menu)
        add_pair_actions(menu, sel_items, getattr(self.main_model, "items", []),
                         unpaired_keys_of(self.main_model), self.pair_requested.emit, self)
        menu.addSeparator()
        
        act_reveal = QAction("Reveal in Filesystem", self)
        act_reveal.triggered.connect(lambda: self._on_action_reveal(paths))
        menu.addAction(act_reveal)
        
        from gui import hotkeys as hk
        act_open = QAction(hk.label("OS Open", hk.OS_OPEN), self)
        act_open.triggered.connect(lambda: self._on_action_open(paths))
        menu.addAction(act_open)
        
        menu.addSeparator()

        if len(paths) == 1:
            abs_path = os.path.normpath(os.path.abspath(paths[0]))
            item = self.proxy._path_to_item.get(abs_path)
            if item:
                key = self.main_model.get_version_stack_key(item)
                stack = self.main_model.version_stacks.get(key)
                if stack and len(stack["items"]) > 1:
                    v_stack_enabled = getattr(self.main_model, "v_stack_enabled", False)
                    if v_stack_enabled:
                        sub_menu = menu.addMenu("Version Stack")
                        sorted_items = sorted(stack["items"], key=lambda it: it.version, reverse=True)
                        for v_item in sorted_items:
                            v = v_item.version
                            is_picked = (v == stack["picked"])
                            if is_picked:
                                action = QAction(f"> {v}", self)
                                action.setIcon(self._get_green_arrow_icon())
                                font = action.font()
                                font.setBold(True)
                                action.setFont(font)
                            else:
                                action = QAction(str(v), self)
                            action.triggered.connect(lambda checked=False, item_obj=item, ver=v: self.change_version_requested.emit(item_obj, ver))
                            sub_menu.addAction(action)
                        menu.addSeparator()
                    else:
                        select_action = QAction("Version Stack Select", self)
                        select_action.triggered.connect(lambda checked=False, it_obj=item: self._select_all_items_in_stack(it_obj))
                        menu.addAction(select_action)
                        menu.addSeparator()
        
        act_rename = QAction("Rename to Label", self)
        act_rename.triggered.connect(lambda: self.rename_to_label_requested.emit(paths))
        menu.addAction(act_rename)

        menu.addSeparator()

        act_front = QAction("Move to Front", self)
        act_front.triggered.connect(lambda: self.move_front_back_requested.emit("front", paths))
        menu.addAction(act_front)

        act_back = QAction("Move to Back", self)
        act_back.triggered.connect(lambda: self.move_front_back_requested.emit("back", paths))
        menu.addAction(act_back)
        
        # Check for AYON items in selection
        ayon_items_in_sel = []
        all_items = getattr(self.main_model, "all_items", self.main_model.items)
        for idx in indexes:
            if idx.column() == 0:
                source_idx = self.proxy.mapToSource(idx)
                val = source_idx.data(Qt.UserRole)
                if val:
                    for it in all_items:
                        if getattr(it, "is_ayon_item", False):
                            path_val = it.file_path if it.file_path else (getattr(it, "ayon_path", "") or it.label or it.filename)
                            lbl = it.label or it.filename
                            r_id = getattr(it, "repre_id", "")
                            if val in (path_val, lbl, r_id) or (isinstance(val, str) and (val == path_val or val == lbl or val.lower() == str(path_val).lower())):
                                if it not in ayon_items_in_sel:
                                    ayon_items_in_sel.append(it)

        if ayon_items_in_sel:
            menu.addSeparator()
            act_del_ayon = QAction(hk.label("Delete AYON Item" if len(ayon_items_in_sel) == 1 else "Delete AYON Items",
                                            hk.DELETE), self)
            act_del_ayon.triggered.connect(lambda checked=False, items_to_del=ayon_items_in_sel: self.main_model.remove_items(items_to_del))
            menu.addAction(act_del_ayon)
            
        self._exec_context_menu(menu, self.tree.viewport().mapToGlobal(pos))

    def _exec_context_menu(self, menu, global_pos):
        """Show a context menu (separate so tests can capture it without a popup)."""
        menu.exec(global_pos)

    def _on_shortcut_open(self):
        indexes = self.tree.selectionModel().selectedIndexes()
        paths = []
        for idx in indexes:
            if idx.column() == 0:
                source_idx = self.proxy.mapToSource(idx)
                model = self.proxy.sourceModel()
                if hasattr(model, "filePath"):
                    path = model.filePath(source_idx)
                else:
                    is_scene = source_idx.data(Qt.UserRole + 1)
                    path = source_idx.data(Qt.UserRole) if not is_scene else None
                if path and isinstance(path, str):
                    paths.append(path)
        if paths:
            self._on_action_open(paths)

    def _on_shortcut_delete(self):
        sel_model = self.tree.selectionModel()
        if not sel_model:
            return
        selected_indexes = sel_model.selectedRows()
        if not selected_indexes:
            return
            
        ayon_items_to_delete = []
        scene_ids_to_delete = []
        all_items = getattr(self.main_model, "all_items", self.main_model.items)
        
        for idx in selected_indexes:
            if idx.column() == 0:
                source_idx = self.proxy.mapToSource(idx)
                val = source_idx.data(Qt.UserRole)
                if not val:
                    continue
                is_scene = source_idx.data(Qt.UserRole + 1)
                if is_scene and (not isinstance(val, str) or not val.startswith("ayon://")):
                    scene_ids_to_delete.append(str(val))
                    
                for item in all_items:
                    if getattr(item, "is_ayon_item", False):
                        path_val = item.file_path if item.file_path else (getattr(item, "ayon_path", "") or item.label or item.filename)
                        lbl = item.label or item.filename
                        r_id = getattr(item, "repre_id", "")
                        if val in (path_val, lbl, r_id) or (isinstance(val, str) and (val == path_val or val == lbl or val.lower() == str(path_val).lower())):
                            if item not in ayon_items_to_delete:
                                ayon_items_to_delete.append(item)
                                
        if ayon_items_to_delete:
            self.main_model.remove_items(ayon_items_to_delete)

        if scene_ids_to_delete:
            self.delete_scene_items_requested.emit(scene_ids_to_delete)

    def _on_action_reveal(self, paths):
        import subprocess
        for path in paths:
            path = os.path.normpath(path)
            if os.path.exists(path):
                # On Windows, explorer /select,path opens folder and selects file
                subprocess.run(['explorer', '/select,', path])
                # Usually we only reveal the first one if multiple selected, but let's allow it?
                # Actually, explorer /select only supports one file.
                break 

    def _on_action_open(self, paths):
        for path in paths:
            if os.path.exists(path):
                os.startfile(path)

    def _get_green_arrow_icon(self):
        pixmap = QPixmap(16, 16)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor("#4caf50"), 3))
        painter.drawLine(4, 3, 11, 8)
        painter.drawLine(11, 8, 4, 13)
        painter.end()
        return QIcon(pixmap)

    def _select_all_items_in_stack(self, item):
        key = self.main_model.get_version_stack_key(item)
        stack = self.main_model.version_stacks.get(key)
        if not stack: return
        paths = [it.file_path for it in stack["items"]]
        self.select_paths(paths)
