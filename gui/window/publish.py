"""CSV export, validation, AYON publish, ingest check, PDF report, duplicate / version checks.

Mixin of MainWindow (gui/main_window.py): methods use the window's
attributes (self.model, self.config, self.thumb_area, ...).
"""
import os
import re
import json
import csv
import tempfile
import subprocess
import logging
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QSplitter, 
                             QPushButton, QMessageBox, QInputDialog, QApplication,
                             QDialog, QLineEdit, QLabel, QHBoxLayout, QPlainTextEdit, QFormLayout, QScrollArea, QCheckBox, QStyle)
from PySide6.QtCore import Qt, QTimer, QItemSelectionModel, QItemSelection, QThread, Signal, QRect
from PySide6.QtGui import QKeySequence, QCursor, QShortcut, QPainter, QColor, QImage, QAction, QTextCursor

from gui.top_bar import TopBar
from gui.ayon_panel import AyonPanel
from gui.filter_panel import FilterPanel
from gui.thumbnail_area import ThumbnailArea
from gui.spreadsheet_panel import SpreadsheetPanel
from gui.prefs_dialog import PreferencesDialog
from logic.image_model import ImageTableModel
from logic.csv_model import CSVPreviewModel
from logic.scanner import ImageScanner, ThumbnailConversionWorker, ReviewConversionWorker
from gui.conversion_queue_dialog import ConversionQueueDialog
from gui.notify import show_info, play_notification_sound
from ayon_client import AyonClient
from utils import evaluate_preset
from logic.tag_parser import get_parse_target, parse_item_tags
from logic.grouping_engine import (
    compute_group_key, find_matching_group_def, 
    validate_group_representations, apply_group_inheritance,
    pair_group_reviews, apply_thumbnail_source_inheritance, repre_of
)
from gui.window.dialogs import RenameDialog, HelpContentWidget, HelpOverlay, SearchReplaceDialog
from gui.window.ayon_threads import AyonFolderThumbnailThread, AyonThumbnailDownloadThread, AyonGetRepreThread
import html as html_lib
from logic.settings import value



class PublishMixin:
    def perform_export_csv(self):
        tagged_items = self._get_tagged_for_ingest()
        if not tagged_items: return
        
        source_folder = self.config.get("last_source_folder")
        if not source_folder or not os.path.exists(source_folder):
            QMessageBox.warning(self, "Export CSV", "No valid source folder scanned.")
            return

        # 1. Validate items
        self.log_message("Export CSV: Running validation checks...")
        valid_items, dup_groups, collision_details = self._validate_tagged_items(tagged_items)
            
        total_dups = sum(len(g) for g in dup_groups.values())
        total_colls = len(collision_details)

        if not valid_items:
            msg = "All selected items were skipped due to errors / duplicate checks:\n\n"
            if dup_groups:
                msg += f"Duplicate items ({total_dups}):\n"
                for ident, items in dup_groups.items():
                    labels = ", ".join([f"'{it.label}' ({it.filename})" for it in items])
                    msg += f"  - [{ident}]: {labels}\n"
                msg += "\n"
            if total_colls:
                msg += f"Version collisions ({total_colls}):\n"
                for item, prod_name, eff_v, last_v in collision_details:
                    msg += f"  - {item.label}: v{eff_v} <= AYON v{last_v}\n"
            
            invalid_items = list(set([it for g in dup_groups.values() for it in g] + [item for item, _, _, _ in collision_details]))
            self.select_items(invalid_items)
            msg += "\nThe skipped items have been selected in the interface."
            QMessageBox.warning(self, "Export CSV", msg)
            return

        # 2. Export logic
        folder_name = os.path.basename(os.path.abspath(source_folder))
        if not folder_name: folder_name = "export"
        csv_path = os.path.join(source_folder, f"{folder_name}.csv")
        
        try:
            self._write_csv_from_preview(valid_items, csv_path)
            self.log_message(f"Exported {len(valid_items)} items to CSV: {csv_path}", "success")
            
            # Summary message
            summary = f"CSV exported successfully to:\n{csv_path}\n\n"
            summary += f"Total exported: {len(valid_items)}\n"
            if total_dups or total_colls:
                summary += f"Total skipped: {total_dups + total_colls}\n"
                if total_dups:
                    summary += f"  - Duplicates ({total_dups}):\n"
                    for ident, items in dup_groups.items():
                        labels = ", ".join([f"'{it.label}' ({it.filename})" for it in items])
                        summary += f"    * [{ident}]: {labels}\n"
                if total_colls:
                    summary += f"  - Version collisions ({total_colls}):\n"
                    for item, prod_name, eff_v, last_v in collision_details:
                        summary += f"    * {item.label} (v{eff_v} <= v{last_v})\n"
                
                invalid_items = list(set([it for g in dup_groups.values() for it in g] + [item for item, _, _, _ in collision_details]))
                self.select_items(invalid_items)
                summary += "\nThe skipped items have been selected in the interface."
            
            show_info(self, "Export CSV", summary, self.config)
            
        except Exception as e:
            self.log_message(f"Failed to export CSV: {e}", "error")
            QMessageBox.critical(self, "Export CSV", f"Failed to export CSV: {e}")

    def _on_show_grouped_toggled(self, checked):
        """Handle Show Grouped toggle from spreadsheet panel toolbar."""
        if hasattr(self, "model") and self.model:
            self.model.show_grouped = checked
            self.model.headerDataChanged.emit(Qt.Horizontal, 6, 6)  # Group By <-> Group Name
        self._update_grouping_and_inheritance()
        if hasattr(self, "spreadsheet"):
            self.spreadsheet._apply_row_heights()  # group gaps appear / disappear

    def _update_grouping_and_inheritance(self):
        """Compute grouping key, validate representations, apply column inheritance, and set group background indices."""
        if not hasattr(self, "model") or not self.model or not self.model.items:
            return

        from logic.grouping_engine import apply_grouping
        apply_grouping(self.model.items, self.config, self.model)  # same pass as core.Session

        if getattr(self.model, "show_grouped", False):
            self.model.items.sort(key=lambda it: (getattr(it, "group_index", 0), getattr(it, "representation", "") or ""))

        self.model.layoutChanged.emit()
        self.model.order_pairs()  # paired reviews right below their main file, whatever the sort
        if hasattr(self, "filter_panel"):
            self.filter_panel.tree.viewport().update()  # check frames follow the new results
        if hasattr(self, "spreadsheet"):
            self.spreadsheet.update_filtering()
        if hasattr(self, "thumb_area"):
            self.thumb_area.rearrange_items()

    def refresh_checks(self, log=True):
        """Run the presets' error / warning checks again (logic/checks.py) - after the
        metadata arrived, or after the presets changed - and repaint the rows."""
        if not getattr(self, "model", None) or not self.model.items:
            return 0, 0
        from logic import checks
        n_err, n_warn = checks.apply(
            self.model.items, lambda it: (lambda t: self.model.expand_tokens(t, it)))
        self.model.layoutChanged.emit()
        if hasattr(self, "spreadsheet"):
            self.spreadsheet.update_filtering()
        if hasattr(self, "filter_panel"):
            self.filter_panel.tree.viewport().update()  # red / orange frames, tooltips
        if log and (n_err or n_warn):
            self.log_message(f"Checks: {n_err} item(s) with errors, {n_warn} with warnings "
                             f"(hover a red / orange row for the reason).",
                             "warning" if not n_err else "error")
        return n_err, n_warn

    def _validate_tagged_items(self, tagged_items):
        """Run duplicity, version collision, and grouping representation checks and return (valid_items, dup_groups, collision_details)."""
        self._update_grouping_and_inheritance()
        
        check_dups = getattr(self, "chk_check_duplicates", None) is None or self.chk_check_duplicates.isChecked()
        check_vers = getattr(self, "chk_check_versions", None) is None or self.chk_check_versions.isChecked()
        check_group_repres = self.config.get("group_do_not_export_missing_repres", True)

        # Reset item validation states
        for item in tagged_items:
            item.is_duplicate = False
            item.version_collision = None

        # 0. Check missing representations in group
        group_blocked_set = set()
        if check_group_repres:
            for item in tagged_items:
                if getattr(item, "group_error", False):
                    group_blocked_set.add(item)

        if group_blocked_set:
            self.log_message(f"Validation Warning: {len(group_blocked_set)} item(s) belong to groups with missing required representations.", "warning")
            for item in group_blocked_set:
                missing_str = ", ".join(getattr(item, "group_missing_repres", []))
                self.log_message(f"  - Item '{item.label}' (Group '{item.group_key}') missing representations: {missing_str}", "warning")

        # 0b. Failed checks of the presets (logic/checks.py); Preferences > AYON decides
        # whether rows with errors / warnings are left out of the publish and the CSV
        from logic.settings import value
        skip_err = bool(value(self.config, "publish_skip_check_errors"))
        skip_warn = bool(value(self.config, "publish_skip_check_warnings"))
        check_blocked = set()
        errored = [it for it in tagged_items if getattr(it, "check_errors", None)]
        if errored:
            if skip_err:
                check_blocked.update(errored)
            self.log_message(f"Checks: {len(errored)} item(s) have errors - "
                             + ("not published." if skip_err else "published anyway (Preferences > AYON)."),
                             "error")
            for item in sorted(errored, key=lambda i: i.label or ""):
                for msg in item.check_errors:
                    self.log_message(f"  - {item.label}: {msg}", "error")
        warned = [it for it in tagged_items if getattr(it, "check_warnings", None)]
        if warned:
            if skip_warn:
                check_blocked.update(warned)
            self.log_message(f"Checks: {len(warned)} item(s) have warnings - "
                             + ("not published (Preferences > AYON)." if skip_warn else "published."),
                             "warning")
            for item in sorted(warned, key=lambda i: i.label or ""):
                for msg in item.check_warnings:
                    self.log_message(f"  - {item.label}: {msg}", "warning")
        group_blocked_set |= check_blocked

        # 0c. Group definitions that hold back the whole group (Preferences > Grouping)
        held = [it for it in tagged_items if getattr(it, "group_blocked", "")]
        if held:
            self.log_message(f"Groups: {len(held)} item(s) not published - a repre of their group has errors.", "error")
            for reason in sorted({it.group_blocked for it in held}):
                self.log_message(f"  - {reason}", "error")
            group_blocked_set |= set(held)

        # 1. Run Duplicity Test (if enabled)
        duplicate_set = set()
        dup_groups = {}
        if check_dups:
            duplicate_set, dup_groups = self._check_duplicates_in_list(tagged_items)
            for item in duplicate_set:
                item.is_duplicate = True
        
        # 2. Run Version Collision Test (Synchronous, if enabled)
        collision_set = set()
        collision_details = []
        if check_vers:
            project = self.ayon_panel.combo_project.currentText()
            v_map = {}
            if project:
                v_map = self._check_versions_sync(tagged_items)
            
            path_map = self.ayon_panel.get_path_to_id_map()
            for item in tagged_items:
                if not item.ayon_path:
                    continue
                folder_path = "/".join(item.ayon_path.split("/")[:-1])
                f_id = path_map.get(folder_path)
                if f_id:
                    prod_name = self.model.product_name(item)
                    key = f"{f_id}|{prod_name}|{item.product_type}"
                    last_v = v_map.get(key)
                    if last_v is not None:
                        item.last_ayon_version = last_v
                        eff_v = item.effective_version
                        try:
                            eff_v_int = int(eff_v)
                            is_colliding = (last_v >= eff_v_int)
                        except (ValueError, TypeError):
                            is_colliding = True
                            
                        if is_colliding:
                            item.version_collision = True
                            collision_set.add(item)
                            collision_details.append((item, prod_name, eff_v, last_v))
                        else:
                            item.version_collision = False
        
        valid_items = []
        for item in tagged_items:
            if item in duplicate_set or item in collision_set or item in group_blocked_set:
                continue
            valid_items.append(item)
            
        return valid_items, dup_groups, collision_details

    def _check_duplicates_in_list(self, items):
        """Returns tuple of (duplicate_set, dup_groups)."""
        dup_template = self.config.get("duplicate_identity", "{ayon_path_val}{prod_name}{variant}{item.version}")
        identity_map = {}
        for item in items:
            identity = self.model.expand_tokens(dup_template, item)
            if identity not in identity_map:
                identity_map[identity] = []
            identity_map[identity].append(item)
            
        dup_groups = {}
        duplicate_set = set()
        for identity, group in identity_map.items():
            if len(group) > 1:
                dup_groups[identity] = group
                for item in group:
                    duplicate_set.add(item)
                    
        return duplicate_set, dup_groups

    def _check_versions_sync(self, items):
        """Synchronously fetch versions from AYON for the provided items."""
        import time
        start_t = time.perf_counter()
        project = self.ayon_panel.combo_project.currentText()
        if not project: return {}
        
        path_map = self.ayon_panel.get_path_to_id_map()
        folder_ids = set()
        for item in items:
            if not item.ayon_path: continue
            folder_path = "/".join(item.ayon_path.split("/")[:-1])
            f_id = path_map.get(folder_path)
            if f_id: folder_ids.add(f_id)
            
        if not folder_ids: return {}
        
        try:
            print(f"[Timer] Starting synchronous pull of last versions for {len(folder_ids)} folders in project '{project}' from AYON...")
            res = self.ayon.get_last_versions(project, list(folder_ids))
            elapsed = time.perf_counter() - start_t
            print(f"[Timer] Synchronous pull of last versions from AYON took {elapsed:.4f} seconds.")
            return res
        except Exception as e:
            self.log_message(f"Version check failed during export: {e}", "error")
            return {}

    def _validated_for_publish(self, title):
        """The tagged items that pass validation (duplicates, versions, groups, checks);
        asks whether to go on when some are skipped. None = nothing to publish / canceled."""
        tagged_items = self._get_tagged_for_ingest()
        if not tagged_items:
            return None

        # 1. Validate items
        self.log_message(f"{title}: Running validation checks...")
        valid_items, dup_groups, collision_details = self._validate_tagged_items(tagged_items)
        
        total_dups = sum(len(g) for g in dup_groups.values())
        total_colls = len(collision_details)
        
        # Log duplicates in detail to log console
        if dup_groups:
            self.log_message(f"Validation Warning: Found {total_dups} duplicate items across {len(dup_groups)} duplicate identities:", "warning")
            for identity, group in dup_groups.items():
                self.log_message(f"  - Duplicate identity '{identity}':", "warning")
                for item in group:
                    prod_name = self.model.product_name(item)
                    self.log_message(f"      * '{item.label}' (File: {item.filename}, AYON Path: {item.ayon_path}, Product: {prod_name}, Version: v{item.effective_version})", "warning")

        # Log version collisions in detail to log console
        if collision_details:
            self.log_message(f"Validation Warning: Found {total_colls} version collisions:", "warning")
            for item, prod_name, eff_v, last_v in collision_details:
                self.log_message(f"  - '{item.label}' (Product: {prod_name}, Version: v{eff_v} <= existing AYON v{last_v})", "warning")

        if dup_groups or collision_details:
            popup_lines = []
            
            if dup_groups:
                popup_lines.append(f"<b>DUPLICATE ITEMS ({total_dups} items in {len(dup_groups)} groups):</b>")
                g_idx = 1
                displayed_items = 0
                max_display = 20
                for identity, group in dup_groups.items():
                    if displayed_items >= max_display:
                        remaining_dups = total_dups - displayed_items
                        popup_lines.append(f"  <i>... and {remaining_dups} more duplicate items (see log console for full list)</i>")
                        break
                    popup_lines.append(f"<b>Group {g_idx}</b> (Identity: <i>{identity}</i>):")
                    for item in group:
                        popup_lines.append(f"  • <b>{item.label}</b> (File: {item.filename}, Version: v{item.effective_version}, AYON Path: {item.ayon_path})")
                        displayed_items += 1
                        if displayed_items >= max_display:
                            break
                    g_idx += 1
                popup_lines.append("")
                
            if collision_details:
                popup_lines.append(f"<b>VERSION COLLISIONS ({total_colls} items):</b>")
                displayed_colls = 0
                max_coll_display = 15
                for item, prod_name, eff_v, last_v in collision_details:
                    popup_lines.append(f"  • <b>{item.label}</b>: Version v{eff_v} ≤ existing AYON version v{last_v} (Product: {prod_name})")
                    displayed_colls += 1
                    if displayed_colls >= max_coll_display:
                        remaining_colls = total_colls - displayed_colls
                        if remaining_colls > 0:
                            popup_lines.append(f"  <i>... and {remaining_colls} more version collisions (see log console)</i>")
                        break
                popup_lines.append("")

            if not valid_items:
                dialog_text = "<b>All selected items were skipped due to validation errors:</b><br/><br/>"
                dialog_text += "<br/>".join(popup_lines)
                QMessageBox.warning(self, title, dialog_text)
                return None
            else:
                dialog_text = f"<b>Found {total_dups + total_colls} invalid items which will be skipped:</b><br/><br/>"
                dialog_text += "<br/>".join(popup_lines)
                dialog_text += f"<br/><b>Do you want to proceed with publishing the remaining {len(valid_items)} valid item(s)?</b>"
                res = QMessageBox.question(self, title, dialog_text, QMessageBox.Yes | QMessageBox.No)
                if res == QMessageBox.No:
                    return None

        if not valid_items:
            self.log_message(f"{title}: nothing left to publish after validation.", "warning")
        return valid_items

    def perform_publish_local(self):
        valid_items = self._validated_for_publish("Publish Ayon Local")
        if not valid_items:
            return

        # 2. Proceed with publish
        project = self.ayon_panel.combo_project.currentText()
        
        # Ingest log CSV (and later the PDF report) go to the Ingest Log Folder
        import datetime
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        csv_path = os.path.normpath(os.path.join(self._ingest_log_dir(project), f"ayon_ingest_{timestamp}.csv"))
        self.log_message(f"Ingest log: {csv_path}", "info")
        
        try:
            self._write_csv_from_preview(valid_items, csv_path)
        except Exception as e:
            self.log_message(f"Failed to write temporary CSV: {e}", "error")
            QMessageBox.critical(self, "CSV Error", f"Failed to write temporary CSV: {e}")
            return
        
        from logic.traypublisher import build_command, build_env
        cmd = build_command(csv_path, project, self.config, self.secrets)
        print(cmd)

        try:
            # Environment with the Ftrack credentials (install.json)
            env = build_env(self.secrets)
            
            # Show log console and inform user
            self.log_console.show()
            self.btn_toggle_log.setChecked(True)
            self.log_message("Starting Ayon Publish process...", "info")

            class PublishWorker(QThread):
                line_received = Signal(str)
                
                def __init__(self, cmd, env):
                    super().__init__()
                    self.cmd = cmd
                    self.env = env
                    
                def run(self):
                    # UTF-8 decoding (ayon_console prints UTF-8; the Windows default code page
                    # would raise on some characters and stop reading -> the tool blocks).
                    try:
                        process = subprocess.Popen(
                            self.cmd,
                            env=self.env,
                            stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace",
                            bufsize=1,
                            creationflags=0x08000000
                        )
                    except Exception as e:
                        self.line_received.emit(f"Failed to start TrayPublisher: {e}")
                        return
                    for line in process.stdout:
                        self.line_received.emit(line.strip())
                    rc = process.wait()
                    if rc != 0:
                        self.line_received.emit(f"TrayPublisher exited with code {rc}")

            if getattr(self, "_publish_worker", None) is not None and self._publish_worker.isRunning():
                self.log_message("A publish is already running; wait for it to finish.", "warning")
                return
            self._publish_worker = PublishWorker(cmd, env)
            self._publish_worker.line_received.connect(lambda line: self.log_message(f"[TrayPublisher] {line}"))
            self._publish_worker.finished.connect(lambda: self._on_publish_finished(csv_path, valid_items))
            self._publish_worker.start()

        except Exception as e:
            self.log_message(f"Failed to start TrayPublisher: {e}", "error")

    def _ingest_log_dir(self, project=""):
        """Folder for ingest CSV logs and PDF reports.

        Preferences > General > Ingest Log Folder (${ENV} variables allowed, relative
        paths are relative to the app folder); empty -> <app>/ingestLog. With
        "Per Project Logging" a sub-folder per AYON project is used.
        """
        import tempfile
        from utils import expand_env_vars
        folder = (self.secrets.get("ingest_log_folder") or "").strip()
        folder = expand_env_vars(folder) if folder else ""
        if not folder:
            folder = "ingestLog"
        if not os.path.isabs(folder):
            folder = os.path.join(self._settings_dir(), folder)
        if self.secrets.get("per_project_logging", True) and project:
            safe_project = re.sub(r'[<>:"/\\|?*]', "_", project)
            folder = os.path.join(folder, safe_project)
        try:
            os.makedirs(folder, exist_ok=True)
            return os.path.normpath(folder)
        except OSError as e:
            fallback = os.path.join(tempfile.gettempdir(), "IngestDesktop_ingestLog")
            os.makedirs(fallback, exist_ok=True)
            self.log_message(f"Cannot use Ingest Log Folder '{folder}' ({e}); using {fallback}", "warning")
            return fallback

    def _ingest_item_map(self, items):
        """Lookup from any path the CSV may contain (file, ####/%04d sequence pattern,
        review movie) to the item, normalised and lower-case."""
        def norm(p):
            return os.path.normpath(os.path.abspath(p)).lower() if p else None
        item_map = {}
        for item in items:
            for key in (item.file_path,
                        self.model.expand_tokens("{filename}", item),
                        self.model.expand_tokens("{filename_printf}", item),
                        self.model.expand_tokens("{prefs_review_path}", item)):
                k = norm(key)
                if k and k not in item_map:
                    item_map[k] = item
        return item_map

    def _report_without_check(self, csv_path, valid_items, reason):
        """Ingest Check could not run: still write the PDF report (status "Not checked")."""
        if not self.config.get("create_ingest_report", True):
            return
        if not csv_path or not os.path.exists(csv_path):
            self.log_message(f"No ingest log to build a report from ({csv_path}).", "warning")
            return
        import csv
        delimiter = self.config.get("csv_delimiter", ",")
        quotechar = self.config.get("csv_quotechar", '"')
        try:
            with open(csv_path, "r", newline="", encoding="utf-8") as f:
                reader = csv.reader(f, delimiter=delimiter, quotechar=quotechar)
                headers = next(reader, [])
                rows = [list(r) + [f"Not checked ({reason})"] for r in reader if r]
        except Exception as e:
            self.log_message(f"Cannot read ingest log for the report: {e}", "error")
            return
        cols = {h.lower().strip(): i for i, h in enumerate(headers)}
        def col(*names):
            return next((cols[n] for n in names if n in cols), -1)
        pdf_path = os.path.splitext(csv_path)[0] + "_notChecked.pdf"
        self._last_report_path = None
        self.generate_ingest_pdf_report(pdf_path, rows, list(headers) + ["Check"],
                                        col("file path", "filepath"),
                                        col("ayon path", "folder path", "folder_path"),
                                        col("version", "v"), self._ingest_item_map(valid_items))
        if getattr(self, "_last_report_path", None):
            self._offer_report(self._last_report_path,
                               f"Publish finished. Ingest Check did not run ({reason}).", csv_path=csv_path)

    # -- the PDF report ---------------------------------------------------------
    def open_report(self, path):
        """Open the PDF report (or the CSV log) in its default application."""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        if not path or not os.path.exists(path):
            self.log_message(f"Report not found: {path}", "error")
            return False
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))
        return True

    def _offer_report(self, path, text, csv_path=None):
        """After a publish without Ingest Check: the files written, with Open / Reveal."""
        self._show_publish_result("Publish Report", html_lib.escape(text),
                                  [("Ingest log", csv_path), ("PDF report", path)])

    def _show_publish_result(self, title, html, files, warning=False):
        """The publish summary with the Ingest Log CSV and PDF report: Open and Reveal buttons."""
        files = [(label, p) for label, p in files if p]
        if os.environ.get("INGESTDESKTOP_NO_DIALOGS"):
            print(f"[Publish] {title}: " + ", ".join(f"{l}: {p}" for l, p in files))
            return None
        from gui.publish_result_dialog import PublishResultDialog
        dlg = PublishResultDialog(
            title, html, files,
            icon=QStyle.SP_MessageBoxWarning if warning else QStyle.SP_MessageBoxInformation,
            parent=self, open_file=self.open_report, reveal_file=self.reveal_file,
            default_open="PDF report")
        play_notification_sound(self.config, error=warning)
        dlg.exec()
        return dlg

    def reveal_file(self, path):
        """Show the file in Explorer / Finder."""
        from gui.publish_result_dialog import reveal_path
        if not reveal_path(path):
            self.log_message(f"File not found: {path}", "error")
            return False
        return True

    def _on_publish_finished(self, csv_path, valid_items):
        self.log_message("Publish process finished.", "success")
        self.refresh_ayon()
        
        # Check if Ingest Check is enabled
        if not self.config.get("ayon_ingest_check", True):
            self._report_without_check(csv_path, valid_items, "Ingest Check disabled")
            return
            
        self.log_message("Starting Ingest Check verification...", "info")
        
        import csv
        import shutil
        import datetime
        import ayon_api
        
        if not self.ayon.is_connected:
            self.log_message("AYON is not connected. Ingest Check cannot run.", "error")
            self._report_without_check(csv_path, valid_items, "AYON not connected")
            return
            
        project = self.ayon_panel.combo_project.currentText()
        if not project:
            self.log_message("No project selected for Ingest Check.", "error")
            self._report_without_check(csv_path, valid_items, "no AYON project")
            return
            
        if not csv_path or not os.path.exists(csv_path):
            self.log_message(f"Ingest Log file not found at: {csv_path}", "error")
            return
            
        prepared = self._prepare_ingest_check(csv_path, valid_items)
        if prepared is None:
            return
        ctx, check_rows = prepared
        from logic.ingest_check import IngestChecker
        checker = IngestChecker(ayon_api, project, dict(self.config))

        class IngestCheckWorker(QThread):
            message = Signal(str, str)

            def run(self_w):
                checker.log = lambda level, text: self_w.message.emit(text, level)
                try:
                    self_w.results = checker.check(check_rows)
                except Exception as e:  # never leave the publish without a result
                    self_w.results = [f"Failed: Error checking AYON database: {e}" for _ in check_rows]

        worker = IngestCheckWorker()
        worker.results = []
        worker.message.connect(lambda text, level: self.log_message(text, level))
        worker.finished.connect(lambda: self._finish_ingest_check(ctx, worker.results))
        self._ingest_check_worker = worker  # keep a reference while it runs
        self.log_message(f"Checking {len(check_rows)} rows in AYON...", "info")
        worker.start()

    def _prepare_ingest_check(self, csv_path, valid_items):
        """(ctx, check rows) for the Ingest Check of a written ingest log CSV: what to look
        for per CSV row (logic/ingest_check.Row), worked out here because it needs the
        items and the model. None when the CSV can't be read."""
        delimiter = self.config.get("csv_delimiter", ",")
        quotechar = self.config.get("csv_quotechar", '"')
        
        from logic.ingest_check import read_csv, find_columns
        try:
            headers, rows = read_csv(csv_path, delimiter, quotechar)
        except Exception as e:
            self.log_message(f"Error reading Ingest Log file: {e}", "error")
            return None
        cols = find_columns(headers)
        file_path_col, ayon_path_col = cols["file_path"], cols["ayon_path"]
        product_name_col, version_col = cols["product_name"], cols["version"]
        repre_col, task_col = cols["representation"], cols["task"]

        from logic.ingest_check import Row, IngestChecker

        # What to look for, per CSV row - prepared here (the model is not thread-safe),
        # checked against AYON on a worker thread (logic/ingest_check.py, bulk queries).
        item_map = self._ingest_item_map(valid_items)
        check_rows = []
        for row in rows:
            while len(row) < len(headers):
                row.append("")
            file_path_val = row[file_path_col] if file_path_col >= 0 else ""
            ayon_path_val = row[ayon_path_col] if ayon_path_col >= 0 else ""
            version_val = row[version_col] if version_col >= 0 else ""
            matched_item = None
            if file_path_val:
                matched_item = item_map.get(os.path.normpath(os.path.abspath(file_path_val)).lower())
            product_name_val = self.model.product_name(matched_item) if matched_item else ""
            if not product_name_val and 0 <= product_name_col < len(row):
                product_name_val = row[product_name_col]
            if not product_name_val:
                product_name_val = self._product_name_from_csv_row(headers, row)
            repre_name = row[repre_col] if 0 <= repre_col < len(row) else ""
            if not repre_name and file_path_val:
                repre_name = os.path.splitext(file_path_val)[1].replace(".", "").lower()
            task_name = row[task_col] if (0 <= task_col < len(row) and row[task_col]) else ""
            # product type, variant and task: AYON builds the product name from them
            # with the project's anatomy templates (logic/product_names.py)
            ptype, variant, task_type = self._csv_type_and_variant(headers, row)
            if matched_item is not None:
                ptype = self.model.expand_tokens("{product_type}", matched_item) or ptype
                variant = self.model.variant_value(matched_item) or variant
                task_type = self.model.expand_tokens("{task_type}", matched_item) or task_type
                task_name = task_name or self.model.expand_tokens("{task_name}", matched_item)
            check_rows.append(Row(ayon_path_val, product_name_val, version_val, repre_name, task_name,
                                  product_type=ptype, variant=variant, task_type=task_type))

        ctx = dict(csv_path=csv_path, headers=headers, rows=rows, item_map=item_map,
                   delimiter=delimiter, quotechar=quotechar, file_path_col=file_path_col,
                   ayon_path_col=ayon_path_col, version_col=version_col)
        return ctx, check_rows

    @staticmethod
    def _csv_type_and_variant(headers, row):
        """(product type, variant, task type) from the CSV columns, '' where missing."""
        out = {"type": "", "variant": "", "task_type": ""}
        for idx, h in enumerate(headers):
            h_lower = h.lower().strip()
            val = row[idx] if idx < len(row) else ""
            if h_lower in ("product type", "product_type", "producttype", "family"):
                out["type"] = val
            elif h_lower == "variant":
                out["variant"] = val
            elif h_lower in ("task type", "task_type"):
                out["task_type"] = val
        return out["type"], out["variant"], out["task_type"]

    def _product_name_from_csv_row(self, headers, row):
        """Product name rebuilt from 'Product Type' + 'Variant' columns (rows without an item)."""
        p_type_val = variant_val = ""
        for idx, h in enumerate(headers):
            h_lower = h.lower().strip()
            if "product type" in h_lower or "product_type" in h_lower:
                p_type_val = row[idx] if idx < len(row) else ""
            elif "variant" in h_lower:
                variant_val = row[idx] if idx < len(row) else ""
        if not (p_type_val or variant_val):
            return ""
        if self.config.get("product_name_camel", True) and variant_val:
            variant_val = variant_val[0].upper() + variant_val[1:]
        return f"{p_type_val}{variant_val}"

    @staticmethod
    def _ingest_summary_html(check_results, title="AYON Ingest Verification Complete"):
        """The summary shown after the Ingest Check: counts, and the failures."""
        ok_count = list(check_results).count("OK")
        fail_count = len(check_results) - ok_count
        text = f"<h3>{title}</h3>"
        text += f"<p><b>Total checked:</b> {len(check_results)}<br/>"
        text += f"<span style='color: #4caf50;'><b>Successfully Ingested (OK):</b> {ok_count}</span><br/>"
        if fail_count > 0:
            text += f"<span style='color: #f44336;'><b>Failed Ingest Check:</b> {fail_count}</span></p>"
            text += "<p><b>Ingest failure details:</b><ul style='color: #f44336;'>"
            text += "".join(f"<li>{html_lib.escape(str(r))}</li>" for r in check_results if r != "OK")
            text += "</ul></p>"
        else:
            text += "<span style='color: #4caf50;'><b>All items ingested perfectly!</b></span></p>"
        return text

    def _apply_ingest_results(self, ctx, check_results):
        """Ingest status (OK / Failed) of the items, from the check results per CSV row."""
        rows, item_map, file_path_col = ctx["rows"], ctx["item_map"], ctx["file_path_col"]
        item_statuses = {}
        for row, status_str in zip(rows, check_results):
            file_path_val = row[file_path_col] if 0 <= file_path_col < len(row) else ""
            if file_path_val:
                norm_f = os.path.normpath(os.path.abspath(file_path_val)).lower()
                item_statuses.setdefault(norm_f, []).append(status_str)
        for norm_f, statuses in item_statuses.items():
            matched_item = item_map.get(norm_f)
            if matched_item:
                matched_item.ingest_status = "Failed" if any(s != "OK" for s in statuses) else "OK"
                self.model.update_item(matched_item)
                if hasattr(self, "thumb_area"):
                    self.thumb_area.note_ingest_result(matched_item, matched_item.ingest_status == "OK")

    def _finish_ingest_check(self, ctx, check_results):
        """Second half of the Ingest Check, back on the GUI thread: item statuses, the
        checked CSV, the PDF report and the summary."""
        import shutil
        self._ingest_check_worker = None
        csv_path, headers, rows, item_map = ctx["csv_path"], ctx["headers"], ctx["rows"], ctx["item_map"]
        delimiter, quotechar = ctx["delimiter"], ctx["quotechar"]
        file_path_col, ayon_path_col, version_col = ctx["file_path_col"], ctx["ayon_path_col"], ctx["version_col"]
        if len(check_results) != len(rows):  # should not happen; keep the report consistent
            check_results = list(check_results) + ["Failed: not checked"] * (len(rows) - len(check_results))
        self._apply_ingest_results(ctx, check_results)


        from logic.ingest_finish import write_checked_csv
        try:
            new_csv_path, suffix, checked_rows, checked_headers = write_checked_csv(
                csv_path, headers, rows, check_results, delimiter, quotechar)
        except Exception as e:
            self.log_message(f"Failed to overwrite checked CSV file: {e}", "error")
            return
        base_no_ext = os.path.splitext(csv_path)[0]
        if new_csv_path != csv_path:
            self.log_message(f"Ingest Check completed! Result suffix: {suffix}. File renamed to: {os.path.basename(new_csv_path)}", "success")
        else:
            self.log_message("Failed to rename Ingest Log CSV.", "error")

        # Generate PDF Ingest Report if configured
        self._last_report_path = None
        if self.config.get("create_ingest_report", True):
            pdf_path = f"{base_no_ext}{suffix}.pdf"
            self.generate_ingest_pdf_report(pdf_path, checked_rows, checked_headers, file_path_col, ayon_path_col, version_col, item_map)
            
        ok_count = check_results.count("OK")
        fail_count = len(check_results) - ok_count
        summary_text = self._ingest_summary_html(check_results)

        report = getattr(self, "_last_report_path", None)
        log_path = new_csv_path if os.path.exists(new_csv_path) else csv_path
        self._show_publish_result("AYON Ingest Check Summary", summary_text,
                                  [("Ingest log", log_path), ("PDF report", report)],
                                  warning=fail_count > 0)

        # Hide the LOG window when pressing OK / closing the summary popup
        self.log_console.hide()
        self.btn_toggle_log.setChecked(False)

        self.model.layoutChanged.emit()

    def generate_ingest_pdf_report(self, pdf_path, checked_rows, headers, file_path_col, ayon_path_col, version_col, item_map):
        """The PDF Ingest Report of the checked rows (the last column is the check result);
        drawn by logic/report_pdf.py, which the farm check job uses too."""
        self.log_message(f"Generating Ingest PDF report: {os.path.basename(pdf_path)}...", "info")
        try:
            rows = [r for r in checked_rows if r]
            infos = self._report_row_infos(headers, rows, file_path_col, ayon_path_col, version_col, item_map)
            for info, row in zip(infos, rows):
                info["check"] = row[-1]
            if not infos:
                self.log_message("Nothing was published; no PDF report written.", "warning")
                return
            from logic import report_pdf
            report_pdf.write_report(
                pdf_path, infos, value(self.config, "report_page_size"), value(self.config, "report_orientation"),
                bool(value(self.config, "report_show_times")), bool(value(self.config, "report_check_messages")),
                value(self.config, "timezone_offset_a"), value(self.config, "timezone_offset_b"))
            self._last_report_path = pdf_path
            self.log_message(f"Ingest PDF report written: {pdf_path}", "success")
        except Exception as e:
            self.log_message(f"Failed to generate Ingest PDF report: {e}", "error")

    def _report_row_infos(self, headers, rows, file_path_col, ayon_path_col, version_col, item_map,
                          thumb_dir=None):
        """One report row dict per CSV row (logic/report_pdf.py), from the CSV and the
        matching item: variant, frame range, thumbnail, failed check messages.
        thumb_dir: save the thumbnails there as PNG files (for the farm check job) and
        give their paths, instead of the images."""
        from PySide6.QtCore import Qt as _Qt
        from logic.report_pdf import ERROR_COLOR, WARNING_COLOR
        variant_col = next((i for i, h in enumerate(headers) if h.lower().strip() == "variant"), -1)
        out = []
        for n, row in enumerate(rows):
            file_path_val = row[file_path_col] if 0 <= file_path_col < len(row) else ""
            item = None
            if file_path_val:
                item = item_map.get(os.path.normpath(os.path.abspath(file_path_val)).lower())
            info = {"filename": os.path.basename(file_path_val) if file_path_val else "",
                    "folder": row[ayon_path_col] if 0 <= ayon_path_col < len(row) else "",
                    "version": row[version_col] if 0 <= version_col < len(row) else "",
                    "variant": row[variant_col] if 0 <= variant_col < len(row) else "",
                    "length": "1", "frame_start": "-", "frame_end": "-", "thumb": None, "messages": []}
            if item is not None:
                info["variant"] = item.effective_variant
                fs, fe = item.frame_start, item.frame_end
                if (item.is_sequence or item.category == "Video") and isinstance(fs, int) and isinstance(fe, int):
                    info.update(frame_start=str(fs), frame_end=str(fe), length=str(fe - fs + 1))
                if item.thumbnail and not item.thumbnail.isNull():
                    img = item.thumbnail.scaled(75, 75, _Qt.KeepAspectRatio, _Qt.SmoothTransformation).toImage()
                    if thumb_dir:
                        path = os.path.join(thumb_dir, f"thumb_{n:04d}.png")
                        info["thumb"] = path if img.save(path) else None
                    else:
                        info["thumb"] = img
                info["messages"] = ([(ERROR_COLOR, "Error: " + str(m)) for m in (getattr(item, "check_errors", None) or [])]
                                    + [(WARNING_COLOR, "Warning: " + str(m)) for m in (getattr(item, "check_warnings", None) or [])])
            out.append(info)
        return out

    def _get_tagged_for_ingest(self):
        v_stack_enabled = getattr(self.model, "v_stack_enabled", False)
        tagged_items = [
            item for item in self.model.items 
            if item.is_tagged and (not v_stack_enabled or self.model.is_item_visible_by_v_stack(item, True))
            and not self.model.hidden_by_category(item)
        ]
        if not tagged_items:
            QMessageBox.warning(self, "Ingest", "No images tagged for ingest.")
            return None
        return tagged_items

    def _write_csv_from_preview(self, items, csv_path):
        """Write items to CSV using the column definitions from CSVPreviewModel."""
        column_defs = self.csv_preview_model.column_defs
        delimiter = self.config.get("csv_delimiter", ",")
        quotechar = self.config.get("csv_quotechar", '"')
        
        from logic.csv_export import write_csv
        write_csv(csv_path, items, column_defs, self.model.expand_tokens, delimiter, quotechar)

    def _problem_popup(self, title, text):
        """A warning window (only a log line when dialogs are off, e.g. in tests)."""
        if os.environ.get("INGESTDESKTOP_NO_DIALOGS"):
            print(f"[{title}] {text}")
            return
        QMessageBox.warning(self, title, text)

    def run_checks_after_assign(self):
        """After an AYON assignment: Version Check and Duplicate Check (as switched on next
        to Export / Publish), quietly - a window only when they find a problem.
        The groups are worked out again first: the task (and folder) is part of the group
        key and of the group definitions' Task Name(s) / Task Type(s)."""
        try:
            self._update_grouping_and_inheritance()
        except Exception as e:
            self.log_message(f"Regrouping after the assignment failed: {e}", "warning")
        if getattr(self, "chk_check_duplicates", None) is None or self.chk_check_duplicates.isChecked():
            self.perform_duplicate_check(quiet=True)
        if getattr(self, "chk_check_versions", None) is None or self.chk_check_versions.isChecked():
            self.perform_version_collision_check(fix=False, quiet=True)

    def perform_duplicate_check(self, quiet=False):
        """Identify items sharing same {ayon_path}{product_name}{version} strings.
        quiet: no window when everything is fine, no selection change (after an assignment)."""
        if not quiet:
            self.log_message("Starting duplicate check...")
        
        is_csv = self.spreadsheet._is_csv_mode
        
        # 1. Gather candidate items based on criteria
        # - tagged on
        # - valid AYON path assigned (only required if not in CSV mode)
        # - visible according to current UI filters
        candidates = []
        for item in self.model.items:
            item.is_duplicate = False # Reset status for all
            
            if not item.is_tagged:
                continue
            
            if not is_csv and not item.ayon_path:
                continue
            
            if not is_csv:
                # Check if fits the right filter panel
                age_min = item.age_minutes
                label = item.label
                matches_search = not self._search_filter_text or self._search_filter_text in label.lower()
                matches_age = not self._age_filter_enabled or (age_min < self._age_filter_value)
                
                if not (matches_search and matches_age) or self.model.hidden_by_category(item):
                    continue
            
            candidates.append(item)

        if not candidates:
            if not quiet:
                self.log_message("No candidate items (tagged, assigned, and filtered) for duplicate check.", "warning")
            self.model.layoutChanged.emit()
            if is_csv:
                self.csv_preview_model._refresh_data()
            return

        # 2. Group by identity string using configurable template via _check_duplicates_in_list
        duplicate_set, dup_groups = self._check_duplicates_in_list(candidates)
        for item in duplicate_set:
            item.is_duplicate = True

        # 3. Refresh view to show updated {is_duplicate} in Key Value Pairs column
        self.model.layoutChanged.emit()
        if is_csv:
            self.csv_preview_model._refresh_data()
        
        if dup_groups:
            total_dup_items = sum(len(g) for g in dup_groups.values())
            self.log_message(f"Duplicate check complete: Found {total_dup_items} items sharing {len(dup_groups)} unique identities.", "warning")
            msg = f"Found {total_dup_items} duplicate items sharing {len(dup_groups)} unique identities:\n\n"
            for identity, group in dup_groups.items():
                items_str = ", ".join([f"'{it.label}' ({it.filename})" for it in group])
                self.log_message(f"  - Duplicate identity [{identity}]: {items_str}", "warning")
                msg += f"• Identity [{identity}]:\n"
                for it in group:
                    msg += f"   - {it.label} ({it.filename})\n"
            
            if quiet:
                msg += "\nThey are marked in the spreadsheet ({is_duplicate}); Export and Publish refuse them."
            else:
                self.select_items(list(duplicate_set))
                msg += "\nThe duplicate items have been selected in the interface."
            self._problem_popup("Duplicate Check", msg)
        elif quiet:
            self.log_message("Duplicate check: no duplicates.", "info")
        else:
            self.log_message("Duplicate check complete: No duplicates found among candidate items.", "success")
            show_info(self, "Duplicate Check", "No duplicate items found.", self.config)

    def perform_version_collision_check(self, fix=False, quiet=False):
        """Batch check current versions in AYON for tagged and filtered items.
        quiet: fewer log lines, and a window only when a version already exists in AYON."""
        project = self.ayon_panel.combo_project.currentText()
        if not project:
            if not quiet:
                self.log_message("No project selected for version check.", "warning")
            return
        if quiet and not getattr(getattr(self, "ayon", None), "is_connected", False):
            return
        
        is_csv = self.spreadsheet._is_csv_mode
        
        # 1. Gather candidate items based on criteria
        candidates = []
        for item in self.model.items:
            if not (item.is_tagged and item.ayon_path):
                continue
            
            if not is_csv:
                # Check if fits the right filter panel
                age_min = item.age_minutes
                label = item.label
                matches_search = not self._search_filter_text or self._search_filter_text in label.lower()
                matches_age = not self._age_filter_enabled or (age_min < self._age_filter_value)
                
                if not (matches_search and matches_age) or self.model.hidden_by_category(item):
                    continue
            
            candidates.append(item)

        if not quiet:
            self.log_message(f"Version Check: Found {len(candidates)} candidate items.")

        if not candidates:
            if not quiet:
                self.log_message("No candidate items (tagged, assigned, and filtered) for version collision check.", "warning")
            return
        
        path_map = self.ayon_panel.get_path_to_id_map()
        folder_ids = set()
        items_to_check = []
        
        for item in candidates:
            # ayon_path is /Project/Folder/Task - we need the folder path
            folder_path = "/".join(item.ayon_path.split("/")[:-1])
            f_id = path_map.get(folder_path)
            
            variant = self.model.variant_value(item)
            prod_name = self.model.product_name(item)
            
            if not quiet:
                self.log_message(f"Debug Item: {item.filename} | Variant: {variant} | Product: {prod_name}", "info")
            
            if f_id:
                folder_ids.add(f_id)
                items_to_check.append((item, f_id, prod_name))
            else:
                self.log_message(f"Debug: Could not find folder ID for path '{folder_path}' in path_map", "warning")

        if not folder_ids:
            self.log_message(f"Could not resolve any AYON folder IDs. Path map size: {len(path_map)}", "error")
            return
            
        self.log_message(f"Checking AYON versions for {len(candidates)} items across {len(folder_ids)} folders...")
        
        if hasattr(self, "_ver_thread") and self._ver_thread.isRunning():
            try:
                self._ver_thread.finished.disconnect()
            except Exception:
                pass
            # (no terminate(): killing a thread mid-request can corrupt the AYON connection;
            #  it is disconnected above and kept alive below until it finishes)
            if not hasattr(self, "_old_threads"):
                self._old_threads = []
            self._old_threads = [t for t in self._old_threads if t.isRunning()]
            self._old_threads.append(self._ver_thread)

        class VersionThread(QThread):
            finished = Signal(object)
            def __init__(self, ayon, project, f_ids):
                super().__init__()
                self.ayon = ayon
                self.project = project
                self.f_ids = f_ids
            def run(self):
                import time
                start_t = time.perf_counter()
                print(f"[Timer] Starting to pull last versions for {len(self.f_ids)} folder IDs in project '{self.project}' from AYON...")
                versions = self.ayon.get_last_versions(self.project, self.f_ids)
                elapsed = time.perf_counter() - start_t
                print(f"[Timer] Pulling last versions for folder IDs in project '{self.project}' from AYON took {elapsed:.4f} seconds.")
                self.finished.emit(versions)

        self._ver_thread = VersionThread(self.ayon, project, list(folder_ids))
        self._ver_thread.finished.connect(
            lambda v_map: self._on_versions_fetched(v_map, items_to_check, fix=fix, quiet=quiet))
        self._ver_thread.start()

    def _version_keys(self, item, f_id, prod_name):
        """Keys of v_map ("folder id|product name|type") the item's product may have: the
        name from the project's product name templates (AYON anatomy) first, then ours."""
        names = []
        try:
            from logic.product_names import expected_names
            profiles = None
            if getattr(self.ayon, "is_connected", False) and hasattr(self.ayon, "get_product_name_profiles"):
                profiles = self.ayon.get_product_name_profiles(self.ayon_panel.combo_project.currentText())
            variant = self.model.variant_value(item)
            if item.product_type and variant:
                names = expected_names(item.product_type, variant, getattr(item, "ayon_task_name", "") or "",
                                       getattr(item, "ayon_task_type", "") or "", profiles)
        except Exception:
            names = []
        if prod_name not in names:
            names.append(prod_name)
        return [f"{f_id}|{n}|{item.product_type}" for n in names]

    def _on_versions_fetched(self, v_map, items_to_check, fix=False, quiet=False):
        updated = 0
        collision_mode = self.config.get("version_collision", "fail")
        
        if not quiet:
            self.log_message(f"Debug: Received {len(v_map)} product versions from AYON.")
        lower_map = {str(k).lower(): v for k, v in (v_map or {}).items()}
        
        for item, f_id, prod_name in items_to_check:
            # Key is f"{f_id}|{prod_name}|{prod_type}"
            last_v = None
            for key in self._version_keys(item, f_id, prod_name):
                last_v = v_map.get(key)
                if last_v is None:
                    last_v = lower_map.get(key.lower())
                if last_v is not None:
                    break
            
            if last_v is not None:
                item.last_ayon_version = last_v
                item.version_collision = (last_v >= item.version)
                
                if fix:
                    eff_ver = item.effective_version
                    if last_v >= eff_ver or collision_mode == "lowest":
                        item.version_user = str(last_v + 1)
                    
                updated += 1
            else:
                # Debug log for missing product
                if len(v_map) > 0 and not quiet:
                    self.log_message(f"Debug: No match for {prod_name} ({item.product_type}) in folder {f_id}", "info")
                item.last_ayon_version = 0 
                item.version_collision = None 
        
        # Refresh Version (9), Version User (10), Last Version (11), and Key Value Pairs (15) columns
        self.model.dataChanged.emit(
            self.model.index(0, 9), 
            self.model.index(len(self.model.items)-1, 15)
        )
        if self.spreadsheet._is_csv_mode:
            self.csv_preview_model._refresh_data()
        if not quiet:
            self.log_message(f"Version check complete. Updated {updated} items.", "success")
            return
        clashes = [it for it, _f, _p in items_to_check if getattr(it, "version_collision", None)]
        if not clashes:
            self.log_message("Version check: no version exists in AYON yet.", "info")
            return
        lines = [f"   - {it.label}: v{it.effective_version}, AYON already has v{it.last_ayon_version}"
                 for it in clashes[:30]]
        if len(clashes) > 30:
            lines.append(f"   ... and {len(clashes) - 30} more")
        self.log_message(f"Version check: {len(clashes)} item(s) have a version that already exists in AYON.",
                         "warning")
        self._problem_popup(
            "Version Check",
            f"{len(clashes)} item(s) have a version that already exists in AYON:\n\n" + "\n".join(lines)
            + "\n\nVersion Check Fix sets them to the next free version.")
