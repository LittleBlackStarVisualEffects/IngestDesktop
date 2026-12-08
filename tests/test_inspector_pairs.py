"""Inspector with Show Reviews: a main item selected with its reviews counts as one."""
import unittest

from logic.items import ImageItem, single_main


class TestSingleMain(unittest.TestCase):
    def test_pair_is_one(self):
        main = ImageItem("D:/F/a.1001.exr", "a", camel_case=False)
        rev = ImageItem("D:/F/a.mp4", "a", category="Video", camel_case=False)
        main.pair_review(rev)
        self.assertIs(single_main([main, rev]), main)
        self.assertIs(single_main([rev]), main)
        other = ImageItem("D:/F/b.exr", "b", camel_case=False)
        self.assertIsNone(single_main([main, rev, other]))
        self.assertIsNone(single_main([]))
        self.assertIs(single_main([other]), other)


if __name__ == "__main__":
    unittest.main()
