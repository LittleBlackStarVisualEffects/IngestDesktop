"""Category preset > Use Super-preset (thumbnail): the review's super-preset makes the thumbnail."""
import sys
import unittest

from logic import vfx_transcode as vt


class TestCommand(unittest.TestCase):
    def test_from_review_super_preset(self):
        p = {"Thumbnail Use Super Preset": True, "Convert Review Command": vt.review_command("CGreview")}
        cmd = vt.preset_thumbnail_command(p)
        self.assertIn('-super_preset "CGreview"', cmd)
        self.assertIn('-ot "{prefs_thumb_path}"', cmd)
        self.assertNotIn(" -o ", cmd)  # thumbnail only
        self.assertIn("-thumbnail_format jpg", cmd)  # keeps the .jpg name of {prefs_thumb_path}
        self.assertIn("-thumbnail_format png", vt.preset_thumbnail_command(p, ".png"))
        self.assertEqual(vt.preset_thumbnail_command(p, ".tif"), "")  # vfx-transcode can't: normal command

    def test_destination_is_prefs_thumb_path(self):
        from logic.items import ImageItem
        from logic.item_context import ItemContext
        it = ImageItem("D:/shots/sh010/plate.1001.exr", "plate", category="Image Sequence",
                       camel_case=False, is_sequence=True)
        ctx = ItemContext()
        ctx.source_folder = "D:/shots"
        p = {"Thumbnail Use Super Preset": True, "Convert Review Command": vt.review_command("CGreview")}
        cmd = ctx.expand_tokens(vt.preset_thumbnail_command(p), it)
        self.assertIn('-ot "' + ctx.expand_tokens("{prefs_thumb_path}", it) + '"', cmd)

    def test_off_or_no_super_preset(self):
        self.assertEqual(vt.preset_thumbnail_command({"Convert Review Command": vt.review_command("X")}), "")
        self.assertEqual(vt.preset_thumbnail_command({"Thumbnail Use Super Preset": True,
                                                      "Convert Review Command": "ffmpeg -i x y"}), "")


class TestWidget(unittest.TestCase):
    def test_checkbox(self):
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication(sys.argv)  # noqa: F841
        from gui.preset_widget import PresetWidget
        w = PresetWidget("sequences", {"Name": "EXRs", "Convert Review Command": "ffmpeg -i a b"})
        self.assertFalse(w.thumb_use_super_preset.isEnabled())       # no super-preset in the review
        w.convert_review_cmd.setPlainText(vt.review_command("CGreview"))
        self.assertTrue(w.thumb_use_super_preset.isEnabled())
        w.thumb_use_super_preset.setChecked(True)
        self.assertFalse(w.convert_thumb_cmd.isEnabled())
        self.assertTrue(w.get_data()["Thumbnail Use Super Preset"])
        w2 = PresetWidget("sequences", w.get_data())
        self.assertTrue(w2.thumb_use_super_preset.isChecked())


if __name__ == "__main__":
    unittest.main()
