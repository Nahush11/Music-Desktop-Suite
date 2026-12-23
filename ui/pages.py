"""The pages that the sidebar switches between."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGridLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ui.player_card import PlayerCard
from ui.theme import ACCENT_PRESETS
from ui.visualiser import Visualiser


def make_label(name, text):
    label = QLabel(text)
    label.setObjectName(name)
    label.setWordWrap(True)
    return label


class Page(QWidget):
    """A page with a heading. The other pages build on this one."""

    def __init__(self, heading, description):
        super().__init__()
        self.content = QVBoxLayout(self)
        self.content.setContentsMargins(32, 28, 32, 28)
        self.content.setSpacing(4)
        self.content.addWidget(make_label("heading", heading))
        self.content.addWidget(make_label("muted", description))
        self.content.addSpacing(18)


class VisualiserPanel(QFrame):
    """A card containing the visualiser and an honest description of it."""

    def __init__(self, theme):
        super().__init__()
        self.setObjectName("card")
        self.visualiser = Visualiser(theme)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.addWidget(make_label("section", "Visualiser preview"))
        layout.addWidget(
            make_label("muted", "Placeholder animation. It doesn't react to sound yet.")
        )
        layout.addWidget(self.visualiser, 1)


class DashboardPage(Page):
    def __init__(self, theme):
        super().__init__("Dashboard", "Your music, your atmosphere.")
        self.player = PlayerCard(theme)
        self.panel = VisualiserPanel(theme)
        self.content.addWidget(self.player)
        self.content.addSpacing(16)
        self.content.addWidget(self.panel, 1)


class VisualiserPage(Page):
    def __init__(self, theme):
        super().__init__("Visualiser", "More styles will arrive with audio support.")
        self.panel = VisualiserPanel(theme)
        self.content.addWidget(self.panel, 1)


class LyricsPage(Page):
    def __init__(self):
        super().__init__("Lyrics", "Floating, synchronised lyrics are coming later.")
        self.content.addStretch()


class SettingsPage(Page):
    def __init__(self, theme):
        super().__init__("Settings", "Make the app feel like yours.")
        card = QFrame()
        card.setObjectName("card")
        grid = QGridLayout(card)
        grid.setContentsMargins(22, 20, 22, 22)
        grid.setSpacing(12)
        grid.addWidget(make_label("section", "Accent colour"), 0, 0, 1, 3)

        self.swatches = QButtonGroup(self)
        for index, (name, colour) in enumerate(ACCENT_PRESETS.items()):
            button = QPushButton(self.colour_dot(colour), "  " + name)
            button.setObjectName("swatch")
            button.setAccessibleName(f"{name} accent colour")
            button.setCheckable(True)
            button.setChecked(name == theme.accent_name)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            # "name=name" stores this button's own name for when it is clicked.
            button.clicked.connect(lambda checked, name=name: theme.set_accent(name))
            self.swatches.addButton(button)
            grid.addWidget(button, 1 + index // 3, index % 3)

        self.content.addWidget(card)
        self.content.addStretch()

    @staticmethod
    def colour_dot(colour):
        pixmap = QPixmap(48, 48)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(colour))
        painter.drawEllipse(3, 3, 42, 42)
        painter.end()
        return QIcon(pixmap)
