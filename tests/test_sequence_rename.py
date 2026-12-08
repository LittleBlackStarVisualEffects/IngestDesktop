"""Sequence Rename (F2 with several items): Label section (on) and Variant section (off)."""
import sys
import unittest

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from gui.canvas.widgets import SequenceRenameDialog  # noqa: E402
from logic.items import ImageItem  # noqa: E402


class TestDialog(unittest.TestCase):
    def test_defaults(self):
        d = SequenceRenameDialog()
        v = d.get_values()
        self.assertTrue(v["label_on"])
        self.assertFalse(v["variant"]["on"])
        self.assertEqual((v["variant"]["prefix"], v["variant"]["start"], v["variant"]["zeroes"]), ("Main", 1, 2))
        self.assertEqual(SequenceRenameDialog.make_text(v["variant"], 1), "Main02")
        d.grp_label.setChecked(False)
        self.assertFalse(d.btn_ok.isEnabled())  # nothing to do
        d.grp_variant.setChecked(True)
        self.assertTrue(d.btn_ok.isEnabled())


class TestApply(unittest.TestCase):
    def test_label_and_variant(self):
        from gui.main_window import MainWindow
        win = MainWindow()
        try:
            a = ImageItem("D:/F/a.1001.exr", "a", camel_case=False)
            b = ImageItem("D:/F/b.1001.exr", "b", camel_case=False)
            rev = ImageItem("D:/F/a.mp4", "a", category="Video", camel_case=False)
            a.pair_review(rev)
            win.model.add_items([a, b, rev])
            ta = win.thumb_area
            app.processEvents()
            thumbs = [ta.item_to_thumb[x] for x in (a, b, rev) if x in ta.item_to_thumb]
            ta.item_to_thumb[a].setPos(0, 0)
            ta.item_to_thumb[b].setPos(500, 0)
            vals = SequenceRenameDialog().get_values()
            vals["variant"]["on"] = True
            ta.apply_sequence_rename(thumbs, vals)
            self.assertEqual((a.label, b.label), ("img001", "img002"))
            self.assertEqual(rev.label, "img001")                       # review: same as its main
            self.assertEqual((a.variant_user, b.variant_user), ("Main01", "Main02"))
            # label section off: only the variant
            vals["label_on"] = False
            vals["variant"]["start"] = 5
            ta.apply_sequence_rename(thumbs, vals)
            self.assertEqual((a.label, a.variant_user, b.variant_user), ("img001", "Main05", "Main06"))
        finally:
            win.close()


if __name__ == "__main__":
    unittest.main()
