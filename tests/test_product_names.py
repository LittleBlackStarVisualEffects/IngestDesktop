"""Variant out of an AYON product name with the project's product name templates."""
import unittest

from logic import product_names as pn
from logic import guess_assign as ga

SETTINGS = {"core": {"tools": {"creator": {"product_name_profiles": [
    {"product_types": [], "hosts": [], "task_types": [], "task_names": [], "template": "{productType}{Variant}"},
    {"product_types": ["render"], "hosts": [], "task_types": ["Lighting"], "task_names": [],
     "template": "{productType}{Task}{Variant}"},
    {"product_types": ["plate"], "hosts": ["traypublisher"], "task_types": [], "task_names": [],
     "template": "{productType}_{task[name]}_{variant}"},
]}}}}


class TestProductNames(unittest.TestCase):
    def setUp(self):
        self.profiles = pn.profiles_from_settings(SETTINGS)

    def test_profiles(self):
        self.assertEqual(len(self.profiles), 3)
        self.assertIsNone(pn.profiles_from_settings({}))
        self.assertIsNone(pn.profiles_from_settings(None))

    def test_task_in_template(self):
        self.assertEqual(pn.variant_from_name("renderLgtUtils", "render", "lgt", "Lighting", self.profiles), "Utils")
        self.assertEqual(pn.variant_from_name("renderLgtBeauty", "render", "lgt", "Lighting", self.profiles), "Beauty")

    def test_no_task_in_template(self):
        # Compositing task: only the default template applies, the task stays in the variant
        self.assertEqual(pn.variant_from_name("renderCompMain", "render", "comp", "Compositing", self.profiles),
                         "CompMain")
        self.assertEqual(pn.variant_from_name("renderMain", "render", "lgt", "Lighting", self.profiles), "Main")

    def test_task_name_token_and_separators(self):
        self.assertEqual(pn.variant_from_name("plate_cmp_bg", "plate", "cmp", "Compositing", self.profiles), "bg")

    def test_unknown_settings_strips_task(self):
        self.assertEqual(pn.variant_from_name("renderLgtUtils", "render", "lgt", "Lighting", None), "Utils")
        self.assertEqual(pn.variant_from_name("renderMain", "render", "lgt", "Lighting", None), "Main")
        self.assertEqual(pn.variant_from_name("renderLgt", "render", "lgt", "", None), "Lgt")

    def test_cased_tokens(self):
        rx = pn.template_regex("{PRODUCTTYPE}_{TASK}_{Variant}", "render", "lgt")
        self.assertEqual(rx.fullmatch("RENDER_LGT_Main").group("variant"), "Main")
        self.assertIsNone(pn.template_regex("{productType}{Task}", "render", "lgt"))

    def test_guess_assign_task_variants(self):
        task = {"id": "t1", "name": "lgt", "type": "Lighting"}
        prods = [{"name": "renderLgtUtils", "type": "render", "task_id": "t1"},
                 {"name": "renderLgtDeep", "type": "render", "task_id": "t1"},
                 {"name": "renderLgtBeauty", "type": "render", "task_id": "t1"},
                 {"name": "renderOther", "type": "render", "task_id": "t2"}]
        self.assertEqual(ga.task_variants(prods, task, self.profiles), ["Beauty", "Deep", "Utils"])
        self.assertEqual(ga.task_variants(prods, task), ["Beauty", "Deep", "Utils"])  # settings unknown


if __name__ == "__main__":
    unittest.main()
