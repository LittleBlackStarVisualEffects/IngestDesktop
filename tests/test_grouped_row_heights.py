"""Show Grouped: every row's content has the same height; a group's first row only adds a gap."""
import sys
import unittest

from PySide6.QtWidgets import QApplication, QStyleOptionViewItem

app = QApplication.instance() or QApplication(sys.argv)

from logic.items import ImageItem  # noqa: E402


class TestGroupedRows(unittest.TestCase):
    def setUp(self):
        from gui.main_window import MainWindow
        self.win = MainWindow()
        self.sp = self.win.spreadsheet
        self.items = [ImageItem(f"D:/F/shot{i}.exr", f"shot{i}", category="Still", camel_case=False)
                      for i in range(3)]
        for it, g in zip(self.items, (0, 0, 1)):
            it.group_index = g
        self.win.model.show_grouped = True
        self.win.model.add_items(self.items)

    def tearDown(self):
        self.win.close()

    def test_heights_reapplied_after_model_change(self):
        QApplication.processEvents()  # the scheduled re-apply after rowsInserted
        h = self.sp.table.verticalHeader().defaultSectionSize()
        self.assertEqual(self.sp.table.rowHeight(1), h)
        self.assertEqual(self.sp.table.rowHeight(2), h + h // 2)  # new group: content + gap
        # the group changes without any height update -> the next model signal fixes it
        self.items[1].group_index = 1
        self.win.model.layoutChanged.emit()
        QApplication.processEvents()
        self.assertEqual(self.sp.table.rowHeight(1), h + h // 2)
        self.assertEqual(self.sp.table.rowHeight(2), h)

    def test_no_gap_drawn_when_row_not_enlarged(self):
        from gui.spreadsheet_panel import ScalingDelegate
        from PySide6.QtGui import QImage, QPainter
        from PySide6.QtCore import QRect
        h = self.sp.table.verticalHeader().defaultSectionSize()
        d = ScalingDelegate(self.sp.table)
        idx = self.sp.table.model().index(2, 2)
        opt = QStyleOptionViewItem()
        opt.widget = self.sp.table
        opt.rect = QRect(0, 0, 200, h)  # group start, but still the plain height
        img = QImage(200, h, QImage.Format_ARGB32)
        img.fill(0)
        p = QPainter(img)
        d.paint(p, opt, idx)
        p.end()
        # no dark gap band painted at the top
        self.assertNotEqual(img.pixelColor(100, 1).name(), "#111111")

    def test_thumbnail_width_uses_content_height(self):
        from gui.spreadsheet_panel import ScalingDelegate
        QApplication.processEvents()
        h = self.sp.table.verticalHeader().defaultSectionSize()
        d = ScalingDelegate(self.sp.table, is_thumb_col=True)
        opt = QStyleOptionViewItem()
        opt.widget = self.sp.table
        from PySide6.QtGui import QPixmap
        pm = QPixmap(160, 90)
        self.items[2].thumbnail = pm
        size = d.sizeHint(opt, self.sp.table.model().index(2, 1))
        self.assertEqual(size.height(), h)
