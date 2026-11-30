"""vfx-transcode integration: studio super-presets from the ini, review command, tuner."""
import json
import os
import shutil
import tempfile
import unittest

from logic import vfx_transcode as vt


class TestVfxTranscode(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="vfxt_")
        self.app = os.path.join(self.tmp, "app")
        self.studio = os.path.join(self.tmp, "studio")
        os.makedirs(self.app)
        os.makedirs(self.studio)
        self.exe = os.path.join(self.app, "vfx-transcode.exe")
        open(self.exe, "wb").close()
        open(os.path.join(self.app, "vfx-transcode-tuner.exe"), "wb").close()
        os.environ["VFXT_TEST_STUDIO"] = self.studio
        with open(os.path.join(self.app, "vfx-transcode.ini"), "w", encoding="utf-8") as f:
            f.write("; comment\n[vfx-transcode]\nstudio_prefs = %VFXT_TEST_STUDIO%\n")
        with open(os.path.join(self.studio, "super_presets.json"), "w", encoding="utf-8") as f:
            json.dump({"super_presets": {"review h264": {"notes": "client review", "inputs": ["exr", "image"]},
                                         "prores": {"inputs": ["movie"]}}}, f)
        with open(os.path.join(self.app, "super_presets.json"), "w", encoding="utf-8") as f:
            json.dump({"super_presets": {"local test": {}, "prores": {"notes": "local copy"}}}, f)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_super_presets_studio_first(self):
        sps = vt.super_presets(self.exe)
        self.assertEqual([s["name"] for s in sps], ["review h264", "prores", "local test"])
        self.assertEqual(sps[0]["notes"], "client review")
        self.assertTrue(vt.fits(sps[0], "sequences"))
        self.assertFalse(vt.fits(sps[1], "sequences"))
        self.assertTrue(vt.fits(sps[1], "videos"))
        self.assertTrue(vt.fits(sps[2], "videos"))   # no inputs listed = any

    def test_review_command_round_trip(self):
        cmd = vt.review_command("review h264")
        self.assertIn('-super_preset "review h264"', cmd)
        self.assertIn('"{prefs_review_path}"', cmd)
        self.assertEqual(vt.super_preset_in(cmd), "review h264")
        self.assertEqual(vt.super_preset_in("{ffmpeg} -i x"), "")

    def test_tuner(self):
        self.assertEqual(vt.tuner_command(self.exe, "c:/a.1001.exr"),
                         [os.path.join(self.app, "vfx-transcode-tuner.exe"), "c:/a.1001.exr"])
        self.assertEqual(vt.tuner_command(""), [])
        self.assertIn("not found", vt.open_tuner(os.path.join(self.tmp, "nowhere", "vfx-transcode.exe")))


if __name__ == "__main__":
    unittest.main()
