"""Conversion Queue: failures explained, log popup, Convert Again, thumbnails like the spreadsheet."""
import sys
import unittest

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from logic import conversion_log  # noqa: E402
from logic.items import ImageItem  # noqa: E402


def _item(name, status, category="Sequence", preset="exr"):
    it = ImageItem(f"D:/F/{name}.####.exr", name, category=category, camel_case=False)
    it.review_status = status
    it.preset_name = preset
    return it


class TestLogLogic(unittest.TestCase):
    def test_hint_and_summary(self):
        it = _item("a", "failed")
        e = conversion_log.record(it, "review", False, command="ffmpeg -i x", returncode=1,
                                  output="frame=1\nx.exr: No such file or directory")
        self.assertIn("does not exist", conversion_log.summary(e))
        text = conversion_log.as_text(it)
        self.assertIn("ffmpeg -i x", text)
        self.assertIn("Exit code: 1", text)
        self.assertIn("No such file or directory", text)

    def test_reason_wins(self):
        it = _item("a", "failed")
        conversion_log.record(it, "review", False, reason="The preset 'exr' has no Review Cmd")
        self.assertEqual(conversion_log.summary(conversion_log.entry_for(it)), "The preset 'exr' has no Review Cmd")

    def test_unknown_output_uses_last_line(self):
        e = conversion_log.record(_item("a", "failed"), "review", False, returncode=3, output="x\nweird thing")
        self.assertEqual(conversion_log.summary(e), "Exit code 3: weird thing")

    def test_no_log(self):
        self.assertIn("No conversion log", conversion_log.as_text(_item("a", "waiting")))


class TestQueueDialog(unittest.TestCase):
    def setUp(self):
        from gui.main_window import MainWindow
        from gui.conversion_queue_dialog import ConversionQueueDialog
        self.win = MainWindow()
        self.ok = _item("ok", "done")
        self.bad = _item("bad", "failed", "Video", "mov")
        self.off = _item("off", "do not convert")
        self.bad.thumbnail = QPixmap(160, 90)
        conversion_log.record(self.bad, "review", False, command="ffmpeg ...", returncode=1,
                              output="Unknown encoder 'libx265'")
        self.win.model.add_items([self.ok, self.bad, self.off])
        self.dlg = ConversionQueueDialog(self.win.model, self.win)

    def tearDown(self):
        self.win.close()

    def _cell(self, item, col):
        return self.dlg.queue.data(self.dlg.queue.index(self.dlg.queue.row_of(item), col))

    def test_reviews_are_not_rows(self):
        rev = ImageItem("D:/F/ok_review.mp4", "ok", category="Video", camel_case=False)
        rev.review_status = "waiting"
        self.ok.pair_review(rev)
        self.win.model.add_items([rev])
        self.dlg.queue.rebuild()
        self.assertNotIn(rev, self.dlg.queue.rows)
        self.assertIn(self.ok, self.dlg.queue.rows)
        from gui.window.conversions import queue_state
        self.assertNotEqual(queue_state([self.ok, rev])[0], "needed")  # its status doesn't count

    def test_every_column_resizable(self):
        from PySide6.QtWidgets import QHeaderView
        hh = self.dlg.table.horizontalHeader()
        for c in range(self.dlg.queue.columnCount()):
            self.assertEqual(hh.sectionResizeMode(c), QHeaderView.Interactive, c)
        self.dlg.table.setColumnWidth(0, 150)
        self.dlg._after_change()
        self.assertEqual(self.dlg.table.columnWidth(0), 150)  # the user's width stays

    def test_rows_columns_and_details(self):
        from gui.conversion_queue_dialog import C_CAT, C_PRESET, C_STATUS, C_DETAILS
        self.assertEqual(self.dlg.queue.rows, [self.ok, self.bad])  # 'do not convert' is not listed
        self.assertEqual(self._cell(self.bad, C_CAT), "Video")
        self.assertEqual(self._cell(self.bad, C_PRESET), "mov")
        self.assertEqual(self._cell(self.bad, C_STATUS), "Failed")
        self.assertIn("encoder", self._cell(self.bad, C_DETAILS))
        self.assertIn("1 failed", self.dlg.lbl_summary.text())

    def test_filter_failed(self):
        self.dlg.combo_filter.setCurrentText("Failed")
        self.assertEqual(self.dlg.queue.rows, [self.bad])

    def test_status_change_follows(self):
        self.bad.review_status = "processing 40%"
        self.win.model.update_item(self.bad)
        from gui.conversion_queue_dialog import C_STATUS
        self.assertEqual(self._cell(self.bad, C_STATUS), "Converting 40%")

    def test_thumbnail_same_as_spreadsheet_and_not_square(self):
        r = self.win.model.items.index(self.bad)
        sheet = self.win.model.data(self.win.model.index(r, 1), Qt.DecorationRole)
        mine = self.dlg.queue.data(self.dlg.queue.index(self.dlg.queue.row_of(self.bad), 0), Qt.DecorationRole)
        self.assertEqual(mine.cacheKey(), sheet.cacheKey())
        from gui.conversion_queue_dialog import C_THUMB
        from gui.spreadsheet_panel import ScalingDelegate
        self.assertIsInstance(self.dlg.table.itemDelegateForColumn(C_THUMB), ScalingDelegate)
        self.dlg.table.resizeColumnToContents(C_THUMB)
        h = self.dlg.table.verticalHeader().defaultSectionSize()
        self.assertGreater(self.dlg.table.columnWidth(C_THUMB), h * 1.4)  # 16:9, not square

    def test_context_menu_and_log(self):
        menus = []
        self.dlg._exec_menu = lambda m, p: menus.append(m)
        self.dlg.table.selectRow(self.dlg.queue.row_of(self.bad))
        self.dlg._on_context_menu(self.dlg.table.visualRect(self.dlg.queue.index(self.dlg.queue.row_of(self.bad), 1)).center())
        acts = {a.text(): a for a in menus[0].actions() if a.text()}
        self.assertTrue(acts["Show Log..."].isEnabled())
        acts["Show Log..."].trigger()
        log = self.dlg._log_dialogs[-1]
        self.assertIn("libx265", log.text.toPlainText())
        self.assertIn("ffmpeg ...", log.text.toPlainText())
        log.close()
        got = []
        self.dlg.convertAgainRequested.connect(got.append)
        acts["Convert Again (this item)"].trigger()
        self.assertEqual(got, [[self.bad]])

    def test_convert_again_in_app(self):
        calls = []
        self.win.start_review_conversions = lambda **kw: calls.append(kw)
        self.win.convert_again([self.bad, self.off])
        self.assertEqual(self.bad.review_status, "waiting")
        self.assertEqual(self.off.review_status, "do not convert")
        self.assertEqual(calls[0]["items"], [self.bad])
        self.assertTrue(calls[0]["force_overwrite"])
