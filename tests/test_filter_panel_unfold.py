import sys
import unittest
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from logic.image_model import ImageTableModel
from gui.filter_panel import FilterPanel

class TestFilterPanelUnfold(unittest.TestCase):
    def setUp(self):
        self.model = ImageTableModel()
        self.filter_panel = FilterPanel(self.model)

    def test_unfold_button_existence_and_position(self):
        self.assertTrue(hasattr(self.filter_panel, "btn_unfold"))
        self.assertEqual(self.filter_panel.btn_unfold.text(), "Unfold")
        self.assertTrue(self.filter_panel.btn_unfold.isCheckable())
        self.assertFalse(self.filter_panel.btn_unfold.isChecked())

    def test_unfold_active_state_logic(self):
        # Default: Files ON, Flat OFF -> Unfold active
        self.assertTrue(self.filter_panel.btn_files_only.isChecked())
        self.assertFalse(self.filter_panel.btn_flat.isChecked())
        self.assertTrue(self.filter_panel.btn_unfold.isEnabled())

        # Turn OFF Files -> Unfold inactive
        self.filter_panel.btn_files_only.setChecked(False)
        self.assertFalse(self.filter_panel.btn_unfold.isEnabled())

        # Restore Files ON, turn ON Flat -> Unfold inactive
        self.filter_panel.btn_files_only.setChecked(True)
        self.filter_panel.btn_flat.setChecked(True)
        self.assertFalse(self.filter_panel.btn_unfold.isEnabled())

        # Flat OFF -> Unfold active again
        self.filter_panel.btn_flat.setChecked(False)
        self.assertTrue(self.filter_panel.btn_unfold.isEnabled())

    def test_unfold_click_expands_tree(self):
        # Verify clicking btn_unfold triggers expandAll without throwing errors
        self.filter_panel.btn_unfold.click()
        self.assertTrue(self.filter_panel.btn_unfold.isChecked())
        self.filter_panel.btn_unfold.click()
        self.assertFalse(self.filter_panel.btn_unfold.isChecked())

    def test_new_rows_unfold_only_while_on(self):
        from unittest import mock
        fp = self.filter_panel
        with mock.patch.object(fp, "_on_unfold_clicked") as unfold:
            fp.main_model.modelReset.emit()
            fp._unfold_timer.timeout.emit()
            unfold.assert_not_called()           # off: nothing happens
            fp.btn_unfold.setChecked(True)
            unfold.reset_mock()
            fp.main_model.modelReset.emit()     # rescan
            self.assertTrue(fp._unfold_timer.isActive())
            fp._unfold_timer.timeout.emit()
            unfold.assert_called_once()
            fp._unfold_timer.stop()
            fp.btn_files_only.setChecked(False)  # not the folder tree: no auto unfold
            unfold.reset_mock()
            fp._schedule_unfold()
            self.assertFalse(fp._unfold_timer.isActive())

    def test_remembered(self):
        from gui.window.settings import SettingsMixin
        self.assertIn(("files_unfold", "filter_panel.btn_unfold"), SettingsMixin.GUI_TOGGLES)

if __name__ == "__main__":
    unittest.main()
