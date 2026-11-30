"""Preferences: short fields get a reasonable width. Scan of only reviews: Show Reviews on."""
import sys
import unittest

from PySide6.QtWidgets import QApplication, QFormLayout, QHBoxLayout

app = QApplication.instance() or QApplication(sys.argv)

from logic.items import ImageItem  # noqa: E402


class TestCompactPrefs(unittest.TestCase):
    def setUp(self):
        from gui.prefs_dialog import PreferencesDialog
        self.dlg = PreferencesDialog({}, {})
        self.dlg.resize(1400, 800)

    def test_short_fields_limited(self):
        full = 16777215
        for name in ("timezone_offset_a", "age_source", "default_fps", "ayon_project_name",
                     "auto_assign_fuzzy_threshold", "item_info_align"):
            w = getattr(self.dlg, name)
            self.assertLess(w.maximumWidth(), 700, name)
        self.assertLess(self.dlg.timezone_offset_a.maximumWidth(), self.dlg.ayon_project_name.maximumWidth())
        # paths / templates keep the full width
        self.assertEqual(self.dlg.default_scan_folder.maximumWidth(), full)

    def test_choice_still_fits_its_text(self):
        c = self.dlg.age_source
        self.assertGreaterEqual(c.maximumWidth(), c.sizeHint().width())

    def test_radio_row_packed_left(self):
        lay = None
        for form in self.dlg.findChildren(QFormLayout):
            for r in range(form.rowCount()):
                it = form.itemAt(r, QFormLayout.FieldRole)
                l = it.layout() if it is not None else None
                if isinstance(l, QHBoxLayout) and any(l.itemAt(i).widget() is self.dlg.ver_collision_fail
                                                      for i in range(l.count())):
                    lay = l
        self.assertIsNotNone(lay)
        self.assertIsNotNone(lay.itemAt(lay.count() - 1).spacerItem())


class TestOnlyReviews(unittest.TestCase):
    def setUp(self):
        from gui.main_window import MainWindow
        self.win = MainWindow()
        for b in (self.win.thumb_area.btn_show_reviews, self.win.filter_panel.btn_show_reviews,
                  self.win.spreadsheet.btn_show_reviews):
            b.setChecked(False)

    def tearDown(self):
        self.win.close()

    def _items(self, review_flags):
        out = []
        for i, rev in enumerate(review_flags):
            it = ImageItem(f"D:/F/clip{i}.mov", f"clip{i}", category="Video", camel_case=False)
            it.is_review_repre = rev
            out.append(it)
        return out

    def test_all_reviews_turns_toggles_on(self):
        self.win.model.add_items(self._items([True, True]))
        self.assertTrue(self.win._show_reviews_if_only_reviews())
        for b in (self.win.thumb_area.btn_show_reviews, self.win.filter_panel.btn_show_reviews,
                  self.win.spreadsheet.btn_show_reviews):
            self.assertTrue(b.isChecked())
        self.assertEqual(self.win.spreadsheet.table.selectionModel().selectedRows(), [])

    def test_mixed_keeps_toggles(self):
        self.win.model.add_items(self._items([True, False]))
        self.assertFalse(self.win._show_reviews_if_only_reviews())
        self.assertFalse(self.win.thumb_area.btn_show_reviews.isChecked())

    def test_scan_finished_calls_it(self):
        items = self._items([True])
        self.win._update_grouping_and_inheritance = lambda: None
        self.win._on_scan_finished(items)
        self.assertTrue(self.win.thumb_area.btn_show_reviews.isChecked())
