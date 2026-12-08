"""Spreadsheet Enable column: a click both disables and enables (PySide6 passes an int)."""
import sys
import unittest

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from logic.image_model import ImageTableModel  # noqa: E402
from logic.items import ImageItem  # noqa: E402


class TestEnableCheckbox(unittest.TestCase):
    def test_toggle_both_ways(self):
        m = ImageTableModel()
        it = ImageItem("D:/F/a.exr", "a", camel_case=False)
        m.add_items([it])
        idx = m.index(0, 0)
        m.setData(idx, 0, Qt.CheckStateRole)              # as the view sends it: ints
        self.assertFalse(it.is_tagged)
        m.setData(idx, 2, Qt.CheckStateRole)
        self.assertTrue(it.is_tagged)
        m.setData(idx, Qt.Unchecked, Qt.CheckStateRole)   # the enum works too
        self.assertFalse(it.is_tagged)
        m.setData(idx, Qt.Checked, Qt.CheckStateRole)
        self.assertTrue(it.is_tagged)


if __name__ == "__main__":
    unittest.main()
