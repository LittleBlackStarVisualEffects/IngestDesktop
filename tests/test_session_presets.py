"""Opening a project / the last session matches the presets again (they are not stored)."""
import os
import sys
import tempfile
import unittest

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from gui.main_window import MainWindow  # noqa: E402
from logic.items import ImageItem  # noqa: E402


class TestSessionPresets(unittest.TestCase):
    def test_presets_and_task_after_load(self):
        tmp = tempfile.mkdtemp(prefix="sess_presets_")
        img = os.path.join(tmp, "sh010_bg_v001.jpg")
        with open(img, "wb") as f:
            f.write(b"\xff\xd8\xff\xd9")
        win = MainWindow()
        try:
            win.rescan_current = lambda *a, **k: None    # no disk scan in the test
            it = ImageItem(img, "sh010_bg", category="Still")
            it.ayon_path = "/shots/sh010/comp"
            it.ayon_task_name, it.ayon_task_type = "comp", "Compositing"
            win.model.add_items([it])
            win._update_model_presets()
            self.assertEqual(it.preset_name, "Jpeg 709")
            win.top_bar.path_display.setText(tmp)
            path = os.path.join(tmp, "proj.yaml")
            win.save_project_files(path)
            self.assertTrue(win.load_project_file(path))
            loaded = win.model.items[0]
            self.assertIsNot(loaded, it)
            self.assertEqual(loaded.preset_name, "Jpeg 709")            # matched again
            self.assertEqual(loaded.preset_data.get("Representation"), "jpg")
            self.assertEqual(loaded.ayon_task_type, "Compositing")      # stored now
            self.assertEqual(loaded.review_status, "do not convert")
        finally:
            win.close()


if __name__ == "__main__":
    unittest.main()
