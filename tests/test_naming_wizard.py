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
