"""Canvas: resting the mouse on an item plays it (Player: Stop / Selected), moving off stops it."""
import os
import sys
import tempfile
import unittest

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

from logic.items import ImageItem  # noqa: E402


class TestHoverPlay(unittest.TestCase):
    def setUp(self):
        from gui.main_window import MainWindow
        self.win = MainWindow()
        self.win.resize(1400, 900)
        self.win.show()
        self.ta = self.win.thumb_area
        self.movie = os.path.join(tempfile.mkdtemp(), "clip.mp4")
        open(self.movie, "wb").write(b"x")
        self.item = ImageItem(self.movie.replace("\\", "/"), "clip", category="Video", camel_case=False)
        self.win.model.add_items([self.item])
        QApplication.processEvents()
        self.thumb = self.ta.item_to_thumb[self.item]
        self.thumb.show()
        self.ta.frame_all()
        QApplication.processEvents()
        self.ta.find_media_path = lambda data: self.movie
        import gui.video_player as vp_mod
        self._orig_mm = vp_mod.is_multimedia_available
        vp_mod.is_multimedia_available = lambda: True
        self.loaded = []
        self.ta.video_player.load_video = lambda path, name="": self.loaded.append(path)
        self.cleared = []
        self.ta.video_player.clear_video = lambda: self.cleared.append(1)

    def tearDown(self):
        import gui.video_player as vp_mod
        vp_mod.is_multimedia_available = self._orig_mm
        self.win.close()

    def _move(self, scene_pt):
        vp = self.ta.view.viewport()
        pos = QPointF(self.ta.view.mapFromScene(scene_pt))
        ev = QMouseEvent(QEvent.MouseMove, pos, vp.mapToGlobal(pos.toPoint()), Qt.NoButton, Qt.NoButton, Qt.NoModifier)
        self.ta._track_hover(vp, ev)

    def _rest_on_item(self):
        self._move(self.thumb.mapToScene(self.thumb.get_image_rect().center()))
        self.assertTrue(self.ta._hover_timer.isActive())
        self.assertEqual(self.ta._hover_timer.interval(), 1000)  # half the tooltip time
        self.ta._on_hover_timeout()

    def test_stop_mode_plays_hovered_and_stops_on_leave(self):
        self.ta.player_mode = "stop"
        self._rest_on_item()
        self.assertEqual(self.loaded, [self.movie])
        self.assertTrue(self.ta.video_player.pass_through)  # mouse still reaches the canvas
        far = self.thumb.mapToScene(self.thumb.boundingRect().bottomRight()) + QPointF(500, 500)
        self._move(far)
        self.assertIsNone(self.ta._hover_thumb)
        self.assertTrue(self.cleared)
        self.assertFalse(self.ta.video_player.pass_through)

    def test_selected_mode_plays_hovered(self):
        self.ta.player_mode = "selected"
        self.ta.scene.clearSelection()
        self._rest_on_item()
        self.assertEqual(self.loaded[-1], self.movie)

    def test_all_mode_ignores_hover(self):
        self.ta.player_mode = "all"
        self._move(self.thumb.mapToScene(self.thumb.get_image_rect().center()))
        self.assertFalse(self.ta._hover_timer.isActive())
        self.assertIsNone(self.ta._hover_thumb)

    def test_moving_off_before_the_delay_cancels(self):
        self.ta.player_mode = "stop"
        self._move(self.thumb.mapToScene(self.thumb.get_image_rect().center()))
        far = self.thumb.mapToScene(self.thumb.boundingRect().bottomRight()) + QPointF(500, 500)
        self._move(far)
        self.assertFalse(self.ta._hover_timer.isActive())
        self.assertEqual(self.loaded, [])
