"""The canvas click circle is grey (no colour)."""
import sys
import unittest

from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)


class TestClickMarker(unittest.TestCase):
    def test_grey(self):
        from gui.thumbnail_area import ThumbnailArea
        area = ThumbnailArea()
        area._show_placement_marker(QPointF(10, 10))
        markers = [it for it in area.scene.items() if getattr(it, "_is_placement_marker", False)]
        self.assertEqual(len(markers), 1)
        for c in (markers[0].pen().color(), markers[0].brush().color()):
            self.assertEqual(c.red(), c.green())
            self.assertEqual(c.green(), c.blue())
