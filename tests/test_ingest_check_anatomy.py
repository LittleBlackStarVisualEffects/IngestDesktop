"""Ingest Check finds products by the AYON project anatomy (product name templates)."""
import unittest

from logic.ingest_check import IngestChecker, Row
from logic.product_names import expected_names, format_template, profiles_from_settings
from tests.test_ingest_check import FakeApi

SETTINGS = {"core": {"tools": {"creator": {"product_name_profiles": [
    {"product_types": [], "hosts": [], "task_types": [], "task_names": [], "template": "{productType}{Variant}"},
    {"product_types": ["render"], "hosts": ["traypublisher"], "task_types": [], "task_names": ["lgt"],
     "template": "{productType}{Task}{Variant}"},
    {"product_types": ["render"], "hosts": ["nuke"], "task_types": [], "task_names": [],
     "template": "{productType}_{variant}"},
]}}}}


class AnatomyApi(FakeApi):
    def __init__(self, settings=SETTINGS):
        super().__init__()
        self.settings = settings
        self.products = [{"id": "p1", "name": "renderLgtExplosion", "productType": "render", "folderId": "f1"}]
        self.versions = [{"id": "v1", "version": 48, "productId": "p1"}]
        self.repres = [{"id": "r1", "name": "exr", "versionId": "v1"}]

    def get_project_settings(self, project):
        if self.settings is None:
            raise RuntimeError("no settings access")
        return self.settings


class TestAnatomy(unittest.TestCase):
    def test_format_and_expected(self):
        self.assertEqual(format_template("{productType}{Task}{Variant}", "render", "explosion", "lgt"),
                         "renderLgtExplosion")
        self.assertIsNone(format_template("{productType}{task[short]}{Variant}", "render", "x", "lgt"))
        prof = profiles_from_settings(SETTINGS)
        self.assertEqual(expected_names("render", "explosion", "lgt", "Lighting", prof)[0], "renderLgtExplosion")
        # another task: only the default template
        self.assertEqual(expected_names("render", "explosion", "comp", "Compositing", prof), ["renderExplosion"])
        # host nuke templates are not used for traypublisher publishes
        self.assertNotIn("render_explosion", expected_names("render", "explosion", "lgt", "", prof))

    def test_check_finds_task_in_name(self):
        api = AnatomyApi()
        # IngestDesktop's own name lacks the task: the anatomy name is found
        rows = [Row("/sq/sh010", "renderExplosion", "v048", "exr", "lgt",
                    product_type="render", variant="explosion", task_type="Lighting")]
        self.assertEqual(IngestChecker(api, "proj").check(rows), ["OK"])

    def test_without_settings_reads_names_back(self):
        api = AnatomyApi(settings=None)
        rows = [Row("/sq/sh010", "renderExplosion", "48", "exr", "lgt",
                    product_type="render", variant="Explosion")]
        self.assertEqual(IngestChecker(api, "proj").check(rows), ["OK"])

    def test_wrong_variant_still_fails_with_names(self):
        api = AnatomyApi()
        rows = [Row("/sq/sh010", "renderSmoke", "48", "exr", "lgt", product_type="render", variant="smoke")]
        res = IngestChecker(api, "proj").check(rows)
        self.assertTrue(res[0].startswith("Failed: Product name"))
        self.assertIn('"renderLgtSmoke"', res[0])


if __name__ == "__main__":
    unittest.main()
