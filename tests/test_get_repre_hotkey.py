"""Ctrl+G: Get Repre of the lowest level selected in the AYON panel."""
import sys
import unittest

from PySide6.QtCore import Qt, QItemSelectionModel
from PySide6.QtGui import QStandardItem
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from gui.main_window import MainWindow  # noqa: E402

FOLDERS = [
    {"name": "sh0010", "type": "Shot", "path": "/shots/sh0010", "id": "F1",
     "tasks": [{"name": "comp", "type": "Compositing", "folderId": "F1", "id": "T1"}], "children": []},
]


class TestGetRepre(unittest.TestCase):
    def setUp(self):
        self.win = MainWindow()
        self.p = self.win.ayon_panel
        if self.p.btn_assigned_only.isChecked():
            self.p.btn_assigned_only.setChecked(False)  # every folder listed
        self.p.proxy.setFilterRegularExpression("")
        self.p.proxy._assigned_only = False
        self.p.set_hierarchy(FOLDERS)
        self.got = []
        self.p.get_folder_repres_requested.connect(lambda f: self.got.append(("folder", f)))
        self.p.get_task_repre_requested.connect(lambda t: self.got.append(("task", t)))
        self.p.get_product_repre_requested.connect(lambda p: self.got.append(("product", p)))
        self.p.get_repre_repre_requested.connect(lambda r: self.got.append(("representation", r)))

    def tearDown(self):
        self.win.close()

    def _select_tree(self, want_task):
        def walk(parent):
            for r in range(self.p.proxy.rowCount(parent)):
                idx = self.p.proxy.index(r, 0, parent)
                d = self.p.proxy.mapToSource(idx).data(Qt.UserRole) or {}
                if ("folderId" in d) == want_task and d:
                    return idx
                found = walk(idx)
                if found is not None:
                    return found
            return None
        from PySide6.QtCore import QModelIndex
        idx = walk(QModelIndex())
        self.assertIsNotNone(idx)
        self.p.tree.selectionModel().select(idx, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)

    def test_levels(self):
        self.assertEqual(self.p.get_repre_for_selection(), "")
        self._select_tree(want_task=False)
        self.assertEqual(self.p.get_repre_for_selection(), "folder")
        self._select_tree(want_task=True)
        self.assertEqual(self.p.get_repre_for_selection(), "task")
        # a product selected: the product, not the task
        self.p.product_model.clear()
        it = QStandardItem("plateMain")
        it.setData({"name": "plateMain", "version_id": "V1"}, Qt.UserRole)
        self.p.product_model.appendRow([it])
        self.p.product_view.selectionModel().select(self.p.product_model.index(0, 0),
                                                    QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
        self.assertEqual(self.p.get_repre_for_selection(), "product")
        # a representation selected: the representation
        self.p.repre_model.clear()
        r = QStandardItem("exr")
        r.setData({"name": "exr", "id": "R1"}, Qt.UserRole)
        self.p.repre_model.appendRow([r])
        self.p.repre_view.selectionModel().select(self.p.repre_model.index(0, 0),
                                                  QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
        self.got.clear()
        self.win._on_get_repre_pressed()
        self.assertEqual([k for k, _ in self.got], ["representation"])
        self.assertEqual(self.win.shortcut_get_repre.key().toString(), "Ctrl+G")


if __name__ == "__main__":
    unittest.main()
