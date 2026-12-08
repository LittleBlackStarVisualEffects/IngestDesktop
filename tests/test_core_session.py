"""core.Session: scan, tokens, CSV and the Traypublisher command without the window."""
import csv
import os
import shutil
import tempfile
import unittest

from core import Session
from logic import settings


class TestSession(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="core_session_")
        for n in ["sq010_sh010_plate_v002.1001.exr", "sq010_sh010_plate_v002.1002.exr",
                  "sq010_sh020_comp_v003.mov", "readme.txt"]:
            with open(os.path.join(self.tmp, n), "wb") as f:
                f.write(b"x")
        cfg = settings.defaults()
        cfg["folder_regex"] = r"^([^_]*_[^_]*)_.*$"      # generic shot naming, not the studio default
        cfg["extensions"] = {"stills": ".jpg", "sequences": ".exr", "videos": ".mov", "other": ".txt"}
        cfg["product_name"] = "{product_type}{variant}"
        cfg["presets"] = {"sequences": [{"Name": "EXR", "Filter By": "Extension", "Filter": "exr",
                                         "Product Type": "plate", "Variant": "Main"}]}
        cfg["csv_columns"] = "File Path={filename}\nFolder Path={folder_name}\nProduct={product_name}\nVersion={version}"
        self.s = Session(config=settings.with_aliases(cfg), install={"traypublisher_path": "ayon_console.exe"})

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_scan_and_csv(self):
        items = self.s.scan(self.tmp, metadata=False)
        by_label = {it.label: it for it in items}
        seq = by_label["sq010_sh010_plate"]
        self.assertTrue(seq.is_sequence)
        self.assertEqual(seq.version, 2)
        self.assertEqual(seq.metadata.get("folder_name"), "sq010_sh010")
        self.assertEqual(self.s.product_name(seq), "plateMain")
        out = os.path.join(self.tmp, "out.csv")
        self.s.export_csv(items, out)
        with open(out, newline="", encoding="utf-8") as f:
            rows = list(csv.reader(f))
        self.assertEqual(rows[0], ["File Path", "Folder Path", "Product", "Version"])
        plate = next(r for r in rows[1:] if r[2] == "plateMain")
        self.assertTrue(plate[0].endswith("sq010_sh010_plate_v002.####.exr"), plate[0])
        self.assertEqual(plate[1:], ["sq010_sh010", "plateMain", "2"])

    def test_publish_command(self):
        cmd = self.s.publish_command("c:/tmp/a.csv", "proj")
        self.assertEqual(cmd[:4], ["ayon_console.exe", "addon", "traypublisher", "ingestcsv"])
        self.assertIn("--ignore-validators", cmd)

    def test_check_ingest_never_sets_statuses_by_default(self):
        from test_ingest_check import FakeApi  # tests/ is on sys.path under pytest
        api = FakeApi()
        path = os.path.join(self.tmp, "ingest.csv")
        with open(path, "w", newline="", encoding="utf-8") as f:
            f.write("File Path,Folder Path,Product Name,Version,Representation\n")
            f.write("c:/x/a.exr,/sq/sh010,plateMain,3,exr\n")
        self.assertEqual(self.s.check_ingest(path, "proj", api=api), ["OK"])
        self.assertEqual(api.updates, [])


if __name__ == "__main__":
    unittest.main()
