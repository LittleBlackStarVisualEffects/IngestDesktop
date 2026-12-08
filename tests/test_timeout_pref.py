"""Preferences > Conversions: Timeout switch (on by default, 300 s)."""
import unittest

from logic import settings
from logic.settings import timeout_seconds


class TestTimeout(unittest.TestCase):
    def test_defaults(self):
        d = settings.defaults()
        self.assertTrue(d["timeout_enabled"])
        self.assertEqual(d["timeout_seconds"], 3000)
        self.assertEqual(timeout_seconds(d), 3000)

    def test_off_means_no_limit(self):
        self.assertEqual(timeout_seconds({"timeout_enabled": False, "timeout_seconds": 300}), 0)
        self.assertEqual(timeout_seconds({"timeout_seconds": 20}), 20)


if __name__ == "__main__":
    unittest.main()
