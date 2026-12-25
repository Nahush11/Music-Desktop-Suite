"""Icons, drawn from Windows' own icon font, and the app's logo."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPixmap

MUSIC_NOTE = "\ue8d6"
PREVIOUS, NEXT = "\ue892", "\ue893"
PLAY, PAUSE = "\uf5b0", "\uf8ae"
EXPAND, SHRINK = "\ue740", "\ue73f"
MINIMISE = "\ue921"
TICK, CLOSE = "\ue73e", "\ue711"
LEFT, RIGHT = "\ue76b", "\ue76c"

SHARPNESS = 3  # Draw at 3x size so pictures stay sharp on any screen


def icon_font(size):
    """Windows 11's icon font, or the older one on Windows 10."""
    font = QFont(["Segoe Fluent Icons", "Segoe MDL2 Assets"])
    font.setPixelSize(size)
    return font


def logo(first, second, size):
    """The app's logo: four sound bars on a gradient tile."""
    full = size * SHARPNESS
    pixmap = QPixmap(full, full)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    gradient = QLinearGradient(0, 0, full, full)
    gradient.setColorAt(0, first)
    gradient.setColorAt(1, second)
    painter.setBrush(gradient)
    painter.drawRoundedRect(QRectF(0, 0, full, full), full * 0.28, full * 0.28)
    painter.setBrush(QColor("#0b0b10"))
    bar = full * 0.09
    for index, height in enumerate((0.26, 0.54, 0.38, 0.18)):
        left = full * (0.245 + index * 0.14)
        tall = full * height
        painter.drawRoundedRect(
            QRectF(left, (full - tall) / 2, bar, tall), bar / 2, bar / 2
        )
    painter.end()
    return pixmap
