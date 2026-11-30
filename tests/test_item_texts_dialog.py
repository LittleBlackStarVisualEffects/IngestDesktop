"""F2 / Rename edits label, variant user, version user and comment of one item."""
import sys
import unittest

from PySide6.QtWidgets import QApplication, QDialog

app = QApplication.instance() or QApplication(sys.argv)

from gui.item_texts_dialog import ItemTextsDialog  # noqa: E402
from logic.items import ImageItem  # noqa: E402


def _item(**kw):
    it = ImageItem("D:/FOOTAGE/sh010_plate_v003.exr", "sh010_plate", camel_case=False, **kw)
    return it


class TestDialog(unittest.TestCase):
    def test_prefilled_and_changes_only(self):
        it = _item(variant_user="main", comment="old note")
        dlg = ItemTextsDialog(it, "")
        self.assertEqual(dlg.ed_label.text(), "sh010_plate")
        self.assertEqual(dlg.ed_variant.text(), "main")
        self.assertEqual(dlg.ed_comment.toPlainText(), "old note")
        self.assertEqual(dlg.changes(), {})
        dlg.ed_version.setText(" 12 ")
        dlg.ed_comment.setPlainText("fixed edge\nsecond line")
        self.assertEqual(dlg.changes(), {"version_user": "12", "comment": "fixed edge\nsecond line"})

    def test_label_validation(self):
        dlg = ItemTextsDialog(_item(), r"^[a-zA-Z0-9_]*$")
        self.assertTrue(dlg.btn_ok.isEnabled())
        dlg.ed_label.setText("bad label!")
        self.assertFalse(dlg.btn_ok.isEnabled())
        self.assertIn("Allowed Label Characters", dlg.lbl_error.text())
        dlg.ed_label.setText("")
        self.assertFalse(dlg.btn_ok.isEnabled())
        dlg.ed_label.setText("good_one")
        self.assertTrue(dlg.btn_ok.isEnabled())

    def test_broken_pattern_does_not_block(self):
        dlg = ItemTextsDialog(_item(), r"^[a-zA-Z_-0-9]$")
        dlg.ed_label.setText("anything")
        self.assertTrue(dlg.btn_ok.isEnabled())

    def test_paired_review_fields_read_only(self):
        main, rev = _item(), ImageItem("D:/FOOTAGE/sh010_plate_v003.mov", "sh010_plate_rev", camel_case=False)
        main.pair_review(rev) if hasattr(main, "pair_review") else setattr(rev, "pair_main", main)
        dlg = ItemTextsDialog(rev, "")
        self.assertTrue(dlg.ed_variant.isReadOnly())
        self.assertTrue(dlg.ed_comment.isReadOnly())
        self.assertFalse(dlg.ed_label.isReadOnly())
        dlg.ed_label.setText("new_rev")
        self.assertEqual(dlg.changes(), {"label": "new_rev"})


class TestF2Flow(unittest.TestCase):
    def test_f2_applies_all_fields(self):
        from gui.main_window import MainWindow
        import gui.item_texts_dialog as mod
        win = MainWindow()
        orig = mod.ItemTextsDialog.exec

        def fake_exec(dlg):
            dlg.ed_label.setText("sh010_bg")
            dlg.ed_variant.setText("bg")
            dlg.ed_version.setText("7")
            dlg.ed_comment.setPlainText("vendor fix")
            return QDialog.Accepted
        mod.ItemTextsDialog.exec = fake_exec
        try:
            win.model.label_allowed_regex = ""
            it = _item()
            win.model.add_items([it])
            win.spreadsheet.table.selectRow(0)
            win._on_f2_pressed()
            self.assertEqual((it.label, it.variant_user, it.version_user, it.comment),
                             ("sh010_bg", "bg", "7", "vendor fix"))
        finally:
            mod.ItemTextsDialog.exec = orig
            win.close()


class TestPairedReviews(unittest.TestCase):
    def test_skipped_and_renamed_with_main(self):
        from gui.main_window import MainWindow
        import gui.item_texts_dialog as mod
        win = MainWindow()
        orig = mod.ItemTextsDialog.exec
        seen = []

        def fake_exec(dlg):
            seen.append(dlg.item)
            seen.append(dlg._neighbour(1))
            dlg.ed_label.setText("sh010_new")
            return QDialog.Accepted
        mod.ItemTextsDialog.exec = fake_exec
        try:
            win.model.label_allowed_regex = ""
            main = ImageItem("D:/F/sh010_plate.1001.exr", "sh010_plate", camel_case=False)
            rev = ImageItem("D:/F/sh010_plate.mp4", "sh010_plate", category="Video", camel_case=False)
            other = ImageItem("D:/F/sh020_plate.1001.exr", "sh020_plate", camel_case=False)
            main.pair_review(rev)
            win.model.add_items([main, rev, other])
            win.spreadsheet.table.selectRow(win.model.items.index(rev))  # F2 on the review
            win._on_f2_pressed()
            self.assertIs(seen[0], main)    # edits the main file
            self.assertIs(seen[1], other)   # Next skips the review
            self.assertEqual((main.label, rev.label), ("sh010_new", "sh010_new"))
        finally:
            mod.ItemTextsDialog.exec = orig
            win.close()


class TestPreviewAndNavigation(unittest.TestCase):
    def setUp(self):
        from logic.image_model import ImageTableModel
        self.model = ImageTableModel()
        self.items = [ImageItem(f"D:/F/sh0{i}0_v003.exr", f"sh0{i}0", camel_case=False) for i in range(1, 5)]
        self.items[2].is_tagged = False  # disabled -> skipped
        for it in self.items:
            it.is_tagged = it.is_tagged if it is self.items[2] else True
        self.model._items = list(self.items)
        self.applied, self.shown = [], []

    def _dlg(self, start=0):
        return ItemTextsDialog(self.items[start], "", model=self.model,
                               apply=lambda it, ch: (self.applied.append((it.label, ch)), [setattr(it, k, v) for k, v in ch.items()]),
                               navigate=self.shown.append)

    def test_version_preview_and_collision(self):
        it = self.items[0]
        it.version, it.last_ayon_version = 3, 5
        dlg = self._dlg()
        self.assertIn("Version: 3", dlg.lbl_version.text())
        self.assertIn("exists", dlg.lbl_version.text())
        dlg.ed_version.setText("6")
        self.assertIn("Version: 6", dlg.lbl_version.text())
        self.assertNotIn("exists", dlg.lbl_version.text())
        self.assertEqual(it.version_user, "")  # preview never writes

    def test_variant_preview_is_live_and_restored(self):
        it = self.items[0]
        dlg = self._dlg()
        dlg.ed_variant.setText("bgPlate")
        self.assertIn("bgPlate", dlg.lbl_variant.text())
        self.assertEqual(it.variant_user, "")

    def test_next_skips_disabled_and_applies(self):
        dlg = self._dlg(start=1)
        self.assertEqual(dlg.lbl_pos.text(), "2 / 3")
        self.assertTrue(dlg.btn_prev.isEnabled())
        dlg.ed_comment.setPlainText("checked")
        dlg.btn_next.click()
        self.assertIs(dlg.item, self.items[3])          # items[2] is disabled
        self.assertEqual(self.shown, [self.items[3]])
        self.assertEqual(self.applied, [("sh020", {"comment": "checked"})])
        self.assertEqual(dlg.lbl_pos.text(), "3 / 3")
        self.assertFalse(dlg.btn_next.isEnabled())
        dlg.btn_prev.click()
        self.assertIs(dlg.item, self.items[1])
        self.assertEqual(dlg.ed_comment.toPlainText(), "checked")

    def test_invalid_label_blocks_navigation(self):
        dlg = self._dlg()
        dlg.ed_label.setText("")
        self.assertFalse(dlg.btn_next.isEnabled())

    def test_no_navigation_without_callbacks(self):
        dlg = ItemTextsDialog(self.items[0], "")
        self.assertTrue(dlg.btn_next.isHidden())
