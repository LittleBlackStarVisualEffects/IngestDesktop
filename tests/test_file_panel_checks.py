"""File panel: files whose preset checks failed get the messages as tooltip and a thin
red (error) / orange (warning) frame while not selected."""
import sys
import unittest

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QApplication, QStyle, QStyleOptionViewItem

app = QApplication.instance() or QApplication(sys.argv)

from gui.filter_panel import FilterPanel, CheckFrameDelegate, CHECK_ROLE, CHECK_COLORS  # noqa: E402
from logic.image_model import ImageTableModel  # noqa: E402
from logic.items import ImageItem  # noqa: E402


class _Idx:
    def column(self):
        return 0


class TestFilePanelChecks(unittest.TestCase):
    def test_role_and_tooltip(self):
        fp = FilterPanel(ImageTableModel())
        p = fp.proxy
        err, warn, ok = ImageItem("c:/x/a.exr"), ImageItem("c:/x/b.exr"), ImageItem("c:/x/c.exr")
        err.check_errors = ["a: codec wrong"]
        warn.check_warnings = ["b: not 1080p"]
        paths = {"c:/x/a.exr": err, "c:/x/b.exr": warn, "c:/x/c.exr": ok}
        current = {}
        p._path_to_item = paths
        p.mapToSource = lambda i: i
        p._get_item_info = lambda src: (current["path"], False, False)
        p._partners = {}
        for path, state in (("c:/x/a.exr", "error"), ("c:/x/b.exr", "warning"), ("c:/x/c.exr", None)):
            current["path"] = path
            self.assertEqual(p.data(_Idx(), CHECK_ROLE), state)
        current["path"] = "c:/x/a.exr"
        self.assertEqual(p.data(_Idx(), Qt.ToolTipRole), "Error: a: codec wrong")

    def _paint(self, state, selected=False):
        model = QStandardItemModel()
        it = QStandardItem("a.exr")
        it.setData(state, CHECK_ROLE)
        model.appendRow(it)
        img = QImage(120, 20, QImage.Format_RGB32)
        img.fill(QColor("#000000"))
        opt = QStyleOptionViewItem()
        opt.rect = QRect(0, 0, 120, 20)
        if selected:
            opt.state |= QStyle.State_Selected
        painter = QPainter(img)
        CheckFrameDelegate().paint(painter, opt, model.index(0, 0))
        painter.end()
        return img.pixelColor(0, 10).name()

    def test_frame(self):
        self.assertEqual(self._paint("error"), CHECK_COLORS["error"])
        self.assertEqual(self._paint("warning"), CHECK_COLORS["warning"])
        self.assertNotEqual(self._paint("error", selected=True), CHECK_COLORS["error"])
        self.assertNotEqual(self._paint(None), CHECK_COLORS["error"])


if __name__ == "__main__":
    unittest.main()
