"""Thumbnail / review conversions, the conversion queue and Deadline submission.

Mixin of MainWindow (gui/main_window.py): methods use the window's
attributes (self.model, self.config, self.thumb_area, ...).
"""
from logic.settings import timeout_seconds as prefs_timeout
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
from logic import conversion_log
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


QUEUE_COLORS = {  # Conversion Queue button: state -> background
    "processing": "#d9822b",  # orange
    "done": "#3f9c4f",        # green
    "failed": "#d9659d",      # pink
    "needed": "#3a78c9",      # blue
}


def queue_state(items, running=False, paused=False):
    """(state, text) of the Conversion Queue button. state: processing / failed / needed /
    done, or "" when there is nothing to convert."""
    if running:
        return "processing", "Conversion Queue: paused" if paused else "Conversion Queue: processing"
    items = [it for it in (items or []) if not getattr(it, "is_review", False)]  # as the Queue rows
    failed = sum(1 for it in items if it.review_status == "failed"
                 or (getattr(it, "thumbnail_log", None) or {}).get("ok") is False)
    waiting = sum(1 for it in items if it.review_status == "waiting")
    if failed:
        return "failed", f"Conversion Queue: {failed} failed"
    if waiting:
        return "needed", f"Conversion Queue: {waiting} waiting"
    if items:
        return "done", "Conversion Queue: done"
    return "", "Conversion Queue: waiting to start"


class ConversionMixin:
    def refresh_queue_button(self):
        """Colour + text of the Conversion Queue button: orange while converting, pink when
        something failed, blue when items wait for conversion, green when all is done."""
        btn = getattr(getattr(self, "thumb_area", None), "btn_queue", None)
        if btn is None:
            return
        running = any(w is not None and w.isRunning() for w in (self._conv_worker, self._review_worker))
        paused = bool(self._review_worker is not None and getattr(self._review_worker, "_is_paused", False))
        items = list(getattr(self.model, "all_items", self.model.items) or [])
        state, text = queue_state(items, running, paused)
        btn.setText(text)
        btn.setProperty("queueState", state)
        color = QUEUE_COLORS.get(state)
        btn.setStyleSheet(f"QPushButton {{ background-color: {color}; color: #ffffff; border: 1px solid {color}; }}"
                          if color else "")

    def _schedule_queue_button(self, *_):
        t = getattr(self, "_queue_btn_timer", None)
        if t is None:
            from PySide6.QtCore import QTimer
            t = self._queue_btn_timer = QTimer(self)
            t.setSingleShot(True)
            t.setInterval(150)
            t.timeout.connect(self.refresh_queue_button)
        t.start()

    def start_conversions(self, items, force=False, force_review=False):
        """Start background conversion of thumbnails based on preferences."""
        if self._conv_worker and self._conv_worker.isRunning():
            self._conv_worker.cancel()
            # Wait at most 2 seconds for the previous worker to finish its current command cleanup
            if not self._conv_worker.wait(2000):
                self.log_message("Previous conversion worker did not stop in time, starting new one anyway.", "warning")
            
        self._conv_worker = ThumbnailConversionWorker(items, self.model, self.config, force=force, timeout=prefs_timeout(self.config))
        self._conv_worker.item_updated.connect(self._on_conversion_item_updated)
        self._conv_worker.log.connect(lambda msg: self.log_message(msg))
        self._conv_worker.status_text.connect(lambda txt: self.statusBar().showMessage(txt))
        self._conv_worker.finished.connect(lambda: self.start_review_conversions(force=force_review))
        self._conv_worker.finished.connect(self._schedule_queue_button)
        self._conv_worker.start()
        self.refresh_queue_button()

    def start_review_conversions(self, force=False, reset=False, force_overwrite=False, items=None):
        """Triggered after thumbnail conversions are done or scan finished.
        items: convert only these (Conversion Queue > Convert Again)."""
        if not force and not self.config.get("run_review_after_scan", False):
            self.trigger_ayon_thumbnail_downloads()
            return
            
        if self._review_worker and self._review_worker.isRunning():
            return
            
        if reset:
            for it in self.model.items:
                if it.review_status != "do not convert":
                    it.review_status = "waiting"
            self.model.layoutChanged.emit()

        pool = list(items) if items is not None else self.model.items
        items_to_convert = [it for it in pool if it.review_status == "waiting"]
        if not items_to_convert:
            self.refresh_queue_button()
            return
            
        self._review_worker = ReviewConversionWorker(pool, self.model, self.config, force_overwrite=force_overwrite)
        self._review_worker.item_updated.connect(self.model.update_item)
        self._review_worker.item_updated.connect(lambda it: self._refresh_tables())
        self._review_worker.progress.connect(self._on_review_progress)
        self._review_worker.status_text.connect(lambda txt: self.statusBar().showMessage(txt))
        self._review_worker.log.connect(lambda msg: self.log_message(msg))
        self._review_worker.finished.connect(self._on_review_finished)
        
        self._review_worker.start()
        self.refresh_queue_button()

    def _refresh_tables(self):
        if self._queue_dialog and self._queue_dialog.isVisible():
            self._queue_dialog.table.viewport().update()
            self._queue_dialog.table.update()
        self.spreadsheet.table.viewport().update()
        self.spreadsheet.table.update()

    def _on_review_progress(self, current, total):
        if self._queue_dialog:
            self._queue_dialog.set_queue_status(f"Processing {current}/{total}")
        self._refresh_tables()
            
    def convert_again(self, items):
        """Conversion Queue > Convert Again: convert these items' reviews again (overwriting).
        While another run is busy they wait and start when it ends."""
        items = [it for it in items if it.review_status != "do not convert"]
        if not items:
            return
        for it in items:
            it.review_status = "waiting"
        self.model.layoutChanged.emit()
        if self._review_worker and self._review_worker.isRunning():
            self._again_items = list(getattr(self, "_again_items", []) or []) + items
            self.log_message(f"{len(items)} item(s) will be converted again after the current run.", "info")
            return
        self.start_review_conversions(force=True, force_overwrite=True, items=items)

    def _on_review_finished(self):
        again = [it for it in (getattr(self, "_again_items", None) or []) if it.review_status == "waiting"]
        self._again_items = []
        if again and not getattr(self._review_worker, "_is_canceled", False):
            self.start_review_conversions(force=True, force_overwrite=True, items=again)
            return
        self.refresh_queue_button()
        if self._queue_dialog:
            self._queue_dialog.set_queue_status("Done")
        self._refresh_tables()
        self.trigger_ayon_thumbnail_downloads()
        self._rescan_after_conversions()

    def _rescan_after_conversions(self):
        """When the queue made new reviews, rescan the source folder (as Rescan does): the
        new review movies are found, paired with their footage and shown (Show Reviews).
        Only after a run that converted something, so a rescan never starts a loop."""
        worker = self._review_worker
        if worker is None or getattr(worker, "_is_canceled", False):
            return
        made = [it for it in (getattr(worker, "items", None) or []) if it.review_status == "done"]
        if not made or not self.config.get("rescan_after_conversions", True):
            return
        if hasattr(self, "scanner") and self.scanner.isRunning():
            return
        self.log_message(f"{len(made)} review(s) made - rescanning to pick them up.", "info")
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, self.rescan_current)

    def show_queue_dialog(self):
        if not self._queue_dialog:
            self._queue_dialog = ConversionQueueDialog(self.model, self)
            self._queue_dialog.btn_pause.clicked.connect(self._on_queue_pause)
            self._queue_dialog.btn_cancel.clicked.connect(self._on_queue_cancel)
            self._queue_dialog.btn_restart.clicked.connect(self._on_queue_restart)
            self._queue_dialog.convertReviewsRequested.connect(lambda: self.start_review_conversions(force=True, reset=False, force_overwrite=False))
            self._queue_dialog.forceConvertReviewsRequested.connect(lambda: self.start_review_conversions(force=True, reset=True, force_overwrite=True))
            self._queue_dialog.convertThumbsRequested.connect(lambda: self.start_conversions(self.model.items, force=False))
            self._queue_dialog.forceConvertThumbsRequested.connect(lambda: self.start_conversions(self.model.items, force=True))
            self._queue_dialog.convertAgainRequested.connect(self.convert_again)
            self._queue_dialog.revealRequested.connect(lambda paths: self._reveal_paths(paths))
            
        selected_items = self.get_selected_items()
        self._queue_dialog.set_selected_items(selected_items)
        self._queue_dialog.show()
        self._queue_dialog.raise_()

    def _reveal_paths(self, paths):
        """Show the first path in Explorer (a missing file -> its folder)."""
        for p in paths:
            p = os.path.normpath(p)
            if not os.path.exists(p):
                p = os.path.dirname(p)
            if os.path.isdir(p):
                os.startfile(p)
                return
            if os.path.exists(p):
                self.filter_panel._on_action_reveal([p])
                return
        self.log_message("Nothing to reveal - the file and its folder do not exist (yet).", "warning")

    def _on_queue_pause(self):
        if self._review_worker:
            is_paused = self._review_worker.toggle_pause()
            self._queue_dialog.set_pause_text(is_paused)
            if is_paused:
                self.refresh_queue_button()
            else:
                self.refresh_queue_button()

    def _on_queue_cancel(self):
        if self._review_worker:
            self._review_worker.cancel()
            self.refresh_queue_button()
            if self._queue_dialog:
                self._queue_dialog.set_queue_status("Canceled")

    def _on_queue_restart(self):
        # Reset statuses
        for it in self.model.items:
            if it.review_status in ["done", "failed", "processing"]:
                it.review_status = "waiting"
        self.model.layoutChanged.emit()
        self.start_review_conversions()

    def _on_conversion_item_updated(self, item):
        """Reload thumbnail from converted file and update UI."""
        if getattr(item, "thumbnail_image", None) is not None:
            pass  # model.update_item() below turns the worker's QImage into the pixmap
        elif hasattr(item, "temp_qimage") and item.temp_qimage:
            from PySide6.QtGui import QPixmap
            item.thumbnail = QPixmap.fromImage(item.temp_qimage)
            try:
                delattr(item, "temp_qimage")
            except AttributeError:
                pass
        elif item.conversion_thumb_path:
            # Fallback if somehow temp_qimage is missing
            from utils import generate_thumbnail
            new_thumb = generate_thumbnail(item.conversion_thumb_path, self.config.get("default_thumb_size", 150))
            if new_thumb:
                item.thumbnail = new_thumb
        
        self.model.update_item(item)
        self._refresh_tables()

    def perform_publish_deadline(self):
        # Stop all playback before sending items to deadline
        if hasattr(self, "thumb_area") and hasattr(self.thumb_area, "video_player"):
            try:
                self.thumb_area.video_player.clear_video()
            except Exception:
                pass

        # 1. Detect deadlinecommand
        import os
        import shutil
        import subprocess
        
        from logic import deadline as dl
        deadline_bin = dl.find_deadlinecommand()

        if not deadline_bin:
            self.log_message("Error: deadlinecommand executable not found. Make sure DEADLINE_PATH environment variable is set.", "error")
            QMessageBox.critical(self, "Deadline Error", "deadlinecommand.exe not found! Please check your DEADLINE_PATH environment variable.")
            return

        # 2. Gather selected items
        selected_items = []
        selected_thumbs = self.thumb_area.scene.selectedItems()
        if selected_thumbs:
            selected_items = [thumb.data for thumb in selected_thumbs]
        else:
            selection_model = self.spreadsheet.table.selectionModel()
            selected_items = self._items_for_table_rows(selection_model.selectedRows())

        from logic.paths import is_self_review

        def requires_review(item):
            if is_self_review(item):
                return False  # an mp4 needs no mp4 made from it
            p_data = item.preset_data or {}
            return item.review_status == "waiting" or p_data.get("Convert Review", True)

        # 3. Filter review items based on selection
        if selected_items:
            review_items = [item for item in selected_items if requires_review(item)]
            if not review_items:
                show_info(self, "Deadline", "None of the selected items require review conversion.", self.config)
                return
        else:
            review_items = [item for item in self.model.items if requires_review(item)]
            if not review_items:
                show_info(self, "Deadline", "No items in the project require review conversion.", self.config)
                return

        # 4. Confirm with the user before submitting
        reply = QMessageBox.question(
            self,
            "Submit to Deadline",
            f"Are you sure you want to submit {len(review_items)} review conversion(s) to Deadline?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes
        )
        if reply == QMessageBox.No:
            return

        success_count = 0
        fail_count = 0
        
        self.log_message(f"Starting Deadline submission for {len(review_items)} jobs...", "info")
        
        for item in review_items:
            p_data = item.preset_data or {}
            cmd_template = p_data.get("Convert Review Command", "")
            if not cmd_template:
                self.log_message(f"Skipping {item.label}: No Convert Review Command preset defined.", "warning")
                item.review_status = "failed"
                conversion_log.record(item, "deadline", False, reason=(
                    f"The preset '{getattr(item, 'preset_name', '') or '?'}' has no Review Cmd - nothing to send to Deadline."))
                self.model.layoutChanged.emit()
                fail_count += 1
                continue
                
            # Expand tokens, then backslashes in the paths only (logic/deadline.py)
            from logic.item_context import review_cmd_template
            cmd = dl.windows_paths(self.model.expand_tokens(review_cmd_template(
                cmd_template, p_data, self.config.get("thumb_format", ".jpg")), item))
            target_path = dl.windows_paths(self.model.expand_tokens("{review_target_path}", item))

            if not cmd or not target_path:
                self.log_message(f"Skipping {item.label}: Failed to evaluate tokens in command or review path.", "warning")
                item.review_status = "failed"
                conversion_log.record(item, "deadline", False, command=cmd or cmd_template, target=target_path or "",
                                      reason="The Review Cmd or the review path came out empty after filling in the tokens.")
                self.model.layoutChanged.emit()
                fail_count += 1
                continue

            # Ensure output directory exists
            os.makedirs(os.path.dirname(target_path), exist_ok=True)

            executable, arguments = dl.split_command(cmd)

            # Job name: any token works (Preferences > Deadline > Job Name)
            name_template = self.secrets.get("deadline_job_name", "Encoding {label} Review for {ayon_path}/{ayon_task_name}")
            job_name = self.model.expand_tokens(name_template, item) or (item.label or "IngestDesktop review")

            job_info_content = dl.job_info(job_name, self.secrets)
            plugin_info_content = dl.plugin_info(executable, arguments)

            try:
                # Write files
                job_file = tempfile.NamedTemporaryFile(mode="w", suffix="_job.txt", delete=False, encoding="utf-8")
                job_file.write("\n".join(job_info_content))
                job_file.close()
                
                plugin_file = tempfile.NamedTemporaryFile(mode="w", suffix="_plugin.txt", delete=False, encoding="utf-8")
                plugin_file.write("\n".join(plugin_info_content))
                plugin_file.close()

                creationflags = 0
                if os.name == 'nt':
                    creationflags = 0x08000000 # CREATE_NO_WINDOW
                
                self.log_message(f"Submitting Deadline job for {item.label}...", "info")
                process = subprocess.Popen([deadline_bin, job_file.name, plugin_file.name],
                                           stdout=subprocess.PIPE,
                                           stderr=subprocess.PIPE,
                                           text=True,
                                           creationflags=creationflags)
                stdout, stderr = process.communicate()
                
                # Cleanup temp files
                try:
                    os.remove(job_file.name)
                    os.remove(plugin_file.name)
                except Exception:
                    pass
                
                if process.returncode == 0:
                    self.log_message(f"Successfully submitted Deadline job for {item.label}: {stdout.strip()}", "success")
                    item.review_status = "submitted"
                    conversion_log.record(item, "deadline", True, command=cmd, returncode=0, output=stdout,
                                          target=target_path, reason=f"Submitted to Deadline: {job_name}")
                    success_count += 1
                else:
                    err_msg = stderr or stdout or "Unknown error"
                    self.log_message(f"Failed to submit Deadline job for {item.label}: {err_msg.strip()}", "error")
                    item.review_status = "failed"
                    conversion_log.record(item, "deadline", False, command=cmd, returncode=process.returncode,
                                          output=err_msg, target=target_path,
                                          reason="Deadline did not accept the job (see the output below).")
                    fail_count += 1
            except Exception as e:
                self.log_message(f"Exception while submitting Deadline job for {item.label}: {e}", "error")
                item.review_status = "failed"
                conversion_log.record(item, "deadline", False, command=cmd, target=target_path,
                                      reason=f"Could not submit to Deadline: {e}")
                fail_count += 1
            
            self.model.layoutChanged.emit()

        summary_msg = f"Deadline Submission Finished. Success: {success_count}, Failed: {fail_count}."
        self.log_message(summary_msg, "success" if fail_count == 0 else "warning")
        show_info(self, "Deadline Submission Summary", summary_msg, self.config)
