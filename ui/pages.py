"""The Now playing and Visualiser pages."""

from PySide6.QtCore import QRect, Qt, Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ui.backdrop import Light
from ui.controls import SettingRow, SettingsCard, Switch, make_label
from ui.player_card import PlayerCard
from ui.style_picker import StylePicker
from ui.tiles import SIDE_MARGIN, FeaturePage

PICKER_WIDTH = 700
NO_GRAPHICS = "This computer's graphics can't show the moving backgrounds."


class DashboardPage(QWidget):
    """The current song, in the middle of the page."""

    expand_cover = Signal(QRect)  # Sends where the artwork is on this page

    def __init__(self, theme, top):
        super().__init__()
        self.top = top
        # The same space above and below keeps the song in the middle.
        self.player = PlayerCard(theme, (SIDE_MARGIN, top, SIDE_MARGIN, top))
        self.player.artwork.clicked.connect(self.artwork_clicked)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.player)

    def artwork_clicked(self):
        artwork = self.player.artwork
        frame = artwork.frame
        place = QRect(artwork.mapTo(self, artwork.rect().topLeft()), artwork.size())
        self.expand_cover.emit(place.adjusted(frame, frame, -frame, -frame))

    def resizeEvent(self, event):
        """Make the artwork as large as the window comfortably allows."""
        super().resizeEvent(event)
        size = round(max(260, min(self.height() * 0.66, self.width() * 0.40, 720)))
        self.player.artwork.set_size(size)
        # Keep the same space on the left and the right.
        words = round(self.width() * 0.40)
        side = max(SIDE_MARGIN, (self.width() - size - self.player.GAP - words) // 2)
        self.player.layout().setContentsMargins(side, self.top, side, self.top)

    def lights(self):
        """The main light sits behind the artwork."""
        size = self.player.artwork.width()
        left = self.player.layout().contentsMargins().left()
        x = (left + size * 0.5) / max(1, self.width())
        return (
            Light(x, 0.5, 0.60, 0.56),
            Light(1.02, 0.18, 0.55, 0.42),
            Light(0.55, 1.0, 0.55, 0.26),
        )

    def palette_colours(self):
        return None


class VisualiserPage(FeaturePage):
    """Chooses the moving picture that is shown behind the whole app."""

    def __init__(self, theme, top, background=None):
        super().__init__(top)
        self.hero.hide()  # The whole window is the preview
        self.column.addSpacing(20)
        self.column.addWidget(make_label("heading", "Visualiser"))
        self.note = make_label(
            "muted", "Pick a style, then move your mouse to make waves."
        )
        self.column.addWidget(self.note)
        self.column.addSpacing(14)
        self.picker = None
        if background is None:  # The graphics card can't do it
            self.note.setText(NO_GRAPHICS)
        else:
            self.picker = StylePicker(background)
            self.column.addWidget(self.picker)
            self.follow = Switch(theme, "Colours from the music", background.follow_song)
            self.follow.toggled.connect(background.set_follow_song)
            self.column.addSpacing(10)
            self.follow_card = SettingsCard(
                theme,
                SettingRow(
                    "Colours from the music",
                    "Taken from the cover of the song that's playing.",
                    self.follow,
                ),
            )
            self.column.addWidget(self.follow_card)
            background.failed.connect(self.show_failure)
        self.column.addStretch(1)
        self.scroll.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.content.setMaximumWidth(PICKER_WIDTH)

    def show_failure(self):
        self.picker.hide()
        self.follow_card.hide()
        self.note.setText(NO_GRAPHICS)

    def lights(self):
        return (
            Light(0.42, 0.52, 0.62, 0.50),
            Light(1.0, 0.35, 0.50, 0.44),
            Light(0.0, 0.1, 0.42, 0.16),
        )
