"""File panel: one selected file marks the thumbnail / review files it is paired with."""
import os
import sys
import tempfile
import unittest

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from logic.items import ImageItem  # noqa: E402


class TestPairIndicator(unittest.TestCase):
    def setUp(self):
        from gui.main_window import MainWindow
        self.win = MainWindow()
        self.fp = self.win.filter_panel
        d = os.path.realpath(tempfile.mkdtemp())
        self.src = os.path.join(d, "plate.png")
        self.other_src = os.path.join(d, "other.png")
        self.thumb = os.path.join(d, "_thumbs", "plate_thumbnail.jpg")
        self.rev = os.path.join(d, "plate.mp4")
        os.makedirs(os.path.dirname(self.thumb))
        for p in (self.src, self.other_src, self.thumb, self.rev):
            open(p, "wb").write(b"x")
        self.main = ImageItem(self.src, "plate", category="Still", camel_case=False)
        self.main.conversion_thumb_path = self.thumb
        self.main.metadata["paired_thumbnail"] = self.thumb  # paired by name at the scan
        self.review = ImageItem(self.rev, "plate", category="Video", camel_case=False)
        self.main.pair_review(self.review)
        self.other = ImageItem(self.other_src, "other", category="Still", camel_case=False)
        self.win.model.add_items([self.main, self.review, self.other])
        self.fp.btn_files_only.setChecked(True)
        self.fp.btn_thumbs.setChecked(True)
        self.fp.btn_flat.setChecked(True)
        self.fp._on_toggles_changed()
        QApplication.processEvents()

    def tearDown(self):
        self.win.close()

    def _row_of(self, path):
        n = os.path.normpath(path)
        for r in range(self.fp.proxy.rowCount()):
            idx = self.fp.proxy.index(r, 0)
            src = self.fp.proxy.mapToSource(idx)
            p = src.data(Qt.UserRole)
            if p and os.path.normpath(os.path.abspath(p)) == n:
                return idx
        fm = getattr(self.fp, "flat_model", None)
        raise AssertionError(
            f"row for {n} not found; proxy rows={self.fp.proxy.rowCount()} "
            f"src={type(self.fp.proxy.sourceModel()).__name__} flat rows={fm.rowCount() if fm else None} "
            f"flat paths={[fm.item(r).data(Qt.UserRole) for r in range(fm.rowCount())] if fm else None} "
            f"path_info={list(self.fp.proxy._path_info)[:5]} files_only={self.fp.proxy.files_only}")

    def _select(self, *paths):
        sm = self.fp.tree.selectionModel()
        sm.clearSelection()
        from PySide6.QtCore import QItemSelectionModel
        for p in paths:
            sm.select(self._row_of(p), QItemSelectionModel.Select | QItemSelectionModel.Rows)
        QApplication.processEvents()

    def test_one_file_marks_partners(self):
        self._select(self.src)
        partners = self.fp.proxy._partners
        self.assertEqual(partners.get(os.path.normpath(self.thumb)), "thumbnail")
        self.assertEqual(partners.get(os.path.normpath(self.rev)), "review")
        self.assertFalse(self.fp.lbl_pairing.isHidden())
        self.assertIn("plate_thumbnail.jpg", self.fp.lbl_pairing.text())
        self.assertIn("plate.mp4", self.fp.lbl_pairing.text())
        t_idx = self._row_of(self.thumb)
        self.assertTrue(self.fp.proxy.data(t_idx, Qt.DisplayRole).startswith("● "))
        self.assertEqual(self.fp.proxy.data(t_idx, Qt.ForegroundRole).name(), "#64d8cb")

    def test_two_files_mark_nothing(self):
        self._select(self.src, self.other_src)
        self.assertEqual(self.fp.proxy._partners, {})
        self.assertTrue(self.fp.lbl_pairing.isHidden())

    def test_selecting_the_thumbnail_marks_nothing(self):
        self._select(self.thumb)
        self.assertEqual(self.fp.proxy._partners, {})

    def test_file_without_pairs(self):
        self._select(self.other_src)
        self.assertEqual(self.fp.proxy._partners, {})
        self.assertTrue(self.fp.lbl_pairing.isHidden())


class TestGroupReviewCanBeUnpaired(TestPairIndicator):
    def test_group_review_filled_and_unpairable(self):
        # another movie of the same group is this item's review movie (grouping): Unpair Review undoes it
        group_movie = os.path.join(os.path.dirname(self.src), "other_movie.mp4")
        open(group_movie, "wb").write(b"x")
        self.win.model.add_items([ImageItem(group_movie, "other_movie", category="Video", camel_case=False)])
        self.other.review_file_path = group_movie
        self._select(self.other_src)
        n = os.path.normpath(group_movie)
        self.assertEqual(self.fp.proxy._partners.get(n), "group review")
        self.assertIn("group review", self.fp.lbl_pairing.text())
        self.assertIn("\u25cf", self.fp.lbl_pairing.text())
        movie = self.win.model.items[-1]
        self.assertEqual(self.fp._group_review_pairs([self.other]), [(self.other, movie)])
