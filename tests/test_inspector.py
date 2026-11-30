"""Inspector: keys/values of one item, search, and the context-menu entry."""
import sys
import unittest

from PySide6.QtCore import QPoint
from PySide6.QtGui import QContextMenuEvent
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from logic.inspector import item_rows, matches  # noqa: E402
from logic.items import ImageItem  # noqa: E402


def _item(name="sh010_plate"):
    return ImageItem(f"D:/FOOTAGE/{name}_v003.exr", name, camel_case=False,
                     metadata={"width": 1920, "height": 1080, "timecode": "01:00:00:00"})


class TestData(unittest.TestCase):
    def test_rows_have_tokens_metadata_fields(self):
        rows = item_rows(_item())
        keys = {k: v for _g, k, v in rows}
        self.assertEqual(keys["{label}"], "sh010_plate")
        self.assertEqual(keys["{metadata.width}"], "1920")
        self.assertEqual(keys["file_path"], "D:/FOOTAGE/sh010_plate_v003.exr")
        self.assertIn("{ayon_path}", keys)  # empty values are listed too

    def test_search(self):
        row = ("Metadata", "{metadata.timecode}", "01:00:00:00")
        self.assertTrue(matches(row, "TIMECODE"))
        self.assertTrue(matches(row, "01:00 metadata"))
        self.assertFalse(matches(row, "width"))
        self.assertFalse(matches(("Token", "{ayon_path}", ""), "", hide_empty=True))


class TestDialog(unittest.TestCase):
    def test_filter_and_copy(self):
        from gui.inspector_dialog import InspectorDialog
        dlg = InspectorDialog()
        dlg.show_item(_item())
        total = len(dlg.rows)
        dlg.search.setText("1920")
        self.assertEqual([r[1] for r in dlg.visible_rows()], ["{metadata.width}"])
        self.assertEqual(dlg.lbl_count.text(), f"1 / {total}")
        r = [i for i, row in enumerate(dlg.rows) if row[1] == "{metadata.width}"][0]
        dlg.table.selectRow(r)
        dlg.copy_selected()
        self.assertEqual(QApplication.clipboard().text(), "{metadata.width}=1920")
        dlg.search.setText("")
        dlg.chk_hide_empty.setChecked(True)
        self.assertTrue(all(v for _g, _k, v in dlg.visible_rows()))


class TestMenus(unittest.TestCase):
    def setUp(self):
        from gui.main_window import MainWindow
        self.win = MainWindow()
        self.a, self.b = _item("sh010"), _item("sh020")
        self.win.model.add_items([self.a, self.b])
        QApplication.processEvents()

    def tearDown(self):
        self.win.close()

    def _canvas_action(self):
        menus = []
        self.win.thumb_area._exec_context_menu = lambda m, p: menus.append(m)
        self.win.thumb_area.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Mouse, QPoint(5, 5), QPoint(5, 5)))
        return [a for a in menus[0].actions() if a.text().startswith("Inspector...")][0]

    def test_canvas_one_item_only(self):
        ta = self.win.thumb_area
        ta.item_to_thumb[self.a].setSelected(True)
        ta.item_to_thumb[self.b].setSelected(True)
        self.assertFalse(self._canvas_action().isEnabled())
        ta.item_to_thumb[self.b].setSelected(False)
        act = self._canvas_action()
        self.assertTrue(act.isEnabled())
        act.trigger()
        self.assertTrue(self.win._inspector.isVisible())
        self.assertIs(self.win._inspector.item, self.a)
        self.win._inspector.close()

    def test_spreadsheet_one_row_only(self):
        sp = self.win.spreadsheet
        menus = []
        sp._exec_context_menu = lambda m, p: menus.append(m)
        sp.table.selectRow(1)
        sp._on_context_menu(QPoint(5, 5))
        act = [a for a in menus[0].actions() if a.text().startswith("Inspector...")][0]
        self.assertTrue(act.isEnabled())
        act.trigger()
        self.assertIs(self.win._inspector.item, self.b)
        self.win._inspector.close()


class TestHotkey(TestMenus):
    def test_ctrl_i_opens_for_one_item(self):
        ta = self.win.thumb_area
        self.win.spreadsheet.table.clearSelection()
        ta.item_to_thumb[self.a].setSelected(True)
        ta.item_to_thumb[self.b].setSelected(True)
        logs = []
        self.win.log_message = lambda m, level="info": logs.append(m)
        self.win._on_inspector_pressed()
        self.assertIsNone(getattr(self.win, "_inspector", None))
        self.assertTrue(any("exactly one" in m for m in logs))
        self.win.spreadsheet.table.clearSelection()
        ta.scene.clearSelection()
        self.win.spreadsheet.table.selectRow(1)
        self.win._on_inspector_pressed()
        self.assertIs(self.win._inspector.item, self.b)
        self.win._inspector.close()

    def test_shortcut_and_menu_label(self):
        self.assertEqual(self.win.shortcut_inspector.key().toString(), "Ctrl+I")
        self.win.thumb_area.item_to_thumb[self.a].setSelected(True)
        menus = []
        self.win.thumb_area._exec_context_menu = lambda m, p: menus.append(m)
        self.win.thumb_area.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Mouse, QPoint(5, 5), QPoint(5, 5)))
        self.assertIn("Inspector...\tCtrl+I", [a.text() for a in menus[0].actions()])
