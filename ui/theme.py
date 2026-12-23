"""Colours and styling shared by the whole application."""

from PySide6.QtCore import QObject, Signal

ACCENT_PRESETS = {
    "Violet": "#8b7cf6",
    "Ocean": "#38a9f5",
    "Mint": "#34d3a6",
    "Amber": "#f5b13d",
    "Coral": "#fb7a6b",
    "Pink": "#f27cc4",
}
DEFAULT_ACCENT = "Violet"

TEXT = "#f5f5fa"
MUTED_TEXT = "#a0a0b4"

# Qt Style Sheets work like CSS. ACCENT is swapped for the chosen colour.
STYLESHEET = """
QMainWindow { background-color: #12121a; }
QLabel, QPushButton { font-family: "Segoe UI"; }
QLabel { color: #f5f5fa; }
QToolTip {
    background-color: #262636; color: #f5f5fa;
    border: 1px solid #3a3a4e; padding: 4px;
}

#sidebar { background-color: #0d0d14; border-right: 1px solid #20202c; }
#brand { font-size: 17px; font-weight: 600; }
#sidebar QPushButton {
    color: #a0a0b4; background: transparent;
    border: 1px solid transparent; border-radius: 10px;
    padding: 11px 14px; font-size: 14px; text-align: left;
}
#sidebar QPushButton:hover { background-color: #181822; color: #f5f5fa; }
#sidebar QPushButton:checked {
    background-color: #20202e; color: #f5f5fa; font-weight: 600;
}
QPushButton:focus { border: 1px solid ACCENT; }

#heading { font-size: 28px; font-weight: 600; }
#muted { color: #a0a0b4; font-size: 14px; }
#section { font-size: 15px; font-weight: 600; }
#card {
    background-color: #1a1a26; border: 1px solid #262636;
    border-radius: 18px;
}

#song { font-size: 27px; font-weight: 600; }
#artist { color: #d0d0de; font-size: 17px; }
#album { color: #a0a0b4; font-size: 14px; }
#status {
    color: #a0a0b4; background-color: #262636;
    border-radius: 13px; padding: 4px 12px;
    font-size: 13px; font-weight: 600;
}
#status[playing="true"] { color: #12121a; background-color: ACCENT; }

#swatch {
    color: #f5f5fa; background-color: #20202e;
    border: 1px solid #2e2e40; border-radius: 10px;
    padding: 10px 16px; font-size: 14px; text-align: left;
}
#swatch:hover { background-color: #2a2a3b; }
#swatch:checked { border: 2px solid ACCENT; font-weight: 600; }
"""


class Theme(QObject):
    """Remembers the accent colour and announces when it changes."""

    accent_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.accent_name = DEFAULT_ACCENT

    @property
    def accent(self):
        return ACCENT_PRESETS[self.accent_name]

    def set_accent(self, name):
        if name != self.accent_name:
            self.accent_name = name
            self.accent_changed.emit(self.accent)

    def stylesheet(self):
        return STYLESHEET.replace("ACCENT", self.accent)
