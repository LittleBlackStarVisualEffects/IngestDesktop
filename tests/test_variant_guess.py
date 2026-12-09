"""Pick from AYON task: the most probable variant from file / path parts, spread over rows
that share folder + task + version."""
import unittest
from types import SimpleNamespace

from logic import guess_assign as ga


def _it(path, label=None):
    import os
    name = os.path.basename(path)
    return SimpleNamespace(file_path=path, label=label or name.split(".")[0], metadata={})


VARIANTS = ["Beauty", "Deep", "Utils"]
BASE = "D:/footage/CG/exr/"


class TestVariantGuess(unittest.TestCase):
    def test_words(self):
        w = ga.item_words(_it(BASE + "utilities/DB_066C_0030_lgt_explosion_v48_utilities.####.exr"))
        self.assertIn("utilities", w)
        self.assertIn("explosion", w)
        self.assertIn("exr", w)  # folder part

    def test_scores(self):
        s = ga.variant_scores(_it(BASE + "DB_066C_0030_lgt_explosion_v48_beauty.####.exr"), VARIANTS)
        self.assertEqual(max(s, key=s.get), "Beauty")
        s = ga.variant_scores(_it(BASE + "DB_066C_0030_lgt_explosion_v48_utilities.####.exr"), VARIANTS)
        self.assertEqual(max(s, key=s.get), "Utils")
        # camelCase variant words are matched one by one
        s = ga.variant_scores(_it(BASE + "sh010_plate_bg_v003.exr"), ["PlateBg", "PlateFg"])
        self.assertEqual(max(s, key=s.get), "PlateBg")

    def test_spread_screenshot_case(self):
        items = [_it(BASE + "DB_066C_0030_lgt_explosion_v48_utilities.####.exr"),
                 _it(BASE + "DB_066C_0030_lgt_explosion_v48.####.exr"),
                 _it(BASE + "DB_066C_0030_lgt_explosion_v48_beauty.####.exr")]
        key = ("/shots/cgingest/DB_066C_0030", "lgt", "48")
        rows = [(i, key, ga.variant_scores(it, VARIANTS), None) for i, it in enumerate(items)]
        self.assertEqual(ga.spread_variants(rows), {0: "Utils", 1: "Deep", 2: "Beauty"})

    def test_fixed_and_groups(self):
        sc = {"A": 0.9, "B": 0.1}
        rows = [(0, "k1", sc, "A"), (1, "k1", dict(sc), None),   # A is taken by hand -> B
                (2, "k2", dict(sc), None), (3, "k2", dict(sc), None), (4, "k2", dict(sc), None)]
        out = ga.spread_variants(rows)
        self.assertNotIn(0, out)
        self.assertEqual(out[1], "B")
        self.assertEqual(sorted([out[2], out[3]]), ["A", "B"])
        self.assertEqual(out[4], "A")  # more rows than variants: best fit again

    def test_pick_variant_single(self):
        it = _it(BASE + "DB_066C_0030_lgt_explosion_v48_beauty.####.exr")
        rule = ga.Rule(variant_mode="pick")
        self.assertEqual(ga.pick_variant(it, rule, VARIANTS), "Beauty")


try:
    from PySide6.QtWidgets import QApplication
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 needed")
class TestDialogSpread(unittest.TestCase):
    def test_dialog_rows_get_different_variants(self):
        import sys
        QApplication.instance() or QApplication(sys.argv)
        from gui.fuzzy_assign_dialog import FuzzyAssignDialog
        from logic.items import ImageItem
        folders = [{"name": "DB_066C_0030", "type": "Shot", "path": "/shots/cgingest/DB_066C_0030",
                    "tasks": [{"id": "t1", "name": "lgt", "type": "Lighting"}], "children": []}]
        products = [{"name": "render" + v, "type": "render", "task_id": "t1"}
                    for v in ("LgtUtils", "LgtDeep", "LgtBeauty")]
        names = ["DB_066C_0030_lgt_explosion_v48_utilities", "DB_066C_0030_lgt_explosion_v48",
                 "DB_066C_0030_lgt_explosion_v48_beauty"]
        items = [ImageItem(f"D:/f/{n}.1100.exr", n, category="Sequence", camel_case=False) for n in names]
        for it in items:
            it.version = 48
        rule = ga.Rule(variant_mode="pick", folder_source="label", folder_groups="1 2")
        dlg = FuzzyAssignDialog(items, folders, rule=rule, products_for=lambda f: products)
        got = [dlg._variant_combos[r].currentText() for r in range(3)]
        self.assertEqual(got, ["Utils", "Deep", "Beauty"])
        # the user takes "Deep" for the beauty row: the plain row moves to the free one
        vc = dlg._variant_combos[2]
        vc.setCurrentIndex(vc.findText("Deep"))
        dlg._on_variant_activated(2)
        got = [dlg._variant_combos[r].currentText() for r in range(3)]
        self.assertEqual(got, ["Utils", "Beauty", "Deep"])
        dlg.deleteLater()


if __name__ == "__main__":
    unittest.main()
