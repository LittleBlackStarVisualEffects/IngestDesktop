"""After an AYON assignment, Version Check and Duplicate Check run quietly:
a window only when there is a problem."""
import sys
import unittest

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from gui.main_window import MainWindow  # noqa: E402
from logic.items import ImageItem  # noqa: E402


class TestChecksAfterAssign(unittest.TestCase):
    def setUp(self):
        self.win = MainWindow()
        self.popups = []
        self.win._problem_popup = lambda title, text: self.popups.append((title, text))
        self.win.config["duplicate_identity"] = "{ayon_path}{label}"
        self.a = ImageItem("D:/f/a/sh010_plate_v001.exr", "sh010_plate", category="Image")
        self.b = ImageItem("D:/f/b/sh010_plate_v001.exr", "sh010_plate", category="Image")
        self.c = ImageItem("D:/f/c/sh020_plate_v001.exr", "sh020_plate", category="Image")
        self.win.model.add_items([self.a, self.b, self.c])
        for it in (self.a, self.b, self.c):
            it.is_tagged = True

    def tearDown(self):
        self.win.close()

    def test_no_duplicates_no_window(self):
        self.a.ayon_path = "/shots/sh010/comp"
        self.c.ayon_path = "/shots/sh020/comp"
        self.win.perform_duplicate_check(quiet=True)
        self.assertEqual(self.popups, [])
        self.assertFalse(self.a.is_duplicate)

    def test_duplicates_window(self):
        self.a.ayon_path = self.b.ayon_path = "/shots/sh010/comp"
        self.win.perform_duplicate_check(quiet=True)
        self.assertEqual([t for t, _ in self.popups], ["Duplicate Check"])
        self.assertTrue(self.a.is_duplicate and self.b.is_duplicate)

    def test_version_window_only_on_clash(self):
        self.a.ayon_path = "/shots/sh010/comp"
        self.a.version = 3
        self.a.product_type = "plate"
        win = self.win
        name = win.model.product_name(self.a)
        win._on_versions_fetched({f"f1|{name}|plate": 1}, [(self.a, "f1", name)], quiet=True)
        self.assertEqual(self.popups, [])
        win._on_versions_fetched({f"f1|{name}|plate": 5}, [(self.a, "f1", name)], quiet=True)
        self.assertEqual([t for t, _ in self.popups], ["Version Check"])
        self.assertIn("AYON already has v5", self.popups[0][1])

    def test_switches_respected(self):
        calls = []
        self.win.perform_duplicate_check = lambda quiet=False: calls.append(("dup", quiet))
        self.win.perform_version_collision_check = lambda fix=False, quiet=False: calls.append(("ver", quiet))
        self.win.run_checks_after_assign()
        self.assertEqual(calls, [("dup", True), ("ver", True)])
        calls.clear()
        self.win.chk_check_duplicates.setChecked(False)
        self.win.chk_check_versions.setChecked(False)
        self.win.run_checks_after_assign()
        self.assertEqual(calls, [])

    def test_assign_by_hand_runs_checks(self):
        calls = []
        self.win.run_checks_after_assign = lambda: calls.append(1)
        self.win.spreadsheet.table.selectRow(0)
        self.win._on_ayon_task_selected("/shots/sh010", "comp", "Compositing")
        self.assertEqual(calls, [1])



class TestGroupNameAfterAssign(unittest.TestCase):
    def test_group_definition_with_task_name(self):
        win = MainWindow()
        try:
            win.config["group_definitions"] = [{"name": "CGrenderGroup", "enabled": True,
                                                "task_types": "", "task_names": "lgt"}]
            it = ImageItem("D:/f/DB_066C_0030_lgt_explosion_v48.1100.exr", "DB_066C_0030_lgt_explosion",
                           category="Sequence")
            win.model.add_items([it])
            win.chk_check_duplicates.setChecked(False)
            win.chk_check_versions.setChecked(False)
            win.spreadsheet.table.selectRow(0)
            win._on_ayon_task_selected("/shots/cgingest/DB_066C_0030", "lgt", "Lighting")
            self.assertEqual(it.group_name, "CGrenderGroup")
        finally:
            win.close()


if __name__ == "__main__":
    unittest.main()
