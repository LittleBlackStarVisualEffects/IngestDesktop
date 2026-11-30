"""Guess Assign rules: groups, folder guesses, tasks, variants, learning from picks."""
import unittest

from logic.guess_assign import (Rule, split_groups, parse_groups, pick, queries, folder_guesses,
                                pick_task, task_variants, learn_rule, default_rule, preset_matches_project)
from logic.items import ImageItem

FOLDERS = [
    {"name": "edit01_sh010", "path": "/shots/edit01/edit01_sh010",
     "tasks": [{"name": "aivid", "type": "Compositing", "id": "t1"}, {"name": "roto", "type": "Roto", "id": "t2"}]},
    {"name": "edit01_sh020", "path": "/shots/edit01/edit01_sh020", "tasks": [{"name": "aivid", "type": "Compositing"}]},
    {"name": "sh080", "path": "/shots/obsdn/sh080", "tasks": [{"name": "comp", "type": "Compositing"}]},
    {"name": "stills1", "path": "/assets/develop/stills1", "tasks": [{"name": "aimg", "type": "Compositing"}]},
]


def _item(path, label=None, folder_name=""):
    it = ImageItem(path, label or path.rsplit("/", 1)[-1].split(".")[0], camel_case=False)
    if folder_name:
        it.metadata["folder_name"] = folder_name
    return it


class TestGroups(unittest.TestCase):
    def test_split(self):
        self.assertEqual(split_groups("obsdn_sh080-v001.plateBg", "file"), ["obsdn", "sh080", "v001", "plate", "Bg"])
        self.assertEqual(split_groups("D:/FOOTAGE/AI_vids/lgt", "path"), ["D:", "FOOTAGE", "AI_vids", "lgt"])

    def test_pick(self):
        g = ["a", "b", "c"]
        self.assertEqual(pick(g, [1]), "a")
        self.assertEqual(pick(g, [-1]), "c")
        self.assertEqual(pick(g, [1, -1]), "a_c")
        self.assertEqual(pick(g, [5]), "")
        self.assertEqual(parse_groups("1 -1 x 0"), [1, -1])


class TestGuess(unittest.TestCase):
    def test_file_name_groups_find_folder(self):
        it = _item("D:/FOOTAGE/AI_vids/lgt/obsdn_sh080_v001.mp4")
        g = folder_guesses(it, Rule(folder_source="file", folder_groups="2"), FOLDERS)
        self.assertEqual(g[0][1]["path"], "/shots/obsdn/sh080")

    def test_no_groups_tries_all_parts(self):
        it = _item("D:/FOOTAGE/AI_vids/lgt/obsdn_sh080_v001.mp4")
        g = folder_guesses(it, Rule(folder_source="file"), FOLDERS)
        self.assertEqual(g[0][1]["path"], "/shots/obsdn/sh080")

    def test_always_offers_a_folder(self):
        it = _item("D:/x/magnific_widen-the-framing.mp4")
        self.assertTrue(folder_guesses(it, Rule(), FOLDERS))

    def test_rules_source_uses_auto_assign(self):
        it = _item("D:/x/whatever.mp4", folder_name="edit01_sh020")
        g = folder_guesses(it, Rule(folder_source="rules"), FOLDERS)
        self.assertEqual(g[0][1]["path"], "/shots/edit01/edit01_sh020")

    def test_task(self):
        tasks = FOLDERS[0]["tasks"]
        self.assertEqual(pick_task(tasks, Rule(task_mode="type", task_values="roto"))["name"], "roto")
        self.assertEqual(pick_task(tasks, Rule(task_mode="name", task_values="AIVID"))["name"], "aivid")
        self.assertEqual(pick_task(tasks, Rule(task_mode="name", task_values="nothing"))["name"], "aivid")
        self.assertIsNone(pick_task([], Rule()))

    def test_task_variants(self):
        products = [{"name": "renderMain", "type": "render", "task_id": "t1"},
                    {"name": "plateBG", "type": "plate", "task_name": "aivid"},
                    {"name": "renderOther", "type": "render", "task_id": "t2"}]
        self.assertEqual(task_variants(products, FOLDERS[0]["tasks"][0]), ["BG", "Main"])


class TestLearn(unittest.TestCase):
    def test_learns_group_from_picks(self):
        a = _item("D:/F/vendorX_edit01_sh010_comp.exr")
        b = _item("D:/F/vendorX_edit01_sh020_comp.exr")
        rule, hits = learn_rule([(a, FOLDERS[0])], FOLDERS, Rule())
        self.assertEqual(hits, 1)
        g = folder_guesses(b, rule, FOLDERS, top=1)
        self.assertEqual(g[0][1]["path"], "/shots/edit01/edit01_sh020")

    def test_preset_project(self):
        self.assertTrue(preset_matches_project("INT_002_Obsidian_vendor", "INT_002_Obsidian"))
        self.assertFalse(preset_matches_project("default", "INT_002_Obsidian"))
        self.assertEqual(default_rule({}, "int_002_obsidian_x", "INT_002_Obsidian").folder_source, "rules")
        self.assertEqual(default_rule({}, "other", "INT_002_Obsidian").folder_source, "label")


class TestAyonPathLimits(unittest.TestCase):
    F = [{"path": "/assets/props/chair", "name": "chair", "tasks": [{"name": "model"}]},
         {"path": "/assets/propsX", "name": "propsX", "tasks": [{"name": "m"}]},
         {"path": "/edit/sh010", "name": "sh010", "tasks": [{"name": "edit"}]},
         {"path": "/shots/sh010", "name": "sh010", "tasks": [{"name": "comp"}]}]

    def test_include_adds_slash_and_respects_segments(self):
        from logic.guess_assign import allowed_folders, norm_ayon_path
        self.assertEqual(norm_ayon_path("assets/props/"), "/assets/props")
        self.assertEqual([f["path"] for f in allowed_folders(self.F, Rule(include_path="assets/props"))],
                         ["/assets/props/chair"])

    def test_exclude(self):
        from logic.guess_assign import allowed_folders
        self.assertEqual([f["path"] for f in allowed_folders(self.F, Rule(exclude_paths="/edit assets"))],
                         ["/shots/sh010"])
        it = _item("D:/x/sh010_v1.exr")
        self.assertEqual(folder_guesses(it, Rule(exclude_paths="/edit"), self.F)[0][1]["path"], "/shots/sh010")
        self.assertEqual(folder_guesses(it, Rule(include_path="/edit"), self.F)[0][1]["path"], "/edit/sh010")

    def test_nothing_left(self):
        self.assertEqual(folder_guesses(_item("D:/x/sh010.exr"), Rule(include_path="/nothing"), self.F), [])


class TestVariantParts(unittest.TestCase):
    def test_parsed_variant_from_parts(self):
        from logic.items import ImageItem
        from logic.guess_assign import variant_from_parts, pick_variant
        it = ImageItem("D:/f/sh010_plate_bg_v003.exr", "sh010_plate_bg", category="Still", camel_case=False)
        r = Rule(folder_source="label", variant_groups="2 3")
        self.assertEqual(variant_from_parts(it, r), "plate_bg")
        self.assertEqual(pick_variant(it, r), "plate_bg")
        r.variant_groups = "-1"
        self.assertEqual(pick_variant(it, r), "bg")
        r.variant_mode = "user"
        r.variant_value = "X"
        self.assertEqual(pick_variant(it, r), "X")      # only Parsed uses the parts
        r = Rule(folder_source="rules", variant_groups="1")
        self.assertEqual(pick_variant(it, r), "sh010")  # rules: the label's parts
        self.assertEqual(Rule.from_config(Rule(variant_groups="2").to_config()).variant_groups, "2")
