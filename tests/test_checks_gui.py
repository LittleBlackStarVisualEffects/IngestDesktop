"""Checks editor in a category preset, and how failed checks show in the spreadsheet."""
import sys
import unittest

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from gui.preset_widget import PresetWidget  # noqa: E402

CHECK = {"enabled": True,
         "if": {"left": "{extension}", "op": "equals", "right": "mov"},
         "check": {"left": "{metadata.codec_name}", "op": "in", "right": "prores, dnxhd"},
         "mode": "warning", "message": "{label}: {metadata.codec_name}"}


class TestChecksEditor(unittest.TestCase):
    def test_round_trip(self):
        w = PresetWidget("videos", {"Name": "Movs", "Filter": "mov", "Checks": [CHECK]})
        self.assertEqual(len(w.checks_editor.rows), 1)
        self.assertEqual(w.get_data()["Checks"], [CHECK])

    def test_add_remove_and_modes(self):
        w = PresetWidget("videos", {"Name": "Movs", "Filter": "mov"})
        self.assertEqual(w.get_data()["Checks"], [])
        row = w.checks_editor.add_row()
        row.mode_buttons["required"].setChecked(True)
        self.assertFalse(row.message.isEnabled())   # no message for preset checks
        row.check_edit.op.setCurrentText("is empty")
        self.assertTrue(row.check_edit.right.isHidden())
        data = w.get_data()["Checks"][0]
        self.assertEqual((data["mode"], data["check"]["op"]), ("required", "is empty"))
        w.checks_editor.add_row()
        w.checks_editor.remove_row(row)
        self.assertEqual(len(w.get_data()["Checks"]), 1)
        self.assertEqual(w.get_data()["Checks"][0]["mode"], "error")


class TestSpreadsheetFlags(unittest.TestCase):
    def test_colours_and_tooltip(self):
        from PySide6.QtCore import Qt
        from logic.image_model import ImageTableModel, CHECK_ERROR_BG, CHECK_WARNING_BG
        from logic.items import ImageItem
        m = ImageTableModel()
        a, b = ImageItem("c:/x/a.mov", label="a"), ImageItem("c:/x/b.mov", label="b")
        a.check_errors = ["a: wrong codec"]
        b.check_warnings = ["b: not 1080p"]
        m.items = [a, b]
        self.assertEqual(m.data(m.index(0, 2), Qt.BackgroundRole).name(), CHECK_ERROR_BG)
        self.assertEqual(m.data(m.index(1, 2), Qt.BackgroundRole).name(), CHECK_WARNING_BG)
        self.assertIn("Error: a: wrong codec", m.data(m.index(0, 2), Qt.ToolTipRole))


if __name__ == "__main__":
    unittest.main()


class TestChecksAfterMetadata(unittest.TestCase):
    """The checks run again when the metadata has been read (scan finished -> metadata_done)."""

    def test_refresh_checks(self):
        from gui.main_window import MainWindow
        from logic.items import ImageItem
        win = MainWindow()
        try:
            it = ImageItem("c:/x/plate.1001.exr", label="plate")
            it.preset_data = {"Checks": [{"check": {"left": "{metadata.compression}", "op": "in", "right": "zips, zip"},
                                          "mode": "error", "message": "compression {metadata.compression}"}]}
            win.model.items = [it]
            self.assertEqual(win.refresh_checks(), (1, 0))   # before the metadata: empty -> error
            it.metadata["compression"] = "zips"
            self.assertEqual(win.refresh_checks(), (0, 0))   # metadata read: OK
            self.assertEqual(it.check_errors, [])
            win._start_post_scan_work([])                     # the metadata_done path runs them
            it.metadata["compression"] = "piz"
            win._start_post_scan_work([])
            self.assertEqual(it.check_errors, ["compression piz"])
        finally:
            win.close()
