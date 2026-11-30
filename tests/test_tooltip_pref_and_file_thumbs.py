"""Item Info Tooltip preference (off by default); file panel Thumbs toggle and two button rows."""
import sys
import unittest

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from logic.items import ImageItem  # noqa: E402


class TestItemInfoTooltip(unittest.TestCase):
    def setUp(self):
        from gui.main_window import MainWindow
        self.win = MainWindow()
        self.win.config["item_info_stills"] = "STILL {label}"
        self.item = ImageItem("D:/F/a.png", "a", category="Still", camel_case=False)
        self.win.model.add_items([self.item])

    def tearDown(self):
        self.win.close()

    def _apply(self, on):
        self.win.config["item_info_tooltip"] = on
        self.win._restore_gui_state()
        self.win.thumb_area.set_tooltip_templates(self.win.thumb_area.tooltip_templates)

    def test_off_by_default(self):
        from logic import settings
        self.assertFalse(settings.defaults()["item_info_tooltip"])
        self._apply(False)
        thumb = self.win.thumb_area.item_to_thumb[self.item]
        self.assertEqual(thumb.toolTip(), "")
        self.assertEqual(thumb.info_text, "STILL a")  # the Info text still works
        self.assertIsNone(self.win.model.data(self.win.model.index(0, 2), Qt.ToolTipRole))

    def test_on(self):
        self._apply(True)
        thumb = self.win.thumb_area.item_to_thumb[self.item]
        self.assertEqual(thumb.toolTip(), "STILL a")
        self.assertEqual(self.win.model.data(self.win.model.index(0, 2), Qt.ToolTipRole), "STILL a")

    def test_pref_in_dialog(self):
        from gui.prefs_dialog import PreferencesDialog
        dlg = PreferencesDialog({}, {})
        self.assertFalse(dlg.item_info_tooltip.isChecked())
        dlg.item_info_tooltip.setChecked(True)
        self.assertTrue(dlg.get_settings()[0]["item_info_tooltip"])


class TestFileThumbs(unittest.TestCase):
    def setUp(self):
        from gui.main_window import MainWindow
        self.win = MainWindow()
        self.fp = self.win.filter_panel

    def tearDown(self):
        self.win.close()

    def test_two_rows(self):
        row = lambda b: b.parentWidget().layout().indexOf(b) >= 0 and b.y()
        self.win.show()
        QApplication.processEvents()
        first = {self.fp.btn_files_only.y(), self.fp.btn_flat.y(), self.fp.btn_unfold.y(), self.fp.btn_v_stack.y()}
        second = {self.fp.btn_sequences.y(), self.fp.btn_show_reviews.y(), self.fp.btn_thumbs.y()}
        self.assertEqual(len(first), 1)
        self.assertEqual(len(second), 1)
        self.assertGreater(second.pop(), first.pop())

    def test_display_thumbnails_checkbox(self):
        self.assertTrue(self.fp.chk_display_thumbs.isChecked())  # on by default
        self.assertEqual(self.fp.tree.iconSize().width(), 64)
        self.fp.chk_display_thumbs.setChecked(False)
        self.assertFalse(self.fp.proxy.show_thumbs)
        self.assertLess(self.fp.tree.iconSize().width(), 64)
        self.assertFalse(self.fp.get_toggle_states()["display_thumbs"])
        self.fp.set_toggle_states(dict(self.fp.get_toggle_states(), display_thumbs=True))
        self.assertTrue(self.fp.proxy.show_thumbs)
        # under the Age row
        lay = self.fp.layout
        pos = {}
        for i in range(lay.count()):
            it = lay.itemAt(i)
            if it.widget() is self.fp.chk_display_thumbs:
                pos["thumbs"] = i
            sub = it.layout()
            if sub is not None and any(sub.itemAt(j).widget() is self.fp.chk_age for j in range(sub.count())):
                pos["age"] = i
        self.assertEqual(pos["thumbs"], pos["age"] + 2)  # the category toggles sit between

    def test_thumbs_toggle_lists_thumbnail_files(self):
        import os
        import tempfile
        d = tempfile.mkdtemp()
        src = os.path.join(d, "plate.png")
        thumb = os.path.join(d, "_thumbs", "plate_thumbnail.jpg")
        os.makedirs(os.path.dirname(thumb))
        for p in (src, thumb):
            open(p, "wb").write(b"x")
        item = ImageItem(src.replace("\\", "/"), "plate", category="Still", camel_case=False)
        item.conversion_thumb_path = thumb
        self.win.model.add_items([item])
        norm = os.path.normpath(os.path.abspath(thumb))
        self.fp.btn_thumbs.setChecked(False)
        self.assertNotIn(norm, self.fp.proxy._thumb_files)
        self.fp.btn_thumbs.setChecked(True)
        self.assertIs(self.fp.proxy._thumb_files.get(norm), item)
        self.assertTrue(self.fp.get_toggle_states()["thumbs"])
        self.fp.btn_flat.setChecked(True)  # flat list: the thumbnail file is a row
        rows = [self.fp.flat_model.item(r).data(Qt.UserRole) for r in range(self.fp.flat_model.rowCount())]
        self.assertIn(norm, [os.path.normpath(os.path.abspath(r)) for r in rows])

    def test_thumb_icon_keeps_aspect(self):
        item = ImageItem("D:/F/b.png", "b", category="Still", camel_case=False)
        pm = QPixmap(160, 40)
        pm.fill(Qt.red)
        item.thumbnail = pm
        self.fp.proxy._path_to_item["D:/F/b.png"] = item
        self.fp.proxy._path_info["D:/F/b.png"] = (True, 0, "b", "done", "b.png", "unknown")
        icon = self.fp.proxy._thumb_icon("D:/F/b.png")
        img = icon.pixmap(64, 36).toImage()
        self.assertEqual(img.pixelColor(32, 2).alpha(), 0)    # letterbox above the wide image
        self.assertEqual(img.pixelColor(32, 18).red(), 255)   # the image itself
