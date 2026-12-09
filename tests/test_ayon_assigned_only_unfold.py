"""AYON panel: with Assigned Only the (filtered) tree is always fully unfolded."""
import sys
import unittest

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from gui.ayon_panel import AyonPanel  # noqa: E402


def _tree():
    task = {"id": "t1", "name": "comp", "type": "Compositing", "folderId": "f3", "assignees": []}
    sh = {"id": "f3", "name": "sh010", "path": "/shots/sq01/sh010", "type": "Shot", "tasks": [task], "children": []}
    sq = {"id": "f2", "name": "sq01", "path": "/shots/sq01", "type": "Sequence", "tasks": [], "children": [sh]}
    return [{"id": "f1", "name": "shots", "path": "/shots", "type": "Folder", "tasks": [],
             "children": [sq, {"id": "f4", "name": "other", "path": "/other", "type": "Folder",
                               "tasks": [], "children": []}]}]


class TestAssignedOnlyUnfold(unittest.TestCase):
    def setUp(self):
        self.p = AyonPanel()
        self.p.set_hierarchy(_tree())

    def tearDown(self):
        self.p.deleteLater()

    def _all_expanded(self):
        tree, model = self.p.tree, self.p.tree.model()
        out = []

        def walk(parent):
            for r in range(model.rowCount(parent)):
                idx = model.index(r, 0, parent)
                if model.rowCount(idx):
                    out.append(tree.isExpanded(idx))
                    walk(idx)
        walk(self.p.tree.rootIndex())
        return out

    def _task_path(self):
        found = []

        def walk(item):
            for r in range(item.rowCount()):
                ch = item.child(r, 0)
                d = ch.data(0x0100) if ch else None
                if d and "full_ayon_path" in d:
                    found.append(d["full_ayon_path"])
                if ch:
                    walk(ch)
        walk(self.p.model.invisibleRootItem())
        return found[0]

    def test_unfolded_on_toggle_and_on_new_assignments(self):
        path = self._task_path()
        self.p.update_assigned_status({path})
        self.p.tree.collapseAll()
        self.p.btn_assigned_only.setChecked(True)
        exp = self._all_expanded()
        self.assertTrue(exp and all(exp))
        # the user folds it, then an assignment changes: unfolded again
        self.p.tree.collapseAll()
        self.p.update_assigned_status({path})
        exp = self._all_expanded()
        self.assertTrue(exp and all(exp))
        # a refresh of the hierarchy keeps it unfolded
        self.p.set_hierarchy(_tree())
        self.p.update_assigned_status({path})
        exp = self._all_expanded()
        self.assertTrue(exp and all(exp))


if __name__ == "__main__":
    unittest.main()
