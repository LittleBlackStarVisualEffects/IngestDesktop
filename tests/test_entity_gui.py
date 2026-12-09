"""AYON panel > Create: the Add Folder dialog (single / sequence), and the window flow:
ask for a template, create (ftrack or AYON), refresh."""
import sys
import time
import unittest
from unittest import mock

from PySide6.QtWidgets import QApplication, QDialog

app = QApplication.instance() or QApplication(sys.argv)

from gui.entity_dialogs import AddFolderDialog, ApplyTemplateDialog, ManageTemplatesDialog  # noqa: E402
from logic import entity_create as ec  # noqa: E402

HIER = [{"id": "f1", "name": "sq020", "path": "/sq020", "type": "Sequence", "tasks": [],
         "children": [{"id": "f2", "name": "sq020_sh010", "path": "/sq020/sq020_sh010", "type": "Shot",
                       "tasks": [{"name": "comp", "type": "Compositing"}], "children": []}]}]


class TestAddFolderDialog(unittest.TestCase):
    def test_single_and_sequence(self):
        dlg = AddFolderDialog("PRJ", "sq020", ["sq020", "sq020/sq020_sh010"], ["Folder", "Shot"])
        self.assertEqual(dlg.parent_path(), "sq020")
        self.assertEqual(dlg.type_combo.currentText(), "Shot")   # default type
        no_shot = AddFolderDialog("PRJ", "", [], ["Folder", "Asset"])   # no Shot type: the first one
        self.assertEqual(no_shot.type_combo.currentText(), "Folder")
        self.assertFalse(dlg.btn_create.isEnabled())
        dlg.label_edit.setText("sq020_sh200")
        self.assertEqual(dlg.names(), ["sq020_sh200"])
        self.assertTrue(dlg.btn_create.isEnabled())
        dlg.sequence_check.setChecked(True)
        dlg.first_edit.setText("sh200")
        dlg.second_edit.setText("sh210")
        dlg.count_spin.setValue(10)
        dlg.prefix_check.setChecked(True)
        names = dlg.names()
        self.assertEqual((names[0], names[-1], len(names)), ("sq020_sh200", "sq020_sh290", 10))
        self.assertIn("sq020_sh200, sq020_sh210, sq020_sh220 ... sq020_sh290", dlg.lbl_example.text())
        self.assertEqual(dlg.btn_create.text(), "✓ Create 10 folders")
        got = []
        dlg.create_requested.connect(lambda p, n, t, tpl: got.append((p, n, t, tpl)))
        dlg.type_combo.setCurrentText("Shot")
        dlg.more_check.setChecked(True)
        dlg._on_create()
        self.assertEqual(got[0][0], "sq020")
        self.assertEqual(got[0][2], "Shot")
        self.assertEqual(len(got[0][1]), 10)
        self.assertIsNone(got[0][3])                       # (no template)

    def test_template_choice(self):
        t = ec.normalize_template({"name": "Shot", "tasks": [{"name": "comp", "type": "Compositing"}]})
        dlg = AddFolderDialog("PRJ", "", [], ["Folder"], templates=[t])
        self.assertIsNone(dlg.template())
        dlg.template_combo.setCurrentIndex(1)
        self.assertEqual(dlg.template()["name"], "Shot")
        no_templates = AddFolderDialog("PRJ", "", [], ["Folder"])
        self.assertFalse(no_templates.template_combo.isEnabled())

    def test_bad_name_blocks(self):
        dlg = AddFolderDialog("PRJ", "", [], ["Folder"])
        dlg.label_edit.setText("bad name")
        self.assertFalse(dlg.btn_create.isEnabled())


class TestTemplateDialogs(unittest.TestCase):
    def test_apply_choice_and_manage(self):
        t = ec.normalize_template({"name": "Shot", "tasks": [{"name": "comp", "type": "Compositing"}]})
        dlg = ApplyTemplateDialog([t], ["sq020/sh200"], ask_mode=True)
        dlg.rb_skip.setChecked(True)
        self.assertEqual(dlg.choice()[1:], ("skip", True, True))
        m = ManageTemplatesDialog([t])
        m.editor.setPlainText('{"name": "Shot2", "tasks": [{"name": "lgt", "type": "Lighting"}]}')
        m._keep_edit()
        self.assertEqual(m.templates[0]["name"], "Shot2")
        m.editor.setPlainText("{nope")
        m._keep_edit()
        self.assertIn("Not valid JSON", m.lbl_error.text())
        m._delete()
        self.assertEqual(m.templates, [])


class TestWindowFlow(unittest.TestCase):
    def setUp(self):
        from gui.main_window import MainWindow
        self.win = MainWindow()
        self.win.ayon_panel.combo_project.addItem("PRJ")
        self.win.ayon_panel.combo_project.setCurrentText("PRJ")
        self.win.ayon_panel.set_hierarchy(HIER)
        self.win.config["entity_templates"] = [{"name": "Shot", "scope": "studio",
                                                "tasks": [{"name": "comp", "type": "Compositing"}],
                                                "folders": [{"name": "plates", "type": "Folder"}]}]
        self.win.save_config = lambda *a, **k: None

    def tearDown(self):
        # never destroy a running thread (Qt aborts the process)
        for name in ("_entity_worker", "_sync_wait"):
            t = getattr(self.win, name, None)
            if t is not None and hasattr(t, "wait"):
                try:
                    t.wait(5000)
                except TypeError:
                    pass
        self.win.close()

    def _wait(self, cond, secs=5):
        end = time.time() + secs
        while time.time() < end and not cond():
            app.processEvents()
            time.sleep(0.02)

    def test_create_with_template_in_ayon(self):
        api = mock.Mock()
        api.create_folder.side_effect = ["n1", "n2", "n3", "n4"]
        orig = ec.AyonBackend.__init__

        def init(be, project, api_=None, existing=None):
            orig(be, project, api=api, existing=existing)
        with mock.patch.object(ec, "ftrack_session", return_value=(None, "ftrack is not set up")), \
                mock.patch.object(ec.AyonBackend, "__init__", init), \
                mock.patch.object(self.win, "refresh_ayon_async") as refresh:
            tpl = self.win._entity_templates()[0]       # picked in the Add Folder dialog
            self.win._create_folders("sq020", ["sq020_sh010", "sq020_sh020", "sq020_sh030"], "Shot", tpl)
            self._wait(lambda: refresh.called)
        # sh010 exists: skipped; 2 shots + their "plates" folders; comp on the 2 shots and none on plates
        names = [c[0][1] for c in api.create_folder.call_args_list]
        self.assertEqual(sorted(names), ["plates", "plates", "sq020_sh020", "sq020_sh030"])
        self.assertEqual(api.create_task.call_count, 2)
        api.create_folder.assert_any_call("PRJ", "sq020_sh020", folder_type="Shot", parent_id="f1")

    def test_ftrack_waits_for_sync(self):
        backend = mock.Mock()
        backend.name = "ftrack"
        backend.create_folder.side_effect = lambda p, n, t: f"{p}/{n}".strip("/")
        with mock.patch.object(ec, "ftrack_session", return_value=(object(), "")), \
                mock.patch.object(ec, "FtrackBackend", return_value=backend), \
                mock.patch("gui.window.entities.SyncWaitThread") as wait_cls:
            self.win._create_folders("sq020", ["sq020_sh200"], "Shot")
            self._wait(lambda: wait_cls.called)
        self.assertEqual(wait_cls.call_args[0][1], ["sq020/sq020_sh200"])
        backend.commit.assert_called_once()

    def test_sync_wait_thread(self):
        from gui.window.entities import SyncWaitThread
        seen = {"n": 0}

        def get(project, path, fields=None):
            seen["n"] += 1
            return {"id": "x"} if seen["n"] > 1 else None
        t = SyncWaitThread("PRJ", ["a/b"], get_folder=get, timeout=5, step=0.01)
        got = []
        t.done.connect(lambda f, w: got.append((f, w)))
        t.start()
        self._wait(lambda: got)
        t.wait(5000)
        self.assertEqual(got, [(1, 1)])

    def test_sync_wait_includes_tasks(self):
        """A template that only adds tasks: the refresh waits until AYON has the tasks."""
        from gui.window.entities import SyncWaitThread
        calls = {"n": 0}

        def get_task(project, folder_id, name, fields=None):
            calls["n"] += 1
            return {"id": "t"} if calls["n"] > 2 else None   # the sync brings the task later
        t = SyncWaitThread("PRJ", [], tasks=[("sq020/sh010", "lgt")], timeout=5, step=0.01,
                           get_folder=lambda p, path, fields=None: {"id": "f"}, get_task=get_task)
        got = []
        t.done.connect(lambda f, w: got.append((f, w)))
        t.start()
        self._wait(lambda: got)
        t.wait(5000)
        self.assertEqual(got, [(1, 1)])
        self.assertEqual(calls["n"], 3)

    def test_ftrack_tasks_only_waits_for_tasks(self):
        backend = mock.Mock()
        backend.name = "ftrack"
        with mock.patch.object(ec, "ftrack_session", return_value=(object(), "")), \
                mock.patch.object(ec, "FtrackBackend", return_value=backend), \
                mock.patch("gui.window.entities.SyncWaitThread") as wait_cls:
            self.win._run_entity_ops([("task", "sq020/sq020_sh010", "lgt", "Lighting")], "1 task(s)")
            self._wait(lambda: wait_cls.called)
        self.assertEqual(wait_cls.call_args[0][1], [])
        self.assertEqual(wait_cls.call_args[1]["tasks"], [("sq020/sq020_sh010", "lgt")])

    def test_refresh_while_refreshing_runs_again(self):
        real = getattr(self.win, "_conn_thread", None)
        if real is not None:
            real.wait(10000)   # the window's own connection thread: never drop it while it runs
        self._keep = real
        thread = mock.Mock()
        thread.isRunning.return_value = True
        self.win._conn_thread = thread
        self.win.refresh_ayon_async()
        self.assertTrue(self.win._ayon_refresh_again)
        thread.isRunning.return_value = False
        with mock.patch.object(self.win, "_later") as later:
            self.win._on_ayon_refreshed(False, [])
        later.assert_called_once_with(self.win.refresh_ayon_async)

    def test_create_template_from_folder(self):
        from gui.entity_dialogs import CreateTemplateDialog
        # plain functions, not MagicMocks: PySide crashes connecting signals on a class with mocks
        with mock.patch.object(CreateTemplateDialog, "exec", lambda self: QDialog.Accepted), \
                mock.patch.object(CreateTemplateDialog, "values", lambda self: ("Seq", "PRJ", False, True)):
            self.win._on_create_template(self.win.ayon_panel.folder_by_path("sq020"))
        t = [x for x in self.win.config["entity_templates"] if x["name"] == "Seq"][0]
        self.assertEqual((t["scope"], t["folders"][0]["name"]), ("PRJ", "sq020_sh010"))


if __name__ == "__main__":
    unittest.main()
