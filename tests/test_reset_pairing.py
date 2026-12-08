"""Reset Pairing: forget remembered pairing decisions for files / a source folder."""
import unittest

from logic.pairing import forget_pairing, remembered_pairing, unpair_key


class TestForget(unittest.TestCase):
    def _cfg(self):
        return {
            "unpaired_reviews": [unpair_key("D:/S/exr/deep/x_v48.1106.exr", "D:/S/_reviews/x_v48_review.mp4"),
                                 unpair_key("D:/Other/a.1001.exr", "D:/Other/a.mp4")],
            "manual_thumbnails": [unpair_key("D:/S/exr/beauty/b.1106.exr", "D:/S/_thumbs/b_thumbnail.jpg")],
            "manual_pairs": [], "unpaired_thumbnails": [],
        }

    def test_selected_files_any_frame(self):
        cfg = self._cfg()
        self.assertEqual(remembered_pairing(cfg, ["D:/S/exr/deep/x_v48.1100.exr"]), 1)  # other frame
        self.assertEqual(forget_pairing(cfg, ["D:/S/exr/deep/x_v48.1100.exr"]), 1)
        self.assertEqual(len(cfg["unpaired_reviews"]), 1)                                # D:/Other kept

    def test_review_side_counts_too(self):
        cfg = self._cfg()
        self.assertEqual(forget_pairing(cfg, ["D:/S/_thumbs/b_thumbnail.jpg"]), 1)

    def test_folder(self):
        cfg = self._cfg()
        self.assertEqual(forget_pairing(cfg, folder="D:/S"), 2)
        self.assertEqual(cfg["unpaired_reviews"], [unpair_key("D:/Other/a.1001.exr", "D:/Other/a.mp4")])
        self.assertEqual(cfg["manual_thumbnails"], [])


if __name__ == "__main__":
    unittest.main()
