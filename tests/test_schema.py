"""logic/schema.py is the one description of the preferences: it matches the dialog,
the defaults, the install keys and the tooltips."""
import os
import re
import unittest

from logic import schema, settings

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class TestSchema(unittest.TestCase):
    def test_defaults_come_from_schema(self):
        self.assertEqual(settings.PREFERENCES, schema.preferences_by_section())
        for key, value in settings.defaults().items():
            if key in settings.SESSION or key in settings.RUNTIME_KEYS:
                continue
            self.assertEqual(value, schema.get(key).default, key)

    def test_install_keys_are_described(self):
        self.assertEqual(set(settings.INSTALL_KEYS), set(schema.keys(section="Install")))

    def test_every_dialog_key_is_in_schema(self):
        src = _read("gui/prefs_dialog.py")
        # the dicts the dialog returns: get_settings() and get_secrets()
        body = src[src.index("    def get_settings"):]
        dialog_keys = set(re.findall(r'^\s+"([a-z_0-9]+)":\s', body, re.M))
        known = {p.key for p in schema.SCHEMA}
        self.assertEqual(sorted(dialog_keys - known), [])

    def test_widgets_exist_in_dialog(self):
        src = _read("gui/prefs_dialog.py")
        for p in schema.SCHEMA:
            if p.widget:
                self.assertIn(f"self.{p.widget}", src, p.key)

    def test_every_pref_has_label_and_help(self):
        for p in schema.SCHEMA:
            self.assertTrue(p.label, p.key)
            self.assertTrue(p.help, p.key)
            self.assertIn(p.level, ("basic", "advanced", "studio"), p.key)

    def test_validate(self):
        problems = dict(schema.validate({
            "label_allowed_chars": "^[a-zA-Z_-0-9]$",   # bad range
            "version_collision": "maybe",
            "thumb_size": 99999,
            "detect_sequences": 1,
            "version_regex": r"([._]v|v)(\d+)",
            "unknown_key": object()}))
        self.assertEqual(set(problems), {"label_allowed_chars", "version_collision", "thumb_size",
                                         "detect_sequences"})
        self.assertEqual(schema.validate(settings.defaults()), [])

    def test_markdown(self):
        md = schema.markdown()
        self.assertIn("## Auto-Assign", md)
        self.assertIn("`version_regex`", md)


if __name__ == "__main__":
    unittest.main()
