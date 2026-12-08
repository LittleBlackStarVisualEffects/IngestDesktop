"""Paired reviews are placed right below their main item, also when the main item has no
size metadata (0x0 EXR sequence) - its thumbnail decides the height, even when it arrives later."""
import sys
import unittest

from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from logic.items import ImageItem  # noqa: E402
from gui.canvas.layout import FOLLOW_GAP  # noqa: E402

VALS = {"cols": 5, "gap_h": 50, "gap_v": 50, "sort_by": "File Name", "reverse": False,
        "paired_follow": True, "thumb_size": 150}


class TestFollowPlacement(unittest.TestCase):
    def setUp(self):
        from gui.main_window import MainWindow
        self.win = MainWindow()
        self.ta = self.win.thumb_area
        self.main = ImageItem("D:/F/x.1001.exr", "x", camel_case=False)
        self.main.metadata.update({"width": 0, "height": 0})      # no size known
        self.rev = ImageItem("D:/F/x_review.mp4", "x", category="Video", camel_case=False)
        self.rev.metadata.update({"width": 1920, "height": 1080})
        self.main.pair_review(self.rev)
        self.win.model.add_items([self.main, self.rev])
        app.processEvents()
        self.tm, self.tr = self.ta.item_to_thumb[self.main], self.ta.item_to_thumb[self.rev]

    def tearDown(self):
        self.win.close()

    def _gap(self):
        return self.tr.pos().y() - (self.tm.pos().y() + self.tm.boundingRect().height())

    def test_thumbnail_decides_height(self):
        self.main.thumbnail = QPixmap(160, 90)  # 16:9 thumbnail, metadata 0x0
        self.ta._apply_arrangement([self.tm, self.tr], "grid", dict(VALS), anchor=(0, 0))
        self.assertAlmostEqual(self._gap(), FOLLOW_GAP, delta=1)

    def test_follows_when_thumbnail_arrives_later(self):
        self.main.thumbnail = None  # square until the thumbnail is known
        self.ta._apply_arrangement([self.tm, self.tr], "grid", dict(VALS), anchor=(0, 0))
        self.assertAlmostEqual(self._gap(), FOLLOW_GAP, delta=1)
        self.main.thumbnail = QPixmap(160, 90)   # now shorter
        self.ta._refollow_reviews(self.tm)
        self.assertAlmostEqual(self._gap(), FOLLOW_GAP, delta=1)


if __name__ == "__main__":
    unittest.main()
