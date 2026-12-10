"""Reveal in ftrack / AYON Overview / AYON Products: the URLs."""
import sys
import unittest
from unittest import mock

from logic import web_links as wl


class TestLinks(unittest.TestCase):
    def test_ayon(self):
        self.assertEqual(wl.ayon_url("https://ayon.x/", "BCV 000", "overview", "task", "abc"),
                         "https://ayon.x/projects/BCV%20000/overview?project=BCV+000&type=task&id=abc")
        self.assertEqual(wl.ayon_url("https://ayon.x", "p", "products", "version", "v1"),
                         "https://ayon.x/projects/p/products?project=p&type=version&id=v1")
        self.assertEqual(wl.ayon_url("https://ayon.x", "p", "products"), "https://ayon.x/projects/p/products")
        self.assertIsNone(wl.ayon_url("", "p", "overview"))
        self.assertIsNone(wl.ayon_url("https://ayon.x", "p", "browser"))

    def test_ftrack(self):
        self.assertEqual(wl.ftrack_id({"attrib": {"ftrackId": "f-1"}}), "f-1")
        self.assertEqual(wl.ftrack_id({"data": {"ftrackId": "f-2"}}), "f-2")
        self.assertEqual(wl.ftrack_id({"attrib": {}}), "")
        self.assertEqual(wl.ftrack_url("https://studio.ftrackapp.com/", "f-1"),
                         "https://studio.ftrackapp.com/#entityId=f-1&entityType=task&slideEntityId=f-1&slideEntityType=task"
                         "&itemId=projects&view=tasks")
        self.assertIsNone(wl.ftrack_url("https://studio.ftrackapp.com", ""))


try:
    from PySide6.QtWidgets import QApplication
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 needed")
class TestWindowReveal(unittest.TestCase):
    def test_reveal(self):
        QApplication.instance() or QApplication(sys.argv)
        from gui.main_window import MainWindow
        win = MainWindow()
        try:
            win.ayon_panel.combo_project.addItem("proj")
            win.ayon_panel.combo_project.setCurrentText("proj")
            creds = {"ayon_url": "https://ayon.x", "ftrack_url": "https://ft.x"}
            opened = []
            with mock.patch("logic.credentials.resolve", return_value=creds), \
                    mock.patch("PySide6.QtGui.QDesktopServices.openUrl", lambda u: opened.append(u.toString())):
                task = {"id": "t1", "name": "comp", "folderId": "f1", "attrib": {"ftrackId": "ft-task"}}
                win.reveal_in_web("overview", "task", "t1", task)
                win.reveal_in_web("products", "folder", "f1", {"id": "f1"})
                win.reveal_in_web("ftrack", "task", "t1", task)
                self.assertIsNone(win.reveal_in_web("ftrack", "folder", "f1", {"id": "f1", "attrib": {}}))
                # a version without its own ftrack id: its task
                win.ayon_panel.root_folders = [{"id": "f1", "tasks": [task], "children": []}]
                win.reveal_in_web("ftrack", "version", "v1", {"id": "v1", "task_id": "t1"})
            self.assertEqual(opened, [
                "https://ayon.x/projects/proj/overview?project=proj&type=task&id=t1",
                "https://ayon.x/projects/proj/products?project=proj&type=folder&id=f1",
                "https://ft.x/#entityId=ft-task&entityType=task&slideEntityId=ft-task&slideEntityType=task"
                "&itemId=projects&view=tasks",
                "https://ft.x/#entityId=ft-task&entityType=task&slideEntityId=ft-task&slideEntityType=task"
                "&itemId=projects&view=tasks"])
            # the menu entries
            from PySide6.QtWidgets import QMenu
            menu = QMenu()
            win.ayon_panel._add_reveal_actions(menu, "task", task)
            self.assertEqual([a.text() for a in menu.actions() if a.text()],
                             ["Reveal in Ftrack", "Reveal in AYON Overview", "Reveal in AYON Products"])
        finally:
            win.close()


if __name__ == "__main__":
    unittest.main()
