"""core.Session.scan runs the same grouping pass as the app (group keys, review flags,
group-review pairing), so a CSV from the command line matches the app's."""
import os
import shutil
import tempfile
import unittest

from core import Session
from logic import settings


class TestSessionGrouping(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="session_group_")
        for n in ["sq010_sh010_plate_v002.1001.exr", "sq010_sh010_plate_v002.1002.exr",
                  "sq010_sh010_plate_v002.mp4", "sq020_sh030_comp_v001.mp4"]:
            with open(os.path.join(self.tmp, n), "wb") as f:
                f.write(b"x")
        cfg = settings.defaults()
        cfg.update({
            "extensions": {"stills": ".jpg", "sequences": ".exr", "videos": ".mp4", "other": ""},
            "folder_regex": r"^([^_]*_[^_]*)_.*$", "variant_parse": "File Name Only",
            "variant_regex": r"^[^_]*_[^_]*_([^_]*)_.*$", "fixed_task_name_enabled": False,
            "group_by": "{folder_name}{variant}{version}", "group_definitions": [],
            "pair_existing_media": False,  # only the group pass can make the review
        })
        self.s = Session(config=settings.with_aliases(cfg), install={})

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_scan_groups_and_flags_reviews(self):
        items = {os.path.basename(i.file_path): i for i in self.s.scan(self.tmp, metadata=False)}
        seq = next(i for n, i in items.items() if n.endswith(".exr"))
        review = items["sq010_sh010_plate_v002.mp4"]
        lone = items["sq020_sh030_comp_v001.mp4"]
        self.assertTrue(all(getattr(i, "group_key", None) for i in items.values()))
        self.assertEqual(seq.group_key, review.group_key)
        self.assertTrue(review.is_review_repre)   # has footage in its group
        self.assertFalse(lone.is_review_repre)    # a movie alone is footage

    def test_apply_grouping_again(self):
        items = self.s.scan(self.tmp, metadata=False)
        groups = self.s.apply_grouping(items)
        self.assertEqual(sum(len(g) for g in groups.values()), len(items))


if __name__ == "__main__":
    unittest.main()
