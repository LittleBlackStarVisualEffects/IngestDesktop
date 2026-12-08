"""Containers: frame end = frame start (Preferences) + length - 1, also after Apply in
Preferences, and from duration x fps when the container has no usable frame count."""
import json
import sys
import unittest

from logic.items import ImageItem
from logic.metadata import frame_count, video_frame_end


def movie(**md):
    it = ImageItem("c:/x/sh010.mov", category="Video")
    it.metadata.update(md)
    return it


class TestVideoFrameEnd(unittest.TestCase):
    def test_nb_frames(self):
        self.assertEqual(video_frame_end(movie(nb_frames="48"), 1000), 1047)

    def test_duration_when_count_unusable(self):
        self.assertEqual(video_frame_end(movie(nb_frames="N/A", duration="2.0", framerate=24.0), 1001), 1048)
        self.assertEqual(video_frame_end(movie(nb_frames="0", duration="1.0", avg_frame_rate="25/1"), 1), 25)

    def test_unknown_length(self):
        self.assertEqual(video_frame_end(movie(), 1001), 1001)
        self.assertIsNone(frame_count({"nb_frames": "N/A"}))


class TestApplyKeepsLength(unittest.TestCase):
    def test_prefs_apply(self):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication(sys.argv)
        from gui.main_window import MainWindow
        win = MainWindow()
        try:
            it = movie(nb_frames="100")
            it.frame_start, it.frame_end = 1001, 1100
            win.model.items = [it]
            args = (win.config.get("detect_sequences"), win.config.get("seq_thumb_frame"),
                    win.config.get("version_regex"), json.dumps(win.config.get("extensions", {}), sort_keys=True))
            win._apply_preferences({"video_start_frame": 1000, "video_start_from_tc": False}, {}, *args,
                                   show_message=False, save=False)
            self.assertEqual((it.frame_start, it.frame_end), (1000, 1099))
        finally:
            win.close()


if __name__ == "__main__":
    unittest.main()
