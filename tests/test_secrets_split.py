"""Credentials live in secrets.json only; install.json never gets them."""
import json
import os
import tempfile
import unittest

from logic import settings as prefs_io


def _w(folder, name, data):
    with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
        json.dump(data, f)


def _r(folder, name):
    p = os.path.join(folder, name)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


class TestSplit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_both_files_merged(self):
        _w(self.d, "install.json", {"ffmpeg_path": "C:/ff.exe", "ayon_server_url": "http://ayon"})
        _w(self.d, "secrets.json", {"ayon_api_key": "KEY1", "ftrack_api_key": "KEY2"})
        data, needs = prefs_io.load_install(self.d)
        self.assertEqual(data["ayon_api_key"], "KEY1")
        self.assertEqual(data["ffmpeg_path"], "C:/ff.exe")
        self.assertFalse(needs)

    def test_key_in_install_moves_to_secrets(self):
        _w(self.d, "install.json", {"ffmpeg_path": "C:/ff.exe", "ayon_api_key": "OLD"})
        data, needs = prefs_io.load_install(self.d)
        self.assertTrue(needs)
        prefs_io.save_install(self.d, data)
        self.assertNotIn("ayon_api_key", _r(self.d, "install.json"))
        self.assertEqual(_r(self.d, "secrets.json"), {"ayon_api_key": "OLD"})

    def test_secrets_json_wins(self):
        _w(self.d, "install.json", {"ayon_api_key": "OLD"})
        _w(self.d, "secrets.json", {"ayon_api_key": "NEW"})
        self.assertEqual(prefs_io.load_install(self.d)[0]["ayon_api_key"], "NEW")

    def test_old_whole_file_secrets_json(self):
        # an old secrets.json held everything; install.json (edited by hand) wins for paths
        _w(self.d, "install.json", {"ffmpeg_path": "C:/new.exe"})
        _w(self.d, "secrets.json", {"ffmpeg_path": "C:/old.exe", "presets_folder": "P:/presets",
                                    "ayon_api_key": "KEY"})
        data, needs = prefs_io.load_install(self.d)
        self.assertTrue(needs)
        self.assertEqual(data["ffmpeg_path"], "C:/new.exe")
        self.assertEqual(data["presets_folder"], "P:/presets")
        prefs_io.save_install(self.d, data)
        self.assertEqual(_r(self.d, "secrets.json"), {"ayon_api_key": "KEY"})
        self.assertEqual(_r(self.d, "install.json"), {"ffmpeg_path": "C:/new.exe", "presets_folder": "P:/presets"})

    def test_save_never_puts_keys_in_install(self):
        prefs_io.save_install(self.d, {"ffmpeg_path": "x", "ayon_api_key": "K", "ftrack_api_key": ""})
        self.assertEqual(_r(self.d, "install.json"), {"ffmpeg_path": "x"})
        self.assertEqual(_r(self.d, "secrets.json"), {"ayon_api_key": "K"})

    def test_no_empty_secrets_file_created(self):
        prefs_io.save_install(self.d, {"ffmpeg_path": "x"})
        self.assertIsNone(_r(self.d, "secrets.json"))

    def test_core_session_reads_both(self):
        from core.session import load_preferences
        _w(self.d, "install.json", {"ffmpeg_path": "x"})
        _w(self.d, "secrets.json", {"ayon_api_key": "K"})
        _config, install = load_preferences(self.d)
        self.assertEqual(install["ayon_api_key"], "K")


class TestGuiSave(unittest.TestCase):
    def test_preferences_save_splits(self):
        import sys
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication(sys.argv)
        tmp_dir = tempfile.mkdtemp()
        old = {k: os.environ.get(k) for k in ("INGESTDESKTOP_CONFIG_DIR", "INGESTDESKTOP_NO_SAVE")}
        os.environ["INGESTDESKTOP_CONFIG_DIR"] = tmp_dir
        os.environ.pop("INGESTDESKTOP_NO_SAVE", None)
        try:
            from gui.main_window import MainWindow
            win = MainWindow()
            win.secrets["ayon_api_key"] = "TYPED"
            win.secrets["ffmpeg_path"] = "C:/ff.exe"
            win.save_secrets()
            self.assertNotIn("ayon_api_key", _r(tmp_dir, "install.json"))
            self.assertEqual(_r(tmp_dir, "secrets.json")["ayon_api_key"], "TYPED")
            win.close()
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            import shutil
            shutil.rmtree(tmp_dir, ignore_errors=True)
