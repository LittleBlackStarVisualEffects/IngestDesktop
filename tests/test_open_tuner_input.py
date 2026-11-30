"""Preferences > category preset > Open Tuner loads the selected item as the tuner's input."""
import sys
import unittest

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from gui.preset_widget import PresetWidget  # noqa: E402
from logic.items import ImageItem  # noqa: E402


def _item(path, preset=""):
    it = ImageItem(path, "x", camel_case=False)
    it.preset_name = preset
    return it


class TestTunerInput(unittest.TestCase):
    def tearDown(self):
        PresetWidget.selected_items = []

    def _widget(self, name):
        w = PresetWidget("videos")
        w.name.setText(name)
        return w

    def test_prefers_item_using_this_preset(self):
        PresetWidget.selected_items = [_item("D:/F/a.exr", "exr"), _item("D:/F/b.mov", "mov")]
        self.assertEqual(self._widget("mov").tuner_input(), "D:/F/b.mov")
        self.assertEqual(self._widget("mp4").tuner_input(), "D:/F/a.exr")  # else the first

    def test_nothing_selected(self):
        self.assertEqual(self._widget("mov").tuner_input(), "")

    def test_button_passes_input(self):
        import logic.vfx_transcode as vt
        calls = []
        orig = vt.open_tuner
        vt.open_tuner = lambda exe, path="": calls.append(path) or ""
        try:
            PresetWidget.selected_items = [_item("D:/F/b.mov", "mov")]
            w = self._widget("mov")
            w.btn_tuner.click()
        finally:
            vt.open_tuner = orig
        self.assertEqual(calls, ["D:/F/b.mov"])

    def test_preferences_get_main_window_selection(self):
        from gui.main_window import MainWindow
        from gui.window import settings as settings_mod
        win = MainWindow()
        try:
            a = _item("D:/F/sel.mov", "mov")
            win.model.add_items([a])
            win.spreadsheet.table.selectRow(0)
            seen = []

            class FakeDialog:
                def __init__(self, *args, **kw):
                    seen.append(list(PresetWidget.selected_items))
                    raise RuntimeError("stop here")
            orig = settings_mod.PreferencesDialog
            settings_mod.PreferencesDialog = FakeDialog
            try:
                try:
                    win.show_preferences()
                except RuntimeError:
                    pass
            finally:
                settings_mod.PreferencesDialog = orig
            self.assertEqual(seen, [[a]])
        finally:
            win.close()
