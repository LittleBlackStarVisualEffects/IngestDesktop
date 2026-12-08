"""Preferences: Basic / Advanced / All, search and 'changed only' (gui/prefs_filter.py)."""
import sys
import unittest

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from gui.prefs_dialog import PreferencesDialog  # noqa: E402
from logic import settings  # noqa: E402


def _tab(dlg, name):
    for i in range(dlg.tabs.count()):
        if dlg.tabs.tabText(i) == name:
            return i
    raise KeyError(name)


def _row_visible(dlg, widget):
    for r in dlg.prefs_filter.rows:
        if any(getattr(dlg, p.widget, None) is widget for p in r.prefs):
            return r.form.isRowVisible(r.row)
    raise KeyError(widget)


class TestPrefsFilter(unittest.TestCase):
    def setUp(self):
        cfg = settings.defaults()
        cfg["version_collision"] = "fail"        # changed from default
        self.dlg = PreferencesDialog(cfg, {})
        self.f = self.dlg.prefs_filter

    def test_levels(self):
        self.f.combo_level.setCurrentText("Basic")
        tabs = self.dlg.tabs
        self.assertTrue(tabs.isTabVisible(_tab(self.dlg, "General")))
        self.assertFalse(tabs.isTabVisible(_tab(self.dlg, "CSV")))        # studio only
        self.assertFalse(tabs.isTabVisible(_tab(self.dlg, "Grouping")))
        self.assertFalse(_row_visible(self.dlg, self.dlg.timezone_offset_a))  # advanced
        self.assertTrue(_row_visible(self.dlg, self.dlg.default_scan_folder))  # basic
        self.f.combo_level.setCurrentText("All")
        self.assertTrue(tabs.isTabVisible(_tab(self.dlg, "CSV")))
        self.assertTrue(_row_visible(self.dlg, self.dlg.timezone_offset_a))

    def test_search(self):
        self.f.search.setText("ffmpeg")
        self.assertTrue(self.dlg.tabs.isTabVisible(_tab(self.dlg, "Conversions")))
        self.assertTrue(_row_visible(self.dlg, self.dlg.ffmpeg_path))
        self.assertFalse(self.dlg.tabs.isTabVisible(_tab(self.dlg, "Clipboard")))
        self.f.search.setText("")
        self.assertTrue(self.dlg.tabs.isTabVisible(_tab(self.dlg, "Clipboard")))

    def test_changed_only_and_marker(self):
        self.f.chk_changed.setChecked(True)
        self.assertTrue(_row_visible(self.dlg, self.dlg.ver_collision_fail))
        self.assertFalse(_row_visible(self.dlg, self.dlg.default_scan_folder))
        labels = [r.label for r in self.f.rows if r.label is not None and r.label.property("changed")]
        self.assertTrue(any("Version Collision" in lbl.text() for lbl in labels))

    def test_level_is_remembered(self):
        self.f.combo_level.setCurrentText("Advanced")
        self.assertEqual(self.dlg.config["prefs_view_level"], "Advanced")


if __name__ == "__main__":
    unittest.main()
