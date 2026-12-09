"""Deadline: submission reads the job IDs as Deadline prints them, runs on a thread with a
progress bar, the Queue popup can start it, and the farm is checked until the reviews exist."""
import io
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

from logic import deadline as dl


class FakeProc:
    def __init__(self, text, code=0):
        self.stdout = io.StringIO(text)
        self.returncode = code

    def wait(self, timeout=None):
        return self.returncode

    def poll(self):
        return self.returncode

    def kill(self):
        pass


class TestDeadlineLogic(unittest.TestCase):
    def test_parse_job_ids(self):
        self.assertEqual(dl.parse_job_ids("Result=Success\nJobID=5b747b30c3ca512de42d01d2\n"),
                         ["5b747b30c3ca512de42d01d2"])

    def test_run_deadline(self):
        out = "Submitting\nResult=Success\nJobID=abc123abc123abc123abc123\n"
        ok, ids, text = dl.run_deadline(["deadlinecommand"], popen=lambda *a, **k: FakeProc(out))
        self.assertTrue(ok)
        self.assertEqual(ids, ["abc123abc123abc123abc123"])
        ok, ids, _ = dl.run_deadline(["deadlinecommand"], popen=lambda *a, **k: FakeProc("Error: no pool\n", 1))
        self.assertFalse(ok)

    def test_submit_job_removes_temp_files(self):
        seen = {}

        def popen(cmd, **k):
            seen["files"] = cmd[1:]
            seen["exist"] = all(os.path.exists(f) for f in cmd[1:])
            return FakeProc("Result=Success\nJobID=aaaaaaaaaaaaaaaaaaaaaaaa\n")
        ok, jid, _ = dl.submit_job("deadlinecommand", ["Plugin=CommandLine"], ["Executable=x"], popen=popen)
        self.assertTrue(ok and seen["exist"])
        self.assertEqual(jid, "aaaaaaaaaaaaaaaaaaaaaaaa")
        self.assertFalse(any(os.path.exists(f) for f in seen["files"]))
        ok, _, out = dl.submit_job("deadlinecommand", ["Name=a\nb"], [], popen=popen)
        self.assertFalse(ok)

    def test_job_ids_with_status(self):
        res = mock.Mock(returncode=0, stdout="5b747b30c3ca512de42d01d2\n5d434e08c3ca51565c1b44cb\n")
        run = mock.Mock(return_value=res)
        ids = dl.job_ids_with_status("deadlinecommand", "Failed", user="jirka", run=run)
        self.assertEqual(ids, {"5b747b30c3ca512de42d01d2", "5d434e08c3ca51565c1b44cb"})
        args = run.call_args[0][0]
        self.assertEqual(args[1:], ["-GetJobIdsFilterAnd", "Status=Failed", "UserName=jirka"])
        self.assertIsNone(dl.job_ids_with_status("x", "Failed", user="u", run=mock.Mock(side_effect=OSError)))

    def test_farm_state(self):
        tmp = tempfile.mkdtemp()
        try:
            p = os.path.join(tmp, "a.mp4")
            self.assertEqual(dl.farm_state(p), ("missing", None))
            open(p, "wb").write(b"x" * 10)
            self.assertEqual(dl.farm_state(p), ("growing", 10))
            self.assertEqual(dl.farm_state(p, 10), ("done", 10))
            open(p, "ab").write(b"y")
            self.assertEqual(dl.farm_state(p, 10)[0], "growing")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestDeadlineWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication(sys.argv)

    def setUp(self):
        from gui.main_window import MainWindow
        from logic.items import ImageItem
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="dl_farm_"))
        self.win = MainWindow()
        self.items = []
        for n in ("sh010", "sh020"):
            it = ImageItem(os.path.join(self.tmp, f"{n}.1001.exr"), label=n, category="Sequence")
            it.preset_data = {"Convert Review": True, "Convert Review Command": "ffmpeg -i {file_path} {review_target_path}",
                              "Review Format": ".mp4"}
            it.review_status = "waiting"
            self.items.append(it)
        self.win.model.items = list(self.items)

    def tearDown(self):
        timer = getattr(self.win, "_farm_timer", None)
        if timer is not None:
            timer.stop()
        self.win.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _wait(self, cond, secs=5):
        end = time.time() + secs
        while time.time() < end and not cond():
            self.app.processEvents()
            time.sleep(0.02)

    def _submit(self, items=None, submit=None):
        from PySide6.QtWidgets import QMessageBox
        ids = iter(["a" * 24, "b" * 24, "c" * 24])
        submit = submit or (lambda b, j, p: (True, next(ids), "Result=Success"))
        with mock.patch.object(dl, "find_deadlinecommand", return_value="deadlinecommand"), \
                mock.patch.object(dl, "submit_job", submit), \
                mock.patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            self.win.perform_publish_deadline(items)
            self._wait(lambda: getattr(self.win, "_deadline_worker", None) is None)

    def test_submit_progress_and_farm_check(self):
        progress = []
        orig = self.win._on_deadline_progress
        self.win._on_deadline_progress = lambda d, t, l: (progress.append((d, t)), orig(d, t, l))
        self._submit(items=[])          # [] from the Queue = all rows
        self.assertEqual([it.review_status for it in self.items], ["submitted", "submitted"])
        self.assertEqual(self.items[0].deadline_job_id, "a" * 24)
        self.assertIn((2, 2), progress)
        self.assertTrue(self.win._farm_timer.isActive())
        # the farm writes sh010's review; sh020's job fails on the farm
        target = self.items[0].deadline_target
        os.makedirs(os.path.dirname(target), exist_ok=True)
        open(target, "wb").write(b"movie")
        self.win._on_farm_status({"b" * 24}, set())
        with mock.patch.object(self.win, "_ask_farm_status"):
            self.win._poll_farm()          # file seen (size noted), job b failed
            self.assertEqual(self.items[0].review_status, "submitted")
            self.assertEqual(self.items[1].review_status, "failed")
            with mock.patch.object(self.win, "rescan_current"):
                self.win._poll_farm()      # same size: done -> nothing left: timer stops
        self.assertEqual(self.items[0].review_status, "done")
        self.assertEqual(self.items[0].review_file_path, target.replace("\\", "/"))
        self.assertFalse(self.win._farm_timer.isActive())

    def test_rejected_job_and_skip_on_farm(self):
        self._submit(items=[self.items[0]], submit=lambda b, j, p: (False, "", "Error: bad pool"))
        self.assertEqual(self.items[0].review_status, "failed")
        self.items[1].review_status = "submitted"
        with mock.patch("gui.window.conversions.show_info") as info:
            self._submit(items=[self.items[1]])
        self.assertIn("already on Deadline", info.call_args[0][2])

    def test_queue_button(self):
        self.win.show_queue_dialog()
        got = []
        self.win.perform_publish_deadline = lambda items=None: got.append(items)
        self.win._queue_dialog.deadlineRequested.disconnect()
        self.win._queue_dialog.deadlineRequested.connect(self.win.perform_publish_deadline)
        self.win._queue_dialog.btn_deadline.click()
        self.assertEqual(got, [[]])

    def test_queue_state_on_farm(self):
        from gui.window.conversions import queue_state
        self.items[0].review_status = "submitted"
        self.items[1].review_status = "done"
        self.assertEqual(queue_state(self.items), ("processing", "Conversion Queue: 1 on Deadline"))


if __name__ == "__main__":
    unittest.main()
