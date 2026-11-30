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
