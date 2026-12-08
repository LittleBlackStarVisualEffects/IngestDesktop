"""Naming wizard dialog: ticks -> preview -> Auto-Assign fields of Preferences."""
import sys
import unittest

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from gui.prefs_dialog import PreferencesDialog  # noqa: E402
from gui.naming_wizard import NamingWizard  # noqa: E402
from logic import settings  # noqa: E402


class TestNamingWizard(unittest.TestCase):
    def test_ticks_fill_preferences(self):
        dlg = PreferencesDialog(settings.defaults(), {})
        wiz = NamingWizard(dlg, ["sq010_sh020_comp_v003.1001.exr", "sq020_sh110_light_v012.mov"])
        for role, idx in (("folder", 0), ("folder", 1), ("task", 2), ("version", 3)):
            wiz.checks[(role, idx)].setChecked(True)
        self.assertEqual(wiz.table.rowCount(), 2)
        self.assertEqual(wiz.table.item(0, 1).text(), "sq010_sh020")
        self.assertEqual(wiz.table.item(1, 2).text(), "light")
        wiz._apply()
        self.assertEqual(dlg.folder_regex.text(), wiz.result_config["folder_regex"])
        self.assertEqual(dlg.episode_regex.text(), "")          # cleared: not ticked
        self.assertEqual(dlg.folder_parse.currentText(), "File Name Only")
        self.assertFalse(dlg.fixed_task_name_enabled.isChecked())
        new_config, _secrets = dlg.get_settings()
        self.assertEqual(new_config["task_regex"], wiz.result_config["task_regex"])

    def test_parts_must_touch(self):
        dlg = PreferencesDialog(settings.defaults(), {})
        wiz = NamingWizard(dlg, ["a_b_c.exr"])
        wiz.checks[("folder", 0)].setChecked(True)
        wiz.checks[("folder", 2)].setChecked(True)
        self.assertFalse(wiz.btn_apply.isEnabled())
        self.assertIn("next to each other", wiz.lbl_status.text())


if __name__ == "__main__":
    unittest.main()


class TestNamingWizardFolders(unittest.TestCase):
    def test_folder_columns_and_rules_view(self):
        dlg = PreferencesDialog(settings.defaults(), {})
        root = "D:/show/shots"
        files = [f"{root}/sq010/sh020/sq010_sh020_comp_v003.1001.exr", f"{root}/sq020/sh110/sq020_sh110_light_v012.mov"]
        wiz = NamingWizard(dlg, files, scan_folder=root)
        self.assertEqual(wiz.combo_example.itemText(0), "sq010/sh020/sq010_sh020_comp_v003.1001.exr")
        self.assertIn("Folder +2", wiz.columns)
        self.assertTrue(wiz.checks[("folder", "Folder +2")].isEnabled())
        self.assertFalse(wiz.checks[("folder", "Folder +3")].isEnabled())   # no 3rd folder
        wiz.checks[("folder", "Folder +2")].setChecked(True)
        wiz.checks[("task", 2)].setChecked(True)
        self.assertEqual(wiz.table.item(1, 1).text(), "sh110")
        self.assertEqual(wiz.table.item(1, 0).text(), "sq020/sh110/sq020_sh110_light_v012.mov")
        # Rules view
        self.assertTrue(wiz.table.isVisibleTo(wiz) and not wiz.rules_table.isVisibleTo(wiz))
        wiz.btn_rules.click()
        self.assertTrue(wiz.rules_table.isVisibleTo(wiz) and not wiz.table.isVisibleTo(wiz))
        from logic.naming import ROLES
        r = ROLES.index("folder")
        self.assertEqual(wiz.rules_table.item(r, 0).text(), "Folder +2")
        wiz._apply()
        self.assertEqual(dlg.folder_parse.currentText(), "Folder +2")

    def test_mixed_folder_and_part_blocks_apply(self):
        dlg = PreferencesDialog(settings.defaults(), {})
        wiz = NamingWizard(dlg, ["D:/r/sq010/a_b.exr"], scan_folder="D:/r")
        wiz.checks[("folder", 0)].setChecked(True)
        wiz.checks[("folder", "Folder -1")].setChecked(True)
        self.assertFalse(wiz.btn_apply.isEnabled())
        self.assertIn("not both", wiz.lbl_status.text())
