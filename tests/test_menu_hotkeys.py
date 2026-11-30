"""Context menus show the hotkeys of their items; 'Rename... F2' does what F2 does."""
import sys
import unittest

from PySide6.QtCore import QPoint
from PySide6.QtGui import QContextMenuEvent
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from logic.items import ImageItem  # noqa: E402


def _texts(menu):
    out = []
    for a in menu.actions():
        out.append(a.text())
        if a.menu():
            out.extend(_texts(a.menu()))
    return out


class TestMenuHotkeys(unittest.TestCase):
    def setUp(self):
        from gui.main_window import MainWindow
        self.win = MainWindow()
        self.item = ImageItem("D:/FOOTAGE/sh010_plate_v003.exr", "sh010_plate", camel_case=False)
        self.win.model.add_items([self.item])
        QApplication.processEvents()
        self.thumb = self.win.thumb_area.item_to_thumb[self.item]
        self.thumb.setSelected(True)

    def tearDown(self):
        self.win.close()

    def _canvas_menu(self):
        menus = []
        self.win.thumb_area._exec_context_menu = lambda m, p: menus.append(m)
        self.win.thumb_area.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Mouse, QPoint(5, 5), QPoint(5, 5)))
        return menus[0]

    def test_canvas_menu_lists_hotkeys(self):
        texts = _texts(self._canvas_menu())
        for t in ("Rename...\tF2", "Enable/Disable Selected\tCtrl+D", "OS Open\tCtrl+O",
                  "Arrange\tAlt+A", "Add Text Note\tCtrl+N", "Add Backdrop\tAlt+N",
                  "Frame All\tZ", "Frame Selection\tF"):
            self.assertIn(t, texts)

    def test_canvas_rename_runs_f2(self):
        called = []
        self.win._on_f2_pressed = lambda: called.append(1)
        menu = self._canvas_menu()
        [a for a in menu.actions() if a.text().startswith("Rename...")][0].trigger()
        self.assertEqual(called, [1])

    def test_spreadsheet_menu_lists_hotkeys(self):
        sp = self.win.spreadsheet
        menus = []
        sp._exec_context_menu = lambda m, p: menus.append(m)
        sp.table.selectRow(0)
        sp._on_context_menu(QPoint(5, 5))
        texts = _texts(menus[0])
        self.assertIn("Rename...\tF2", texts)
        self.assertIn("Enable/Disable Selected\tCtrl+D", texts)


class TestLabelToolsSubmenu(TestMenuHotkeys):
    LABEL_TOOLS = ["Sequence Rename...", "Reset Label", "Add Prefix...", "Add Suffix...",
                   "Search and Replace...", "Trim to Length...", "Trim Right...", "Trim Left..."]

    def test_canvas_label_tools(self):
        menu = self._canvas_menu()
        top = [a.text() for a in menu.actions()]
        subs = {a.text(): a.menu() for a in menu.actions() if a.menu()}
        self.assertIn("Label Tools", subs)
        inside = [a.text() for a in subs["Label Tools"].actions() if a.text()]
        self.assertEqual(inside, self.LABEL_TOOLS)
        for t in self.LABEL_TOOLS:
            self.assertNotIn(t, top)
        self.assertLess(top.index("Rename...\tF2"), top.index("Label Tools"))

    def test_label_tool_emits_action(self):
        got = []
        self.win._on_label_action = lambda a, d: got.append(a)
        self.win.thumb_area.label_action_requested.disconnect()
        self.win.thumb_area.label_action_requested.connect(lambda a, d: got.append(a))
        menu = self._canvas_menu()
        sub = [a.menu() for a in menu.actions() if a.menu() and a.text() == "Label Tools"][0]
        [a for a in sub.actions() if a.text() == "Trim Left..."][0].trigger()
        self.assertEqual(got, ["trim_left"])

    def test_spreadsheet_label_tools(self):
        sp = self.win.spreadsheet
        menus = []
        sp._exec_context_menu = lambda m, p: menus.append(m)
        sp.table.selectRow(0)
        sp._on_context_menu(QPoint(5, 5))
        subs = {a.text(): a.menu() for a in menus[0].actions() if a.menu()}
        inside = [a.text() for a in subs["Label Tools"].actions() if a.text()]
        self.assertEqual(inside, self.LABEL_TOOLS[1:])


class TestFrameActions(TestMenuHotkeys):
    def test_frame_actions_call_canvas(self):
        calls = []
        self.win.thumb_area.frame_all = lambda: calls.append("all")
        self.win.thumb_area.frame_selection = lambda: calls.append("sel")
        menu = self._canvas_menu()
        acts = {a.text(): a for a in menu.actions()}
        acts["Frame All\tZ"].trigger()
        acts["Frame Selection\tF"].trigger()
        self.assertEqual(calls, ["all", "sel"])

    def test_frame_selection_disabled_without_selection(self):
        self.win.thumb_area.scene.clearSelection()
        acts = {a.text(): a for a in self._canvas_menu().actions()}
        self.assertFalse(acts["Frame Selection\tF"].isEnabled())
        self.assertTrue(acts["Frame All\tZ"].isEnabled())
