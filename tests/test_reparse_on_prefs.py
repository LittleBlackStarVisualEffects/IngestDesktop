"""Changing Auto-Assign preferences re-parses loaded items: a rule that no longer matches
clears the old value, and Apply in Preferences updates Variant, group keys and checks."""
import json
import sys
import unittest

from logic.items import ImageItem
from logic.tag_parser import parse_item_tags

BASE = {"variant_parse": "File Name Only", "variant_capitalization": "Keep Original",
        "fixed_task_name_enabled": False, "folder_parse": "File Name Only",
        "folder_regex": r"^([^_]*_[^_]*)_", "task_regex": "", "sequence_regex": "", "episode_regex": ""}


class TestParserClearsStale(unittest.TestCase):
    def test_no_match_clears(self):
        it = ImageItem("c:/x/sq01_sh010_comp_main_v001.exr", label="sq01_sh010_comp_main")
        parse_item_tags(it, dict(BASE, variant_regex=r"_(main|alt)_"))
        self.assertEqual(it.metadata["variant_parsed"], "main")
        parse_item_tags(it, dict(BASE, variant_regex=r"_(beauty)_"))
        self.assertNotIn("variant_parsed", it.metadata)

    def test_fixed_task_off_clears(self):
        it = ImageItem("c:/x/sq01_sh010_v001.exr", label="sq01_sh010")
        parse_item_tags(it, dict(BASE, variant_regex="", fixed_task_name_enabled=True, fixed_task_name="lgt"))
        self.assertEqual(it.metadata["task_name"], "lgt")
        parse_item_tags(it, dict(BASE, variant_regex="", fixed_task_name_enabled=False, task_regex=r"_(comp)_"))
        self.assertNotIn("task_name", it.metadata)

    def test_ayon_items_keep_values(self):
        it = ImageItem("c:/x/a.exr", label="a")
        it.is_ayon_item = True
        it.metadata["variant_parsed"] = "Main"
        parse_item_tags(it, dict(BASE, variant_regex=r"_(beauty)_"))
        self.assertEqual(it.metadata["variant_parsed"], "Main")


class TestApplyPreferences(unittest.TestCase):
    def test_variant_follows_new_rule(self):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication(sys.argv)
        from gui.main_window import MainWindow
        win = MainWindow()
        try:
            it = ImageItem("c:/x/sq01_sh010_comp_main_v001.exr", label="sq01_sh010_comp_main",
                           category="Sequence")
            win.model.items = [it]
            preset = {"Name": "EXR", "Filter By": "Extension", "Filter": "exr", "Variant": "{variant_parsed}"}
            cfg = dict(BASE, variant_regex=r"_(main|alt)_", presets={"sequences": [preset]})
            args = (win.config.get("detect_sequences"), win.config.get("seq_thumb_frame"),
                    win.config.get("version_regex"), json.dumps(win.config.get("extensions", {}), sort_keys=True))
            win._apply_preferences(cfg, {}, *args, show_message=False, save=False)
            self.assertEqual(win.model.variant_value(it), "main")
            win._apply_preferences(dict(cfg, variant_regex=r"_(comp)_"), {}, *args, show_message=False, save=False)
            self.assertEqual(win.model.variant_value(it), "comp")
            self.assertEqual(it.metadata["variant_parsed"], "comp")
        finally:
            win.close()


if __name__ == "__main__":
    unittest.main()
