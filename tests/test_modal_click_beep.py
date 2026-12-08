"""No Windows beep when clicking a window blocked by a dialog while Sounds is off."""
import ctypes
import unittest

from gui import notify


def _lparam(hit, mouse_msg):
    return ((mouse_msg & 0xFFFF) << 16) | (hit & 0xFFFF)


class _MSG(ctypes.Structure):
    _fields_ = [("hwnd", ctypes.c_void_p), ("message", ctypes.c_uint),
                ("wParam", ctypes.c_size_t), ("lParam", ctypes.c_ssize_t)]


class TestModalClickBeep(unittest.TestCase):
    def test_detects_blocked_click(self):
        self.assertTrue(notify.is_blocked_click_beep(0x20, _lparam(-2, 0x201)))
        self.assertTrue(notify.is_blocked_click_beep(0x20, _lparam(-2, 0x204)))
        self.assertFalse(notify.is_blocked_click_beep(0x20, _lparam(-2, 0x200)))  # just moving
        self.assertFalse(notify.is_blocked_click_beep(0x20, _lparam(1, 0x201)))   # normal client click
        self.assertFalse(notify.is_blocked_click_beep(0x21, _lparam(-2, 0x201)))

    def _filter(self, sounds, hit, mouse):
        f = notify.ModalClickSilencer(lambda: {"play_sounds": sounds})
        msg = _MSG(None, 0x20, 0, _lparam(hit, mouse))
        return f.nativeEventFilter(b"windows_generic_MSG", ctypes.addressof(msg))

    def test_filter_swallows_only_when_sounds_off(self):
        self.assertEqual(self._filter(False, -2, 0x201), (True, 1))
        self.assertEqual(self._filter(True, -2, 0x201), (False, 0))
        self.assertEqual(self._filter(False, 1, 0x201), (False, 0))

    def test_other_event_types_pass(self):
        f = notify.ModalClickSilencer(lambda: {})
        self.assertEqual(f.nativeEventFilter(b"xcb_generic_event_t", 0), (False, 0))


if __name__ == "__main__":
    unittest.main()
