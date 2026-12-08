"""Naming-convention wizard: example name + roles -> Auto-Assign regexes."""
import unittest

from logic import settings
from logic.naming import split_example, build_config, preview


class TestNaming(unittest.TestCase):
    def setUp(self):
        self.parts, self.seps = split_example("D:/in/sq010_sh020_comp_v003.1001.exr")

    def test_split(self):
        self.assertEqual(self.parts, ["sq010", "sh020", "comp", "v003", "1001", "exr"])
        self.assertEqual(set(self.seps), {"_", "."})

    def test_roles_to_preferences_and_preview(self):
        roles = {"sequence": [0], "folder": [0, 1], "task": [2], "version": [3]}
        cfg = settings.defaults()
        cfg.update(build_config(self.parts, roles, self.seps, clear_unused=True))
        self.assertEqual(cfg["episode_regex"], "")
        self.assertFalse(cfg["fixed_task_name_enabled"])
        rows = dict(preview(["sq010_sh020_comp_v003.1001.exr", "sq020_sh110_light_v012.mov"], cfg))
        self.assertEqual(rows["sq010_sh020_comp_v003.1001.exr"],
                         {"folder_name": "sq010_sh020", "task_name": "comp", "variant_parsed": "",
                          "sequence": "sq010", "episode": "", "version": 3})
        self.assertEqual(rows["sq020_sh110_light_v012.mov"]["task_name"], "light")
        self.assertEqual(rows["sq020_sh110_light_v012.mov"]["version"], 12)

    def test_parts_of_a_role_must_touch(self):
        with self.assertRaises(ValueError):
            build_config(self.parts, {"folder": [0, 2]}, self.seps)


if __name__ == "__main__":
    unittest.main()


class TestFolderRoles(unittest.TestCase):
    def test_folder_parts_and_config(self):
        from logic.naming import folder_parts, build_config, preview, rules
        path = "D:/show/shots/sq010/sh020/comp/sq010_sh020_v003.1001.exr"
        fp = folder_parts(path, "D:/show/shots")
        self.assertEqual((fp["Folder +1"], fp["Folder +2"], fp["Folder +3"]), ("sq010", "sh020", "comp"))
        self.assertEqual((fp["Folder -1"], fp["Folder -2"], fp["Folder -3"]), ("comp", "sh020", "sq010"))
        self.assertEqual(folder_parts("a_b.exr")["Folder +1"], "")
        parts = ["sq010", "sh020", "v003", "1001", "exr"]
        cfg = build_config(parts, {"folder": ["Folder +2"], "task": ["Folder -1"], "version": [2]}, "_.")
        self.assertEqual(cfg["folder_parse"], "Folder +2")
        self.assertEqual(cfg["task_parse"], "Folder -1")
        vals = dict(preview([path], dict(cfg, fixed_task_name_enabled=False,
                                          folder_capitalization="Keep Original",
                                          task_capitalization="Keep Original"), "D:/show/shots"))[path]
        self.assertEqual((vals["folder_name"], vals["task_name"], vals["version"]), ("sh020", "comp", 3))
        table = {r[0]: r for r in rules(dict(cfg, fixed_task_name_enabled=False))}
        self.assertEqual(table["folder"][1:3], ("Folder +2", r"^(.*)$"))

    def test_file_part_and_folder_not_both(self):
        from logic.naming import build_config
        with self.assertRaises(ValueError):
            build_config(["a", "b"], {"folder": [0, "Folder -1"]}, "_")
        with self.assertRaises(ValueError):
            build_config(["a", "b"], {"folder": ["Folder -1", "Folder -2"]}, "_")


class TestSimpleRegexes(unittest.TestCase):
    """The wizard writes regexes the way you'd type them, with the example's separators."""

    def test_shapes(self):
        parts, seps = split_example("sq010_sh020_comp_v003.1001.exr")
        self.assertEqual(seps, ["_", "_", "_", ".", "."])
        cfg = build_config(parts, {"task": [2], "folder": [0, 1], "version": [3], "variant": [5]}, seps)
        self.assertEqual(cfg["task_regex"], r"^[^_]*_[^_]*_([^_]*)_.*$")
        self.assertEqual(cfg["folder_regex"], r"^([^_]*_[^_]*)_.*$")
        self.assertEqual(cfg["version_regex"], r"^[^_]*_[^_]*_[^_]*_v(\d+).*$")
        self.assertEqual(cfg["variant_regex"], r"^[^_]*_[^_]*_[^_]*_[^.]*\.[^.]*\.(.*)$")

    def test_mixed_separators(self):
        import re
        parts, seps = split_example("ep01-sq010.sh020__plate.exr")
        rx = build_config(parts, {"task": [3]}, seps)["task_regex"]
        self.assertEqual(rx, r"^[^-]*-[^.]*\.[^_]*__([^.]*)\..*$")
        self.assertEqual(re.search(rx, "ep02-sq020.sh030__comp.exr").group(1), "comp")
