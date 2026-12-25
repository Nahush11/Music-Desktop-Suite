"""Asks Windows to change how it draws a window's frame."""

import ctypes
from ctypes import wintypes

# Numbers that Windows uses for these settings
DARK_MODE, CORNERS, BORDER_COLOUR, CAPTION_COLOUR = 20, 33, 34, 35
USUAL_CORNERS, SQUARE_CORNERS = 0, 1
USUAL_COLOUR, NO_COLOUR = 0xFFFFFFFF, 0xFFFFFFFE


def set_frame(window, setting, value):
    """Windows 10 ignores the settings that it doesn't know."""
    ctypes.windll.dwmapi.DwmSetWindowAttribute(
        ctypes.c_void_p(int(window.winId())),
        setting,
        ctypes.byref(ctypes.c_uint(value)),
        ctypes.sizeof(ctypes.c_uint),
    )


def colour_title_bar(window, colour):
    """Make the Windows title bar match the app."""
    set_frame(window, DARK_MODE, 1)
    set_frame(
        window, CAPTION_COLOUR,
        colour.red() | colour.green() << 8 | colour.blue() << 16,
    )


def hide_outline(window, hidden=True):
    """Windows 11 gives windows a thin grey line and round corners.

    On a window that fills the screen, they look like a gap around the edges.
    """
    set_frame(window, CORNERS, SQUARE_CORNERS if hidden else USUAL_CORNERS)
    set_frame(window, BORDER_COLOUR, NO_COLOUR if hidden else USUAL_COLOUR)


class FullScreen:
    """Lets a window cover everything, including the taskbar.

    Qt has its own full screen, but Windows then hands the whole screen to the
    moving background's OpenGL, and old pictures get stuck. Being one pixel
    taller than the screen avoids that, and nobody can see the extra pixel.
    """

    STYLE = -16
    FRAME = 0x00C00000 | 0x00040000  # The title bar and the resizing border
    NEW_FRAME, KEEP_ORDER = 0x20, 0x04

    def __init__(self, window):
        self.window = window
        self.on = False
        self.place = None  # Where the window was before

    def set_on(self, on):
        if on == self.on:
            return
        self.on = on
        user32 = ctypes.windll.user32
        handle = ctypes.c_void_p(int(self.window.winId()))
        style = user32.GetWindowLongW(handle, self.STYLE)
        flags = self.NEW_FRAME | self.KEEP_ORDER
        hide_outline(self.window, on)
        if on:
            self.place = wintypes.RECT()
            user32.GetWindowRect(handle, ctypes.byref(self.place))
            user32.SetWindowLongW(handle, self.STYLE, style & ~self.FRAME)
            screen = self.window.screen()
            corner = screen.geometry().topLeft()  # Qt doesn't scale the corner
            size = screen.size() * screen.devicePixelRatio()
            user32.SetWindowPos(
                handle, None, corner.x(), corner.y(),
                size.width(), size.height() + 1, flags,
            )
        else:
            user32.SetWindowLongW(handle, self.STYLE, style | self.FRAME)
            place = self.place
            user32.SetWindowPos(
                handle, None, place.left, place.top,
                place.right - place.left, place.bottom - place.top, flags,
            )
