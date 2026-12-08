"""Quiet notification helpers.

On Windows, QMessageBox.information/warning/critical make the system play its
"asterisk"/"exclamation" sound every time a box appears. For routine
confirmations ("Settings saved", "Preset saved", "CSV exported") that beep is
noise, so we show a plain QDialog instead, which Windows does not treat as an
alert. A sound is played only when the user enabled "play_sounds" in
Preferences > General (default: off).
"""
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QHBoxLayout,
                               QLabel, QStyle, QVBoxLayout)
from PySide6.QtCore import Qt
import os


def sounds_enabled(config):
    return bool((config or {}).get("play_sounds", False))


def play_notification_sound(config, error=False):
    """Play a short system sound if the user enabled sounds."""
    if not sounds_enabled(config):
        return
    try:
        import winsound
        winsound.MessageBeep(winsound.MB_ICONEXCLAMATION if error else winsound.MB_OK)
    except Exception:
        QApplication.beep()


def show_info(parent, title, text, config=None, icon=QStyle.SP_MessageBoxInformation):
    """Modal info box that looks like QMessageBox.information but stays silent
    unless sounds are enabled in preferences."""
    if os.environ.get("INGESTDESKTOP_NO_DIALOGS"):  # automated tests: never block on a popup
        print(f"[{title}] {text}")
        return
    dlg = QDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setWindowFlag(Qt.WindowContextHelpButtonHint, False)

    row = QHBoxLayout()
    icon_lbl = QLabel()
    icon_lbl.setPixmap(dlg.style().standardIcon(icon).pixmap(32, 32))
    icon_lbl.setAlignment(Qt.AlignTop)
    row.addWidget(icon_lbl)
    msg = QLabel(text)
    msg.setWordWrap(True)
    msg.setTextInteractionFlags(Qt.TextSelectableByMouse)
    msg.setMinimumWidth(320)
    row.addWidget(msg, 1)

    buttons = QDialogButtonBox(QDialogButtonBox.Ok)
    buttons.accepted.connect(dlg.accept)

    layout = QVBoxLayout(dlg)
    layout.addLayout(row)
    layout.addWidget(buttons)

    play_notification_sound(config)
    dlg.exec()


def show_warning(parent, title, text, config=None):
    show_info(parent, title, text, config, icon=QStyle.SP_MessageBoxWarning)


# --- Windows "click outside a modal dialog" beep ---------------------------------
# Clicking a window that a modal dialog blocks makes Windows ask for the cursor with
# hit test HTERROR; the default handler then plays the system "Default Beep".
# While sounds are off that message is answered here, so no beep plays.
WM_SETCURSOR = 0x0020
HTERROR = -2
_BUTTON_DOWNS = {0x0201, 0x0204, 0x0207, 0x020B}  # left, right, middle, x button down


def is_blocked_click_beep(msg_id, lparam):
    """True for the WM_SETCURSOR that would make Windows beep (blocked window clicked)."""
    if msg_id != WM_SETCURSOR:
        return False
    lparam = int(lparam) & 0xFFFFFFFF
    hit = lparam & 0xFFFF
    if hit >= 0x8000:
        hit -= 0x10000  # signed: HTERROR is -2
    return hit == HTERROR and (lparam >> 16) & 0xFFFF in _BUTTON_DOWNS


try:
    from PySide6.QtCore import QAbstractNativeEventFilter
except ImportError:  # pragma: no cover
    QAbstractNativeEventFilter = object


class ModalClickSilencer(QAbstractNativeEventFilter):
    """Native event filter (Windows) that swallows the blocked-click beep unless
    the user turned sounds on. get_config returns the current preferences."""

    def __init__(self, get_config):
        super().__init__()
        self.get_config = get_config

    def nativeEventFilter(self, event_type, message):
        try:
            if bytes(event_type) != b"windows_generic_MSG" or sounds_enabled(self.get_config()):
                return False, 0
            import ctypes

            class _MSG(ctypes.Structure):
                _fields_ = [("hwnd", ctypes.c_void_p), ("message", ctypes.c_uint),
                            ("wParam", ctypes.c_size_t), ("lParam", ctypes.c_ssize_t)]
            msg = _MSG.from_address(int(message))
            if is_blocked_click_beep(msg.message, msg.lParam):
                return True, 1  # handled: cursor "set", no beep
        except Exception:
            pass
        return False, 0


def install_modal_click_silencer(app, get_config):
    """Install once on Windows; returns the filter (keep a reference) or None."""
    import sys
    if sys.platform != "win32" or app is None:
        return None
    f = ModalClickSilencer(get_config)
    app.installNativeEventFilter(f)
    return f
