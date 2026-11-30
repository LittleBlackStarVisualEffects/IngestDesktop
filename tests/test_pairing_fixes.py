"""Solo groups for items with nothing parsed; unpaired movies stop being reviews;
group-review links can be unpaired; the app's own thumbnail is not a pairing."""
import os
import sys
import tempfile
import unittest

from logic.items import ImageItem
from logic.grouping_engine import compute_group_key, flag_reviews, pair_group_reviews, SOLO_PREFIX
from logic.pairing import unpair_key


def _it(path, cat):
    it = ImageItem(path, os.path.basename(path), category=cat, camel_case=False)
    it.seq_key = ("x", 1)  # a tuple, as the scanner sets it
    return it


class TestSoloGroups(unittest.TestCase):
    def test_nothing_parsed_is_own_group(self):
        a, b = _it("D:/f/sh210.mp4", "Video"), _it("D:/f/beauty.1001.png", "sequence")
        ka, kb = compute_group_key(a), compute_group_key(b)
        self.assertTrue(ka.startswith(SOLO_PREFIX))
        self.assertNotEqual(ka, kb)

    def test_parsed_folder_groups_together(self):
        a, b = _it("D:/f/sh210.mp4", "Video"), _it("D:/f/sh210.1001.png", "sequence")
        for x in (a, b):
            x.metadata["folder_name"] = "sh210"
        self.assertEqual(compute_group_key(a), compute_group_key(b))


class TestUnpairedGroupReview(unittest.TestCase):
    def setUp(self):
        self.seq = _it("D:/f/sh210.1001.png", "Image Sequence")
        self.mov = _it("D:/f/sh210.mp4", "Video")
        self.group = [self.seq, self.mov]

    def test_group_movie_is_review(self):
        flag_reviews(self.group, {"mp4"})
        self.assertTrue(self.mov.is_review_repre)

    def test_unpaired_movie_is_not_review(self):
        keys = {unpair_key(self.seq.file_path, self.mov.file_path)}
        self.seq.review_file_path = self.mov.file_path
        pair_group_reviews(self.group, {"unpaired_reviews": list(keys)})
        flag_reviews(self.group, {"mp4"}, None, keys)
        self.assertFalse(self.mov.is_review_repre)
        self.assertEqual(self.seq.review_file_path, "")

    def test_unpair_review_clears_flag(self):
        self.seq.pair_review(self.mov)
        self.assertTrue(self.mov.is_review_repre)
        self.seq.unpair_review(self.mov)
        self.assertFalse(self.mov.is_review)


class TestOwnThumbnailIsNotAPairing(unittest.TestCase):
    def test_scan(self):
        from core.session import Session
        from logic import settings
        d = os.path.realpath(tempfile.mkdtemp())
        os.makedirs(os.path.join(d, "_thumbs"))
        files = {"plate.png": "", "_thumbs/plate_thumbnail.jpg": "",  # the app's own (Preferences path)
                 "other.png": "", "other.jpg": "",                     # a thumbnail file of its own? (same name)
                 "_thumbs/shot_thumbAyon.jpg": ""}                     # AYON download: never footage
        for rel in files:
            open(os.path.join(d, rel), "wb").write(b"x")
        config = settings.defaults()
        items = Session(config=config, install={}).scan(d, metadata=False)
        names = {os.path.basename(i.file_path): i for i in items}
        self.assertNotIn("shot_thumbAyon.jpg", names)
        plate = names["plate.png"]
        self.assertNotIn("paired_thumbnail", plate.metadata)
        self.assertTrue(plate.conversion_thumb_path.endswith("plate_thumbnail.jpg"))


if __name__ == "__main__":
    unittest.main()
