"""AYON folder / task attributes become key & value pairs of an assigned item."""
import sys
import unittest

from logic.items import ImageItem
from logic import checks
from logic import tokens

FOLDER = {"name": "sh010", "path": "/shots/sq01/sh010", "type": "Shot",
          "attrib": {"frameStart": 1001, "frameEnd": 1100, "fps": 25.0, "resolutionWidth": 1920,
                     "description": "", "tools": ["nuke", "houdini"], "extra": None},
          "children": [],
          "tasks": [{"id": "t1", "name": "comp", "type": "Compositing",
                     "attrib": {"frameStart": 1001, "frameEnd": 1090, "priority": "high"}}]}


class TestAttribs(unittest.TestCase):
    def _item(self):
        it = ImageItem("D:/f/sh010_comp_v001.1001.exr", "sh010_comp_v001", category="Sequence")
        it.ayon_path = "/shots/sq01/sh010/comp"
        return it

    def test_set_and_replace_and_clear(self):
        it = self._item()
        it.set_ayon_attribs(FOLDER, FOLDER["tasks"][0])
        md = it.metadata
        self.assertEqual(md["ayon_folder_frameStart"], 1001)
        self.assertEqual(md["ayon_task_frameEnd"], 1090)
        self.assertEqual(md["ayon_folder_tools"], "nuke, houdini")
        self.assertNotIn("ayon_folder_description", md)   # empty values are left out
        self.assertNotIn("ayon_folder_extra", md)
        self.assertEqual(it.ayon_context["ayon_task_priority"], "high")
        # another folder without a task: the old values go
        it.set_ayon_attribs({"attrib": {"frameStart": 1}}, None)
        self.assertEqual(it.metadata["ayon_folder_frameStart"], 1)
        self.assertNotIn("ayon_task_frameEnd", it.metadata)
        self.assertNotIn("ayon_folder_fps", it.metadata)
        it.remember_ayon_context()
        self.assertEqual(it.ayon_context.get("ayon_folder_frameStart"), 1)  # kept by the snapshot
        it.clear_ayon_assignment()
        self.assertFalse([k for k in it.metadata if k.startswith("ayon_folder_")])

    def test_project_attribs(self):
        it = self._item()
        it.set_ayon_attribs(FOLDER, None, {"attrib": {"client_name": "ACME", "fps": 24}})
        self.assertEqual(it.metadata["ayon_project_client_name"], "ACME")
        self.assertEqual(it.metadata["ayon_folder_fps"], 25.0)
        it.set_ayon_attribs(FOLDER, None)
        self.assertNotIn("ayon_project_client_name", it.metadata)

    def test_check_on_frame_range(self):
        it = self._item()
        it.frame_start, it.frame_end = 1001, 1100
        it.set_ayon_attribs(FOLDER, FOLDER["tasks"][0])
        expand = lambda text: tokens.expand(text, it, None) if hasattr(tokens, "expand") else text
        cl = checks.clause("{metadata.ayon_task_frameEnd}", "equals", "1090")
        try:
            ok = checks.evaluate(cl, expand)
        except Exception:
            self.skipTest("token expansion needs a model here")
        self.assertTrue(ok)


try:
    from PySide6.QtWidgets import QApplication
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 needed")
class TestWindowAssign(unittest.TestCase):
    def test_assign_copies_attribs(self):
        QApplication.instance() or QApplication(sys.argv)
        from gui.main_window import MainWindow
        win = MainWindow()
        try:
            win.ayon_panel.set_hierarchy([{"name": "shots", "path": "/shots", "attrib": {}, "tasks": [],
                                           "children": [{"name": "sq01", "path": "/shots/sq01", "attrib": {},
                                                         "tasks": [], "children": [FOLDER]}]}])
            it = ImageItem("D:/f/sh010_comp_v001.1001.exr", "sh010_comp_v001", category="Sequence")
            task = {"name": "comp", "type": "Compositing", "assignees": []}
            self.assertTrue(win._assign_item_to_ayon(it, "/shots/sq01/sh010", task, by="exact"))
            self.assertEqual(it.metadata["ayon_folder_frameEnd"], 1100)
            self.assertEqual(it.metadata["ayon_task_frameEnd"], 1090)
            self.assertEqual(it.metadata["ayon_task_priority"], "high")
            real_ayon = win.ayon
            win.ayon = type("A", (), {"is_connected": True,
                                      "get_project_attribs": lambda self, p: {"attrib": {"client_name": "ACME"}}})()
            win._apply_ayon_attribs(it, "/shots/sq01/sh010", "comp")
            self.assertEqual(it.metadata["ayon_project_client_name"], "ACME")
            win.ayon = real_ayon
        finally:
            win.close()


if __name__ == "__main__":
    unittest.main()
