"""AYON panel: the Type column is 'Task'; task rows show 'name<newline>type' on two lines."""
import sys
import unittest

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

FOLDERS = [{"name": "sh010", "type": "Shot", "path": "/shots/sh010", "status": "",
            "tasks": [{"name": "comp", "type": "Compositing", "assignees": []}]}]


class TestTaskColumn(unittest.TestCase):
    def setUp(self):
        from gui.main_window import MainWindow
        self.win = MainWindow()
        self.panel = self.win.ayon_panel
        self.panel.set_hierarchy(FOLDERS)

    def tearDown(self):
        self.win.close()

    def test_header_and_search(self):
        from PySide6.QtCore import Qt
        self.assertEqual(self.panel.model.headerData(1, Qt.Horizontal), "Task")
        self.assertEqual(self.panel.search_combo.itemText(1), "Task")

    def test_task_cell_two_lines_and_row_fits(self):
        folder = self.panel.model.item(0, 0)
        self.assertEqual(self.panel.model.item(0, 1).text(), "Shot")
        task_cell = folder.child(0, 1)
        self.assertEqual(task_cell.text(), "comp\nCompositing")
        self.win.show()
        self.panel.tree.expandAll()
        QApplication.processEvents()
        t_idx = self.panel.proxy.mapFromSource(task_cell.index())
        f_idx = self.panel.proxy.mapFromSource(self.panel.model.item(0, 1).index())
        fm = self.panel.tree.fontMetrics()
        self.assertGreaterEqual(self.panel.tree.visualRect(t_idx).height(), 2 * fm.height())
        self.assertGreater(self.panel.tree.visualRect(t_idx).height(), self.panel.tree.visualRect(f_idx).height() - 1)

    def test_search_finds_task_type(self):
        self.panel.search_combo.setCurrentIndex(1)
        self.panel.search_edit.setText("Compositing")
        QApplication.processEvents()
        self.assertGreater(self.panel.proxy.rowCount(), 0)
