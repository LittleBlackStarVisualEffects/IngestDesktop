"""Preferences > AYON: Do not publish rows with error (on) / with warning (off)."""
import sys
import unittest

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from gui.main_window import MainWindow  # noqa: E402
from logic.items import ImageItem  # noqa: E402
from logic import settings  # noqa: E402


class TestPublishSkipChecks(unittest.TestCase):
    def setUp(self):
        self.win = MainWindow()
        self.ok, self.err, self.warn = (ImageItem(f"c:/x/{n}_v001.exr", label=n) for n in ("ok", "err", "warn"))
        self.err.check_errors = ["err: bad"]
        self.warn.check_warnings = ["warn: meh"]
        self.items = [self.ok, self.err, self.warn]
        self.win.model.items = list(self.items)
        self.win.refresh_checks = lambda *a, **k: (0, 0)
        # items without AYON paths would all be "duplicates" of each other: test the checks only
        for name in ("chk_check_duplicates", "chk_check_versions"):
            if getattr(self.win, name, None) is not None:
                getattr(self.win, name).setChecked(False)
        self.win.config["group_do_not_export_missing_repres"] = False
        # keep the item flags set above (the grouping pass would run the presets' checks)
        import logic.checks as ck
        self._apply = ck.apply
        ck.apply = lambda items, f: (0, 0)

    def tearDown(self):
        import logic.checks as ck
        ck.apply = self._apply
        self.win.close()

    def valid(self, **cfg):
        self.win.config.update(cfg)
        return self.win._validate_tagged_items(list(self.items))[0]

    def test_defaults(self):
        d = settings.defaults()
        self.assertTrue(d["publish_skip_check_errors"])
        self.assertFalse(d["publish_skip_check_warnings"])
        self.assertEqual(self.valid(), [self.ok, self.warn])

    def test_switches(self):
        self.assertEqual(self.valid(publish_skip_check_errors=False), [self.ok, self.err, self.warn])
        self.assertEqual(self.valid(publish_skip_check_errors=True, publish_skip_check_warnings=True), [self.ok])

    def test_dialog(self):
        from gui.prefs_dialog import PreferencesDialog
        dlg = PreferencesDialog(settings.defaults(), {})
        self.assertTrue(dlg.publish_skip_check_errors.isChecked())
        self.assertFalse(dlg.publish_skip_check_warnings.isChecked())
        dlg.publish_skip_check_warnings.setChecked(True)
        self.assertTrue(dlg.get_settings()[0]["publish_skip_check_warnings"])


if __name__ == "__main__":
    unittest.main()
