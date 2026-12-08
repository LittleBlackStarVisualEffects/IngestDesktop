"""Defaults live in logic/schema.py only: no config.get("<pref>", <literal>) in logic/ and
core/ (use logic.settings.value), so a partial config behaves like the app."""
import ast
import os
import unittest

from logic import schema
from logic.settings import value

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREF_KEYS = {p.key for p in schema.SCHEMA if p.section != "Install"}


def literal_defaults(folder):
    out = []
    for base, _, files in os.walk(os.path.join(ROOT, folder)):
        if "__pycache__" in base:
            continue
        for name in files:
            if not name.endswith(".py"):
                continue
            path = os.path.join(base, name)
            with open(path, encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for n in ast.walk(tree):
                if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                        and n.func.attr == "get" and len(n.args) == 2
                        and isinstance(n.args[0], ast.Constant) and n.args[0].value in PREF_KEYS):
                    out.append(f"{os.path.relpath(path, ROOT)}:{n.lineno} {n.args[0].value}")
    return out


class TestDefaultsGuard(unittest.TestCase):
    def test_no_literal_defaults_in_logic_and_core(self):
        found = literal_defaults("logic") + literal_defaults("core")
        self.assertEqual(found, [], "use logic.settings.value(config, key):\n" + "\n".join(found))

    def test_value(self):
        self.assertEqual(value({}, "pair_name_mode"), schema.get("pair_name_mode").default)
        self.assertEqual(value({"pair_name_mode": "same"}, "pair_name_mode"), "same")
        self.assertEqual(value({"pair_name_mode": None}, "pair_name_mode"), schema.get("pair_name_mode").default)
        self.assertEqual(value(None, "timeout_seconds"), schema.get("timeout_seconds").default)
        self.assertEqual(value({"product_name": ""}, "product_name"), "")  # empty is a value
        d = value({}, "presets")
        d["x"] = 1  # a copy: the schema default stays untouched
        self.assertNotIn("x", schema.get("presets").default)


if __name__ == "__main__":
    unittest.main()
