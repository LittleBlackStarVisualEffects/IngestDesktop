"""An AYON folder thumbnail never replaces the item's own thumbnail and is never
written next to the footage."""
import os
import shutil
import sys
import tempfile
import unittest

from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QImage, QPixmap, QColor
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from gui.main_window import MainWindow  # noqa: E402
from logic.items import ImageItem  # noqa: E402


def _jpg_bytes(color):
    img = QImage(8, 8, QImage.Format_RGB32)
    img.fill(QColor(color))
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "JPG")
    return bytes(ba)


class TestAyonThumb(unittest.TestCase):
    def setUp(self):
        self.src = os.path.realpath(tempfile.mkdtemp())
        self.cache = os.path.realpath(tempfile.mkdtemp())
        self.win = MainWindow()
        self.win.secrets["ayon_thumbnails_cache"] = self.cache
        self.win.model.source_folder = self.src
        self.item = ImageItem(os.path.join(self.src, "sh010.mp4"), "sh010", category="Video", camel_case=False)
        own = QPixmap(8, 8)
        own.fill(QColor("red"))
        self.item.thumbnail = self.own = own
        self.item.ayon_path = "/shots/sq010/sh010/comp"
        self.win.model.add_items([self.item])
        self.win.ayon_panel.get_path_to_id_map = lambda: {"/shots/sq010/sh010": "F1"}

    def tearDown(self):
        self.win.close()
        shutil.rmtree(self.src, ignore_errors=True)
        shutil.rmtree(self.cache, ignore_errors=True)

    def test_download_keeps_own_thumbnail(self):
        self.win._on_ayon_thumbnail_downloaded("F1", _jpg_bytes("blue"))
        self.assertIs(self.item.thumbnail, self.own)
        self.assertFalse(os.path.exists(os.path.join(self.src, "_thumbs")))  # nothing next to the footage
        stored = self.win._get_ayon_thumb_path(self.item)
        self.assertTrue(os.path.normcase(os.path.abspath(stored)).startswith(os.path.normcase(self.cache)))
        self.assertTrue(os.path.isfile(stored))

    def test_spreadsheet_shows_own_thumbnail(self):
        from PySide6.QtCore import Qt
        self.item.ayon_thumbnail = QPixmap(4, 4)
        self.win.model.show_thumbs = True
        idx = self.win.model.index(self.win.model.items.index(self.item), 1)
        self.assertIs(self.win.model.data(idx, Qt.DecorationRole), self.own)


if __name__ == "__main__":
    unittest.main()
