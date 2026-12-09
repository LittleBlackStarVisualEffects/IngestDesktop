"""PDF Ingest Report: rows are never split over pages; page size / orientation / times / messages prefs."""
import os
import re
import sys
import tempfile
import unittest
from types import SimpleNamespace

from logic import report_layout as rl


class TestPaginate(unittest.TestCase):
    def test_rows_never_split(self):
        heights = [100, 120, 90, 300, 80, 80, 80]
        placements, pages, _ = rl.paginate(150, 30, heights, 500)
        for kind, i, page, y in placements:
            if kind == "row":
                self.assertLessEqual(y + heights[i], 500, f"row {i} split on page {page}")
        self.assertGreater(pages, 1)
        # every page after the first starts with the table header
        for p in range(1, pages):
            self.assertIn(("header", p, p, 0.0), placements)

    def test_too_tall_row_gets_own_page(self):
        placements, pages, _ = rl.paginate(10, 10, [50, 900, 50], 400)
        rows = [(i, page, y) for kind, i, page, y in placements if kind == "row"]
        self.assertEqual(rows[1][1], 1)
        self.assertEqual(rows[1][2], 10)   # under the repeated header
        self.assertEqual(rows[2][1], 2)

    def test_continuous_one_page(self):
        placements, pages, total = rl.paginate(100, 20, [200] * 50, None)
        self.assertEqual(pages, 1)
        self.assertEqual(total, 100 + 20 + 200 * 50)

    def test_sizes(self):
        self.assertEqual(rl.page_size_mm("A4", "Landscape"), (297.0, 210.0))
        self.assertEqual(rl.page_size_mm("Letter", "Portrait"), (215.9, 279.4))
        w, h = rl.content_size_px("Continuous", "Portrait")
        self.assertIsNone(h)
        self.assertAlmostEqual(w, rl.mm_to_px(195))


try:
    from PySide6.QtWidgets import QApplication
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 needed")
class TestReportPdf(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(sys.argv)
        from gui.main_window import MainWindow
        cls.MainWindow = MainWindow

    def setUp(self):
        self.win = self.MainWindow()
        self.tmp = tempfile.mkdtemp(prefix="report_layout_")
        self.headers = ["File Path", "Folder Path", "Version", "Check"]
        self.rows, self.items = [], {}
        for i in range(40):
            path = os.path.join(self.tmp, f"DB_066C_0030_lgt_explosion_v48_pass{i:02d}.####.exr")
            self.rows.append([path, "/shots/cgingest/DB_066C_0030", "48",
                              'Failed: Product name "renderLgtExplosion" not found'])
            self.items[os.path.normpath(os.path.abspath(path)).lower()] = SimpleNamespace(
                effective_variant="explosion", frame_start=1100, frame_end=1111, is_sequence=True,
                category="Sequence", thumbnail=None,
                check_errors=["compression is not zip"] if i % 3 == 0 else [],
                check_warnings=["low resolution"] if i % 4 == 0 else [])

    def tearDown(self):
        self.win.close()

    def _pdf(self, **prefs):
        self.win.config.update(prefs)
        path = os.path.join(self.tmp, "r_%d.pdf" % len(os.listdir(self.tmp)))
        self.win._last_report_path = None
        self.win.generate_ingest_pdf_report(path, self.rows, self.headers, 0, 1, 2, self.items)
        self.assertEqual(self.win._last_report_path, path)
        data = open(path, "rb").read()
        pages = len(re.findall(rb"/Type\s*/Page[^s]", data))
        boxes = [tuple(float(v) for v in m) for m in
                 re.findall(rb"/MediaBox\s*\[\s*[\d.]+\s+[\d.]+\s+([\d.]+)\s+([\d.]+)", data)]
        return pages, boxes

    def test_a4_landscape_default(self):
        pages, boxes = self._pdf()
        self.assertGreater(pages, 1)
        w, h = boxes[0]
        self.assertGreater(w, h)

    def test_portrait_and_letter(self):
        pages, boxes = self._pdf(report_page_size="Letter", report_orientation="Portrait")
        w, h = boxes[0]
        self.assertAlmostEqual(w, 612, delta=2)   # 8.5 in
        self.assertAlmostEqual(h, 792, delta=2)

    def test_continuous_single_page(self):
        pages, boxes = self._pdf(report_page_size="Continuous", report_orientation="Landscape")
        self.assertEqual(pages, 1)
        w, h = boxes[0]
        self.assertAlmostEqual(w, 842, delta=2)   # A4 landscape width
        self.assertGreater(h, 2000)

    def test_row_html_messages_and_times(self):
        from logic import report_pdf
        html = report_pdf.row_html(["a"] * 9, [("#c62828", "Error: bad <zip>"), ("#ef6c00", "Warning: low")])
        self.assertIn("#c62828", html)
        self.assertIn("bad &lt;zip&gt;", html)
        self.assertIn("#ef6c00", html)
        self.assertNotIn("Client:", report_pdf.head_html(3, 1, show_times=False))
        self.assertIn("Client:", report_pdf.head_html(3, 1, show_times=True))
        captured = {}
        orig = report_pdf.write_report

        def spy(pdf_path, rows, page_size, orientation, show_times, show_messages, *a):
            captured.update(rows=rows, show_times=show_times, show_messages=show_messages)
            return orig(pdf_path, rows, page_size, orientation, show_times, show_messages, *a)
        report_pdf.write_report = spy
        try:
            self._pdf(report_show_times=False, report_check_messages=False)
            self.assertFalse(captured["show_times"])
            self.assertFalse(captured["show_messages"])
            self._pdf(report_show_times=True, report_check_messages=True)
            self.assertTrue(captured["show_times"])
            msgs = [t for r in captured["rows"] for _c, t in r["messages"]]
            self.assertIn("Error: compression is not zip", msgs)
            self.assertIn("Warning: low resolution", msgs)
        finally:
            report_pdf.write_report = orig

if __name__ == "__main__":
    unittest.main()
