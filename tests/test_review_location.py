"""Preset Review Location: kept by the preferences, and used when looking for reviews."""
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace

from logic.grouping_engine import pair_group_reviews


def _item(path, preset):
    return SimpleNamespace(file_path=path, is_sequence=False, category="Still", metadata={},
                           preset_data=preset, review_file_path="", review_status="", label="a",
                           group_key="g", representation="jpg", pair_main=None)


class TestReviewLocation(unittest.TestCase):
    def test_grouping_finds_review_where_the_preset_puts_it(self):
        src = tempfile.mkdtemp(prefix="revloc_")
        shot = os.path.join(src, "sh010")
        os.makedirs(os.path.join(src, "_reviews"))
        os.makedirs(shot)
        img = os.path.join(shot, "a.jpg").replace("\\", "/")
        open(img, "wb").close()
        rev = os.path.join(src, "_reviews", "a_review.mp4")
        with open(rev, "wb") as f:
            f.write(b"x")
        preset = {"Convert Review": True, "Review Location": "Relative to Source Folder",
                  "Review Path": "_reviews", "Review Suffix": "_review", "Review Format": ".mp4"}
        it = _item(img, preset)
        pair_group_reviews([it], {}, src)
        self.assertEqual(it.review_status, "done")          # was "waiting": looked in sh010/_reviews
        self.assertEqual(os.path.normcase(os.path.abspath(it.review_file_path)), os.path.normcase(rev))
        # Same as File: next to the file, not in a sub-folder
        rev2 = os.path.join(shot, "a_review.mp4")
        with open(rev2, "wb") as f:
            f.write(b"x")
        it2 = _item(img, dict(preset, **{"Review Location": "Same as File"}))
        pair_group_reviews([it2], {}, src)
        self.assertEqual(it2.review_status, "done")
        self.assertEqual(os.path.normcase(os.path.abspath(it2.review_file_path)), os.path.normcase(rev2))


try:
    from PySide6.QtWidgets import QApplication
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 needed")
class TestPresetWidgetRoundTrip(unittest.TestCase):
    def test_round_trip(self):
        QApplication.instance() or QApplication(sys.argv)
        from gui.preset_widget import PresetWidget
        for loc, path in (("Same as File", "_rev"), ("Relative to Source Folder", "_reviews"),
                          ("Custom", "Z:/reviews")):
            w = PresetWidget("stills", {"Name": "P", "Filter": "jpg", "Review Location": loc, "Review Path": path})
            data = w.get_data()
            self.assertEqual(data["Review Location"], loc)
            self.assertEqual(data["Review Path"], path)
            w.deleteLater()


if __name__ == "__main__":
    unittest.main()
