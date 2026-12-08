"""A movie already in its preset's review format (an mp4) is its own review: no review file,
no conversion, and the player plays the file itself."""
import os
import shutil
import tempfile
import unittest

from logic.items import ImageItem
from logic.paths import is_self_review, find_existing_review


class TestSelfReview(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="selfrev_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def touch(self, name):
        p = os.path.join(self.tmp, name)
        with open(p, "wb") as f:
            f.write(b"x")
        return p

    def test_rule(self):
        mp4 = ImageItem("c:/x/sh010.mp4")
        self.assertTrue(is_self_review(mp4))
        mp4.preset_data = {"Review Format": ".mov"}
        self.assertFalse(is_self_review(mp4))
        self.assertFalse(is_self_review(ImageItem("c:/x/sh010.mov")))      # mov -> mp4 review is wanted
        self.assertFalse(is_self_review(ImageItem("c:/x/sh010.1001.exr")))
        mov = ImageItem("c:/x/a.MOV")
        mov.preset_data = {"Review Format": "mov"}                         # no dot, other case
        self.assertTrue(is_self_review(mov))

    def test_existing_review_is_never_the_file_itself(self):
        p = self.touch("sh010.mp4")
        self.assertIsNone(find_existing_review(p, False, self.tmp, {}))
        exr = self.touch("sh020.exr")
        rev = self.touch("sh020.mp4")
        self.assertEqual(os.path.normcase(find_existing_review(exr, False, self.tmp, {})),
                         os.path.normcase(rev.replace("\\", "/")))

    def test_scan(self):
        from core import Session
        from logic import settings
        self.touch("sh010_v001.mp4")
        self.touch("sh020_v001.mov")
        cfg = settings.defaults()
        cfg["extensions"] = {"stills": "", "sequences": "", "videos": ".mp4 .mov", "other": ""}
        cfg["presets"] = {"videos": [{"Name": "Movies", "Filter By": "Extension", "Filter": "*",
                                      "Convert Review": True, "Convert Review Command": "x",
                                      "Review Format": ".mp4"}]}
        cfg["pair_existing_media"] = False
        items = {os.path.basename(i.file_path): i for i in
                 Session(config=settings.with_aliases(cfg), install={}).scan(self.tmp, metadata=False)}
        mp4, mov = items["sh010_v001.mp4"], items["sh020_v001.mov"]
        self.assertEqual((mp4.review_status, mp4.review_file_path), ("do not convert", ""))
        self.assertEqual(mp4.group_key, mov.group_key)
        # same group (movies only): the mov uses the group's mp4 as its review
        self.assertEqual(mov.review_file_path.replace("\\", "/"), mp4.file_path.replace("\\", "/"))
        self.assertEqual(mov.review_status, "done")


class TestPlayback(unittest.TestCase):
    def test_plays_itself(self):
        import sys
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication(sys.argv)
        from gui.main_window import MainWindow
        tmp = os.path.realpath(tempfile.mkdtemp(prefix="selfrev_play_"))
        win = MainWindow()
        try:
            p = os.path.join(tmp, "sh010.mp4")
            open(p, "wb").write(b"x")
            it = ImageItem(p)
            it.group_key = "g"
            win.model.items = [it]
            self.assertEqual(win.thumb_area.find_media_path(it), p)
            self.assertEqual(getattr(it, "review_file_path", "") or "", "")   # nothing stored
        finally:
            win.close()
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()


class TestMovieAlone(unittest.TestCase):
    def test_lone_mov_keeps_waiting(self):
        from logic.grouping_engine import pair_group_reviews
        mov = ImageItem("c:/x/sh030.mov", category="Video")
        mov.review_status, mov.review_file_path = "waiting", "c:/x/sh030.mov"
        pair_group_reviews([mov], {})
        self.assertEqual((mov.review_status, mov.review_file_path), ("waiting", ""))
