"""Group definitions: do not publish any item of the group when an Always / Optional /
Review repre has failed Error checks (all three on by default)."""
import unittest

from logic.items import ImageItem
from logic.grouping_engine import apply_grouping, group_check_block

GDEF = {"name": "Comp", "enabled": True, "task_names": "", "task_types": "",
        "always_repres": "exr", "always_or_convert_repres": "", "optional_repres": "jpg",
        "review_repre": "mp4"}


def group(*specs):
    items = []
    for name, ext, err in specs:
        it = ImageItem(f"c:/x/sh010_v001_{name}.{ext}", label=name)
        it.representation = ext
        it.check_errors = ["bad"] if err else []
        items.append(it)
    return items


class TestGroupCheckBlock(unittest.TestCase):
    def test_kinds(self):
        self.assertIn("Always repre 'exr'", group_check_block(group(("a", "exr", True), ("b", "jpg", False)), GDEF))
        self.assertIn("Optional repre 'jpg'", group_check_block(group(("a", "exr", False), ("b", "jpg", True)), GDEF))
        self.assertIn("Review repre 'mp4'", group_check_block(group(("a", "exr", False), ("r", "mp4", True)), GDEF))
        self.assertEqual(group_check_block(group(("a", "exr", False), ("b", "jpg", False)), GDEF), "")
        self.assertEqual(group_check_block(group(("a", "exr", True)), None), "")   # no definition

    def test_switches_off(self):
        gdef = dict(GDEF, no_publish_on_always_errors=False, no_publish_on_optional_errors=False,
                    no_publish_on_review_errors=False)
        self.assertEqual(group_check_block(group(("a", "exr", True), ("b", "jpg", True)), gdef), "")
        gdef = dict(GDEF, no_publish_on_optional_errors=False)
        self.assertEqual(group_check_block(group(("a", "exr", False), ("b", "jpg", True)), gdef), "")

    def test_repre_not_listed_does_not_block(self):
        self.assertEqual(group_check_block(group(("a", "exr", False), ("t", "tif", True)), GDEF), "")

    def test_apply_grouping_marks_every_item_of_the_group(self):
        items = group(("a", "exr", False), ("b", "jpg", False))
        for it in items:
            it.metadata["folder_name"] = "sh010"
        items[1].preset_data = {"Checks": [{"check": {"left": "1", "op": "equals", "right": "2"}, "mode": "error"}]}
        apply_grouping(items, {"group_by": "{folder_name}", "group_definitions": [GDEF],
                               "pair_existing_media": False})
        self.assertTrue(all(it.group_blocked for it in items), [it.group_blocked for it in items])


class TestGroupWidget(unittest.TestCase):
    def test_round_trip(self):
        import sys
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication(sys.argv)
        from gui.group_widget import GroupWidget
        w = GroupWidget(dict(GDEF))
        d = w.get_data()
        self.assertTrue(d["no_publish_on_always_errors"] and d["no_publish_on_optional_errors"]
                        and d["no_publish_on_review_errors"])
        w2 = GroupWidget(dict(GDEF, no_publish_on_review_errors=False))
        self.assertFalse(w2.get_data()["no_publish_on_review_errors"])


if __name__ == "__main__":
    unittest.main()
