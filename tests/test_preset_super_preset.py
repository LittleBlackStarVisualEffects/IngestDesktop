"""Category preset: pick a vfx-transcode super-preset for the review command."""
import sys
import unittest

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from gui.preset_widget import PresetWidget  # noqa: E402
from logic import vfx_transcode as vt  # noqa: E402


class TestPresetSuperPreset(unittest.TestCase):
    def setUp(self):
        self._saved = (PresetWidget.vfxtranscode_path, PresetWidget.super_presets)
        PresetWidget.vfxtranscode_path = "c:/nowhere/vfx-transcode.exe"
        PresetWidget.super_presets = [{"name": "review h264", "notes": "n", "inputs": ["exr"], "file": "x"},
                                      {"name": "prores movie", "notes": "", "inputs": ["movie"], "file": "x"}]

    def tearDown(self):
        PresetWidget.vfxtranscode_path, PresetWidget.super_presets = self._saved

    def test_list_fits_category_and_writes_command(self):
        pw = PresetWidget("sequences", {"Name": "EXR"})
        names = [pw.combo_super_preset.itemText(i) for i in range(pw.combo_super_preset.count())]
        self.assertEqual(names, [PresetWidget.OWN_COMMAND, "review h264"])
        pw._on_super_preset_picked(1)
        self.assertEqual(pw.convert_review_cmd.toPlainText(), vt.review_command("review h264"))
        self.assertEqual(pw.get_data()["Convert Review Command"], vt.review_command("review h264"))

    def test_loaded_command_selects_its_super_preset(self):
        pw = PresetWidget("videos", {"Name": "MOV", "Convert Review Command": vt.review_command("prores movie")})
        self.assertEqual(pw.combo_super_preset.currentText(), "prores movie")
        pw.convert_review_cmd.setPlainText("{ffmpeg} -i x")
        self.assertEqual(pw.combo_super_preset.currentIndex(), 0)

    def test_unknown_super_preset_is_kept_visible(self):
        pw = PresetWidget("videos", {"Name": "MOV", "Convert Review Command": vt.review_command("gone")})
        self.assertEqual(pw.combo_super_preset.currentText(), "gone")


if __name__ == "__main__":
    unittest.main()
