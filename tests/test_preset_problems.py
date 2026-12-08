"""A category preset with Convert Review on and an empty Review Cmd can't work: it is
reported by the schema check, and the Preferences dialog warns on Apply / Save."""
import os
import sys
import unittest
from unittest import mock

from logic import schema, settings


def preset(**kw):
    p = {"Name": "mp4", "Filter By": "Extension", "Filter": "mp4", "Convert Review": True,
         "Convert Review Command": ""}
    p.update(kw)
    return p


class TestPresetProblems(unittest.TestCase):
    def test_rule(self):
        self.assertEqual(len(schema.preset_problems({"videos": [preset()]})), 1)
        self.assertIn("'mp4' (Videos)", schema.preset_problems({"videos": [preset()]})[0])
        self.assertEqual(schema.preset_problems({"videos": [preset(**{"Convert Review": False})]}), [])
        self.assertEqual(schema.preset_problems({"videos": [preset(**{"Convert Review Command": "x"})]}), [])
        self.assertEqual(schema.preset_problems({"videos": [preset(**{"Convert Review Command": "  "})]}).__len__(), 1)
        self.assertEqual(schema.preset_problems({"videos": [preset(Enabled=False)]}), [])   # an off preset
        self.assertIn("presets", dict(schema.validate({"presets": {"videos": [preset()]}})))

    def test_defaults_are_valid(self):
        self.assertEqual(schema.preset_problems(settings.defaults()["presets"]), [])


class TestDialogWarns(unittest.TestCase):
    def test_apply_and_save(self):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication(sys.argv)
        import gui.prefs_dialog as pd
        cfg = settings.defaults()
        cfg["presets"] = dict(cfg["presets"], videos=[preset()])
        dlg = pd.PreferencesDialog(cfg, {})
        shown = []
        with mock.patch.object(pd, "show_preset_problems", lambda parent, problems, config=None: shown.append(problems)):
            dlg._on_apply()
            self.assertEqual(len(shown), 1)
            dlg.accept()
            self.assertEqual(len(shown), 2)

    def test_window_warns_on_load(self):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication(sys.argv)
        from gui.main_window import MainWindow
        import gui.prefs_dialog as pd
        win = MainWindow()
        try:
            win.config["presets"] = {"videos": [preset()]}
            shown = []
            with mock.patch.object(pd, "show_preset_problems", lambda parent, problems, config=None: shown.append(problems)):
                self.assertEqual(len(win._warn_preset_problems()), 1)
            self.assertEqual(len(shown), 1)
        finally:
            win.close()


if __name__ == "__main__":
    unittest.main()
