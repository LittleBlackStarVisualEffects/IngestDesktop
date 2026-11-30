"""File panel folder tree: the Thumbs toggle shows the thumbnail files, and hides them again."""
import os
import sys
import tempfile
import time
import unittest

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from logic.items import ImageItem  # noqa: E402


def _wait(cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        QApplication.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


class TestThumbFilesTree(unittest.TestCase):
    def test_on_off_in_tree(self):
        from gui.main_window import MainWindow
        win = MainWindow()
        try:
            fp = win.filter_panel
            d = os.path.realpath(tempfile.mkdtemp())  # long path (not the 8.3 short form)
            src = os.path.join(d, "plate.png")
            thumb = os.path.join(d, "_thumbs", "plate_thumbnail.jpg")
            os.makedirs(os.path.dirname(thumb))
            for p in (src, thumb):
                open(p, "wb").write(b"x")
            item = ImageItem(src.replace("\\", "/"), "plate", category="Still", camel_case=False)
            item.conversion_thumb_path = thumb
            win.model.add_items([item])
            fp.btn_flat.setChecked(False)
            fp.btn_files_only.setChecked(True)
            fp.set_root_folder(d)
            fs = fp.fs_model
            thumbs_dir = os.path.dirname(thumb)
            self.assertTrue(_wait(lambda: fs.index(thumbs_dir).isValid()))
            fs.fetchMore(fs.index(thumbs_dir))
            self.assertTrue(_wait(lambda: fs.index(thumb).isValid()))

            def shown():
                QApplication.processEvents()
                return fp.proxy.mapFromSource(fs.index(thumb)).isValid()

            def diag():
                px = fp.proxy
                ti = fs.index(thumb)
                di = fs.index(thumbs_dir)
                return (f"ignore={px._ignore_enabled} {px._ignore_patterns} files_only={px.files_only} "
                        f"thumb_files={list(px._thumb_files)} show_thumb_files={px.show_thumb_files} "
                        f"dir_accept={px.filterAcceptsRow(di.row(), di.parent())} "
                        f"file_accept={px.filterAcceptsRow(ti.row(), ti.parent())} "
                        f"dir_mapped={px.mapFromSource(di).isValid()} norm={os.path.normpath(os.path.abspath(thumb))}")

            self.assertFalse(shown())
            fp.btn_thumbs.setChecked(True)
            self.assertTrue(shown(), diag())
            fp.btn_thumbs.setChecked(False)
            self.assertFalse(shown(), "still listed after off: " + diag())
            fp.btn_thumbs.setChecked(True)
            self.assertTrue(shown())
        finally:
            win.close()
