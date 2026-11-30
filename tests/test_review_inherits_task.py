"""A paired review uses its main file's AYON task (CSV Task Name, Folder Path)."""
import unittest

from logic.items import ImageItem
from logic import tokens


class TestReviewTask(unittest.TestCase):
    def test_task_follows_main(self):
        main = ImageItem("D:/f/sh010_plate.1001.exr", "sh010_plate", category="Image Sequence", camel_case=False)
        review = ImageItem("D:/f/sh010_plate.mp4", "sh010_plate", category="Video", camel_case=False)
        review.ayon_task_name = "old"
        main.pair_review(review)
        main.ayon_path = "/shots/sh010/comp"
        main.ayon_task_name, main.ayon_task_type = "comp", "Compositing"
        main.ayon_assigned_by = "user"
        for tok, val in (("{ayon_task_name}", "comp"), ("{ayon_task_type}", "Compositing"),
                         ("{ayon_folder_path}", "/shots/sh010")):
            self.assertEqual(tokens.expand(tok, review), val)
        self.assertEqual(review.ayon_assigned_by, "user")
        main.unpair_review(review)
        self.assertEqual(review.ayon_task_name, "old")  # its own value again


if __name__ == "__main__":
    unittest.main()
