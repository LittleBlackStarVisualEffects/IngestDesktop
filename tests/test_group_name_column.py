"""Spreadsheet: with Show Grouped on, the Group By column shows the Group Name (the
group definition each item matched)."""
import sys
import unittest

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from logic.image_model import ImageTableModel, GROUP_NAME_HEADER  # noqa: E402
from logic.items import ImageItem  # noqa: E402
from logic.grouping_engine import apply_grouping  # noqa: E402


class TestGroupNameColumn(unittest.TestCase):
    def setUp(self):
        self.m = ImageTableModel()
        a, b = ImageItem("c:/x/sh010_v001.exr", label="sh010"), ImageItem("c:/x/sh020_v001.exr", label="sh020")
        a.metadata["folder_name"], b.metadata["folder_name"] = "sh010", "sh020"
        self.m.items = [a, b]
        cfg = {"group_by": "{folder_name}", "pair_existing_media": False,
               "group_definitions": [{"name": "Plates", "enabled": True, "task_names": "", "task_types": ""}]}
        apply_grouping(self.m.items, cfg, self.m)

    def test_grouped(self):
        self.m.show_grouped = True
        self.assertEqual(self.m.headerData(6, Qt.Horizontal), GROUP_NAME_HEADER)
        self.assertEqual(self.m.data(self.m.index(0, 6)), "Plates")
        tip = self.m.data(self.m.index(0, 6), Qt.ToolTipRole)
        self.assertIn("Group By: sh010", tip)

    def test_not_grouped(self):
        self.m.show_grouped = False
        self.assertEqual(self.m.headerData(6, Qt.Horizontal), "Group By")
        self.assertEqual(self.m.data(self.m.index(0, 6)), "sh010")

    def test_no_definition(self):
        for it in self.m.items:
            it.group_name = ""
        self.m.show_grouped = True
        self.assertEqual(self.m.data(self.m.index(0, 6)), "-")


if __name__ == "__main__":
    unittest.main()
