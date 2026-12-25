"""The floating navigation at the top of the window."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QButtonGroup, QGridLayout, QHBoxLayout, QLabel, QWidget

from ui.controls import ChoiceButton, Marker, RoundButton
from ui.icons import CLOSE, MINIMISE, SHRINK, logo
from ui.player_card import MiniPlayer
from ui.surfaces import draw_panel

PAGES = ("Now playing", "Lyrics", "Lighting", "Visualiser", "Settings")
BAR_HEIGHT = 84  # Pages leave this much room at the top
LOGO_SIZE = 32
SIDE_WIDTH = 210


class NavPill(QWidget):
    """The smoked glass pill that holds the page names."""

    def __init__(self, theme):
        super().__init__()
        self.setFixedHeight(46)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(2)
        # The group makes sure only one button is selected at a time.
        self.buttons = QButtonGroup(self)
        for index, name in enumerate(PAGES):
            button = ChoiceButton(theme, "nav", name, 18)
            self.buttons.addButton(button, index)
            layout.addWidget(button)
        self.buttons.button(0).setChecked(True)
        self.marker = Marker(theme, self, 18)
        self.buttons.buttonToggled.connect(
            lambda button, on: self.marker.move_to(button) if on else None
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.layout().activate()  # Make sure the buttons are in place first
        self.marker.move_to(self.buttons.checkedButton(), animate=False)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        draw_panel(painter, self.rect(), 23)


class WindowButtons(QWidget):
    """Stand in for the title bar's buttons, which full screen hides."""

    def __init__(self):
        super().__init__()
        self.minimise = RoundButton(MINIMISE, "Minimise", 34, clear=True)
        self.leave = RoundButton(SHRINK, "Exit full screen (Esc)", 34, clear=True)
        self.close_app = RoundButton(CLOSE, "Close", 34, clear=True)
        row = QHBoxLayout(self)
        self.setFixedHeight(46)
        row.setContentsMargins(6, 6, 6, 6)
        row.setSpacing(2)
        for button in (self.minimise, self.leave, self.close_app):
            row.addWidget(button)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        draw_panel(painter, self.rect(), 23)


class TopBar(QWidget):
    page_selected = Signal(int)  # Sends the position of the chosen page

    def __init__(self, theme):
        super().__init__()
        self.theme = theme
        self.has_media = False
        self.setFixedHeight(BAR_HEIGHT)

        self.logo = QLabel()
        self.logo.setFixedSize(LOGO_SIZE, LOGO_SIZE)
        self.logo.setScaledContents(True)
        name = QLabel("Music\nDesktop Suite")
        name.setObjectName("brand")
        brand = QWidget()
        brand.setFixedWidth(SIDE_WIDTH)
        row = QHBoxLayout(brand)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(11)
        row.addWidget(self.logo)
        row.addWidget(name, 1)

        self.nav = NavPill(theme)
        self.buttons = self.nav.buttons
        self.mini_player = MiniPlayer(theme)
        self.mini_player.setFixedWidth(SIDE_WIDTH)
        self.mini_player.hide()

        self.window_buttons = WindowButtons()
        self.window_buttons.hide()
        right = QHBoxLayout()
        right.setSpacing(12)
        right.addStretch()
        right.addWidget(self.mini_player)
        right.addWidget(self.window_buttons)

        # Equal sides keep the pill exactly in the middle.
        layout = QGridLayout(self)
        layout.setContentsMargins(24, 8, 24, 0)
        layout.setColumnMinimumWidth(0, SIDE_WIDTH)
        layout.setColumnMinimumWidth(2, SIDE_WIDTH)
        layout.setColumnStretch(0, 1)
        layout.setColumnStretch(2, 1)
        layout.addWidget(brand, 0, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.nav, 0, 1)
        layout.addLayout(right, 0, 2)

        self.buttons.idToggled.connect(self.update_mini_player)
        self.buttons.idClicked.connect(self.page_selected)
        self.mini_player.clicked.connect(self.buttons.button(0).click)
        self.update_logo()
        theme.colours_changed.connect(self.update_logo)

    def update_logo(self):
        colours = self.theme.accent_now, self.theme.partner_now
        self.logo.setPixmap(logo(*colours, LOGO_SIZE))

    def show_media(self, media):
        self.has_media = media is not None
        if media is not None:
            self.mini_player.show_media(media)
        self.update_mini_player()

    def update_mini_player(self):
        # The first page already shows the song in full.
        first_page = self.buttons.checkedId() == 0
        self.mini_player.setVisible(self.has_media and not first_page)
