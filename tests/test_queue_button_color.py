"""Conversion Queue button: orange processing, pink failed, blue waiting, green done."""
import sys
import unittest

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from gui.window.conversions import queue_state, QUEUE_COLORS  # noqa: E402
from logic.items import ImageItem  # noqa: E402
from logic import conversion_log  # noqa: E402


def _it(status):
    it = ImageItem("D:/F/a.exr", "a", camel_case=False)
    it.review_status = status
    return it


class TestQueueState(unittest.TestCase):
    def test_states(self):
        self.assertEqual(queue_state([_it("done")], running=True)[0], "processing")
        self.assertEqual(queue_state([_it("done"), _it("failed"), _it("waiting")])[0], "failed")
        self.assertEqual(queue_state([_it("done"), _it("waiting")])[0], "needed")
        self.assertEqual(queue_state([_it("done"), _it("do not convert")])[0], "done")
        self.assertEqual(queue_state([])[0], "")
        thumb_failed = _it("done")
        conversion_log.record(thumb_failed, "thumbnail", False, reason="x")
        self.assertEqual(queue_state([thumb_failed])[0], "failed")

    def test_button_follows_model(self):
        from gui.main_window import MainWindow
        win = MainWindow()
        try:
            a = _it("waiting")
            win.model.add_items([a])
            win.refresh_queue_button()
            btn = win.thumb_area.btn_queue
            self.assertEqual(btn.property("queueState"), "needed")
            self.assertIn(QUEUE_COLORS["needed"], btn.styleSheet())
            a.review_status = "done"
            win.refresh_queue_button()
            self.assertIn(QUEUE_COLORS["done"], btn.styleSheet())
            self.assertEqual(btn.text(), "Conversion Queue: done")
        finally:
            win.close()


if __name__ == "__main__":
    unittest.main()
