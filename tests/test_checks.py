"""Checks of category presets (logic/checks.py): conditions, Error / Warning flags,
Required / Remove for preset matching, and the scan / grouping integration."""
import os
import shutil
import tempfile
import unittest

from logic import checks as ck
from logic.items import ImageItem
from utils import evaluate_preset


def exp(values):
    """expand() over a dict of token values: '{a} {b}' -> values."""
    import re
    return lambda t: re.sub(r"\{([^{}]+)\}", lambda m: str(values.get(m.group(1), m.group(0))), t)


class TestCompare(unittest.TestCase):
    def test_ops(self):
        c = ck.compare
        self.assertTrue(c("ProRes", "equals", "prores"))
        self.assertTrue(c("h264", "not equals", "prores"))
        self.assertTrue(c("mov", "in", "mov, mp4"))
        self.assertFalse(c("exr", "in", "mov, mp4"))
        self.assertTrue(c("exr", "not in", "mov, mp4"))
        self.assertTrue(c("mov, mp4", "in", "mp4,mov,mxf"))      # a left list: each must be in
        self.assertFalse(c("mov, exr", "not in", "mov"))
        self.assertTrue(c("prores_ks", "contains", "prores"))
        self.assertTrue(c("prores_ks", "starts with", "PRO"))
        self.assertTrue(c("sh010_comp", "ends with", "comp"))
        self.assertTrue(c("sh010", "matches", r"^sh\d{3}$"))
        self.assertFalse(c("sh010", "matches", "(["))            # bad regex: not met
        self.assertTrue(c("1920", ">=", "1920"))
        self.assertTrue(c("23.976", "<", "24"))
        self.assertFalse(c("abc", ">", "1"))                     # not a number: not met
        self.assertTrue(c("", "is empty", ""))
        self.assertTrue(c("x", "is not empty", ""))

    def test_missing_token_is_empty(self):
        e = exp({})
        self.assertTrue(ck.evaluate(ck.clause("{metadata.codec_name}", "is empty"), e))
        self.assertTrue(ck.evaluate(ck.clause("", "equals", ""), e))   # empty clause: always

    def test_normalize(self):
        c = ck.normalize({"mode": "nonsense", "check": {"op": "weird"}})
        self.assertEqual(c["mode"], "error")
        self.assertEqual(c["check"]["op"], "equals")
        self.assertTrue(c["enabled"])


MOV_CHECKS = [
    {"if": {"left": "{extension}", "op": "equals", "right": "mov"},
     "check": {"left": "{codec}", "op": "equals", "right": "prores"},
     "mode": "error", "message": "{label}: codec {codec}, expected ProRes"},
    {"if": {"left": "{extension}", "op": "equals", "right": "mov"},
     "check": {"left": "{w}x{h}", "op": "equals", "right": "1920x1080"},
     "mode": "warning", "message": ""},
    {"enabled": False, "check": {"left": "1", "op": "equals", "right": "2"}, "mode": "error"},
]


class TestRun(unittest.TestCase):
    def test_error_and_warning(self):
        res = ck.run(MOV_CHECKS, exp({"extension": "mov", "codec": "h264", "w": 3840, "h": 2160, "label": "sh010"}))
        self.assertEqual(res[0], ("error", "sh010: codec h264, expected ProRes"))
        self.assertEqual(res[1][0], "warning")
        self.assertIn("1920x1080", res[1][1])                   # described when no message
        self.assertEqual(len(res), 2)                           # the disabled check never runs

    def test_if_not_met_skips(self):
        self.assertEqual(ck.run(MOV_CHECKS, exp({"extension": "mp4", "codec": "h264"})), [])

    def test_all_met(self):
        self.assertEqual(ck.run(MOV_CHECKS, exp({"extension": "mov", "codec": "prores", "w": 1920, "h": 1080})), [])

    def test_apply_sets_item_lists(self):
        it = ImageItem("c:/x/sh010.mov", label="sh010")
        it.preset_data = {"Checks": MOV_CHECKS}
        n_err, n_warn = ck.apply([it], lambda item: exp({"extension": "mov", "codec": "dnxhd", "w": 1920, "h": 1080, "label": "sh010"}))
        self.assertEqual((n_err, n_warn), (1, 0))
        self.assertEqual(it.check_errors, ["sh010: codec dnxhd, expected ProRes"])
        self.assertEqual(it.check_warnings, [])


class TestPresetMatching(unittest.TestCase):
    PRESETS = {"videos": [
        {"Name": "ProRes masters", "Filter By": "Extension", "Filter": "mov",
         "Checks": [{"check": {"left": "{codec}", "op": "equals", "right": "prores"}, "mode": "required"}]},
        {"Name": "No proxies", "Filter By": "Extension", "Filter": "mov",
         "Checks": [{"check": {"left": "{name}", "op": "contains", "right": "_proxy"}, "mode": "remove"}]},
        {"Name": "Any mov", "Filter By": "Extension", "Filter": "mov"},
    ]}

    def pick(self, **values):
        p = evaluate_preset("c:/x/a.mov", self.PRESETS, "videos", label="a", expand=exp(values))
        return p and p["Name"]

    def test_required_and_remove(self):
        self.assertEqual(self.pick(codec="prores", name="a"), "ProRes masters")
        self.assertEqual(self.pick(codec="h264", name="a"), "No proxies")
        self.assertEqual(self.pick(codec="h264", name="a_proxy"), "Any mov")

    def test_without_expand_checks_are_ignored(self):
        self.assertEqual(evaluate_preset("c:/x/a.mov", self.PRESETS, "videos")["Name"], "ProRes masters")

    def test_has_preset_checks(self):
        self.assertTrue(ck.has_preset_checks(self.PRESETS))
        self.assertFalse(ck.has_preset_checks({"videos": [{"Checks": [{"mode": "error"}]}]}))


class TestScanIntegration(unittest.TestCase):
    """core.Session.scan: presets matched with their checks, error checks flagged."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="checks_scan_")
        for n in ("sh010_plate_v001.png", "sh020_plate_v001.jpg", "sh030_proxy_v001.png"):
            with open(os.path.join(self.tmp, n), "wb") as f:
                f.write(b"x")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_scan(self):
        from core import Session
        from logic import settings
        cfg = settings.defaults()
        cfg["extensions"] = {"stills": ".png .jpg", "sequences": ".exr", "videos": ".mov", "other": ""}
        cfg["presets"] = {"stills": [
            {"Name": "Plates", "Filter By": "Extension", "Filter": "*", "Representation": "{extension}",
             "Checks": [
                 {"check": {"left": "{label}", "op": "contains", "right": "_proxy"}, "mode": "remove"},
                 {"check": {"left": "{extension}", "op": "equals", "right": "png"},
                  "mode": "error", "message": "{label}: {extension} is not png"},
             ]},
        ]}
        items = {os.path.basename(i.file_path): i for i in
                 Session(config=settings.with_aliases(cfg), install={}).scan(self.tmp, metadata=False)}
        self.assertEqual(items["sh010_plate_v001.png"].preset_name, "Plates")
        self.assertEqual(items["sh010_plate_v001.png"].check_errors, [])
        jpg = items["sh020_plate_v001.jpg"]
        self.assertEqual(len(jpg.check_errors), 1)
        self.assertIn("is not png", jpg.check_errors[0])
        from logic import tokens
        self.assertIn("is not png", tokens.expand("{error}", jpg))
        self.assertIsNone(items["sh030_proxy_v001.png"].preset_name)   # removed from the preset


if __name__ == "__main__":
    unittest.main()


class TestRematchAfterMetadata(unittest.TestCase):
    def test_required_check_on_metadata(self):
        from logic.scan_core import ScanCore
        tmp = tempfile.mkdtemp(prefix="checks_meta_")
        try:
            for n in ("a_v001.mov", "b_v001.mov"):
                open(os.path.join(tmp, n), "wb").write(b"x")
            presets = {"videos": [
                {"Name": "ProRes", "Filter By": "Extension", "Filter": "mov",
                 "Checks": [{"check": {"left": "{metadata.codec_name}", "op": "equals", "right": "prores"},
                             "mode": "required"}]},
                {"Name": "Other movs", "Filter By": "Extension", "Filter": "mov"}]}
            result, logs = {}, []
            core = ScanCore(tmp, extensions={"stills": "", "sequences": "", "videos": ".mov", "other": ""},
                            presets=presets, config={"pair_existing_media": False},
                            events={"finished": lambda items: result.setdefault("items", items),
                                    "log": logs.append})

            def fake_metadata(items):
                for it in items:
                    it.metadata["codec_name"] = "prores" if it.file_path.endswith("a_v001.mov") else "h264"
            core._fetch_metadata = fake_metadata
            # before the metadata nothing is prores: both start as "Other movs"
            core.scan()
            names = {os.path.basename(i.file_path): i.preset_name for i in result["items"]}
            self.assertEqual(names, {"a_v001.mov": "ProRes", "b_v001.mov": "Other movs"})
            self.assertTrue(any("another preset" in l for l in logs))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
