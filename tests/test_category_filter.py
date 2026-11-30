"""File panel category toggles: Stills / Sequences / Containers / Other filter items out of
every panel and the ingest; paired reviews are never filtered by category."""
import os
import sys
import tempfile
import unittest

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from logic.items import ImageItem, category_kind, hidden_by_category  # noqa: E402


class TestKinds(unittest.TestCase):
    def test_kinds(self):
        mk = lambda cat: ImageItem("D:/F/x.exr", "x", category=cat, camel_case=False)
        self.assertEqual(category_kind(mk("Still")), "stills")
        self.assertEqual(category_kind(mk("Video")), "containers")
        self.assertEqual(category_kind(mk("Image Sequence")), "sequences")
        self.assertEqual(category_kind(mk("sequence[1001-1010]")), "sequences")
        self.assertEqual(category_kind(mk("Other")), "other")

    def test_paired_review_never_hidden(self):
        seq = ImageItem("D:/F/a.1001.exr", "a", category="Image Sequence", camel_case=False)
        mov = ImageItem("D:/F/a.mp4", "a", category="Video", camel_case=False)
        seq.pair_review(mov)
        self.assertFalse(hidden_by_category(mov, {"containers"}))
        self.assertTrue(hidden_by_category(ImageItem("D:/F/b.mov", "b", category="Video"), {"containers"}))


class TestPanels(unittest.TestCase):
    def setUp(self):
        from gui.main_window import MainWindow
        self.win = MainWindow()
        d = os.path.realpath(tempfile.mkdtemp())
        self.still = ImageItem(os.path.join(d, "s.png"), "s", category="Still", camel_case=False)
        self.movie = ImageItem(os.path.join(d, "m.mov"), "m", category="Video", camel_case=False)
        for it in (self.still, self.movie):
            open(it.file_path, "wb").write(b"x")
            it.is_tagged = True
        self.win.model.add_items([self.still, self.movie])

    def tearDown(self):
        self.win.close()

    def test_stills_off(self):
        fp = self.win.filter_panel
        self.assertTrue(all(b.isChecked() for b in fp.category_buttons.values()))  # default on
        fp.category_buttons["stills"].setChecked(False)
        self.assertEqual(self.win.model.hidden_categories, {"stills"})
        self.assertTrue(fp.proxy.hides_item(self.still))
        self.assertFalse(fp.proxy.hides_item(self.movie))
        self.assertNotIn(self.still, self.win.csv_preview_model.tagged_items)
        self.assertIn(self.movie, self.win.csv_preview_model.tagged_items)
        row = self.win.model.items.index(self.still)
        self.assertTrue(self.win.spreadsheet.table.isRowHidden(row))
        thumb = self.win.thumb_area.item_to_thumb.get(self.still)
        if thumb is not None:
            self.assertFalse(thumb.isVisible())
        self.assertEqual(self.win.config["filter_hidden_categories"], ["stills"])
        fp.category_buttons["stills"].setChecked(True)
        self.assertFalse(self.win.spreadsheet.table.isRowHidden(row))


if __name__ == "__main__":
    unittest.main()
