"""After a publish that wrote a PDF report, the app offers to open it."""
import os
import sys
import tempfile
import unittest
from unittest import mock

from PySide6.QtWidgets import QApplication, QMessageBox

app = QApplication.instance() or QApplication(sys.argv)

from gui.main_window import MainWindow  # noqa: E402


class TestReportOffer(unittest.TestCase):
    def setUp(self):
        self.win = MainWindow()
        self.win.config["create_ingest_report"] = True
        self.tmp = tempfile.mkdtemp(prefix="report_offer_")
        self.csv = os.path.join(self.tmp, "ingest.csv")
        with open(self.csv, "w", encoding="utf-8", newline="") as f:
            f.write("File Path,Folder Path,Product Name,Version\nc:/x/a.exr,/sq/sh010,plateMain,3\n")
        self.pdf = os.path.join(self.tmp, "ingest_notChecked.pdf")

        def fake_report(pdf_path, *a, **k):
            open(pdf_path, "wb").write(b"%PDF")
            self.win._last_report_path = pdf_path
        self.win.generate_ingest_pdf_report = fake_report
        self.opened = []
        self.win.open_report = lambda p: self.opened.append(p)

    def tearDown(self):
        self.win.close()

    def _run(self, click):
        def clicked(box):
            return next((b for b in box.buttons() if b.text() == click), None)
        with mock.patch.dict(os.environ, {"INGESTDESKTOP_NO_DIALOGS": ""}), \
                mock.patch.object(QMessageBox, "exec", lambda box: 0), \
                mock.patch.object(QMessageBox, "clickedButton", clicked):
            self.win._report_without_check(self.csv, [], "Ingest Check disabled")

    def test_open_report_clicked(self):
        self._run("Open Report")
        self.assertEqual(self.opened, [self.pdf])

    def test_close_clicked(self):
        self._run("Close")
        self.assertEqual(self.opened, [])

    def test_no_offer_without_report(self):
        self.win.config["create_ingest_report"] = False
        self._run("Open Report")
        self.assertEqual(self.opened, [])


if __name__ == "__main__":
    unittest.main()
