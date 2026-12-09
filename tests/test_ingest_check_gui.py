"""The Ingest Check after a publish runs on a worker thread and finishes on the GUI thread."""
import os
import sys
import tempfile
import time
import unittest

from PySide6.QtWidgets import QApplication, QMessageBox

app = QApplication.instance() or QApplication(sys.argv)

from gui.main_window import MainWindow  # noqa: E402
from test_ingest_check import FakeApi  # noqa: E402  (tests/ is on sys.path under pytest)


class TestIngestCheckGui(unittest.TestCase):
    def setUp(self):
        self._exec = QMessageBox.exec
        QMessageBox.exec = lambda self_box: 0          # no modal summary in tests
        from gui.publish_result_dialog import PublishResultDialog
        self._result_exec = PublishResultDialog.exec
        PublishResultDialog.exec = lambda dlg: 0
        self._ayon_api = sys.modules.get("ayon_api")
        self.api = FakeApi()
        sys.modules["ayon_api"] = self.api              # `import ayon_api` inside the check
        self.window = MainWindow()
        self.window.refresh_ayon = lambda *a, **k: None
        # a stand-in client: a real AyonClient may reconnect (and drop the flag) in the background
        self.window.ayon = type("ConnectedAyon", (), {"is_connected": True})()
        self.window.ayon_panel.combo_project.addItem("proj")
        self.window.ayon_panel.combo_project.setCurrentText("proj")
        self.window.config["create_ingest_report"] = False
        self.logs = []
        self.window.log_message = lambda text, level="info": self.logs.append((level, text))
        self.tmp = tempfile.mkdtemp(prefix="ingest_check_gui_")

    def tearDown(self):
        QMessageBox.exec = self._exec
        from gui.publish_result_dialog import PublishResultDialog
        PublishResultDialog.exec = self._result_exec
        if self._ayon_api is not None:
            sys.modules["ayon_api"] = self._ayon_api
        else:
            sys.modules.pop("ayon_api", None)

    def test_check_runs_in_worker_and_renames_csv(self):
        csv_path = os.path.join(self.tmp, "ingest.csv")
        with open(csv_path, "w", encoding="utf-8", newline="") as f:
            f.write("File Path,Folder Path,Product Name,Version,Representation\n")
            f.write("c:/x/a.exr,/sq/sh010,plateMain,3,exr\n")
            f.write("c:/x/b.exr,/sq/sh999,plateMain,1,exr\n")
        self.window._on_publish_finished(csv_path, [])
        worker = getattr(self.window, "_ingest_check_worker", None)
        self.assertIsNotNone(worker, f"the check should run on a worker thread; log: {self.logs}")
        self.assertTrue(worker.wait(10000))
        deadline = time.time() + 5
        while self.window._ingest_check_worker is not None and time.time() < deadline:
            app.processEvents()
        mixed = os.path.join(self.tmp, "ingest_checkedMixed.csv")
        self.assertTrue(os.path.exists(mixed), os.listdir(self.tmp))
        with open(mixed, encoding="utf-8") as f:
            text = f.read()
        self.assertIn(",OK", text)
        self.assertIn("Failed: AYON Folder /sq/sh999 not found", text)
        self.assertEqual(self.api.calls.count("products"), 1)


if __name__ == "__main__":
    unittest.main()
