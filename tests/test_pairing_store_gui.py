"""The window keeps the pairing decisions of the scanned folder in pairing.json."""
import os
import sys
import tempfile
import unittest
from unittest import mock

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from logic import pairing_store as ps  # noqa: E402
from logic.pairing import unpair_key  # noqa: E402


class TestWindowPairingStore(unittest.TestCase):
    def setUp(self):
        from gui.main_window import MainWindow
        self.win = MainWindow()
        self.dir = self.win._settings_dir()
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="pairgui_"))
        self.a, self.b = os.path.join(self.tmp, "A"), os.path.join(self.tmp, "B")
        self.ka = unpair_key(os.path.join(self.a, "x.exr"), os.path.join(self.a, "x.mp4"))
        self.kb = unpair_key(os.path.join(self.b, "y.exr"), os.path.join(self.b, "y.mp4"))
        self.env = mock.patch.dict(os.environ, {"INGESTDESKTOP_NO_SAVE": ""})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.win.close()
        try:
            os.remove(ps.store_path(self.dir))
        except OSError:
            pass

    def test_load_and_store_per_folder(self):
        ps.save(self.dir, {"unpaired_reviews": [self.ka, self.kb]})
        self.win.load_pairing_decisions(self.a)
        self.assertEqual(self.win.config["unpaired_reviews"], [self.ka])
        new = unpair_key(os.path.join(self.a, "z.exr"), os.path.join(self.a, "z.mp4"))
        self.win.config["unpaired_reviews"] = [new]   # forgot ka, added z
        self.win.store_pairing_decisions()
        self.assertEqual(sorted(ps.load(self.dir)["unpaired_reviews"]), sorted([self.kb, new]))

    def test_project_decisions_replace_the_folders(self):
        ps.save(self.dir, {"unpaired_reviews": [self.ka, self.kb]})
        self.win.set_pairing_decisions(self.a, {"manual_pairs": [self.ka]})
        st = ps.load(self.dir)
        self.assertEqual(st["unpaired_reviews"], [self.kb])
        self.assertEqual(st["manual_pairs"], [self.ka])

    def test_session_json_migrates(self):
        self.win._migrate_pairing_from_session({"unpaired_thumbnails": [self.ka]})
        self.assertEqual(ps.load(self.dir)["unpaired_thumbnails"], [self.ka])

    def test_nothing_stored_before_a_folder_is_loaded(self):
        self.win._pairing_root = ""
        self.win.config["unpaired_reviews"] = [self.ka]
        self.win.store_pairing_decisions()
        self.assertFalse(os.path.exists(ps.store_path(self.dir)))


if __name__ == "__main__":
    unittest.main()
