"""The navigation menu on the left."""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QButtonGroup, QFrame, QLabel, QPushButton, QVBoxLayout

from ui.theme import MUTED_TEXT

# Each icon is a character in Windows' built-in icon font.
MENU = [
    ("Dashboard", "\ue80f"),
    ("Visualiser", "\ue9d9"),
    ("Lyrics", "\ue8bd"),
    ("Settings", "\ue713"),
]
ICON_SIZE = 18


def draw_symbol(symbol, colour):
    """Draw one icon-font character as a picture."""
    # Drawn at 3x size so it stays sharp on high-resolution screens.
    pixmap = QPixmap(ICON_SIZE * 3, ICON_SIZE * 3)
    pixmap.fill(Qt.GlobalColor.transparent)
    font = QFont("Segoe MDL2 Assets")
    font.setPixelSize(ICON_SIZE * 3)
    painter = QPainter(pixmap)
    painter.setFont(font)
    painter.setPen(QColor(colour))
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, symbol)
    painter.end()
    return pixmap


class Sidebar(QFrame):
    page_selected = Signal(int)  # Sends the position of the chosen item

    def __init__(self, theme):
        super().__init__()
        self.setObjectName("sidebar")
        self.setFixedWidth(220)

        brand = QLabel("Music\nDesktop Suite")
        brand.setObjectName("brand")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 28, 16, 20)
        layout.setSpacing(6)
        layout.addWidget(brand)
        layout.addSpacing(24)

        # The group makes sure only one button is selected at a time.
        self.buttons = QButtonGroup(self)
        for index, (name, _) in enumerate(MENU):
            button = QPushButton("  " + name)
            button.setAccessibleName(name)
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setIconSize(QSize(ICON_SIZE, ICON_SIZE))
            self.buttons.addButton(button, index)
            layout.addWidget(button)
        layout.addStretch()

        self.buttons.button(0).setChecked(True)
        self.buttons.idClicked.connect(self.page_selected)

        self.update_icons(theme.accent)
        theme.accent_changed.connect(self.update_icons)

    def update_icons(self, accent):
        for index, (_, symbol) in enumerate(MENU):
            icon = QIcon(draw_symbol(symbol, MUTED_TEXT))
            icon.addPixmap(
                draw_symbol(symbol, accent), QIcon.Mode.Normal, QIcon.State.On
            )
            self.buttons.button(index).setIcon(icon)
