"""Panel toggles (Show Reviews in every panel, spreadsheet / AYON filters) are remembered."""
import sys
import unittest

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)


class TestToggles(unittest.TestCase):
    def test_gather_and_restore(self):
        from gui.main_window import MainWindow
        from logic import settings
        win = MainWindow()
        try:
            for key, _path in win.GUI_TOGGLES:
                self.assertIn(key, settings.SESSION)  # kept in session.json, not in presets
            win.thumb_area.btn_show_reviews.setChecked(True)
            win.filter_panel.btn_show_reviews.setChecked(True)
            win.spreadsheet.btn_tagged_only.setChecked(True)
            win._gather_gui_state()
            self.assertTrue(win.config["canvas_show_reviews"])
            self.assertTrue(win.config["files_show_reviews"])
            self.assertTrue(win.config["sheet_tagged_only"])
            saved = dict(win.config)
        finally:
            win.close()
        win2 = MainWindow()
        try:
            win2.config.update({k: saved[k] for k, _p in win2.GUI_TOGGLES})
            win2._restore_toggles()
            self.assertTrue(win2.thumb_area.btn_show_reviews.isChecked())
            self.assertTrue(win2.filter_panel.btn_show_reviews.isChecked())
            self.assertTrue(win2.spreadsheet.btn_tagged_only.isChecked())
            self.assertTrue(win2.show_reviews_canvas if hasattr(win2, "show_reviews_canvas") else True)
        finally:
            win2.close()


if __name__ == "__main__":
    unittest.main()
