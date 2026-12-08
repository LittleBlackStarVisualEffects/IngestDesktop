"""Info toggle: thumbnail (cyan) / review (magenta) state dots left on the item."""
import sys
import unittest

from PySide6.QtGui import QImage, QPainter, QColor, QPixmap
from PySide6.QtWidgets import QApplication, QGraphicsScene, QStyleOptionGraphicsItem

app = QApplication.instance() or QApplication(sys.argv)

from gui.canvas.thumbnail_item import ThumbnailItem, STATE_THUMB_COLOR  # noqa: E402
from logic import conversion_log  # noqa: E402
from logic.items import ImageItem  # noqa: E402


def _item(review="waiting"):
    it = ImageItem("D:/F/a.1001.exr", "a", camel_case=False)
    it.review_status = review
    return it


class TestStates(unittest.TestCase):
    def test_thumbnail(self):
        it = _item()
        t = ThumbnailItem(it)
        self.assertEqual(t.thumbnail_state(), "pending")
        it.thumbnail = QPixmap(16, 9)
        self.assertEqual(t.thumbnail_state(), "ready")
        conversion_log.record(it, "thumbnail", False, reason="x")
        self.assertEqual(t.thumbnail_state(), "failed")

    def test_review(self):
        self.assertEqual(ThumbnailItem(_item("waiting")).review_state(), "pending")
        self.assertEqual(ThumbnailItem(_item("submitted")).review_state(), "pending")
        self.assertEqual(ThumbnailItem(_item("done")).review_state(), "ready")
        self.assertEqual(ThumbnailItem(_item("failed")).review_state(), "failed")
        self.assertIsNone(ThumbnailItem(_item("do not convert")).review_state())
        main, rev = _item("done"), ImageItem("D:/F/a.mp4", "a", category="Video", camel_case=False)
        main.pair_review(rev)
        self.assertIsNone(ThumbnailItem(rev).review_state())  # a review movie has none of its own

    def test_drawn_only_with_info(self):
        def colors(info):
            scene = QGraphicsScene()
            scene.show_info = info
            t = ThumbnailItem(_item())
            t.data.thumbnail = QPixmap(160, 90)
            t.data.thumbnail.fill(QColor("black"))
            scene.addItem(t)
            img = QImage(500, 400, QImage.Format_ARGB32)
            img.fill(QColor("black"))
            p = QPainter(img)
            p.translate(50, 50)
            t.paint(p, QStyleOptionGraphicsItem(), None)
            p.end()
            return {img.pixelColor(x, y).name() for x in range(0, 500) for y in range(0, 400, 2)}
        self.assertIn(STATE_THUMB_COLOR, colors(True))
        self.assertNotIn(STATE_THUMB_COLOR, colors(False))


if __name__ == "__main__":
    unittest.main()
