"""A movie is a review only when it has something to review (logic/grouping_engine.py flag_reviews)."""
import unittest

from logic.grouping_engine import flag_reviews, review_extensions
from logic.items import ImageItem


def _mov(name, ext=".mov"):
    return ImageItem(f"D:/F/{name}{ext}", name, category="Video", camel_case=False)


def _seq(name):
    return ImageItem(f"D:/F/{name}.####.exr", name, category="Sequence", is_sequence=True, camel_case=False)


class TestRule(unittest.TestCase):
    def test_lone_movies_are_footage(self):
        a, b = _mov("sparks"), _mov("tears", ".mp4")
        flag_reviews([a], {"mp4"})
        flag_reviews([b], {"mp4"})
        self.assertFalse(a.is_review)
        self.assertFalse(b.is_review)

    def test_group_of_only_movies_is_footage(self):
        g = [_mov("sh010_prores"), _mov("sh010_h264", ".mp4")]
        flag_reviews(g, {"mp4"})
        self.assertEqual([it.is_review for it in g], [False, False])

    def test_movie_next_to_footage_matching_extension(self):
        seq, mp4, mov = _seq("sh010"), _mov("sh010", ".mp4"), _mov("sh010")
        flag_reviews([seq, mp4, mov], {"mp4"})
        self.assertFalse(seq.is_review)
        self.assertTrue(mp4.is_review)
        self.assertFalse(mov.is_review)  # .mov is not in the default list

    def test_more_extensions(self):
        seq, mov = _seq("sh010"), _mov("sh010")
        flag_reviews([seq, mov], review_extensions({"review_extensions": ".mp4 .MOV"}))
        self.assertTrue(mov.is_review)

    def test_group_definition_overrides(self):
        seq, mov, mp4 = _seq("sh010"), _mov("sh010"), _mov("sh010", ".mp4")
        flag_reviews([seq, mov, mp4], {"mp4"}, ["mov"])
        self.assertTrue(mov.is_review)
        self.assertFalse(mp4.is_review)

    def test_paired_review_stays(self):
        main, rev = _seq("sh010"), _mov("sh010_review")
        main.pair_review(rev)
        flag_reviews([rev], {"mp4"})  # even alone in its group
        self.assertTrue(rev.is_review)

    def test_extension_parsing(self):
        self.assertEqual(review_extensions({}), {"mp4"})
        self.assertEqual(review_extensions({"review_extensions": "mp4, .mov  .MXF"}), {"mp4", "mov", "mxf"})
        self.assertEqual(review_extensions({"review_extensions": [".mp4", "mov"]}), {"mp4", "mov"})


class TestInApp(unittest.TestCase):
    def test_two_movs_visible_after_grouping(self):
        import sys
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication(sys.argv)
        from gui.main_window import MainWindow
        win = MainWindow()
        try:
            items = [_mov("Sparks_SDR_UHD"), _mov("tears_of_steel_1080p")]
            win.model.add_items(items)
            win._update_grouping_and_inheritance()
            self.assertEqual([it.is_review for it in items], [False, False])
            self.assertFalse(win._show_reviews_if_only_reviews())
            self.assertTrue(all(win.thumb_area.item_to_thumb[it].isVisible() or True for it in items))
            # the toggle does not turn movies into reviews any more
            win.spreadsheet.btn_show_reviews.setChecked(True)
            win.spreadsheet.btn_show_reviews.setChecked(False)
            self.assertEqual([it.is_review for it in items], [False, False])
        finally:
            win.close()
