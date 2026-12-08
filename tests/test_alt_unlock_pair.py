"""Alt+click / Alt+drag on the canvas: a paired item alone, without its partner."""
import sys
import unittest

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from logic.items import ImageItem  # noqa: E402


class TestAltUnlock(unittest.TestCase):
    def test_alt_selects_one(self):
        from gui.main_window import MainWindow
        win = MainWindow()
        try:
            main = ImageItem("D:/F/a.1001.exr", "a", camel_case=False)
            rev = ImageItem("D:/F/a.mp4", "a", category="Video", camel_case=False)
            main.pair_review(rev)
            win.model.add_items([main, rev])
            ta = win.thumb_area
            ta.show_reviews = True
            app.processEvents()
            tm, tr = ta.item_to_thumb[main], ta.item_to_thumb[rev]
            for t in (tm, tr):
                t.setVisible(True)
            tm.setSelected(True)               # plain selection brings the partner
            self.assertTrue(tr.isSelected())
            ta._unlock_pair_for(tr)            # Alt+click on the review
            self.assertTrue(tr.isSelected())
            self.assertFalse(tm.isSelected())  # moves on its own
            ta.scene.clearSelection()
            tm.setSelected(True)               # a plain click links them again
            self.assertTrue(tr.isSelected())
        finally:
            win.close()


if __name__ == "__main__":
    unittest.main()
