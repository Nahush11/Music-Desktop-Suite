"""Shows the current song: artwork, details and playback status."""

from html import escape

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

ARTWORK_SIZE = 190


class ElidedLabel(QLabel):
    """A one-line label that ends with "..." if the text doesn't fit."""

    def __init__(self, name):
        super().__init__()
        self.full_text = ""
        self.setObjectName(name)
        # Song details come from other apps, so never treat them as HTML.
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def set_full_text(self, text):
        self.full_text = " ".join(text.split())
        self.fit_text()

    def fit_text(self):
        shown = self.fontMetrics().elidedText(
            self.full_text, Qt.TextElideMode.ElideRight, self.width()
        )
        self.setText(shown)
        # Hovering reveals the whole text, but only when it was shortened.
        shortened = shown != self.full_text
        self.setToolTip(f"<span>{escape(self.full_text)}</span>" if shortened else "")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_text()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.FontChange:
            self.fit_text()


class Artwork(QWidget):
    """A rounded album cover, or a music note when there is no cover."""

    def __init__(self, theme):
        super().__init__()
        self.theme = theme
        self.image_data = None
        self.pixmap = QPixmap()
        self.setFixedSize(ARTWORK_SIZE, ARTWORK_SIZE)
        self.setAccessibleName("Album artwork")
        theme.accent_changed.connect(self.update)

    def set_image(self, data):
        """Accept the bytes of an image file, or None."""
        if data == self.image_data:
            return
        self.image_data = data
        self.pixmap = QPixmap()
        if data and self.pixmap.loadFromData(data):
            # Fill the square completely; any excess is cropped when painting.
            size = round(ARTWORK_SIZE * self.devicePixelRatioF())
            self.pixmap = self.pixmap.scaled(
                size,
                size,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        area = QRectF(self.rect())
        shape = QPainterPath()
        shape.addRoundedRect(area, 14, 14)
        painter.setClipPath(shape)

        if not self.pixmap.isNull():
            side = min(self.pixmap.width(), self.pixmap.height())
            source = QRectF(
                (self.pixmap.width() - side) / 2,
                (self.pixmap.height() - side) / 2,
                side,
                side,
            )
            painter.drawPixmap(area, self.pixmap, source)
            return

        accent = QColor(self.theme.accent)
        gradient = QLinearGradient(QPointF(0, 0), area.bottomRight())
        gradient.setColorAt(0, accent.darker(170))
        gradient.setColorAt(1, QColor("#20202e"))
        painter.fillRect(area, gradient)
        font = QFont("Segoe UI Symbol")
        font.setPixelSize(76)
        painter.setFont(font)
        painter.setPen(accent.lighter(135))
        painter.drawText(area, Qt.AlignmentFlag.AlignCenter, "\u266b")


class PlayerCard(QFrame):
    def __init__(self, theme):
        super().__init__()
        self.setObjectName("card")

        self.artwork = Artwork(theme)
        self.status_label = QLabel()
        self.status_label.setObjectName("status")
        self.song_label = ElidedLabel("song")
        self.artist_label = ElidedLabel("artist")
        self.album_label = ElidedLabel("album")

        details = QVBoxLayout()
        details.setSpacing(6)
        details.addStretch()
        details.addWidget(self.status_label, alignment=Qt.AlignmentFlag.AlignLeft)
        details.addSpacing(8)
        details.addWidget(self.song_label)
        details.addWidget(self.artist_label)
        details.addWidget(self.album_label)
        details.addStretch()

        layout = QHBoxLayout(self)
        layout.setContentsMargins(22, 22, 28, 22)
        layout.setSpacing(26)
        layout.addWidget(self.artwork)
        layout.addLayout(details, 1)

        self.set_details("", "Looking for music...", "")

    def show_media(self, media):
        """Display a MediaInfo, or a friendly message if it is None."""
        if media is None:
            self.set_details("", "Nothing is playing", "Play a song to see it here.")
        else:
            self.set_details(
                media.status,
                media.title or "Unknown title",
                media.artist or "Unknown artist",
                media.album or "Unknown album",
                media.artwork,
            )

    def show_error(self, message):
        self.set_details("", "Couldn't read media information", message)

    def set_details(self, status, song, artist, album="", artwork=None):
        symbol = {"Playing": "\u25b6  ", "Paused": "\u275a\u275a  "}.get(status, "")
        self.status_label.setText(symbol + status)
        self.status_label.setVisible(bool(status))
        # Tell the stylesheet whether to use the "playing" look.
        self.status_label.setProperty("playing", status == "Playing")
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

        self.song_label.set_full_text(song)
        self.artist_label.set_full_text(artist)
        self.album_label.set_full_text(album)
        self.artwork.set_image(artwork)
