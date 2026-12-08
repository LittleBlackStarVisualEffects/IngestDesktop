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


class TestReviewRunThumbnail(unittest.TestCase):
    """A super-preset with a Thumbnail area carries a bare -ot: in the review run the thumbnail
    would land next to the review movie. With Use Super-preset on it goes to the Preferences path."""

    def _ctx(self):
        from logic.item_context import ItemContext
        ctx = ItemContext()
        ctx.source_folder = "D:/shots"
        return ctx

    def test_review_run_thumbnail_goes_to_thumb_path(self):
        from logic.items import ImageItem
        from logic.item_context import review_cmd_template
        it = ImageItem("D:/shots/sh010/plate.1001.exr", "plate", category="Image Sequence",
                       camel_case=False, is_sequence=True)
        it.metadata["paired_thumbnail"] = __file__  # an existing paired file: never overwritten
        p = {"Thumbnail Use Super Preset": True, "Convert Review Command": vt.review_command("CGreview")}
        ctx = self._ctx()
        cmd = ctx.expand_tokens(review_cmd_template(p["Convert Review Command"], p), it)
        target = ctx.expand_tokens("{thumb_target_path}", it)
        self.assertTrue(target.endswith("/_thumbs/plate_thumbnail.jpg"))
        self.assertTrue(cmd.rstrip().endswith(f'-ot "{target}" -thumbnail_format jpg'))  # last -ot wins
        # Use Super-preset off: the review command is left as it is
        p["Thumbnail Use Super Preset"] = False
        self.assertNotIn("-ot", review_cmd_template(p["Convert Review Command"], p))
