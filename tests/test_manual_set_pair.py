"""File panel: click the main file, Ctrl+click a second file -> Set as Review / Set as Thumbnail."""
import os
import sys
import tempfile
import unittest

from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtGui import QImage, QColor
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from logic.items import ImageItem  # noqa: E402


def _png(path):
    img = QImage(8, 8, QImage.Format_RGB32)
    img.fill(QColor("green"))
    img.save(path)


class TestSetAsReviewThumbnail(unittest.TestCase):
    def setUp(self):
        from gui.main_window import MainWindow
        self.win = MainWindow()
        self.fp = self.win.filter_panel
        d = self.d = os.path.realpath(tempfile.mkdtemp())
        self.paths = {n: os.path.join(d, n) for n in ("plate.exr", "vendor.mp4", "still.png", "shot.jpg", "notes.txt")}
        for n, p in self.paths.items():
            if n.endswith((".png", ".jpg")):
                _png(p)
            else:
                open(p, "wb").write(b"x")
        cats = {"plate.exr": "Still", "vendor.mp4": "Video", "still.png": "Still", "shot.jpg": "Still",
                "notes.txt": "Other"}
        self.items = {n: ImageItem(p, os.path.splitext(n)[0], category=cats[n], camel_case=False)
                      for n, p in self.paths.items()}
        self.win.model.add_items(list(self.items.values()))
        self.fp.btn_files_only.setChecked(True)
        self.fp.btn_flat.setChecked(True)
        self.fp._on_toggles_changed()

    def tearDown(self):
        self.win.close()

    def _click(self, *names):
        """First name: plain click; the rest: Ctrl+click (selection + click order)."""
        sm = self.fp.tree.selectionModel()
        sm.clearSelection()
        self.fp._click_order = []
        for i, name in enumerate(names):
            for r in range(self.fp.proxy.rowCount()):
                idx = self.fp.proxy.index(r, 0)
                p = self.fp.proxy.mapToSource(idx).data(Qt.UserRole)
                if p and os.path.basename(p) == name:
                    sm.select(idx, QItemSelectionModel.Select | QItemSelectionModel.Rows)
                    self.fp._click_order.append(os.path.normpath(os.path.abspath(p)))

    def _menu(self):
        menus = []
        self.fp._exec_context_menu = lambda m, pos: menus.append(m)
        self.fp._on_context_menu(self.fp.tree.viewport().rect().center())
        return {a.text(): a for a in menus[0].actions() if a.text()}

    def test_review_offered_for_movie(self):
        self._click("plate.exr", "vendor.mp4")
        acts = self._menu()
        self.assertIn("Set as Review of plate.exr", acts)
        self.assertNotIn("Set as Thumbnail of plate.exr", acts)
        acts["Set as Review of plate.exr"].trigger()
        self.assertIs(self.items["vendor.mp4"].pair_main, self.items["plate.exr"])
        self.assertTrue(self.win.config["manual_pairs"])

    def test_order_matters(self):
        self._click("vendor.mp4", "plate.exr")
        acts = self._menu()
        self.assertFalse(any(t.startswith("Set as") for t in acts))  # an .exr is neither

    def test_thumbnail_offered_for_image(self):
        self._click("plate.exr", "shot.jpg")
        acts = self._menu()
        self.assertIn("Set as Thumbnail of plate.exr", acts)
        acts["Set as Thumbnail of plate.exr"].trigger()
        plate = self.items["plate.exr"]
        self.assertEqual(os.path.normcase(plate.metadata["paired_thumbnail"]),
                         os.path.normcase(self.paths["shot.jpg"].replace("\\", "/")))
        self.assertNotIn(self.items["shot.jpg"], self.win.model.items)  # not footage any more
        self.assertTrue(self.win.config["manual_thumbnails"])

    def test_only_two_files(self):
        self._click("plate.exr", "vendor.mp4", "shot.jpg")
        self.assertFalse(any(t.startswith("Set as") for t in self._menu()))
        self._click("plate.exr")
        self.assertFalse(any(t.startswith("Set as") for t in self._menu()))

    def test_neither_for_other_files(self):
        self._click("plate.exr", "notes.txt")
        self.assertFalse(any(t.startswith("Set as") for t in self._menu()))


class TestScanKeepsManualThumbnail(unittest.TestCase):
    def test_rescan(self):
        from core.session import Session
        from logic import settings
        from logic.pairing import unpair_key
        d = os.path.realpath(tempfile.mkdtemp())
        plate, thumb = os.path.join(d, "plate.png"), os.path.join(d, "poster.jpg")
        for p in (plate, thumb):
            _png(p)
        config = settings.defaults()
        config["manual_thumbnails"] = [unpair_key(plate, thumb)]
        items = {os.path.basename(i.file_path): i for i in Session(config=config, install={}).scan(d, metadata=False)}
        self.assertNotIn("poster.jpg", items)
        self.assertTrue(items["plate.png"].metadata.get("paired_thumbnail", "").endswith("poster.jpg"))


if __name__ == "__main__":
    unittest.main()
