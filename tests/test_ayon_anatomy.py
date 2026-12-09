"""Where AYON publishes a product (Deadline OutputDirectory0 of the publish jobs)."""
import unittest
from unittest import mock

from logic import ayon_anatomy as an

CONFIG = {
    "roots": {"work": {"windows": "P:/projects", "linux": "/mnt/projects", "darwin": "/Volumes/projects"}},
    "templates": {
        "version_padding": 3,
        "version": "v{version:0>{@version_padding}}",
        "frame_padding": 4,
        "publish": {
            "default": {"directory": "{root[work]}/{project[name]}/{hierarchy}/{folder[name]}/publish/"
                                     "{product[type]}/{product[name]}/{@version}",
                        "file": "x", "path": "y"},
            "render": {"directory": "{root[work]}/{project[code]}/{hierarchy}/{folder[name]}/render/"
                                    "<{task[short]}/>{product[name]}/{@version}"},
        },
    },
}
SETTINGS = {"core": {"tools": {"publish": {"template_name_profiles": [
    {"product_types": ["render"], "hosts": [], "task_types": ["Lighting"], "task_names": [],
     "template_name": "render"},
]}}}}


class TestAnatomy(unittest.TestCase):
    def _data(self, ptype="render", task_type="Compositing"):
        return an.publish_data("BCV_000_Playground", "BCV", "/shots/cgingest/DB_066C_0030", "Shot", "comp",
                               task_type, ptype, ptype + "CompMain", 1, task_short="cmp")

    def test_default_template(self):
        with mock.patch.object(an, "platform_key", return_value="windows"):
            out = an.publish_directory(CONFIG, self._data(), "default")
        self.assertEqual(out, r"P:\projects\BCV_000_Playground\shots\cgingest\DB_066C_0030\publish\render"
                              r"\renderCompMain\v001")

    def test_profile_and_optional(self):
        profiles = an.template_name_profiles(SETTINGS)
        self.assertEqual(an.template_name(profiles, "render", "lgt", "Lighting"), "render")
        self.assertEqual(an.template_name(profiles, "plate", "lgt", "Lighting"), "default")
        with mock.patch.object(an, "platform_key", return_value="linux"):
            out = an.publish_directory(CONFIG, self._data(task_type="Lighting"), "render")
        self.assertEqual(out, "/mnt/projects/BCV/shots/cgingest/DB_066C_0030/render/cmp/renderCompMain/v001")
        data = self._data()
        data["task"]["short"] = None
        with mock.patch.object(an, "platform_key", return_value="linux"):
            out = an.publish_directory(CONFIG, data, "render")  # optional part dropped
        self.assertEqual(out, "/mnt/projects/BCV/shots/cgingest/DB_066C_0030/render/renderCompMain/v001")

    def test_missing(self):
        self.assertIsNone(an.publish_directory({}, self._data()))
        data = self._data()
        data["product"]["name"] = None
        self.assertIsNone(an.publish_directory(CONFIG, data))
        self.assertEqual(an.template_name([], "render"), "default")


if __name__ == "__main__":
    unittest.main()
