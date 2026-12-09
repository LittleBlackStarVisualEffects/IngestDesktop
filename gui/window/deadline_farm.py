"""Deadline farm: submitting review jobs off the UI thread, and checking the farm.

DeadlineSubmitWorker submits prepared jobs one by one (progress per job, Cancel stops
after the current one). FarmStatusThread asks Deadline which of this user's jobs failed /
completed, in one call each, so the periodic farm check never blocks the window.
The farm logic itself is in logic/deadline.py.
"""
from PySide6.QtCore import QThread, Signal

from logic import deadline as dl


class DeadlineSubmitWorker(QThread):
    progress = Signal(int, int, str)           # submitted so far, total, label of the next job
    submitted = Signal(object, str, str)       # job dict, job id, output
    failed = Signal(object, str)               # job dict, output / reason

    def __init__(self, deadline_bin, jobs, parent=None, submit=None):
        """jobs: [{"item", "job_lines", "plugin_lines", "cmd", "target", "name"}]"""
        super().__init__(parent)
        self.deadline_bin = deadline_bin
        self.jobs = list(jobs)
        self._canceled = False
        self._submit = submit or dl.submit_job
        self.ok_count = self.fail_count = 0
        self.job_ids = []   # ids Deadline gave the jobs submitted so far

    def cancel(self):
        self._canceled = True

    @property
    def canceled(self):
        """Canceled with jobs left unsubmitted (a cancel after the last job is no cancel)."""
        return self._canceled and (self.ok_count + self.fail_count) < len(self.jobs)

    def run(self):
        total = len(self.jobs)
        for i, job in enumerate(self.jobs):
            if self._canceled:
                break
            self.progress.emit(i, total, getattr(job["item"], "label", "") or "")
            job_lines = list(job["job_lines"])
            if job.get("depends_on_previous"):
                # e.g. the farm Ingest Check: waits for every job submitted before it
                ids = [j for j in self.job_ids if j]
                if not ids:
                    self.fail_count += 1
                    self.failed.emit(job, "Not submitted: none of the jobs it waits for was accepted.")
                    continue
                job_lines.append("JobDependencies=" + ",".join(ids))
            try:
                ok, job_id, output = self._submit(self.deadline_bin, job_lines, job["plugin_lines"])
            except Exception as e:  # noqa: BLE001
                ok, job_id, output = False, "", f"Could not run deadlinecommand: {e}"
            if ok:
                self.job_ids.append(job_id)
                self.ok_count += 1
                self.submitted.emit(job, job_id, output)
            else:
                self.fail_count += 1
                self.failed.emit(job, output)
        self.progress.emit(self.ok_count + self.fail_count, total, "")


class FarmStatusThread(QThread):
    result = Signal(object, object)   # failed ids (set or None), completed ids (set or None)

    def __init__(self, deadline_bin, parent=None, query=None):
        super().__init__(parent)
        self.deadline_bin = deadline_bin
        self._query = query or dl.job_ids_with_status

    def run(self):
        failed = self._query(self.deadline_bin, "Failed")
        completed = self._query(self.deadline_bin, "Completed")
        self.result.emit(failed, completed)
