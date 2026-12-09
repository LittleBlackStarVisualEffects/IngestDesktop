"""After a publish the result window lists the CSV log and PDF report with Open / Reveal."""
import os
import sys
import tempfile
import unittest
from unittest import mock

from PySide6.QtWidgets import QApplication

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
        self.revealed = []
        self.win.open_report = lambda p: self.opened.append(p)
        self.win.reveal_file = lambda p: self.revealed.append(p)

    def tearDown(self):
        self.win.close()

    def _run(self, *clicks):
        from gui.publish_result_dialog import PublishResultDialog
        self.dialogs = []

        def fake_exec(dlg):
            self.dialogs.append(dlg)
            for key in clicks:
                dlg.buttons[key].click()
            return 0
        with mock.patch.dict(os.environ, {"INGESTDESKTOP_NO_DIALOGS": ""}), \
                mock.patch.object(PublishResultDialog, "exec", fake_exec):
            self.win._report_without_check(self.csv, [], "Ingest Check disabled")

    def test_open_report_clicked(self):
        self._run(("PDF report", "open"))
        self.assertEqual(self.opened, [self.pdf])

    def test_open_and_reveal_csv(self):
        self._run(("Ingest log", "open"), ("Ingest log", "reveal"), ("PDF report", "reveal"))
        self.assertEqual(self.opened, [self.csv])
        self.assertEqual(self.revealed, [self.csv, self.pdf])
        dlg = self.dialogs[0]
        self.assertTrue(dlg.buttons[("PDF report", "open")].isDefault())
        self.assertIn("Ingest Check disabled", dlg.text.text())

    def test_close_clicked(self):
        self._run()
        self.assertEqual(self.opened, [])
        self.assertEqual(len(self.dialogs), 1)

    def test_no_offer_without_report(self):
        self.win.config["create_ingest_report"] = False
        self._run()
        self.assertEqual(self.opened, [])
        self.assertEqual(getattr(self, "dialogs", []), [])

    def test_missing_file_buttons_disabled(self):
        from gui.publish_result_dialog import PublishResultDialog
        dlg = PublishResultDialog("t", "x", [("Ingest log", os.path.join(self.tmp, "gone.csv")),
                                             ("PDF report", None)])
        self.assertFalse(dlg.buttons[("Ingest log", "open")].isEnabled())
        self.assertFalse(dlg.buttons[("Ingest log", "reveal")].isEnabled())
        self.assertNotIn(("PDF report", "open"), dlg.buttons)
        dlg.deleteLater()


if __name__ == "__main__":
    unittest.main()
