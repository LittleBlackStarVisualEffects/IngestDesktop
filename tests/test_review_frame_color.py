"""Show Frames: review movies get a magenta frame (as in the File panel)."""
import sys
import unittest

from PySide6.QtGui import QImage, QPainter, QColor
from PySide6.QtWidgets import QApplication, QGraphicsScene, QStyleOptionGraphicsItem

app = QApplication.instance() or QApplication(sys.argv)

from gui.canvas.thumbnail_item import ThumbnailItem, REVIEW_FRAME_COLOR  # noqa: E402
from logic.items import ImageItem  # noqa: E402


def _frame_colors(item):
    scene = QGraphicsScene()
    scene.show_frames = True
    scene.addItem(item)
    img = QImage(400, 400, QImage.Format_ARGB32)
    img.fill(QColor("black"))
    p = QPainter(img)
    p.translate(100, 100)
    item.paint(p, QStyleOptionGraphicsItem(), None)
    p.end()
    return {img.pixelColor(x, y).name() for x in range(400) for y in range(0, 400, 3)}


class TestReviewFrame(unittest.TestCase):
    def test_magenta_for_review(self):
        main = ImageItem("D:/F/a.1001.exr", "a", camel_case=False)
        rev = ImageItem("D:/F/a.mp4", "a", category="Video", camel_case=False)
        main.pair_review(rev)
        self.assertIn(REVIEW_FRAME_COLOR, _frame_colors(ThumbnailItem(rev)))
        self.assertNotIn(REVIEW_FRAME_COLOR, _frame_colors(ThumbnailItem(main)))


if __name__ == "__main__":
    unittest.main()
