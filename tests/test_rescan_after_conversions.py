"""After the Conversion Queue made reviews, the source folder is rescanned (once)."""
import sys
import unittest

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from logic.items import ImageItem  # noqa: E402


class _Worker:
    def __init__(self, items, canceled=False):
        self.items = items
        self._is_canceled = canceled

    def isRunning(self):
        return False


class TestRescanAfter(unittest.TestCase):
    def setUp(self):
        from gui.main_window import MainWindow
        self.win = MainWindow()
        self.calls = []
        self.win.rescan_current = lambda: self.calls.append(1)

    def tearDown(self):
        self.win.close()

    def _run(self, statuses, canceled=False):
        items = []
        for s in statuses:
            it = ImageItem("D:/F/a.exr", "a", camel_case=False)
            it.review_status = s
            items.append(it)
        self.win._review_worker = _Worker(items, canceled)
        self.win._rescan_after_conversions()
        for _ in range(5):
            app.processEvents()

    def test_rescans_when_something_was_made(self):
        self._run(["done", "failed"])
        self.assertEqual(self.calls, [1])

    def test_no_rescan_when_nothing_made(self):
        self._run(["failed"])
        self._run([])
        self.assertEqual(self.calls, [])

    def test_no_rescan_when_canceled_or_off(self):
        self._run(["done"], canceled=True)
        self.win.config["rescan_after_conversions"] = False
        self._run(["done"])
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
