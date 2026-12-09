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
    on_farm = sum(1 for it in items if it.review_status == "submitted")
    if failed:
        return "failed", f"Conversion Queue: {failed} failed"
    if on_farm:
        return "processing", f"Conversion Queue: {on_farm} on Deadline"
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
        if any(it.review_status == "submitted" for it in items):
            self.ensure_farm_poll()  # items on the farm (also after loading a project)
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
            self._queue_dialog.deadlineRequested.connect(self.perform_publish_deadline)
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

    def perform_publish_deadline(self, items=None):
        """Process Reviews on Deadline (main window and Conversion Queue): one CommandLine
        job per item, submitted on a worker thread with a progress bar; the farm is then
        checked periodically (see _poll_farm). items: what to send (the Queue's selection);
        None = the selected items, or all items when nothing is selected."""
        if hasattr(self, "thumb_area") and hasattr(self.thumb_area, "video_player"):
            try:
                self.thumb_area.video_player.clear_video()
            except Exception:
                pass
        if not isinstance(items, (list, tuple)):
            items = None   # the main window's button passes its "checked" flag
        if getattr(self, "_deadline_worker", None) is not None and self._deadline_worker.isRunning():
            show_info(self, "Deadline", "A Deadline submission is already running.", self.config)
            return

        from logic import deadline as dl
        deadline_bin = dl.find_deadlinecommand()
        if not deadline_bin:
            self.log_message("Error: deadlinecommand executable not found. Make sure DEADLINE_PATH environment variable is set.", "error")
            QMessageBox.critical(self, "Deadline Error", "deadlinecommand.exe not found! Please check your DEADLINE_PATH environment variable.")
            return

        from logic.paths import is_self_review

        def requires_review(item):
            if is_self_review(item) or getattr(item, "is_review", False):
                return False  # an mp4 needs no mp4 made from it; a review movie is one already
            if item.review_status == "submitted":
                return False  # already on the farm
            p_data = item.preset_data or {}
            return item.review_status == "waiting" or p_data.get("Convert Review", True)

        if items is None:
            selected = []
            selected_thumbs = self.thumb_area.scene.selectedItems()
            if selected_thumbs:
                selected = [thumb.data for thumb in selected_thumbs]
            else:
                selected = self._items_for_table_rows(self.spreadsheet.table.selectionModel().selectedRows())
            items, scope = (selected, "selected") if selected else (list(self.model.items), "all")
        else:
            scope = "selected" if items else "all"
            items = list(items) or list(self.model.items)
        review_items = [it for it in items if requires_review(it)]
        on_farm = sum(1 for it in items if it.review_status == "submitted")
        if not review_items:
            msg = ("None of the selected items require review conversion." if scope == "selected"
                   else "No items in the project require review conversion.")
            if on_farm:
                msg += f" ({on_farm} already on Deadline.)"
            show_info(self, "Deadline", msg, self.config)
            return

        reply = QMessageBox.question(
            self, "Submit to Deadline",
            f"Are you sure you want to submit {len(review_items)} review conversion(s) to Deadline?"
            + (f"\n({on_farm} item(s) already on Deadline are skipped.)" if on_farm else ""),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if reply == QMessageBox.No:
            return

        # Prepare every job here (tokens need the model); submitting runs on a thread
        from logic.item_context import review_cmd_template
        jobs, prep_failed = [], 0
        name_template = self.secrets.get("deadline_job_name", "Encoding {label} Review for {ayon_path}/{ayon_task_name}")
        for item in review_items:
            p_data = item.preset_data or {}
            cmd_template = p_data.get("Convert Review Command", "")
            if not cmd_template:
                self.log_message(f"Skipping {item.label}: No Convert Review Command preset defined.", "warning")
                item.review_status = "failed"
                conversion_log.record(item, "deadline", False, reason=(
                    f"The preset '{getattr(item, 'preset_name', '') or '?'}' has no Review Cmd - nothing to send to Deadline."))
                prep_failed += 1
                continue
            cmd = dl.windows_paths(self.model.expand_tokens(review_cmd_template(
                cmd_template, p_data, self.config.get("thumb_format", ".jpg")), item))
            target_path = dl.windows_paths(self.model.expand_tokens("{review_target_path}", item))
            if not cmd or not target_path:
                self.log_message(f"Skipping {item.label}: Failed to evaluate tokens in command or review path.", "warning")
                item.review_status = "failed"
                conversion_log.record(item, "deadline", False, command=cmd or cmd_template, target=target_path or "",
                                      reason="The Review Cmd or the review path came out empty after filling in the tokens.")
                prep_failed += 1
                continue
            try:
                os.makedirs(os.path.dirname(target_path), exist_ok=True)
            except OSError as e:
                self.log_message(f"Cannot create the review folder for {item.label}: {e}", "warning")
            executable, arguments = dl.split_command(cmd)
            job_name = self.model.expand_tokens(name_template, item) or (item.label or "IngestDesktop review")
            jobs.append({"item": item, "cmd": cmd, "target": target_path, "name": job_name,
                         "job_lines": dl.job_info(job_name, self.secrets),
                         "plugin_lines": dl.plugin_info(executable, arguments)})
        self.model.layoutChanged.emit()
        if not jobs:
            self._deadline_summary(0, prep_failed, canceled=False)
            return

        from gui.window.deadline_farm import DeadlineSubmitWorker
        from PySide6.QtWidgets import QProgressDialog
        self.log_message(f"Starting Deadline submission for {len(jobs)} jobs...", "info")
        prog = QProgressDialog(f"Submitting {len(jobs)} review job(s) to Deadline...", "Cancel", 0, len(jobs), self)
        prog.setWindowTitle("Deadline")
        prog.setWindowModality(Qt.WindowModal)
        prog.setMinimumDuration(0)
        prog.setAutoClose(False)
        prog.setAutoReset(False)
        prog.setValue(0)
        self._deadline_progress = prog
        worker = DeadlineSubmitWorker(deadline_bin, jobs, self)
        worker._prep_failed = prep_failed
        self._deadline_worker = worker
        prog.canceled.connect(worker.cancel)
        worker.progress.connect(self._on_deadline_progress)
        worker.submitted.connect(self._on_deadline_submitted)
        worker.failed.connect(self._on_deadline_failed)
        worker.finished.connect(self._on_deadline_finished)
        worker.start()
        prog.show()

    # -- Deadline submission: progress and results (main thread) --------------------------
    def _on_deadline_progress(self, done, total, label):
        text = f"Submitted {done} / {total} job(s) to Deadline"
        if label:
            text += f"\nNow: {label}"
        prog = getattr(self, "_deadline_progress", None)
        if prog is not None:
            prog.setMaximum(total)
            prog.setValue(done)
            prog.setLabelText(text)
        self.statusBar().showMessage(text.replace("\n", " - "))
        if self._queue_dialog:
            self._queue_dialog.set_queue_status(f"Deadline: submitted {done}/{total}")

    def _on_deadline_submitted(self, job, job_id, output):
        import time as _time
        item = job["item"]
        item.review_status = "submitted"
        item.deadline_job_id = job_id
        item.deadline_target = job["target"]
        item.deadline_submitted_at = _time.time()
        item._farm_size = None
        self.log_message(f"Submitted {item.label} to Deadline" + (f" (job {job_id})." if job_id else "."), "success")
        conversion_log.record(item, "deadline", True, command=job["cmd"], returncode=0, output=output,
                              target=job["target"],
                              reason=f"Submitted to Deadline: {job['name']}" + (f" (job {job_id})" if job_id else ""))
        self.model.update_item(item)
        self._refresh_tables()
        self.refresh_queue_button()

    def _on_deadline_failed(self, job, output):
        item = job["item"]
        item.review_status = "failed"
        self.log_message(f"Failed to submit Deadline job for {item.label}: {(output or '').strip()[-400:]}", "error")
        conversion_log.record(item, "deadline", False, command=job["cmd"], output=output, target=job["target"],
                              reason="Deadline did not accept the job (see the output below).")
        self.model.update_item(item)
        self._refresh_tables()
        self.refresh_queue_button()

    def _on_deadline_finished(self):
        worker = self._deadline_worker
        prog = getattr(self, "_deadline_progress", None)
        if prog is not None:
            # closing a QProgressDialog emits canceled(): disconnect first, or a finished
            # submission is reported as canceled
            try:
                prog.canceled.disconnect()
            except (RuntimeError, TypeError):
                pass
            prog.close()
            prog.deleteLater()
            self._deadline_progress = None
        ok = worker.ok_count if worker else 0
        fail = (worker.fail_count if worker else 0) + (getattr(worker, "_prep_failed", 0) or 0)
        canceled = bool(worker and worker.canceled)
        self._deadline_worker = None
        self._deadline_summary(ok, fail, canceled)
        self.ensure_farm_poll()

    def _deadline_summary(self, ok, fail, canceled):
        summary_msg = f"Deadline Submission Finished. Success: {ok}, Failed: {fail}."
        if canceled:
            summary_msg += " Canceled - the remaining jobs were not submitted."
        if ok:
            summary_msg += " The farm is checked every few seconds; finished reviews show up by themselves."
        self.log_message(summary_msg, "success" if fail == 0 and not canceled else "warning")
        if self._queue_dialog:
            self._queue_dialog.set_queue_status(f"Deadline: {ok} submitted, {fail} failed")
        self.refresh_queue_button()
        show_info(self, "Deadline Submission Summary", summary_msg, self.config)

    # -- Farm check: are the submitted reviews done? -----------------------------------
    def _farm_items(self):
        return [it for it in (getattr(self.model, "all_items", self.model.items) or [])
                if it.review_status == "submitted"]

    def ensure_farm_poll(self):
        """Start the periodic farm check while items are on Deadline (also after loading a
        project that has some). Preferences > Deadline: Check the farm / every N seconds."""
        from logic.settings import value
        timer = getattr(self, "_farm_timer", None)
        pending = self._farm_items()
        if not pending or not value(self.config, "deadline_poll_enabled"):
            if timer is not None and timer.isActive():
                timer.stop()
            return
        if timer is None:
            timer = QTimer(self)
            timer.timeout.connect(self._poll_farm)
            self._farm_timer = timer
            self._farm_finished = 0
        timer.setInterval(max(5, int(value(self.config, "deadline_poll_seconds") or 30)) * 1000)
        if not timer.isActive():
            timer.start()

    def _poll_farm(self):
        """One farm check: review files that exist and stopped growing are Done; jobs Deadline
        reports Failed are Failed; Completed jobs whose file is missing are Failed too."""
        from logic import deadline as dl
        pending = self._farm_items()
        if not pending:
            self._farm_all_done()
            return
        failed_ids = getattr(self, "_farm_failed_ids", None) or set()
        completed_ids = getattr(self, "_farm_completed_ids", None) or set()
        changed = False
        for it in pending:
            target = getattr(it, "deadline_target", "") or self.model.expand_tokens("{review_target_path}", it)
            state, size = dl.farm_state(target, getattr(it, "_farm_size", None))
            it._farm_size = size
            jid = getattr(it, "deadline_job_id", "") or ""
            if state == "done":
                it.review_file_path = target.replace("\\", "/")
                it.review_status = "done"
                conversion_log.record(it, "deadline", True, target=target,
                                      reason="Review rendered on Deadline" + (f" (job {jid})" if jid else ""))
                self._farm_finished = getattr(self, "_farm_finished", 0) + 1
                self.log_message(f"Deadline review ready: {it.label}", "success")
            elif jid and jid in failed_ids:
                it.review_status = "failed"
                conversion_log.record(it, "deadline", False, target=target,
                                      reason=f"The Deadline job {jid} failed - see the Deadline Monitor for its log.")
                self.log_message(f"Deadline job failed: {it.label} (job {jid})", "error")
            elif jid and jid in completed_ids and state == "missing":
                it._farm_missing = getattr(it, "_farm_missing", 0) + 1
                if it._farm_missing >= 2:   # the file may still be arriving on the share
                    it.review_status = "failed"
                    conversion_log.record(it, "deadline", False, target=target,
                                          reason=f"Deadline finished job {jid}, but the review file is not there.")
                    self.log_message(f"Deadline job {jid} finished without a review file: {it.label}", "error")
            else:
                continue
            changed = True
            self.model.update_item(it)
        if changed:
            self._refresh_tables()
            self.refresh_queue_button()
            if hasattr(self, "thumb_area"):
                self.thumb_area.scene.update()
        if not self._farm_items():
            self._farm_all_done()
            return
        self._ask_farm_status(dl)

    def _ask_farm_status(self, dl):
        """Ask Deadline (on a thread) which jobs failed / completed; the next check uses it."""
        thread = getattr(self, "_farm_status_thread", None)
        if thread is not None and thread.isRunning():
            return
        if not any(getattr(it, "deadline_job_id", "") for it in self._farm_items()):
            return
        deadline_bin = dl.find_deadlinecommand()
        if not deadline_bin:
            return
        from gui.window.deadline_farm import FarmStatusThread
        thread = FarmStatusThread(deadline_bin, self)
        thread.result.connect(self._on_farm_status)
        self._farm_status_thread = thread
        thread.start()

    def _on_farm_status(self, failed, completed):
        self._farm_failed_ids = failed or set()
        self._farm_completed_ids = completed or set()

    def _farm_all_done(self):
        timer = getattr(self, "_farm_timer", None)
        if timer is not None:
            timer.stop()
        finished = getattr(self, "_farm_finished", 0)
        self._farm_finished = 0
        if finished:
            self.log_message(f"Deadline: all submitted reviews are back ({finished} made).", "success")
            if self._queue_dialog:
                self._queue_dialog.set_queue_status("Deadline: all reviews are back")
            if self.config.get("rescan_after_conversions", True) and not (
                    hasattr(self, "scanner") and self.scanner.isRunning()):
                QTimer.singleShot(0, self.rescan_current)
