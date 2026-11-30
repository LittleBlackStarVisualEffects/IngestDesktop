"""A review conversion writes to the preset's review location, never over an existing
paired review movie (also with a super-preset command)."""
import os
import tempfile
import unittest

from logic.items import ImageItem
from logic.item_context import ItemContext
from logic.item_context import review_cmd_template
from logic import vfx_transcode


class TestReviewTarget(unittest.TestCase):
    def test_target_ignores_existing_paired_review(self):
        d = os.path.realpath(tempfile.mkdtemp()).replace("\\\\", "/")
        seq = os.path.join(d, "beauty", "X_beauty.1001.exr").replace("\\\\", "/")
        os.makedirs(os.path.dirname(seq))
        paired = os.path.join(d, "beauty", "X_beauty.mp4")
        open(paired, "wb").write(b"x")
        it = ImageItem(seq, "X_beauty", category="Image Sequence", camel_case=False, is_sequence=True)
        it.preset_data = {"Review Location": "Relative to Source Folder", "Review Path": "_reviews",
                          "Review Suffix": "_review", "Review Format": ".mp4"}
        it.review_file_path = paired.replace("\\\\", "/")
        ctx = ItemContext()
        ctx.source_folder = d
        cmd = ctx.expand_tokens(review_cmd_template(vfx_transcode.review_command("CGreview")), it)
        target = ctx.expand_tokens("{review_target_path}", it)
        self.assertIn("/_reviews/", target.replace("\\\\", "/"))
        self.assertTrue(target.endswith("_review.mp4"))
        self.assertIn(target, cmd)
        self.assertNotIn("beauty/X_beauty.mp4", cmd.replace("\\\\", "/"))
        # publishing / CSV still use the existing review
        self.assertEqual(ctx.expand_tokens("{prefs_review_path}", it), it.review_file_path)


if __name__ == "__main__":
    unittest.main()
