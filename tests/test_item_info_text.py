"""Canvas 'Info' toggle: the Item Info text right of each item, and its placement pref."""
import sys
import unittest

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from logic.image_model import ImageItem  # noqa: E402
from gui.canvas.thumbnail_item import ThumbnailItem, info_width  # noqa: E402


class TestItemInfoText(unittest.TestCase):
    def setUp(self):
        from gui.main_window import MainWindow
        self.win = MainWindow()
        self.ta = self.win.thumb_area
        for it in list(self.ta.scene.items()):
            if it.parentItem() is None:
                self.ta.scene.removeItem(it)
        self.ta.item_to_thumb = {}
        self.thumbs = []
        for i, x in enumerate((0, 200, 400, 0)):
            d = ImageItem(f"/tmp/shot{i}.exr", f"shot{i}")
            t = ThumbnailItem(d)
            t.size = 150
            t.info_text = f"info {i}"
            self.ta.scene.addItem(t)
            t.setPos(x, 300 if i == 3 else 0)
            self.ta.item_to_thumb[d] = t
            self.thumbs.append(t)

    def tearDown(self):
        self.win.close()

    def test_buttons(self):
        self.assertEqual(self.ta.btn_show_text.text(), "Text")
        self.assertEqual(self.ta.btn_show_info.text(), "Info")
        self.assertFalse(self.ta.btn_show_info.isChecked())

    def test_info_widens_items_and_shifts_columns(self):
        w0 = self.thumbs[0].boundingRect().width()
        img0 = self.thumbs[0].get_image_rect()
        self.ta.btn_show_info.click()
        self.assertTrue(self.ta.scene.show_info)
        iw = info_width(150)
        self.assertAlmostEqual(self.thumbs[0].boundingRect().width(), w0 + iw)
        self.assertEqual(self.thumbs[0].get_image_rect(), img0)  # the image itself stays put
        xs = [t.pos().x() for t in self.thumbs]
        self.assertEqual(xs, [0, 200 + iw, 400 + 2 * iw, 0])  # same column -> same shift
        # no overlap in a row
        r0, r1 = self.thumbs[0].sceneBoundingRect(), self.thumbs[1].sceneBoundingRect()
        self.assertLessEqual(r0.right(), r1.left() + 0.01)
        self.ta.btn_show_info.click()  # off: back where they were
        self.assertEqual([t.pos().x() for t in self.thumbs], [0, 200, 400, 0])

    def test_restore_does_not_shift(self):
        self.ta.set_show_info(True, shift=False)
        self.assertTrue(self.ta.btn_show_info.isChecked())
        self.assertEqual([t.pos().x() for t in self.thumbs], [0, 200, 400, 0])

    def test_align_and_paint(self):
        from PySide6.QtGui import QImage, QPainter
        self.ta.set_show_info(True, shift=False)
        for align in ("Top", "Center", "Bottom", "nonsense"):
            self.ta.set_info_align(align)
            self.assertIn(self.ta.scene.info_align, ("Top", "Center", "Bottom"))
            img = QImage(800, 400, QImage.Format_ARGB32)
            p = QPainter(img)
            self.ta.scene.render(p)  # paint path incl. _paint_info must not raise
            p.end()
        self.assertEqual(self.ta.scene.info_align, "Top")

    def test_pref_in_dialog(self):
        from gui.prefs_dialog import PreferencesDialog
        dlg = PreferencesDialog({"item_info_align": "Bottom"}, {})
        self.assertEqual(dlg.item_info_align.currentText(), "Bottom")
        dlg.item_info_align.setCurrentText("Center")
        cfg, _ = dlg.get_settings()
        self.assertEqual(cfg["item_info_align"], "Center")


if __name__ == "__main__":
    unittest.main()


class TestCategoryTemplates(unittest.TestCase):
    def test_key_per_category(self):
        from logic.item_context import item_info_key
        self.assertEqual(item_info_key(ImageItem("/a.mov", "a", category="Video")), "item_info_videos")
        self.assertEqual(item_info_key(ImageItem("/a.exr", "a", category="Sequence")), "item_info_sequences")
        self.assertEqual(item_info_key(ImageItem("/a.png", "a", category="Still")), "item_info_stills")
        self.assertEqual(item_info_key(ImageItem("/a.txt", "a", category="Other")), "item_info_other")
        self.assertEqual(item_info_key(ImageItem("ayon://x", "a", is_ayon_item=True)), "item_info_ayon")

    def test_spreadsheet_tooltip_uses_category_template(self):
        from PySide6.QtCore import Qt
        from logic.image_model import ImageTableModel
        model = ImageTableModel()
        model.apply_settings({"item_info_videos": "VIDEO {label}", "item_info_stills": ""})
        vid = ImageItem("/a.mov", "clipA", category="Video", camel_case=False)
        still = ImageItem("/b.png", "imgB", category="Still", camel_case=False)
        model._items = [vid, still]
        self.assertEqual(model.item_info(vid), "VIDEO clipA")
        self.assertEqual(model.item_info(still), "")

    def test_no_generic_item_info_pref(self):
        from logic import schema
        from gui.prefs_dialog import PreferencesDialog
        self.assertNotIn("item_info_generic", {p.key for p in schema.SCHEMA})
        dlg = PreferencesDialog({}, {})
        self.assertFalse(hasattr(dlg, "item_info_generic"))
        self.assertTrue(hasattr(dlg, "item_info_align"))


class TestInfoAfterStartup(unittest.TestCase):
    """Real flow: start-up preferences -> scan adds items -> Info shows the category text."""

    def test_scanned_video_gets_info_text(self):
        from gui.main_window import MainWindow
        win = MainWindow()
        try:
            win.config["item_info_videos"] = "VIDEO\n{label}"
            win._restore_gui_state()
            vid = ImageItem("D:/FOOTAGE/tears_of_steel_1080p.mov", "tears_of_steel_1080p",
                            category="Video", camel_case=False)
            win.model.add_items([vid])
            QApplication.processEvents()
            thumb = win.thumb_area.item_to_thumb.get(vid)
            self.assertIsNotNone(thumb)
            self.assertEqual(thumb.info_text, "VIDEO\ntears_of_steel_1080p")
            win.model.update_item(vid)  # metadata arriving later keeps it
            QApplication.processEvents()
            self.assertEqual(thumb.info_text, "VIDEO\ntears_of_steel_1080p")
        finally:
            win.close()


class TestInfoPixels(unittest.TestCase):
    """The text must really be painted, also for big items seen zoomed out (thumb size 1080 at ~1/6)."""

    def _render_info_area(self, size, zoom):
        from PySide6.QtCore import QRectF, Qt
        from PySide6.QtGui import QImage, QPainter
        from PySide6.QtWidgets import QGraphicsScene
        scene = QGraphicsScene()
        scene.show_info, scene.info_align, scene.show_labels, scene.show_frames = True, "Top", True, True
        d = ImageItem("D:/FOOTAGE/tears_of_steel_1080p.mov", "tears", category="Video", camel_case=False)
        t = ThumbnailItem(d)
        t.size = size
        t.request_high_res = lambda: None
        t.info_text = "VIDEO\nsome/folder/comp\n1920x1080, ln=240"
        scene.addItem(t)
        src = t.sceneBoundingRect()
        img = QImage(int(src.width() * zoom), int(src.height() * zoom), QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        p = QPainter(img)
        scene.render(p, QRectF(0, 0, img.width(), img.height()), src)
        p.end()
        x0 = int((size + 20 + 4) * zoom) + 1   # the info column only
        return sum(1 for x in range(x0, img.width()) for y in range(img.height())
                   if img.pixelColor(x, y).alpha() > 0)

    def test_text_drawn_at_normal_zoom(self):
        self.assertGreater(self._render_info_area(150, 1.0), 50)

    def test_text_drawn_for_big_items_zoomed_out(self):
        self.assertGreater(self._render_info_area(1080, 0.17), 20)
