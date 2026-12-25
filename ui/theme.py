"""Colours and styling shared by the whole application."""

from PySide6.QtCore import QEasingCurve, QObject, QVariantAnimation, Signal
from PySide6.QtGui import QColor

from ui.colours import mix, soften

ACCENT_PRESETS = {
    "Violet": "#8b7cf6",
    "Ocean": "#38a9f5",
    "Mint": "#34d3a6",
    "Amber": "#f5b13d",
    "Coral": "#fb7a6b",
    "Pink": "#f27cc4",
}
# Each accent blends into its partner on buttons, sliders and switches.
ACCENT_PARTNERS = {
    "Violet": "#c084f0",
    "Ocean": "#7585f7",
    "Mint": "#45b9dd",
    "Amber": "#f58a62",
    "Coral": "#ee6f9e",
    "Pink": "#ab84f5",
}
DEFAULT_ACCENT = "Violet"

BASE = "#070709"  # Almost black. All colour comes from the lights on top.
TEXT = "#f6f6fa"
MUTED_TEXT = "#a6a6b0"
SERIF = "Georgia"  # For page and style names

ACCENT_FADE_MS = 450
ALBUM_FADE_MS = 1100

# Qt Style Sheets work like CSS. This covers text and simple shapes. Anything
# with a glow, gradient or animation is painted in controls.py and surfaces.py.
STYLESHEET = """
QWidget { font-family: "Segoe UI Variable Text", "Segoe UI"; font-size: 14px; }
QMainWindow { background-color: #070709; }
QLabel { color: #f6f6fa; background: transparent; }
QToolTip {
    background-color: #23232e; color: #f6f6fa;
    border: 1px solid #3a3a48; padding: 4px 6px;
}

#brand { font-size: 13px; font-weight: 600; }
#nav { padding: 0 16px; min-height: 34px; }
#miniTitle { font-size: 13px; font-weight: 600; }
#miniArtist { color: #a6a6b0; font-size: 12px; }

#heading { font-family: "Georgia"; font-size: 40px; }
#tileName { font-size: 13px; font-weight: 600; }
#overline { color: rgba(255, 255, 255, 165); font-size: 13px; font-weight: 600; }
#description { color: rgba(255, 255, 255, 185); font-size: 15px; }
#muted { color: #a6a6b0; }
#caption { color: #8b8b9b; font-size: 12px; }
#song {
    font-family: "Segoe UI Variable Display", "Segoe UI";
    font-size: 38px; font-weight: 700;
}
#song[long="true"] { font-size: 30px; }
#song[big="true"] { font-size: 58px; }
#song[big="true"][long="true"] { font-size: 44px; }
#coverTitle { font-size: 21px; font-weight: 700; }
#coverArtist { font-size: 14px; color: rgba(255, 255, 255, 185); }
#artist { font-size: 19px; color: #dcdce6; }
#artist[big="true"] { font-size: 26px; }
#album { font-size: 14px; color: #a6a6b0; }
#album[big="true"] { font-size: 18px; }

#section { font-size: 16px; font-weight: 600; }
#pill { padding: 0 24px; min-height: 40px; font-weight: 600; }
#smallPill { padding: 0 16px; min-height: 30px; font-size: 13px; font-weight: 600; }

#segmented {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(0, 0, 0, 105), stop:1 rgba(0, 0, 0, 60));
    border: 1px solid rgba(255, 255, 255, 13); border-radius: 18px;
}
#segment { padding: 0 16px; min-height: 28px; }

/* Only the sizes matter here. The slider itself is painted in controls.py. */
QSlider { min-height: 32px; }
QSlider::groove:horizontal { background: transparent; height: 4px; }
QSlider::handle:horizontal {
    background: transparent; width: 18px; height: 18px; margin: -7px 0;
}

QScrollArea, #scrollContent { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 4px 2px; }
QScrollBar::handle:vertical {
    background: rgba(255, 255, 255, 40); border-radius: 3px; min-height: 40px;
}
QScrollBar::handle:vertical:hover { background: rgba(255, 255, 255, 75); }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
"""


class Theme(QObject):
    """Remembers the app's colours and announces when they change.

    The accent colour and its partner are used for controls. The two "ambient"
    colours light the background. They come from the album cover
    when possible. New colours fade in, so nothing ever jumps.
    """

    accent_changed = Signal(str)  # Sent once, with the newly chosen colour
    colours_changed = Signal()  # Sent many times while colours are fading

    def __init__(self, parent=None):
        super().__init__(parent)
        self.accent_name = DEFAULT_ACCENT
        self.album = None
        self._target = self._start = self._now = self._wanted_colours()
        self._fade = QVariantAnimation(self)
        self._fade.setEasingCurve(QEasingCurve.Type.InOutSine)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.valueChanged.connect(self._fade_step)

    @property
    def accent(self):
        return ACCENT_PRESETS[self.accent_name]

    @property
    def partner(self):
        return ACCENT_PARTNERS[self.accent_name]

    # The colours to paint with at this moment, even halfway through a fade.
    @property
    def accent_now(self):
        return self._now[0]

    @property
    def partner_now(self):
        return self._now[1]

    @property
    def ambient(self):
        return self._now[2:]

    def set_accent(self, name):
        if name != self.accent_name:
            self.accent_name = name
            self.accent_changed.emit(self.accent)
            self._fade_colours(ACCENT_FADE_MS)

    def set_album_colours(self, colours):
        """Accept two colours from the cover, or None to use the accent colour."""
        self.album = colours
        self._fade_colours(ALBUM_FADE_MS)

    def _wanted_colours(self):
        controls = (QColor(self.accent), QColor(self.partner))
        if self.album:
            return controls + tuple(soften(colour) for colour in self.album)
        return controls + controls

    def _fade_colours(self, duration):
        target = self._wanted_colours()
        if target != self._target:
            self._target = target
            self._start = self._now
            self._fade.stop()
            self._fade.setDuration(duration)
            self._fade.start()

    def _fade_step(self, amount):
        self._now = tuple(
            mix(start, end, amount) for start, end in zip(self._start, self._target)
        )
        self.colours_changed.emit()
