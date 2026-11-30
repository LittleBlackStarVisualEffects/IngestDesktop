"""Auto-Assign Repl: safe groups and filters; Python only when install.json allows it."""
import re
import unittest

from logic import repl


def _m(pattern, text):
    return re.search(pattern, text)


class TestSafeRepl(unittest.TestCase):
    def test_groups(self):
        m = _m(r"^(?P<seq>[^_]+)_([^_]+)_", "sq010_sh0020_comp_v001")
        self.assertEqual(repl.apply_repl(m, r"\1/\2"), "sq010/sh0020")
        self.assertEqual(repl.apply_repl(m, r"\g<seq>-\0"), "sq010-sq010_sh0020_")
        self.assertEqual(repl.apply_repl(m, "{1}/{2}"), "sq010/sh0020")
        self.assertEqual(repl.apply_repl(m, "{seq}"), "sq010")

    def test_filters(self):
        m = _m(r"([._]v|v)(\d+)", "shot_v007.exr")
        self.assertEqual(repl.apply_repl(m, "{2|add:1000}"), "1007")
        self.assertEqual(repl.apply_repl(m, "{2|int}"), "7")
        self.assertEqual(repl.apply_repl(m, "{2|int|pad:4}"), "0007")
        m = _m(r"^([a-z]+)_", "comp_v001")
        self.assertEqual(repl.apply_repl(m, "{1|upper}_FX"), "COMP_FX")
        self.assertEqual(repl.apply_repl(m, "{1|capitalize}"), "Comp")
        self.assertEqual(repl.apply_repl(m, "{1|slice:0:2}"), "co")
        self.assertEqual(repl.apply_repl(m, "{1|replace:o:0}"), "c0mp")
        self.assertEqual(repl.apply_repl(m, "{5|default:none}"), "none")

    def test_unknown_braces_kept(self):
        m = _m(r"(a)", "a")
        self.assertEqual(repl.apply_repl(m, "{label}_{1}"), "{label}_a")

    def test_empty_repl_gives_default(self):
        m = _m(r"(a)", "a")
        self.assertEqual(repl.apply_repl(m, "  ", "dflt"), "dflt")


class TestPythonRepl(unittest.TestCase):
    def tearDown(self):
        repl.ALLOW_PYTHON = False

    def test_off_by_default(self):
        m = _m(r"v(\d+)", "v001")
        self.assertFalse(repl.python_allowed())
        self.assertEqual(repl.apply_repl(m, "lambda m: str(int(m.group(1)) + 1)", "dflt"), "dflt")

    def test_install_switch(self):
        repl.set_allow_python({"allow_python_repl": True})
        m = _m(r"v(\d+)", "v001")
        self.assertEqual(repl.apply_repl(m, "lambda m: str(int(m.group(1)) + 1)", "dflt"), "2")
        repl.set_allow_python({})
        self.assertFalse(repl.python_allowed())

    def test_no_builtins_even_when_allowed(self):
        repl.ALLOW_PYTHON = True
        m = _m(r"(a)", "a")
        self.assertEqual(repl.apply_repl(m, "lambda m: __import__('os').getcwd()", "dflt"), "dflt")


if __name__ == "__main__":
    unittest.main()
