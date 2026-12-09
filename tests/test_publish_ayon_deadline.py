"""Publish Ayon Deadline: CSV split by group, one Traypublisher job per group, one batch."""
import os
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest import mock

from logic import deadline_publish as dp


def _it(label, key, main=None):
    return SimpleNamespace(label=label, group_key=key, pair_main=main)


class TestSplit(unittest.TestCase):
    def test_split_and_reviews(self):
        a, b = _it("a_exr", "sh010lgtbeautyv48"), _it("b_exr", "sh010lgtutilsv48")
        a_mp4 = _it("a_mp4", "", main=a)            # paired review: with its main file
        lone1, lone2 = _it("x", ""), _it("y", "")   # no group: each alone
        g = dp.split_by_group([a, b, a_mp4, lone1, lone2])
        self.assertEqual(list(g.values())[0], [a, a_mp4])
        self.assertEqual(len(g), 4)
        paths = dp.part_paths("D:/csv", "ayon_ingest_1", list(g))
        self.assertTrue(paths[0].endswith("ayon_ingest_1_g001_sh010lgtbeautyv48.csv"))
        self.assertEqual(dp.safe_name("/shots/a b:c"), "shots_a_b_c")

    def test_job(self):
        install = {"traypublisher_path": "C:/ayon/ayon_console.exe", "deadline_pool": "all",
                   "deadline_group": "2d", "deadline_publish_group": "publish",
                   "deadline_publish_console": "//srv/ayon/ayon_console.exe"}
        job, plugin, cmd = dp.publish_job("//srv/csv/g1.csv", "proj", {}, install, "AYON publish g1", "batch 1",
                                          ["EnvironmentKeyValue0=FTRACK_SERVER=x"])
        self.assertIn("BatchName=batch 1", job)
        self.assertIn("Group=publish", job)
        self.assertNotIn("Group=2d", job)
        self.assertIn("Pool=all", job)
        self.assertIn("EnvironmentKeyValue0=FTRACK_SERVER=x", job)
        self.assertIn("Executable=\\\\srv\\ayon\\ayon_console.exe", plugin)
        _j, plugin2, _c = dp.publish_job("a.csv", "p", {}, {"traypublisher_path": "C:/AYON 1.6.3/ayon_console.exe"},
                                         "n", "b")
        self.assertIn("Executable=C:\\AYON 1.6.3\\ayon_console.exe", plugin2)
        args = next(l for l in plugin if l.startswith("Arguments="))
        self.assertIn("ingestcsv", args)
        self.assertIn("//srv/csv/g1.csv", args)
        self.assertIn("--project proj", args)

    def test_env(self):
        creds = {"ayon_url": "https://ayon.x/", "ayon_key": "AK", "ayon_user": "jiri", "ftrack_url": "u",
                 "ftrack_user": "me",
                 "ftrack_key": "k"}
        self.assertEqual(dp.job_env_lines({}, False, credentials=creds),
                         ["EnvironmentKeyValue0=AYON_HEADLESS_MODE=1",
                          "EnvironmentKeyValue1=AYON_SERVER_URL=https://ayon.x"])
        lines = dp.job_env_lines({}, True, credentials=creds)
        self.assertIn("EnvironmentKeyValue2=AYON_USERNAME=jiri", lines)
        self.assertIn("EnvironmentKeyValue3=AYON_API_KEY=AK", lines)
        self.assertIn("EnvironmentKeyValue6=FTRACK_API_KEY=k", lines)
        from logic.settings import value
        self.assertTrue(value({}, "deadline_publish_pass_ftrack"))   # on by default

    def test_output_directory(self):
        job, _p, _c = dp.publish_job("a.csv", "p", {}, {}, "n", "b", output_dir=r"P:\proj\publish\v001")
        self.assertIn(r"OutputDirectory0=P:\proj\publish\v001", job)
        job, _p, _c = dp.publish_job("a.csv", "p", {}, {}, "n", "b")
        self.assertFalse([l for l in job if l.startswith("OutputDirectory")])

    def test_timeout(self):
        job, _p, _c = dp.publish_job("a.csv", "p", {}, {}, "n", "b")
        self.assertIn("TaskTimeoutMinutes=60", job)
        job, _p, _c = dp.publish_job("a.csv", "p", {}, {"deadline_publish_timeout": 0}, "n", "b")
        self.assertFalse([l for l in job if l.startswith("TaskTimeout")])

    def test_farm_result(self):
        self.assertEqual(dp.farm_result(["a", "b"], None, None), ("running", 0, 0))
        self.assertEqual(dp.farm_result(["a", "b"], set(), {"a"}), ("running", 1, 0))
        self.assertEqual(dp.farm_result(["a", "b"], {"b"}, {"a"}), ("done", 1, 1))


try:
    from PySide6.QtWidgets import QApplication
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 needed")
class TestWindow(unittest.TestCase):
    def test_submit_and_finish(self):
        app = QApplication.instance() or QApplication(sys.argv)
        from gui.main_window import MainWindow
        from logic.items import ImageItem
        win = MainWindow()
        tmp = tempfile.mkdtemp(prefix="ayon_dl_")
        try:
            win.secrets["ingest_log_folder"] = tmp
            win.secrets["per_project_logging"] = False
            win.secrets["deadline_publish_csv_folder"] = ""
            win.config["deadline_publish_farm_check"] = False
            win.ayon_panel.combo_project.addItem("proj")
            win.ayon_panel.combo_project.setCurrentText("proj")
            items = []
            for name, key in (("a", "g1"), ("b", "g1"), ("c", "g2")):
                it = ImageItem(f"D:/f/{name}.exr", name, category="Image")
                it.group_key = key
                items.append(it)
            win._validated_for_publish = lambda title: items
            submitted = []

            def fake_submit(bin_, job_lines, plugin_lines, timeout=60, popen=None):
                submitted.append((job_lines, plugin_lines))
                return True, f"job{len(submitted)}", "Result=Success"
            finished = []
            win._on_publish_finished = lambda csv_path, valid: finished.append((csv_path, valid))
            results = []
            win._show_publish_result = lambda title, html, files, warning=False: results.append((html, warning))
            with mock.patch("logic.deadline.find_deadlinecommand", return_value="deadlinecommand"), \
                    mock.patch("logic.deadline.submit_job", fake_submit), \
                    mock.patch.dict(os.environ, {"INGESTDESKTOP_NO_DIALOGS": "1"}):
                win._update_grouping_and_inheritance = lambda: None
                win.perform_publish_ayon_deadline()
                end = time.time() + 10
                while win._ayon_dl_worker is not None and time.time() < end:
                    app.processEvents()
                    time.sleep(0.01)
            self.assertEqual(len(submitted), 2)          # two groups -> two jobs
            self.assertNotIn("canceled", results[0][0])  # closing the progress is no cancel
            self.assertFalse(results[0][1])
            batches = {l for job, _p in submitted for l in job if l.startswith("BatchName=")}
            self.assertEqual(len(batches), 1)            # one batch
            state = win._ayon_dl
            self.assertEqual(state["job_ids"], ["job1", "job2"])
            self.assertTrue(os.path.isfile(state["csv_path"]))
            parts = sorted(os.listdir(state["part_dir"]))
            self.assertEqual(len(parts), 2)
            with open(os.path.join(state["part_dir"], parts[0]), encoding="utf-8") as f:
                self.assertEqual(len(f.read().strip().splitlines()), 3)  # header + a + b
            win._ayon_dl_timer.stop()
            win._on_ayon_dl_status(set(), {"job1"})
            self.assertEqual(finished, [])
            win._on_ayon_dl_status(set(), {"job1", "job2"})
            self.assertEqual(finished, [(state["csv_path"], items)])
        finally:
            win.close()


@unittest.skipUnless(HAVE_QT, "PySide6 needed")
class TestFarmCheck(unittest.TestCase):
    """The Ingest Check as the last job of the batch (farm/ingest_check_job.py)."""

    def _window(self, tmp):
        from gui.main_window import MainWindow
        from logic.items import ImageItem
        win = MainWindow()
        win.secrets["ingest_log_folder"] = tmp
        win.secrets["per_project_logging"] = False
        win.secrets["deadline_publish_csv_folder"] = ""
        win.config["deadline_publish_farm_check"] = True
        win.config["ayon_ingest_check"] = True
        win.ayon_panel.combo_project.addItem("proj")
        win.ayon_panel.combo_project.setCurrentText("proj")
        items = []
        for name, key in (("a", "g1"), ("c", "g2")):
            it = ImageItem(f"D:/f/{name}.exr", name, category="Image")
            it.group_key = key
            it.check_errors = ["bad"] if name == "a" else []
            items.append(it)
        win._validated_for_publish = lambda title: items
        win._update_grouping_and_inheritance = lambda: None
        return win, items

    def test_check_job_last_and_result(self):
        import json
        app = QApplication.instance() or QApplication(sys.argv)
        tmp = tempfile.mkdtemp(prefix="ayon_dl_farm_")
        win, items = self._window(tmp)
        try:
            submitted = []

            def fake_submit(bin_, job_lines, plugin_lines, timeout=60, popen=None):
                submitted.append((job_lines, plugin_lines))
                return True, f"job{len(submitted)}", "Result=Success"
            shown = []
            win._show_publish_result = lambda title, html, files, warning=False: shown.append((title, files))
            win._on_publish_finished = lambda *a: self.fail("the app must not check itself")
            with mock.patch("logic.deadline.find_deadlinecommand", return_value="deadlinecommand"), \
                    mock.patch("logic.deadline.submit_job", fake_submit), \
                    mock.patch.dict(os.environ, {"INGESTDESKTOP_NO_DIALOGS": "1"}):
                win.perform_publish_ayon_deadline()
                end = time.time() + 10
                while win._ayon_dl_worker is not None and time.time() < end:
                    app.processEvents()
                    time.sleep(0.01)
            self.assertEqual(len(submitted), 3)               # 2 groups + the check
            check_lines, check_plugin = submitted[-1]
            self.assertIn("JobDependencies=job1,job2", check_lines)
            self.assertIn("ResumeOnFailedDependencies=true", check_lines)
            self.assertIn("OutputDirectory0=" + os.path.dirname(os.path.abspath(win._ayon_dl["csv_path"])),
                          check_lines)
            args = next(l for l in check_plugin if l.startswith("Arguments="))
            self.assertIn("ingest_check_job.py", args)
            self.assertIn("farm_check.json", args)
            state = win._ayon_dl
            self.assertEqual(state["check_job_id"], "job3")
            farm_dir = os.path.join(state["part_dir"], "_farm_check")
            for name in ("ingest_check_job.py", "farm_check.json", os.path.join("logic", "ingest_check.py"),
                         os.path.join("logic", "report_pdf.py")):
                self.assertTrue(os.path.isfile(os.path.join(farm_dir, name)), name)
            with open(os.path.join(farm_dir, "farm_check.json"), encoding="utf-8") as f:
                job = json.load(f)
            self.assertEqual(len(job["check_rows"]), 2)
            self.assertEqual(job["report_rows"][0]["messages"][0][1], "Error: bad")
            self.assertEqual([t for t, _f in shown], ["Publish Ayon Deadline"])  # submitted
            shown.clear()
            # publish jobs done, check still running: nothing yet
            win._ayon_dl_timer.stop()
            win._on_ayon_dl_status(set(), {"job1", "job2"})
            self.assertEqual(shown, [])
            with open(state["result_path"], "w", encoding="utf-8") as f:
                json.dump({"ok": 1, "failed": 1, "csv": state["csv_path"], "pdf": None,
                           "results": ["OK", "Failed: x"], "error": ""}, f)
            win.refresh_ayon = lambda *a, **k: None
            win._on_ayon_dl_status(set(), {"job1", "job2", "job3"})
            self.assertEqual(len(shown), 1)
            self.assertEqual(items[0].ingest_status, "OK")
            self.assertEqual(items[1].ingest_status, "Failed")
        finally:
            win.close()


class TestFarmScript(unittest.TestCase):
    """farm/ingest_check_job.py with a fake AYON: check, checked CSV, PDF, result file."""

    def test_script(self):
        import importlib.util
        import json
        from tests.test_ingest_check import FakeApi
        from logic.deadline_publish import copy_farm_check
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        tmp = tempfile.mkdtemp(prefix="farm_script_")
        farm_dir = os.path.join(tmp, "_farm_check")
        script = copy_farm_check(root, farm_dir)
        csv_path = os.path.join(tmp, "ayon_ingest_1.csv")
        with open(csv_path, "w", encoding="utf-8", newline="") as f:
            f.write("File Path,Folder Path,Product Name,Version\nc:/x/a.exr,/sq/sh010,plateMain,3\n"
                    "c:/x/b.exr,/sq/sh010,plateNope,3\n")
        job = {"project": "p", "csv_path": csv_path, "delimiter": ",", "quotechar": '"',
               "check_rows": [{"folder_path": "/sq/sh010", "product_name": "plateMain", "version": "3",
                               "representation": "exr"},
                              {"folder_path": "/sq/sh010", "product_name": "plateNope", "version": "3",
                               "representation": "exr"}],
               "report_rows": [{"filename": "a.exr", "folder": "/sq/sh010", "version": "3", "thumb": None,
                                "messages": [["#c62828", "Error: bad"]]},
                               {"filename": "b.exr", "folder": "/sq/sh010", "version": "3", "thumb": None,
                                "messages": []}],
               "settings": {"set_version_status_after_check": False}, "create_report": HAVE_QT,
               "report": {}, "result_path": os.path.join(farm_dir, "farm_check_result.json")}
        job_json = os.path.join(farm_dir, "farm_check.json")
        with open(job_json, "w", encoding="utf-8") as f:
            json.dump(job, f)
        spec = importlib.util.spec_from_file_location("ingest_check_job", script)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        with mock.patch.dict(sys.modules, {"ayon_api": FakeApi()}):
            self.assertEqual(mod.main([script, job_json]), 0)
        with open(job["result_path"], encoding="utf-8") as f:
            res = json.load(f)
        self.assertEqual((res["ok"], res["failed"]), (1, 1))
        self.assertTrue(res["csv"].endswith("ayon_ingest_1_checkedMixed.csv"))
        self.assertTrue(os.path.isfile(res["csv"]))
        if HAVE_QT:
            self.assertTrue(res["pdf"] and os.path.isfile(res["pdf"]))
            if os.name == "nt":  # the farm has no screen: the script loads a Windows font itself
                self.assertTrue(mod.load_font(os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")))
                with open(res["pdf"], "rb") as f:
                    self.assertIn(b"/FontFile", f.read())  # a real font is embedded


if __name__ == "__main__":
    unittest.main()
