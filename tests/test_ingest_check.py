"""Ingest Check with a fake AYON: bulk queries, per-row results, statuses set once."""
import unittest

from logic.ingest_check import IngestChecker, Row, find_columns, normalize_version


class FakeApi:
    def __init__(self):
        self.calls = []
        self.updates = []
        self.folders = [{"id": "f1", "path": "/sq/sh010"}, {"id": "f2", "path": "/sq/sh020"}]
        self.products = [{"id": "p1", "name": "plateMain", "folderId": "f1"},
                         {"id": "p2", "name": "plateMain", "folderId": "f2"}]
        self.versions = [{"id": "v1", "version": 3, "productId": "p1"},
                         {"id": "v2", "version": 1, "productId": "p2"}]
        self.repres = [{"id": "r1", "name": "exr", "versionId": "v1"},
                       {"id": "r2", "name": "h264", "versionId": "v1"},
                       {"id": "r3", "name": "exr", "versionId": "v2"}]
        self.tasks = [{"id": "t1", "name": "csvingest", "folderId": "f1"},
                      {"id": "t2", "name": "comp", "folderId": "f1"}]

    def get_folders(self, project, folder_paths=None):
        self.calls.append("folders")
        return [f for f in self.folders if f["path"] in folder_paths]

    def get_folder_by_path(self, project, path):
        self.calls.append("folder_by_path")
        return next((f for f in self.folders if f["path"] == path), None)

    def get_products(self, project, folder_ids=None):
        self.calls.append("products")
        return [p for p in self.products if p["folderId"] in folder_ids]

    def get_versions(self, project, product_ids=None):
        self.calls.append("versions")
        return [v for v in self.versions if v["productId"] in product_ids]

    def get_representations(self, project, version_ids=None):
        self.calls.append("repres")
        return [r for r in self.repres if r["versionId"] in version_ids]

    def get_tasks(self, project, folder_ids=None):
        self.calls.append("tasks")
        return [t for t in self.tasks if t["folderId"] in folder_ids]

    def update_version(self, project, version_id, status):
        self.updates.append(("version", version_id, status))

    def update_product(self, project, product_id, status):
        self.updates.append(("product", product_id, status))

    def update_task(self, project, task_id, status):
        self.updates.append(("task", task_id, status))


class TestIngestCheck(unittest.TestCase):
    def test_results_and_bulk_queries(self):
        api = FakeApi()
        rows = [Row("/sq/sh010", "plateMain", "v003", "exr"),
                Row("/sq/sh010", "plateMain", "3", "h264"),     # same version: statuses once
                Row("/sq/sh010", "plateMain", "4", "exr"),
                Row("/sq/sh999", "plateMain", "1", "exr"),
                Row("/sq/sh020", "plateOther", "1", "exr"),
                Row("/sq/sh020", "plateMain", "1", "mov")]
        logs = []
        res = IngestChecker(api, "proj", {"set_neighbour_status_after_check": True},
                            log=lambda lvl, t: logs.append((lvl, t))).check(rows)
        self.assertEqual(res[0], "OK")
        self.assertEqual(res[1], "OK")
        self.assertEqual(res[2], 'Failed: version 4 of product "plateMain" not found')
        self.assertEqual(res[3], "Failed: AYON Folder /sq/sh999 not found")
        self.assertEqual(res[4], 'Failed: Product name "plateOther" not found')
        self.assertEqual(res[5], 'Failed: version 1 of repre "mov" of product "plateMain" not found')
        # one request per kind (the missing folder is asked once more on its own)
        for kind in ("folders", "products", "versions", "repres", "tasks"):
            self.assertEqual(api.calls.count(kind), 1, kind)
        self.assertEqual(api.calls.count("folder_by_path"), 1)
        # version, product, task and neighbour task: once each
        self.assertEqual(sorted(api.updates), sorted([
            ("version", "v1", "Pending Review"), ("product", "p1", "Pending Review"),
            ("task", "t1", "Pending Review"), ("task", "t2", "Ready to start")]))

    def test_no_status_updates_when_off(self):
        api = FakeApi()
        IngestChecker(api, "proj", {"set_version_status_after_check": False,
                                    "set_product_status_after_check": False,
                                    "set_task_status_after_check": False}).check(
            [Row("/sq/sh010", "plateMain", "3", "exr")])
        self.assertEqual(api.updates, [])
        self.assertNotIn("tasks", api.calls)

    def test_ayon_error_fails_every_row(self):
        api = FakeApi()
        api.get_products = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down"))
        res = IngestChecker(api, "proj").check([Row("/sq/sh010", "plateMain", "3", "exr")])
        self.assertTrue(res[0].startswith("Failed: Error checking AYON database"))

    def test_helpers(self):
        self.assertEqual(normalize_version("v012"), 12)
        self.assertIsNone(normalize_version(""))
        cols = find_columns(["File Path", "Folder Path", "Version", "Representation", "Task Name"])
        self.assertEqual((cols["file_path"], cols["ayon_path"], cols["task"]), (0, 1, 4))
        self.assertEqual(cols["product_name"], -1)


if __name__ == "__main__":
    unittest.main()
