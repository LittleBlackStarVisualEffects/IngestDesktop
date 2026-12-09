"""Publish Ayon Deadline: like Publish Ayon Local, but the CSV is split by group and every
group is published by its own Traypublisher job on Deadline, all in one batch.

The whole ingest log CSV is still written (Ingest Log Folder); when every job of the
batch has finished on the farm, the Ingest Check and the PDF report run on it as after
a local publish. The split logic is in logic/deadline_publish.py.
"""
import datetime
import os

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QMessageBox

from gui.notify import show_info
from logic.settings import value


class PublishDeadlineMixin:
    def perform_publish_ayon_deadline(self):
        from logic import deadline as dl
        from logic import deadline_publish as dp

        if getattr(self, "_ayon_dl_worker", None) is not None and self._ayon_dl_worker.isRunning():
            show_info(self, "Publish Ayon Deadline", "A Deadline publish submission is already running.", self.config)
            return
        deadline_bin = dl.find_deadlinecommand()
        if not deadline_bin:
            self.log_message("Error: deadlinecommand executable not found. Make sure DEADLINE_PATH "
                             "environment variable is set.", "error")
            QMessageBox.critical(self, "Publish Ayon Deadline",
                                 "deadlinecommand.exe not found! Please check your DEADLINE_PATH environment variable.")
            return
        project = self.ayon_panel.combo_project.currentText()
        if not project:
            QMessageBox.warning(self, "Publish Ayon Deadline", "Pick an AYON project first.")
            return

        valid_items = self._validated_for_publish("Publish Ayon Deadline")
        if not valid_items:
            return
        groups = dp.split_by_group(valid_items)

        if not os.environ.get("INGESTDESKTOP_NO_DIALOGS"):
            reply = QMessageBox.question(
                self, "Publish Ayon Deadline",
                f"Publish {len(valid_items)} item(s) on Deadline as {len(groups)} job(s), one per group, "
                f"in one batch?", QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
            if reply == QMessageBox.No:
                return

        # the whole ingest log (Ingest Check + report later) and one CSV per group
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        base = f"ayon_ingest_{timestamp}"
        log_dir = self._ingest_log_dir(project)
        csv_path = os.path.normpath(os.path.join(log_dir, base + ".csv"))
        part_dir = (self.secrets.get("deadline_publish_csv_folder") or "").strip()
        if part_dir:
            from utils import expand_env_vars
            part_dir = os.path.join(expand_env_vars(part_dir), project)
        else:
            part_dir = os.path.join(log_dir, base + "_deadline")
        farm_check = bool(value(self.config, "deadline_publish_farm_check")) and \
            self.config.get("ayon_ingest_check", True) is not False
        if farm_check and (self.secrets.get("deadline_publish_csv_folder") or "").strip():
            # the farm check job updates the ingest log: keep it where the farm can reach it
            csv_path = os.path.normpath(os.path.join(part_dir, base + ".csv"))
        try:
            os.makedirs(part_dir, exist_ok=True)
            self._write_csv_from_preview(valid_items, csv_path)
            parts = dp.part_paths(part_dir, base, list(groups))
            for path, items in zip(parts, groups.values()):
                self._write_csv_from_preview(items, path)
        except Exception as e:
            self.log_message(f"Failed to write the publish CSV files: {e}", "error")
            QMessageBox.critical(self, "CSV Error", f"Failed to write the publish CSV files: {e}")
            return
        self.log_message(f"Ingest log: {csv_path}", "info")
        self.log_message(f"{len(parts)} group CSV file(s) in {part_dir}", "info")
        if part_dir[:2].upper() in ("C:",) and not self.secrets.get("deadline_publish_csv_folder"):
            self.log_message("The group CSV files are on drive C: - farm machines may not see them. "
                             "Set Preferences > Deadline > Publish CSV Folder to a shared folder.", "warning")

        batch = f"IngestDesktop publish {project} {timestamp}"
        env_lines = dp.job_env_lines(self.secrets, bool(value(self.secrets, "deadline_publish_pass_ftrack")))
        jobs = []
        publish_ctx = None
        if getattr(self.ayon, "is_connected", False) and hasattr(self.ayon, "get_publish_context"):
            try:
                publish_ctx = self.ayon.get_publish_context(project)
            except Exception:
                publish_ctx = None
        for (key, items), path in zip(groups.items(), parts):
            name = f"AYON publish {project}: {key} ({len(items)} item(s))"
            job_lines, plugin_lines, cmd = dp.publish_job(path, project, self.config, self.secrets,
                                                         name, batch, env_lines,
                                                         output_dir=self._publish_output_dir(items, project, publish_ctx))
            label = type("Label", (), {"label": key})()  # what the progress shows
            jobs.append({"item": label, "group": key, "csv": path, "cmd": cmd, "name": name,
                         "job_lines": job_lines, "plugin_lines": plugin_lines})

        self._ayon_dl = {"csv_path": csv_path, "items": valid_items, "batch": batch,
                         "job_ids": [], "failed_submit": [], "part_dir": part_dir, "finished": False,
                         "check_job_id": "", "result_path": "", "ctx": None}
        if farm_check:
            try:
                check = self._prepare_farm_check(csv_path, valid_items, part_dir, project, batch, env_lines)
                jobs.append(check)
                self._ayon_dl.update(result_path=check["result_path"], ctx=check["ctx"])
            except Exception as e:
                self.log_message(f"The Ingest Check job could not be prepared ({e}); IngestDesktop checks "
                                 "the publish itself when the batch has finished (keep it open).", "warning")
        from gui.window.deadline_farm import DeadlineSubmitWorker
        from PySide6.QtWidgets import QProgressDialog
        self.log_console.show()
        self.btn_toggle_log.setChecked(True)
        self.log_message(f"Submitting {len(jobs)} publish job(s) to Deadline (batch '{batch}')...", "info")
        prog = QProgressDialog(f"Submitting {len(jobs)} publish job(s) to Deadline...", "Cancel", 0, len(jobs), self)
        prog.setWindowTitle("Publish Ayon Deadline")
        prog.setWindowModality(Qt.WindowModal)
        prog.setMinimumDuration(0)
        prog.setAutoClose(False)
        prog.setAutoReset(False)
        prog.setValue(0)
        self._ayon_dl_progress = prog
        worker = DeadlineSubmitWorker(deadline_bin, jobs, self)
        self._ayon_dl_worker = worker
        self._ayon_dl_bin = deadline_bin
        prog.canceled.connect(worker.cancel)
        worker.progress.connect(self._on_ayon_dl_progress)
        worker.submitted.connect(self._on_ayon_dl_submitted)
        worker.failed.connect(self._on_ayon_dl_failed)
        worker.finished.connect(self._on_ayon_dl_finished)
        worker.start()
        if not os.environ.get("INGESTDESKTOP_NO_DIALOGS"):
            prog.show()

    # -- submission (main thread) -------------------------------------------------
    def _on_ayon_dl_progress(self, done, total, label):
        text = f"Submitted {done} / {total} publish job(s) to Deadline"
        if label:
            text += f"\nNow: {label}"
        prog = getattr(self, "_ayon_dl_progress", None)
        if prog is not None:
            prog.setMaximum(total)
            prog.setValue(done)
            prog.setLabelText(text)
        self.statusBar().showMessage(text.replace("\n", " - "))

    def _on_ayon_dl_submitted(self, job, job_id, output):
        if job.get("is_check"):
            self._ayon_dl["check_job_id"] = job_id or "?"
            self.log_message(f"Ingest Check job submitted (job {job_id}); it runs when the publish jobs have "
                             "finished.", "success")
            return
        self._ayon_dl["job_ids"].append(job_id)
        self.log_message(f"Publish job for group '{job['group']}' submitted" +
                         (f" (job {job_id})." if job_id else "."), "success")

    def _on_ayon_dl_failed(self, job, output):
        if job.get("is_check"):
            self._ayon_dl["check_failed"] = True
            self.log_message(f"The Ingest Check job was not submitted: {(output or '').strip()[-400:]} - "
                             "IngestDesktop checks the publish itself when the batch has finished (keep it open).",
                             "warning")
            return
        self._ayon_dl["failed_submit"].append(job["group"])
        self.log_message(f"Deadline did not accept the publish job of group '{job['group']}': "
                         f"{(output or '').strip()[-400:]}", "error")

    def _on_ayon_dl_finished(self):
        worker = self._ayon_dl_worker
        prog = getattr(self, "_ayon_dl_progress", None)
        if prog is not None:
            # closing a QProgressDialog emits canceled(): disconnect first, or a finished
            # submission is reported as canceled
            try:
                prog.canceled.disconnect()
            except (RuntimeError, TypeError):
                pass
            prog.close()
            prog.deleteLater()
            self._ayon_dl_progress = None
        self._ayon_dl_worker = None
        state = self._ayon_dl
        ok, fail = (worker.ok_count, worker.fail_count) if worker else (0, 0)
        if state.get("check_job_id"):
            ok -= 1  # the counts below are the publish jobs
        if state.get("check_failed"):
            fail -= 1
        canceled = bool(worker and worker.canceled)
        text = (f"Deadline batch '{state['batch']}': {ok} publish job(s) submitted"
                + (f", {fail} not accepted" if fail else "")
                + (" - canceled, the rest was not submitted" if canceled else "") + ".")
        self.log_message(text, "success" if not fail and not canceled else "warning")
        import html as html_lib
        html = html_lib.escape(text)
        if state.get("check_job_id"):
            html += ("<br/><br/>The Ingest Check, the AYON statuses and the PDF report run on the farm as the "
                     "last job of the batch, when the publish jobs have finished - <b>you can close "
                     "IngestDesktop</b>. While it is open, it shows the result when the check is done.")
        elif ok:
            html += ("<br/><br/>The farm is checked every few seconds; when every job of the batch has "
                     "finished, the Ingest Check and the PDF report run as after a local publish.")
        self._show_publish_result("Publish Ayon Deadline", html,
                                  [("Ingest log", state["csv_path"]), ("Group CSVs", state["part_dir"])],
                                  warning=bool(fail or canceled))
        if ok:
            self._start_ayon_dl_poll()

    # -- waiting for the farm --------------------------------------------------------
    def _start_ayon_dl_poll(self):
        timer = getattr(self, "_ayon_dl_timer", None)
        if timer is None:
            timer = QTimer(self)
            timer.timeout.connect(self._poll_ayon_dl)
            self._ayon_dl_timer = timer
        timer.setInterval(max(5, int(value(self.config, "deadline_poll_seconds") or 30)) * 1000)
        timer.start()

    def _poll_ayon_dl(self):
        if getattr(self, "_ayon_dl_status_thread", None) is not None and self._ayon_dl_status_thread.isRunning():
            return
        from gui.window.deadline_farm import FarmStatusThread
        thread = FarmStatusThread(self._ayon_dl_bin, self)
        thread.result.connect(self._on_ayon_dl_status)
        self._ayon_dl_status_thread = thread
        thread.start()

    def _on_ayon_dl_status(self, failed, completed):
        from logic.deadline_publish import farm_result
        state = getattr(self, "_ayon_dl", None)
        if not state or state.get("finished"):
            return
        check_id = state.get("check_job_id")
        if check_id:
            if completed is not None and check_id in completed:
                self._finish_farm_check(state)
            elif failed is not None and check_id in failed:
                self._farm_check_failed(state)
            else:
                _r, n_done, n_fail = farm_result(state["job_ids"], failed, completed)
                self.statusBar().showMessage(f"Deadline publish: {n_done} of {len(state['job_ids'])} job(s) done"
                                             + (f", {n_fail} failed" if n_fail else "") + "; then the Ingest Check")
            return
        result, n_done, n_fail = farm_result(state["job_ids"], failed, completed)
        total = len(state["job_ids"])
        self.statusBar().showMessage(f"Deadline publish: {n_done} of {total} job(s) done"
                                     + (f", {n_fail} failed" if n_fail else ""))
        if result != "done":
            return
        state["finished"] = True
        timer = getattr(self, "_ayon_dl_timer", None)
        if timer is not None:
            timer.stop()
        self.log_message(f"Deadline publish finished: {n_done} job(s) completed"
                         + (f", {n_fail} failed (see the Deadline Monitor)" if n_fail else "") + ".",
                         "success" if not n_fail else "warning")
        self._on_publish_finished(state["csv_path"], state["items"])  # Ingest Check + report

    def _publish_output_dir(self, items, project, publish_ctx):
        """Where AYON will publish the group's main item (its version folder), for
        Deadline's Explore Job Output; None when it can't be worked out."""
        if not publish_ctx or not items:
            return None
        try:
            from logic import ayon_anatomy as an
            from logic.product_names import expected_names
            main = next((it for it in items if not getattr(it, "is_review", False)
                         and getattr(it, "pair_main", None) is None), items[0])
            folder_path = (main.ayon_path or "").rsplit("/", 1)[0]
            if not folder_path:
                return None
            task_name = getattr(main, "ayon_task_name", "") or ""
            task_type = getattr(main, "ayon_task_type", "") or ""
            ptype = self.model.expand_tokens("{product_type}", main) or getattr(main, "product_type", "") or ""
            variant = self.model.variant_value(main)
            profiles = self.ayon.get_product_name_profiles(project) if hasattr(self.ayon, "get_product_name_profiles") else None
            names = expected_names(ptype, variant, task_name, task_type, profiles) if (ptype and variant) else []
            product_name = names[0] if names else self.model.product_name(main)
            folder = self.ayon_panel.folder_by_path(folder_path) if hasattr(self.ayon_panel, "folder_by_path") else None
            data = an.publish_data(project, publish_ctx.get("code"), folder_path, (folder or {}).get("folderType") or (folder or {}).get("type"),
                                   task_name, task_type, ptype, product_name, main.effective_version,
                                   (publish_ctx.get("task_short") or {}).get(task_type, ""))
            name = an.template_name(publish_ctx.get("template_profiles"), ptype, task_name, task_type)
            return an.publish_directory(publish_ctx.get("config"), data, name)
        except Exception as e:
            self.log_message(f"Publish output folder not worked out: {e}", "info")
            return None

    # -- the Ingest Check as a farm job ---------------------------------------------
    def _prepare_farm_check(self, csv_path, valid_items, part_dir, project, batch, env_lines):
        """The job dict of the farm Ingest Check (farm/ingest_check_job.py): the script and
        the logic modules it uses are copied next to the job, with farm_check.json - what
        to look for per CSV row, the report rows (thumbnails as PNG files) and the
        preferences for the statuses and the report."""
        import json
        from logic import deadline_publish as dp
        import sys
        app_dir = getattr(sys, "_MEIPASS", None) or os.path.dirname(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # source files (spec: datas)
        farm_dir = os.path.join(part_dir, "_farm_check")
        script = dp.copy_farm_check(app_dir, farm_dir)
        prepared = self._prepare_ingest_check(csv_path, valid_items)
        if prepared is None:
            raise RuntimeError("the ingest log CSV can't be read")
        ctx, check_rows = prepared
        thumb_dir = os.path.join(farm_dir, "thumbs")
        os.makedirs(thumb_dir, exist_ok=True)
        infos = self._report_row_infos(ctx["headers"], ctx["rows"], ctx["file_path_col"], ctx["ayon_path_col"],
                                       ctx["version_col"], ctx["item_map"], thumb_dir=thumb_dir)
        for info in infos:
            if info.get("thumb"):
                info["thumb"] = os.path.relpath(info["thumb"], farm_dir)
            info["messages"] = [list(m) for m in info.get("messages") or []]
        result_path = os.path.join(farm_dir, "farm_check_result.json")
        if os.path.exists(result_path):
            os.remove(result_path)
        job = {
            "version": 1, "project": project, "csv_path": csv_path,
            "delimiter": ctx["delimiter"], "quotechar": ctx["quotechar"],
            "check_rows": [r.to_dict() for r in check_rows], "report_rows": infos,
            "settings": json.loads(json.dumps(self.config, default=str)),
            "create_report": bool(value(self.config, "create_ingest_report")),
            "report": {"page_size": value(self.config, "report_page_size"),
                       "orientation": value(self.config, "report_orientation"),
                       "show_times": bool(value(self.config, "report_show_times")),
                       "show_messages": bool(value(self.config, "report_check_messages")),
                       "tz_a": value(self.config, "timezone_offset_a"),
                       "tz_b": value(self.config, "timezone_offset_b")},
            "result_path": result_path,
        }
        job_json = os.path.join(farm_dir, "farm_check.json")
        with open(job_json, "w", encoding="utf-8") as f:
            json.dump(job, f, indent=1)
        name = f"AYON Ingest Check {project} ({len(check_rows)} row(s))"
        job_lines, plugin_lines, cmd = dp.check_job(script, job_json, self.secrets, name, batch, env_lines,
                                                    output_dir=os.path.dirname(os.path.abspath(csv_path)))
        label = type("Label", (), {"label": "Ingest Check"})()
        return {"item": label, "group": "Ingest Check", "csv": csv_path, "cmd": cmd, "name": name,
                "job_lines": job_lines, "plugin_lines": plugin_lines, "depends_on_previous": True,
                "is_check": True, "ctx": ctx, "result_path": result_path}

    def _stop_ayon_dl_poll(self, state):
        state["finished"] = True
        timer = getattr(self, "_ayon_dl_timer", None)
        if timer is not None:
            timer.stop()

    def _finish_farm_check(self, state):
        """The farm check job is done: its result into the items, and the summary."""
        import json
        self._stop_ayon_dl_poll(state)
        try:
            with open(state["result_path"], encoding="utf-8") as f:
                res = json.load(f)
        except Exception as e:
            self.log_message(f"The farm Ingest Check finished, but its result can't be read ({e}): "
                             f"{state['result_path']}", "warning")
            return
        if res.get("error"):
            self.log_message(f"The farm Ingest Check failed: {res['error']} (see the job's log in Deadline).", "error")
        results = res.get("results") or []
        if state.get("ctx") and results:
            self._apply_ingest_results(state["ctx"], results)
        self.log_message(f"Farm Ingest Check: {res.get('ok', 0)} OK, {res.get('failed', 0)} failed.",
                         "success" if not res.get("failed") else "warning")
        if hasattr(self, "refresh_ayon"):
            self.refresh_ayon()
        self._show_publish_result(
            "AYON Ingest Check Summary", self._ingest_summary_html(results, "AYON Ingest Check on the farm - done"),
            [("Ingest log", res.get("csv")), ("PDF report", res.get("pdf"))], warning=bool(res.get("failed")))
        if hasattr(self, "model"):
            self.model.layoutChanged.emit()

    def _farm_check_failed(self, state):
        self._stop_ayon_dl_poll(state)
        self.log_message("The Ingest Check job failed on Deadline (see its log in the Deadline Monitor).", "error")
        if state.get("csv_path") and os.path.exists(state["csv_path"]):
            self.log_message("Checking the publish here instead...", "info")
            self._on_publish_finished(state["csv_path"], state["items"])
