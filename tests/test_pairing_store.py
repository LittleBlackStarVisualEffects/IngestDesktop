"""Pairing decisions per folder in pairing.json (logic/pairing_store.py): a scan uses the
decisions of its folder, other folders keep theirs, core.Session reads the same store."""
import os
import shutil
import tempfile
import unittest

from logic import pairing_store as ps
from logic.pairing import unpair_key


class TestStoreLogic(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="pairstore_"))
        self.a = os.path.join(self.tmp, "showA")
        self.b = os.path.join(self.tmp, "showB")
        self.ka = unpair_key(os.path.join(self.a, "sh010.exr"), os.path.join(self.a, "sh010.mp4"))
        self.kb = unpair_key(os.path.join(self.b, "sh020.exr"), os.path.join(self.b, "sh020.mp4"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_empty_store(self):
        self.assertEqual(ps.load(self.tmp), ps.empty())

    def test_folder_filter_and_merge(self):
        ps.save(self.tmp, {"unpaired_reviews": [self.ka, self.kb]})
        self.assertEqual(ps.load_for(self.tmp, self.a)["unpaired_reviews"], [self.ka])
        self.assertEqual(ps.load_for(self.tmp, self.tmp)["unpaired_reviews"], [self.ka, self.kb])
        # folder A forgets its decision; B keeps its own
        ps.store_for(self.tmp, {"unpaired_reviews": []}, self.a)
        self.assertEqual(ps.load(self.tmp)["unpaired_reviews"], [self.kb])
        # a new decision in A is added
        ps.store_for(self.tmp, {"manual_pairs": [self.ka]}, self.a)
        st = ps.load(self.tmp)
        self.assertEqual(st["manual_pairs"], [self.ka])
        self.assertEqual(st["unpaired_reviews"], [self.kb])

    def test_sibling_folder_with_same_prefix_is_not_under(self):
        k = unpair_key(os.path.join(self.tmp, "showA2", "x.exr"), os.path.join(self.tmp, "showA2", "x.mp4"))
        self.assertFalse(ps.under(k, self.a))
        self.assertTrue(ps.under(self.ka, self.a))

    def test_add_dedupes_and_ignores_junk(self):
        ps.add_to_store(self.tmp, {"unpaired_reviews": [self.ka, self.ka, "junk", 5]})
        ps.add_to_store(self.tmp, {"unpaired_reviews": [self.ka]})
        self.assertEqual(ps.load(self.tmp)["unpaired_reviews"], [self.ka])

    def test_runtime_keys_never_in_config_or_presets(self):
        from logic import settings
        flat = settings.defaults()
        flat["unpaired_reviews"] = [self.ka]
        self.assertNotIn("unpaired_reviews", settings.sectioned_preferences(flat).get("Other", {}))
        self.assertNotIn("unpaired_reviews", settings.preferences_only(flat))
        self.assertNotIn("unpaired_reviews", settings.session_state(flat)["Session"])


class TestSessionUsesStore(unittest.TestCase):
    def test_scan_reads_decisions_of_its_folder(self):
        from core import Session
        from logic import settings
        tmp = os.path.realpath(tempfile.mkdtemp(prefix="pairstore_s_"))
        try:
            src, thumb = os.path.join(tmp, "plate.png"), os.path.join(tmp, "plate_thumbnail.jpg")
            for p in (src, thumb):
                open(p, "wb").write(b"x")
            cfg = settings.defaults()
            cfg.update({"pair_name_mode": "same", "pair_thumb_folder": "_thumb"})
            store = os.path.join(tmp, "_store")
            os.makedirs(store)
            first = Session(config=dict(cfg), install={}, pairing_folder=store).scan(tmp, metadata=False)
            main = next(i for i in first if i.file_path.endswith("plate.png"))
            self.assertIn("paired_thumbnail", main.metadata)
            ps.save(store, {"unpaired_thumbnails": [unpair_key(src, thumb)]})
            again = Session(config=dict(cfg), install={}, pairing_folder=store).scan(tmp, metadata=False)
            main = next(i for i in again if i.file_path.endswith("plate.png"))
            self.assertNotIn("paired_thumbnail", main.metadata)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
