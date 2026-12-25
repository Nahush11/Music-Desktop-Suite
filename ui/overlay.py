"""Building blocks for things drawn on top of the desktop."""

import ctypes
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QObject, Qt, Signal
from PySide6.QtWidgets import QWidget


class OverlayWindow(QWidget):
    """A see-through window that floats above everything but can't be clicked."""

    def __init__(self):
        super().__init__(
            None,
            Qt.WindowType.Tool  # Keeps it out of the taskbar and Alt+Tab
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput  # Clicks pass through
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        # An overlay must never keep the app running after its window closes.
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)

    def bring_to_front(self):
        """Move above other always-on-top windows, such as the taskbar."""
        # Qt's own raise_() isn't enough here, so ask Windows directly.
        topmost = wintypes.HWND(-1)
        no_size, no_move, no_activate = 0x0001, 0x0002, 0x0010
        ctypes.windll.user32.SetWindowPos(
            wintypes.HWND(int(self.winId())),
            topmost, 0, 0, 0, 0,
            no_size | no_move | no_activate,
        )


class GlobalHotkey(QObject):
    """A keyboard shortcut (Ctrl+Alt+letter) that works in every application."""

    pressed = Signal()

    WM_HOTKEY = 0x0312
    MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x0001, 0x0002, 0x4000

    class _Filter(QAbstractNativeEventFilter):
        """Listens for the message Windows sends when the shortcut is used."""

        def __init__(self, hotkey):
            super().__init__()
            self.hotkey = hotkey

        def nativeEventFilter(self, event_type, message):
            if event_type == b"windows_generic_MSG":
                msg = wintypes.MSG.from_address(int(message))
                if (
                    msg.message == GlobalHotkey.WM_HOTKEY
                    and msg.wParam == self.hotkey.hotkey_id
                ):
                    self.hotkey.pressed.emit()
                    return True, 0
            return False, 0

    def __init__(self, letter, hotkey_id=1, parent=None):
        super().__init__(parent)
        self.hotkey_id = hotkey_id
        self.name = f"Ctrl+Alt+{letter}"
        self._filter = self._Filter(self)
        QCoreApplication.instance().installNativeEventFilter(self._filter)
        # False if another program already uses this shortcut.
        self.available = bool(
            ctypes.windll.user32.RegisterHotKey(
                None,
                hotkey_id,
                self.MOD_CONTROL | self.MOD_ALT | self.MOD_NOREPEAT,
                ord(letter),
            )
        )

    def release(self):
        """Give the shortcut back to Windows."""
        if self.available:
            ctypes.windll.user32.UnregisterHotKey(None, self.hotkey_id)
            self.available = False
        QCoreApplication.instance().removeNativeEventFilter(self._filter)
