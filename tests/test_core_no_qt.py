"""core/ and the logic modules it uses must work without Qt (CLI, farm scripts, MCP)."""
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

QT_FREE = [
    "core", "core.session", "utils", "logic.items", "logic.item_context", "logic.scan_core",
    "logic.tokens", "logic.tag_parser", "logic.repl", "logic.schema", "logic.settings",
    "logic.ingest_check", "logic.csv_export", "logic.traypublisher", "logic.seqparse",
    "logic.pairing", "logic.paths", "logic.proc", "logic.grouping_engine", "logic.metadata",
    "logic.ayon_autopick", "logic.deadline", "logic.naming", "logic.vfx_transcode",
]


class TestCoreWithoutQt(unittest.TestCase):
    def test_imports_without_pyside(self):
        code = ("import sys; sys.modules['PySide6'] = None\n"
                f"import importlib\nfor m in {QT_FREE!r}:\n    importlib.import_module(m)\nprint('ok')")
        p = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr[-2000:])
        self.assertIn("ok", p.stdout)


if __name__ == "__main__":
    unittest.main()
