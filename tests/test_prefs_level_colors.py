"""Preferences: Advanced settings' labels are marked (blue); changed ones stay orange."""
import sys
import unittest

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)


class TestLevelColours(unittest.TestCase):
    def setUp(self):
        from gui.prefs_dialog import PreferencesDialog
        self.dlg = PreferencesDialog({"default_fps": 30.0}, {})
        self.rows = {p.key: r for r in self.dlg.prefs_filter.rows for p in r.prefs}

    def test_advanced_label_marked(self):
        lbl = self.rows["timezone_offset_a"].label
        self.assertEqual(lbl.property("level"), "advanced")
        self.assertNotEqual(self.rows["age_source"].label.property("level"), "advanced")  # basic

    def test_changed_still_marked(self):
        lbl = self.rows["default_fps"].label
        self.assertEqual(lbl.property("level"), "advanced")
        self.assertTrue(lbl.property("changed"))

    def test_qss_order_changed_wins(self):
        import os
        qss = open(os.path.join(os.path.dirname(__file__), "..", "gui", "style.qss"), encoding="utf-8").read()
        self.assertLess(qss.index('QLabel[level="advanced"]'), qss.index('QLabel[changed="true"]'))
