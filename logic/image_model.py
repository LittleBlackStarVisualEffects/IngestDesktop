import os
import re
import logging
from utils import strip_sequence_counter, app_dir
from logic import tokens
from logic import paths as item_paths
from PySide6.QtCore import Qt, QAbstractTableModel, QModelIndex, Signal
from PySide6.QtGui import QPixmap, QColor
# ImageItem and its helpers live in logic/items.py (no Qt); re-exported for old imports
from logic.item_context import ItemContext
from logic.items import (ImageItem, INHERITED_FIELDS, FORWARDED_FIELDS, parse_version_folder,  # noqa: F401
                         link_pairs_from_metadata, _inherited_field, _norm_fp)



def _is_checked(value):
    """A check state from a view: the enum, or a plain int (PySide6 passes 2 for Checked,
    and 2 == Qt.Checked is False there)."""
    try:
        return int(getattr(value, "value", value)) == int(Qt.Checked.value)
    except (TypeError, ValueError):
        return value == Qt.Checked


ALL_TOKENS_MAX = 200  # longest metadata value shown in the All Tokens column
GROUP_NAME_HEADER = "Group Name"  # column 6 header while Show Grouped is on
CHECK_ERROR_BG = "#5a1e1e"    # row of an item with failed Error checks
CHECK_WARNING_BG = "#4a3815"  # row of an item with failed Warning checks


def check_messages(item):
    """Tooltip text of the item's failed checks ("" when none)."""
    lines = [f"Error: {m}" for m in (getattr(item, "check_errors", None) or [])]
    lines += [f"Warning: {m}" for m in (getattr(item, "check_warnings", None) or [])]
    return "\n".join(lines)

class ImageTableModel(ItemContext, QAbstractTableModel):
    data_changed = Signal()
    # (label, regex): a typed label did not match Preferences > GUI > Allowed Label Characters
    label_refused = Signal(str, str)

    COLUMNS = [
        "Enable", "Thumbnail", "Label", "Variant", "Variant User", "Product Name", "Group By", "Category", "Preset", "Version", 
        "Version User", "Last Version", "Age", "Review", "AYON Path", "Key Value Pairs", "Ingest Status"
    ]

    # Columns a paired review inherits: Variant, Variant User, Version, Version User,
    # Last Version, AYON Path (comment has no column)
    INHERITED_COLUMNS = (3, 4, 9, 10, 11, 14)

    @property
    def all_items(self):
        return self._items

    @property
    def items(self):
        return self._items

    @items.setter
    def items(self, value):
        self._items = value
        self.rebuild_version_stacks()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items = []
        # A paired review shows its main file's values: repaint it when the main row changes
        self.dataChanged.connect(self._refresh_paired_reviews)
        self.v_stack_enabled = False
        self.hidden_categories = set()  # File panel category toggles that are off (logic/items.py)
        self.version_regex = r"([._]v|v)(\d+)"
        self.version_stacks = {}
        self.presets = {} # category -> preset_name
        self.age_unit = "minutes" # minutes, hours, days
        self.label_allowed_regex = "^[a-zA-Z0-9_\\-\\.\\s]*$"
        self.product_name_template = "{label}"
        self.product_name_camel = True
        self.stills_thumb_same = True
        self.source_folder = ""
        self.thumb_location = "Relative to Source Folder"
        self.thumb_location_path = "_thumbs"
        self.thumb_suffix = "_thumbnail"
        self.thumb_format = ".jpg"
        self.ffmpeg_path = "ffmpeg.exe"
        self.ffprobe_path = "ffprobe.exe"
        self.oiiotool_path = "oiiotool.exe"
        self.vfxtranscode = ""
        self.ocio_config = ""
        self.show_thumbs = False
        self.show_grouped = True
        self.default_fps = 25.0
        self.use_fps_from_metadata = True

    def set_presets(self, presets):
        self.presets = presets
        self.layoutChanged.emit()


    def _refresh_paired_reviews(self, top_left, bottom_right, roles=None):
        if not self._items:
            return
        last_col = self.columnCount() - 1
        for row in range(max(0, top_left.row()), min(bottom_right.row(), len(self._items) - 1) + 1):
            for review in getattr(self._items[row], "paired_reviews", ()) or ():
                try:
                    r = self._items.index(review)
                except ValueError:
                    continue
                self.dataChanged.emit(self.index(r, 0), self.index(r, last_col))

    def update_item(self, item):
        """Notify the model that an item has been updated (e.g. metadata fetched)."""
        if hasattr(item, "thumbnail_image") and item.thumbnail_image:
            item.thumbnail = QPixmap.fromImage(item.thumbnail_image)
            try:
                delattr(item, "thumbnail_image")
            except AttributeError:
                pass
        try:
            row = self.items.index(item)
            # Notify that all data columns for this row might have changed
            self.dataChanged.emit(self.index(row, 0), self.index(row, self.columnCount() - 1))
        except ValueError:
            pass

    def rowCount(self, parent=QModelIndex()):
        return len(self.items)

    def columnCount(self, parent=QModelIndex()):
        return len(self.COLUMNS)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or not (0 <= index.row() < len(self.items)):
            return None

        item = self.items[index.row()]
        col = index.column()

        if role == Qt.ForegroundRole:
            if not item.is_tagged:
                return QColor("#ff4444")
            if col == 14 and getattr(item, "ayon_assigned_by", "") == "guess":
                return QColor("#e6b450")  # AYON path guessed by Guess Assign (not confirmed)
            if col == 2 and item.pair_main is not None:
                return QColor("#ff00ff")  # paired review: magenta label
            
            # Version conflict handling:
            last_v = item.last_ayon_version
            if last_v is not None:
                eff_ver = item.effective_version
                base_colliding = (last_v >= item.version) or getattr(item, "version_collision", False)
                
                try:
                    eff_v_int = int(eff_ver)
                    eff_colliding = (last_v >= eff_v_int)
                except (ValueError, TypeError):
                    eff_colliding = True

                # Column 9 (Version): marked red if base version collided with last_v
                if col == 9 and base_colliding:
                    return QColor("#f44336")
                    
                # Column 10 (Version User): marked red if user version override still collides with last_v
                if col == 10 and eff_colliding and str(getattr(item, "version_user", "")).strip():
                    return QColor("#f44336")
                    
                # Column 11 (Last Version): marked orange if there is a version collision
                if col == 11 and (base_colliding or eff_colliding):
                    return QColor("#ff8c00")
                    
            # Ingest status colours must win over the generic dimming below
            if col == 16:
                if item.ingest_status == "OK":
                    return QColor("#4caf50")
                elif item.ingest_status == "Failed":
                    return QColor("#f44336")

            # Dim non-editable text columns (a paired review takes these from its main file)
            if item.pair_main is not None and col in self.INHERITED_COLUMNS:
                return QColor("#888888")
            if col in [3, 5, 6, 7, 8, 11, 12, 13, 14, 15, 16]:
                return QColor("#888888")
            return None

        if role in [Qt.DisplayRole, Qt.EditRole]:
            if col == 2: return item.label
            if col == 3: # Variant (Effective Variant, tokens filled in)
                return self.variant_value(item)
            if col == 4: # Variant User
                return getattr(item, "variant_user", "")
            if col == 5: # Product Name
                return self.product_name(item)
            if col == 6: # Group By (Show Grouped on: Group Name - the matched group definition)
                key = getattr(item, "group_key", "") or "-"
                if key.startswith("solo:"):
                    key = "-"  # nothing parsed to group by: a group of its own
                if getattr(self, "show_grouped", False):
                    key = getattr(item, "group_name", "") or "-"
                if getattr(item, "group_error", False):
                    missing_str = ", ".join(getattr(item, "group_missing_repres", []))
                    return f"{key} [Missing: {missing_str}]"
                return key
            if col == 7: return item.category
            if col == 8: # Preset
                return item.preset_name if item.preset_name else "-"
            if col == 9: return str(item.version)
            if col == 10: return str(getattr(item, "version_user", ""))
            if role == Qt.DisplayRole:
                if col == 11: return str(item.last_ayon_version) if item.last_ayon_version is not None else "-"
                if col == 12: 
                    m = item.age_minutes
                    if self.age_unit == "minutes": return f"{m}m"
                    if self.age_unit == "hours": return f"{m//60}h"
                    if self.age_unit == "days": return f"{m//1440}d"
                    
                    # Default auto-formatting if no specific unit set
                    if m < 60: return f"{m}m"
                    if m < 1440: return f"{m//60}h"
                    return f"{m//1440}d"
                if col == 13: return item.review_status
                if col == 14: return item.ayon_path
                if col == 15: # Key Value Pairs
                    return self._get_all_tokens_string(item)
                if col == 16: return item.ingest_status
            else:
                # For EditRole in non-editable columns
                return None
                
        elif role == Qt.ToolTipRole:
            if col == 6:   # the other of Group Name / Group By
                key = getattr(item, "group_key", "") or ""
                key = "-" if key.startswith("solo:") or not key else key
                name = getattr(item, "group_name", "") or "(no group definition)"
                blocked = getattr(item, "group_blocked", "")
                return f"Group Name: {name}\nGroup By: {key}" + (f"\n{blocked}" if blocked else "")
            checks_tip = check_messages(item)
            if checks_tip and col != 14:
                info = self.item_info(item) if getattr(self, "item_info_tooltip", False) else ""
                return checks_tip + ("\n\n" + info if info else "")
            if col == 14 and item.ayon_path:
                return {"user": "Assigned by hand (kept by Assign / Guess Assign).",
                        "exact": "Assigned by Assign (exact name match).",
                        "guess": "Guessed by Guess Assign - not confirmed. Assign it by hand to keep it.",
                        }.get(getattr(item, "ayon_assigned_by", ""), "")
            if not getattr(self, "item_info_tooltip", False):
                return None  # Preferences > GUI > Item Info Tooltip is off
            return self.item_info(item) or None
        
        elif role == Qt.CheckStateRole and col == 0:
            return Qt.Checked if item.is_tagged else Qt.Unchecked

        elif role == Qt.DecorationRole and col == 1:
            return item.thumbnail  # always the item's own (AYON thumbnails only in the AYON tree)

        elif role == Qt.BackgroundRole:
            if item.is_selected:
                return None # Handled by selection model usually
            
            if col == 0 and (getattr(item, "version_collision", False) or getattr(item, "is_duplicate", False)):
                return QColor("#ff8c00")
                
            if getattr(item, "check_errors", None):     # failed Error checks (logic/checks.py)
                return QColor(CHECK_ERROR_BG)
            if getattr(item, "group_error", False) or getattr(item, "group_blocked", ""):
                return QColor("#3e1f1f")
            if getattr(item, "check_warnings", None):
                return QColor(CHECK_WARNING_BG)

            if getattr(self, "show_grouped", False):
                g_idx = getattr(item, "group_index", 0)
                if not hasattr(self, "GROUP_DIM_COLORS"):
                    self.GROUP_DIM_COLORS = [
                        QColor("#1b2430"),  # Dim Steel Blue
                        QColor("#251c30"),  # Dim Soft Purple
                        QColor("#18292e"),  # Dim Dark Cyan / Teal
                        QColor("#1c213d"),  # Dim Indigo
                        QColor("#241e3d"),  # Dim Blue-Violet
                        QColor("#2b1e2c"),  # Dim Dark Violet
                    ]
                return self.GROUP_DIM_COLORS[g_idx % len(self.GROUP_DIM_COLORS)]

            if not item.is_tagged:
                return None # Or a dim color?

        return None

    def setData(self, index, value, role=Qt.EditRole):
        if not index.isValid() or not (0 <= index.row() < len(self.items)):
            return False

        item = self.items[index.row()]
        col = index.column()

        if role == Qt.CheckStateRole and col == 0:
            item.is_tagged = _is_checked(value)  # on a paired review: the whole pair
            # Emit for every row of the pair to refresh ForegroundRole color
            for member in item.pair_members():
                try:
                    r = self._items.index(member)
                except ValueError:
                    continue
                self.dataChanged.emit(self.index(r, 0), self.index(r, self.columnCount()-1))
            return True
        
        if role == Qt.EditRole:
            if col == 2:
                if not self.label_allowed(value):
                    return False
                item.label = value
            elif col == 4: # Variant User
                item.variant_user = value
                # Emit for the entire row to update Variant, Product Name, and tokens
                self.dataChanged.emit(self.index(index.row(), 0), self.index(index.row(), self.columnCount()-1))
                return True
            elif col == 9: # Version
                try:
                    item.version = int(value)
                except ValueError:
                    return False
            elif col == 10: # Version User
                item.version_user = str(value).strip()
                self.dataChanged.emit(self.index(index.row(), 0), self.index(index.row(), self.columnCount()-1))
                return True
            self.dataChanged.emit(index, index)
            return True

        return False

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole:
            if orientation == Qt.Horizontal:
                if section == 6 and getattr(self, "show_grouped", False):
                    return GROUP_NAME_HEADER
                return self.COLUMNS[section]
            else:
                return str(section + 1)
        return None

    def flags(self, index):
        if not index.isValid():
            return Qt.NoItemFlags
        
        flags = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if index.column() == 0:
            flags |= Qt.ItemIsUserCheckable
        if index.column() in [2, 4, 9, 10]: # Label, Variant User, Version, Version User
            item = self.items[index.row()] if 0 <= index.row() < len(self.items) else None
            if not (item is not None and item.pair_main is not None and index.column() in self.INHERITED_COLUMNS):
                flags |= Qt.ItemIsEditable  # paired review: edit the main file instead
            
        return flags

    def clear(self):
        self.beginResetModel()
        self._items = []
        self.version_stacks = {}
        self.endResetModel()

    def set_age_unit(self, unit):
        if unit in ["minutes", "hours", "days"]:
            self.age_unit = unit
            self.layoutChanged.emit()

    def add_items(self, new_items):
        if not new_items:
            return  # beginInsertRows(n, n-1) would be an invalid range
        for item in new_items:
            item.model = self
            if hasattr(item, "thumbnail_image") and item.thumbnail_image:
                item.thumbnail = QPixmap.fromImage(item.thumbnail_image)
                try:
                    delattr(item, "thumbnail_image")
                except AttributeError:
                    pass
        self.beginInsertRows(QModelIndex(), len(self._items), len(self._items) + len(new_items) - 1)
        self._items.extend(new_items)
        self.rebuild_version_stacks()
        self.endInsertRows()
        self.order_pairs()

    def order_pairs(self):
        """Keep every paired review row directly below its main file (whatever the sort)."""
        ids = {id(it) for it in self._items}
        new, placed = [], set()
        for it in self._items:
            if id(it) in placed:
                continue
            main = getattr(it, "pair_main", None)
            if main is not None and id(main) in ids:
                continue  # placed right after its main file
            new.append(it)
            placed.add(id(it))
            for r in getattr(it, "paired_reviews", None) or []:
                if id(r) in ids and id(r) not in placed:
                    new.append(r)
                    placed.add(id(r))
        for it in self._items:  # safety: never lose a row
            if id(it) not in placed:
                new.append(it)
                placed.add(id(it))
        if all(a is b for a, b in zip(new, self._items)):
            return
        self.layoutAboutToBeChanged.emit()
        old_items = list(self._items)
        persistent = self.persistentIndexList()
        self._items[:] = new
        new_row = {id(it): r for r, it in enumerate(self._items)}
        for idx in persistent:
            if 0 <= idx.row() < len(old_items):
                r = new_row.get(id(old_items[idx.row()]))
                if r is not None:
                    self.changePersistentIndex(idx, self.index(r, idx.column()))
        self.layoutChanged.emit()

    def remove_items(self, items_to_remove):
        if not items_to_remove:
            return
        items_set = set(items_to_remove)
        indices_to_remove = sorted(
            [i for i, item in enumerate(self._items) if item in items_set],
            reverse=True
        )
        if not indices_to_remove:
            return
        # A removed main file releases its reviews; a removed review leaves its main file
        for item in items_to_remove:
            if hasattr(item, "unpair_all"):
                item.unpair_all()

        for idx in indices_to_remove:
            self.beginRemoveRows(QModelIndex(), idx, idx)
            self._items.pop(idx)
            self.endRemoveRows()

        self.rebuild_version_stacks()

    def get_version_stack_key(self, item):
        import os
        import re
        
        filename = os.path.basename(item.file_path)
        version_regex = getattr(self, "version_regex", r"([._]v|v)(\d+)")
        
        if item.is_sequence:
            # 1. remove file counter
            base_no_counter = strip_sequence_counter(filename)
            
            # Get extension
            ext = os.path.splitext(filename)[1].lower()
            if ext and re.match(r"^\.\d+$", ext):
                ext = ""
            name_no_counter = f"{base_no_counter}{ext}"
            
            # 2. remove the version by the regex (entire match)
            clean_name = re.sub(version_regex, "", name_no_counter, flags=re.IGNORECASE)
            return (self._stack_dir(item, version_regex), clean_name.lower(), True)
        else:
            # Still / video / other category:
            # 1. remove the version by the regex (entire match)
            clean_name = re.sub(version_regex, "", filename, flags=re.IGNORECASE)
            return (self._stack_dir(item, version_regex), clean_name.lower(), False)

    @staticmethod
    def _stack_dir(item, version_regex):
        """Folder part of a version-stack key: same name in different shot folders must
        not stack, but shot/v001/x.exr and shot/v002/x.exr (version folders) should."""
        d = os.path.dirname(item.file_path or "")
        parent, ver = parse_version_folder(d, version_regex)
        if ver is not None:
            d = parent
        return os.path.normcase(os.path.normpath(d)) if d else ""

    def rebuild_version_stacks(self):
        old_picked = {key: stack["picked"] for key, stack in getattr(self, "version_stacks", {}).items() if stack["picked"] is not None}
        self.version_stacks = {}
        for item in self._items:
            item.model = self
            key = self.get_version_stack_key(item)
            if key not in self.version_stacks:
                self.version_stacks[key] = {
                    "items": [],
                    "picked": None,
                    "min": None,
                    "max": None
                }
            self.version_stacks[key]["items"].append(item)
        
        for key, stack in self.version_stacks.items():
            versions = [item.version for item in stack["items"]]
            stack["min"] = min(versions) if versions else 1
            stack["max"] = max(versions) if versions else 1
            
            if key in old_picked and old_picked[key] in versions:
                stack["picked"] = old_picked[key]
            else:
                stack["picked"] = stack["max"]

    def hidden_by_category(self, item):
        from logic.items import hidden_by_category
        return hidden_by_category(item, getattr(self, "hidden_categories", None))

    def is_item_visible_by_v_stack(self, item, v_stack_enabled):
        if not v_stack_enabled:
            return True
        key = self.get_version_stack_key(item)
        if key in self.version_stacks:
            stack = self.version_stacks[key]
            return item.version == stack["picked"]
        return True

    def toggle_tag_selection(self, selection_model):
        """Toggle ingest tag for all selected rows."""
        rows = set(index.row() for index in selection_model.selectedRows())
        done = set()
        for row in rows:
            item = self.items[row]
            root = item.pair_main if item.pair_main is not None else item
            if id(root) in done:
                continue  # a main file and its reviews are toggled together, once
            done.add(id(root))
            root.is_tagged = not root.is_tagged
        
        # Notify views
        if rows:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self.items) - 1, self.columnCount() - 1))

    def label_allowed(self, text):
        """True when `text` matches Preferences > GUI > Allowed Label Characters.

        Checked when a label is typed or changed by a label command, not while typing.
        An empty pattern switches the check off; an invalid one is reported once in the
        log and also switches it off (so a typo in the preference never blocks work)."""
        pattern = (self.label_allowed_regex or "").strip()
        if not pattern:
            return True
        try:
            ok = re.fullmatch(pattern, str(text)) is not None
        except re.error as e:
            if getattr(self, "_bad_label_regex", None) != pattern:
                self._bad_label_regex = pattern
                logging.warning(f"Allowed Label Characters '{pattern}' is not a valid regex ({e}); labels are not checked.")
            return True
        if not ok:
            self.label_refused.emit(str(text), pattern)
        return ok

    def modify_labels(self, selection_model, action, data=None):
        """Apply bulk modifications to labels of selected items."""
        rows = set(index.row() for index in selection_model.selectedRows())
        if not rows: return
        
        for row in rows:
            item = self.items[row]
            before = item.label
            if action == "reset":
                # Strip extensions, counters, and versions to reset to base name
                name = os.path.splitext(item.filename)[0]
                name = re.sub(r'[\._]\d{3,6}$', '', name)
                name = re.sub(r'(_v\d+)', '', name)
                item.label = name
            elif action == "prefix":
                item.label = f"{data}{item.label}"
            elif action == "suffix":
                item.label = f"{item.label}{data}"
            elif action == "search_replace":
                search_str, replace_str = data
                if search_str in ["", "*"]:
                    item.label = replace_str
                else:
                    item.label = item.label.replace(search_str, replace_str)
            elif action == "trim_length":
                # Only keep first N characters
                try:
                    n = int(data)
                    item.label = item.label[:n]
                except (ValueError, TypeError):
                    pass
            elif action == "trim_right":
                # Remove N characters from right
                try:
                    n = int(data)
                    if n > 0:
                        item.label = item.label[:-n] if n < len(item.label) else ""
                except (ValueError, TypeError):
                    pass
            elif action == "trim_left":
                # Remove N characters from left
                try:
                    n = int(data)
                    if n > 0:
                        item.label = item.label[n:] if n < len(item.label) else ""
                except (ValueError, TypeError):
                    pass
            if item.label != before and not self.label_allowed(item.label):
                item.label = before  # refused: keep the old label

        # Notify views that Label column (2) changed
        self.dataChanged.emit(self.index(min(rows), 2), self.index(max(rows), 2))

    def sort(self, column, order=Qt.AscendingOrder):
        """Sort model by a specific column."""
        if not self.items:
            return

        def get_value(item):
            if column == 0: return item.is_tagged
            if column == 2: return item.label
            if column == 3:
                if getattr(item, "variant_user", "") and item.variant_user.strip():
                    return item.variant_user.strip()
                return self.variant_value(item)
            if column == 4: return getattr(item, "variant_user", "") or ""
            if column == 5: return self.product_name(item)
            if column == 6: return getattr(item, "group_key", "") or ""
            if column == 7: return item.category
            if column == 8: return item.preset_name or ""
            if column == 9: return item.version
            if column == 10: return getattr(item, "version_user", "") or ""
            if column == 11: return item.last_ayon_version or 0
            if column == 12: return item.age_minutes
            if column == 13: return item.review_status
            if column == 14: return item.ayon_path
            return ""

        def safe_key(item):
            v = get_value(item)
            if v is None:
                return (2, "")
            if isinstance(v, bool):
                return (0, int(v))
            if isinstance(v, (int, float)):
                return (0, v)
            sv = str(v)
            return (0, int(sv)) if sv.strip().isdigit() else (1, sv.lower())

        reverse = (order == Qt.DescendingOrder)
        # Proper layout change so selections/editors follow their rows
        self.layoutAboutToBeChanged.emit()
        old_items = list(self._items)
        persistent = self.persistentIndexList()
        self._items.sort(key=safe_key, reverse=reverse)
        new_row = {id(it): r for r, it in enumerate(self._items)}
        for idx in persistent:
            if 0 <= idx.row() < len(old_items):
                r = new_row.get(id(old_items[idx.row()]))
                if r is not None:
                    self.changePersistentIndex(idx, self.index(r, idx.column()))
        self.layoutChanged.emit()
        self.order_pairs()  # paired reviews stay right below their main file

    # ------------------------------------------------------------------
    # Token expansion: all logic lives in logic/tokens.py (pure Python).
    # The model only supplies settings (product name template, fps, tool
    # paths, thumbnail/review path rules) through the attributes below.
    # ------------------------------------------------------------------
    @property
    def app_dir(self):
        return app_dir





    def _get_replacements(self, item, text="", use_global_camel=False):
        """{"{token}": value} for every known token (kept for older callers/tests)."""
        vals = tokens.all_values(item, self)
        for alias, canonical in tokens.ALIASES.items():
            key = "{" + canonical + "}"
            if key in vals:
                vals["{" + alias + "}"] = vals[key]
        return vals

    def _get_all_tokens_string(self, item):
        """Returns a string listing all key=value pairs for the item."""
        vals = tokens.all_values(item, self)
        pairs = [f"{k}={v}" for k, v in vals.items() if v]
        primary_names = ["folder_name", "task_name", "variant_parsed", "sequence", "episode"]
        for mk, mv in (item.metadata or {}).items():
            if mk not in primary_names:
                text = str(mv)
                if len(text) > ALL_TOKENS_MAX:   # e.g. a ComfyUI workflow: in full in the Inspector
                    text = text[:ALL_TOKENS_MAX] + "\u2026"
                pairs.append(f"{{metadata.{mk}}}={text}")
        return "  ".join(pairs)




    def perform_rename_to_label(self, selected_paths, version_regex):
        """
        Renames files on disk based on their model label.
        Handles sequences and avoids collisions.
        Returns the number of items (files or sequences) renamed.
        """
        import os
        import re
        
        # 1. Map selected paths to items in our model
        abs_selected = {os.path.normpath(os.path.abspath(p)) for p in selected_paths}
        items_to_rename = []
        seen_items = set()
        
        for item in self.items:
            item_abs = os.path.normpath(os.path.abspath(item.file_path))
            if item_abs in abs_selected and item not in seen_items:
                items_to_rename.append(item)
                seen_items.add(item)
                
        if not items_to_rename:
            return 0

        renamed_count = 0
        
        for item in items_to_rename:
            directory = os.path.dirname(item.file_path)
            orig_filename = os.path.basename(item.file_path)
            base, ext = os.path.splitext(orig_filename)
            
            # Extract version string if present (e.g. _v001)
            ver_match = re.search(version_regex, orig_filename, re.IGNORECASE)
            ver_str = ver_match.group(0) if ver_match else ""
            
            # New base name (label + version)
            new_base_no_counter = item.label + ver_str
            
            # Collect all files belonging to this item
            files_to_move = [] # (old_full, new_full)
            collision = False
            
            if item.is_sequence:
                # Pattern: strip counter and version from original filename
                name_no_ver = re.sub(version_regex, "", orig_filename, flags=re.IGNORECASE)
                pattern_base = strip_sequence_counter(name_no_ver)
                
                # Get all files in directory
                try:
                    all_dir_files = [f for f in os.listdir(directory) if os.path.isfile(os.path.join(directory, f))]
                except Exception:
                    continue
                
                for f in all_dir_files:
                    f_no_ver = re.sub(version_regex, "", f, flags=re.IGNORECASE)
                    f_pattern_base = strip_sequence_counter(f_no_ver)
                    f_ver_match = re.search(version_regex, f, re.IGNORECASE)
                    f_ver_str = f_ver_match.group(0) if f_ver_match else ""
                    
                    if f_pattern_base == pattern_base and f_ver_str == ver_str and f.lower().endswith(ext.lower()):
                        # It's part of the sequence.
                        f_base, f_ext = os.path.splitext(f)
                        counter_match = re.search(r"([._]?)(\d+)$", f_base)
                        sep = ""
                        counter = ""
                        if counter_match:
                            sep = counter_match.group(1)
                            counter = counter_match.group(2)
                        
                        new_name = new_base_no_counter + sep + counter + f_ext
                        old_full = os.path.join(directory, f)
                        new_full = os.path.join(directory, new_name)
                        
                        if os.path.exists(new_full) and old_full != new_full:
                            collision = True
                            break
                        files_to_move.append((old_full, new_full))
            else:
                # Single file
                new_name = new_base_no_counter + ext
                old_full = os.path.normpath(os.path.abspath(item.file_path))
                new_full = os.path.join(directory, new_name)
                
                if os.path.exists(new_full) and old_full != new_full:
                    collision = True
                else:
                    files_to_move.append((old_full, new_full))
                    
            if not collision and files_to_move:
                success = True
                for old_p, new_p in files_to_move:
                    try:
                        if old_p == new_p: continue
                        os.rename(old_p, new_p)
                        # If this was the representative file_path, update it
                        if old_p == os.path.normpath(os.path.abspath(item.file_path)):
                            item.file_path = new_p
                            item.filename = os.path.basename(new_p)
                    except Exception as e:
                        print(f"Failed to rename {old_p} -> {new_p}: {e}")
                        success = False
                
                if success:
                    renamed_count += 1

        if renamed_count > 0:
            self.layoutChanged.emit()
            
        return renamed_count


AGE_UNIT_MINUTES = {"minutes": 1, "hours": 60, "days": 1440}


def age_limit_minutes(value, units):
    """Age filter limit: a file passes when its age (whole minutes) is below this.

    "2 hours" = younger than 120 minutes. (It used to add one unit, so "1 day" let
    through files up to 2 days old.)"""
    return max(0, int(value)) * AGE_UNIT_MINUTES.get(units, 1)
