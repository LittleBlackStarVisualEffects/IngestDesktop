"""File panel Unpair Thumbnail / Unpair Review; initial layout fills the canvas."""
import os
import sys
import tempfile
import unittest

from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from logic.items import ImageItem  # noqa: E402


class TestUnpairMenu(unittest.TestCase):
    def setUp(self):
        from gui.main_window import MainWindow
        self.win = MainWindow()
        self.fp = self.win.filter_panel
        d = os.path.realpath(tempfile.mkdtemp())
        self.items = []
        for n in ("a", "b"):
            src, thumb, rev = (os.path.join(d, f"{n}.png"), os.path.join(d, f"{n}_thumbnail.jpg"),
                               os.path.join(d, f"{n}.mp4"))
            for p in (src, thumb, rev):
                open(p, "wb").write(b"x")
            main = ImageItem(src, n, category="Still", camel_case=False)
            main.conversion_thumb_path = thumb
            main.metadata["paired_thumbnail"] = thumb
            review = ImageItem(rev, n, category="Video", camel_case=False)
            main.pair_review(review)
            self.items += [main, review]
        self.mains = self.items[0::2]
        self.win.model.add_items(self.items)
        self.fp.btn_files_only.setChecked(True)
        self.fp.btn_flat.setChecked(True)
        self.fp._on_toggles_changed()
        self.win.start_conversions = lambda items, force=False, force_review=False: self.converted.append(list(items))
        self.converted = []

    def tearDown(self):
        self.win.close()

    def _menu_for(self, items):
        sm = self.fp.tree.selectionModel()
        sm.clearSelection()
        wanted = {os.path.normpath(it.file_path) for it in items}
        for r in range(self.fp.proxy.rowCount()):
            idx = self.fp.proxy.index(r, 0)
            p = self.fp.proxy.mapToSource(idx).data(Qt.UserRole)
            if p and os.path.normpath(p) in wanted:
                sm.select(idx, QItemSelectionModel.Select | QItemSelectionModel.Rows)
        menus = []
        self.fp._exec_context_menu = lambda m, pos: menus.append(m)
        self.fp._on_context_menu(self.fp.tree.viewport().rect().center())
        return {a.text().split(" (")[0]: a for a in menus[0].actions() if a.text()}

    def test_unpair_thumbnail_multi(self):
        acts = self._menu_for(self.mains)
        self.assertTrue(acts["Unpair Thumbnail"].isEnabled())
        acts["Unpair Thumbnail"].trigger()
        for m in self.mains:
            self.assertNotIn("paired_thumbnail", m.metadata)
            self.assertEqual(m.conversion_thumb_path, "")
        self.assertEqual(len(self.win.config["unpaired_thumbnails"]), 2)
        self.assertEqual(self.converted, [self.mains])

    def test_unpair_review_multi(self):
        acts = self._menu_for(self.mains)
        acts["Unpair Review"].trigger()
        for m in self.mains:
            self.assertEqual(list(m.paired_reviews), [])
        self.assertEqual(len(self.win.config["unpaired_reviews"]), 2)

    def test_disabled_without_pairs(self):
        lone = ImageItem(os.path.join(os.path.dirname(self.items[0].file_path), "c.png"), "c", camel_case=False)
        open(lone.file_path, "wb").write(b"x")
        self.win.model.add_items([lone])
        self.fp._on_toggles_changed()
        acts = self._menu_for([lone])
        self.assertFalse(acts["Unpair Thumbnail"].isEnabled())
        self.assertFalse(acts["Unpair Review"].isEnabled())


class TestScanRemembersThumbUnpair(unittest.TestCase):
    def test_rescan_does_not_pair_again(self):
        from logic.scan_core import ScanCore
        from logic.pairing import unpair_key
        d = os.path.realpath(tempfile.mkdtemp())
        src, thumb = os.path.join(d, "plate.png"), os.path.join(d, "plate_thumbnail.jpg")
        for p in (src, thumb):
            open(p, "wb").write(b"x")

        def scan(cfg):
            from core.session import Session
            from logic import settings
            config = settings.defaults()
            config["pair_name_mode"] = "same"
            config["pair_thumb_folder"] = "_thumb"   # "plate_thumbnail.jpg" counts as in the thumbs folder
            config.update(cfg)
            items = Session(config=config, install={}).scan(d, metadata=False)
            return {os.path.basename(i.file_path): i for i in items}
        first = scan({})
        self.assertIn("paired_thumbnail", first["plate.png"].metadata)
        again = scan({"unpaired_thumbnails": [unpair_key(src, thumb)]})
        self.assertNotIn("paired_thumbnail", again["plate.png"].metadata)
        self.assertNotIn("plate_thumbnail.jpg", again)  # still not an item


class TestInitialLayout(unittest.TestCase):
    def setUp(self):
        from gui.main_window import MainWindow
        self.win = MainWindow()
        self.ta = self.win.thumb_area

    def tearDown(self):
        self.win.close()

    def _items(self, n, w=1920, h=1080):
        out = []
        for i in range(n):
            it = ImageItem(f"D:/F/i{i:03}.exr", f"i{i:03}", category="Still", camel_case=False)
            it.metadata.update(width=w, height=h)
            out.append(it)
        return out

    def test_columns_follow_view_shape(self):
        self.win.model.add_items(self._items(24))
        thumbs = list(self.ta.item_to_thumb.values())
        vals = {"thumb_size": 150, "gap_h": 30, "gap_v": 20}
        wide = self.ta.best_grid_columns(thumbs, 1600, 400, vals)
        tall = self.ta.best_grid_columns(thumbs, 400, 1600, vals)
        self.assertGreater(wide, tall)
        self.assertGreaterEqual(tall, 1)

    def test_auto_layout_after_scan(self):
        self.win.resize(1400, 900)
        self.win.show()
        QApplication.processEvents()
        items = self._items(12)
        self.win._update_grouping_and_inheritance = lambda: None
        self.win._on_scan_finished(items)
        QApplication.processEvents()
        xs = sorted({round(self.ta.item_to_thumb[i].pos().x()) for i in items})
        ys = sorted({round(self.ta.item_to_thumb[i].pos().y()) for i in items})
        cols = self.ta._last_arrange_vals["cols"]
        self.assertEqual(len(xs), min(cols, 12))
        self.assertEqual(len(ys), -(-12 // cols))
        self.assertTrue(self.win._auto_layout_pending)
        # metadata done -> laid out again; a hand-moved item stops that
        self.ta.item_to_thumb[items[0]].is_manually_moved = True
        self.win._redo_auto_layout()
        self.assertFalse(self.win._auto_layout_pending)
