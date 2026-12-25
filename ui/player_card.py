"""Shows the current song: artwork, details and playback status."""

from html import escape

from PySide6.QtCore import (
    QEvent,
    QPointF,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPixmap,
    QPolygonF,
    QTextLayout,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ui.colours import faded, mix
from ui.controls import RoundButton, draw_focus, make_label
from ui.icons import EXPAND, MUSIC_NOTE, NEXT, PAUSE, PLAY, PREVIOUS, icon_font
from ui.surfaces import (
    WHITE,
    HoverFade,
    draw_edge,
    draw_glass,
    draw_glow,
    draw_panel,
)
from ui.theme import BASE, TEXT

CROSSFADE_MS = 450
NOTE_MS = 5000
LONG_TITLE = 34  # Titles with more letters than this use a smaller size


class SongText(QLabel):
    """Text that wraps onto a few lines, then ends with "..." if it's too long."""

    def __init__(self, name, max_lines=1):
        super().__init__()
        self.full_text = ""
        self.max_lines = max_lines
        self.setObjectName(name)
        # Song details come from other apps, so never treat them as HTML.
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def set_full_text(self, text):
        self.full_text = " ".join(text.split())
        self.setVisible(bool(self.full_text))
        long = len(self.full_text) > LONG_TITLE
        if self.property("long") != long:
            self.setProperty("long", long)
            self.style().unpolish(self)  # Makes the stylesheet look again
            self.style().polish(self)
        self.fit_text()

    def fit_text(self):
        width = self.width()
        lines, start = [], 0
        layout = QTextLayout(self.full_text, self.font())
        layout.beginLayout()
        while start < len(self.full_text):
            line = layout.createLine()
            line.setLineWidth(width)
            end = start + max(1, line.textLength())
            if len(lines) == self.max_lines - 1 or end >= len(self.full_text):
                # The last line that fits takes everything left, shortened if needed.
                rest = self.full_text[start:]
                lines.append(
                    self.fontMetrics().elidedText(
                        rest, Qt.TextElideMode.ElideRight, width
                    )
                )
                break
            lines.append(self.full_text[start:end].rstrip())
            start = end
        layout.endLayout()
        shown = "\n".join(lines)
        if shown != self.text():
            self.setText(shown)
        # Hovering reveals the whole text, but only when it was shortened.
        shortened = bool(lines) and lines[-1].endswith("\u2026")
        self.setToolTip(f"<span>{escape(self.full_text)}</span>" if shortened else "")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.fit_text()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.FontChange:
            self.fit_text()


class Artwork(QAbstractButton):
    """A rounded album cover, or a record when there is no cover.

    The large one sits in a glass frame, and can be clicked to expand it.
    """

    def __init__(self, theme, size, radius, frame=0):
        super().__init__()
        self.theme = theme
        self.radius = radius
        self.frame = frame  # Thickness of the glass frame
        self.hover = HoverFade(self)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.image_data = None
        self.original = QPixmap()  # Full quality, for resizing later
        self.pixmap = QPixmap()  # The right size for the screen
        self.previous = QPixmap()  # The last cover, while it fades out
        self.setFixedSize(size, size)
        self.setAccessibleName("Album artwork")
        self.fade = QVariantAnimation(self)
        self.fade.setDuration(CROSSFADE_MS)
        self.fade.setStartValue(0.0)
        self.fade.setEndValue(1.0)
        self.fade.valueChanged.connect(self.update)
        theme.colours_changed.connect(self.colours_changed)
        if frame:
            effect = QGraphicsDropShadowEffect(self)
            effect.setBlurRadius(70)
            effect.setOffset(0, 18)
            effect.setColor(QColor(0, 0, 0, 170))
            self.setGraphicsEffect(effect)

    def set_image(self, data):
        """Accept the bytes of an image file, or None."""
        if data == self.image_data:
            return
        self.image_data = data
        self.previous = self.pixmap
        self.original = QPixmap()
        if data:
            self.original.loadFromData(data)
        self.scale_picture()
        self.fade.stop()
        self.fade.start()
        self.allow_expanding()

    def allow_expanding(self):
        if self.frame:
            ready = not self.pixmap.isNull()
            self.setEnabled(ready)
            self.setCursor(
                Qt.CursorShape.PointingHandCursor if ready else Qt.CursorShape.ArrowCursor
            )
            self.setFocusPolicy(
                Qt.FocusPolicy.TabFocus if ready else Qt.FocusPolicy.NoFocus
            )

    def set_size(self, size):
        if size != self.width():
            self.setFixedSize(size, size)
            self.previous = QPixmap()
            self.scale_picture()

    def scale_picture(self):
        """Fill the square completely, cropping any extra evenly from both sides."""
        self.pixmap = QPixmap()
        if self.original.isNull():
            return
        size = round((self.width() - 2 * self.frame) * self.devicePixelRatioF())
        scaled = self.original.scaled(
            size,
            size,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.pixmap = scaled.copy(
            (scaled.width() - size) // 2, (scaled.height() - size) // 2, size, size
        )

    def colours_changed(self):
        if self.pixmap.isNull():
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        area = QRectF(self.rect())
        if self.frame:
            draw_glass(painter, area, self.radius + self.frame, self.theme.ambient[0], 1.7)
            area = area.adjusted(self.frame, self.frame, -self.frame, -self.frame)
        shape = QPainterPath()
        shape.addRoundedRect(area, self.radius, self.radius)
        painter.setClipPath(shape)
        fading = self.fade.state() == QVariantAnimation.State.Running
        if fading:
            self.draw_picture(painter, area, self.previous)
            painter.setOpacity(self.fade.currentValue())
        self.draw_picture(painter, area, self.pixmap)
        painter.setOpacity(1)
        hint = max(self.hover.amount, 1.0 if self.hasFocus() else 0.0)
        if self.frame and hint and not self.pixmap.isNull():
            painter.fillRect(area, QColor(0, 0, 0, round(95 * hint)))
            painter.setPen(faded(WHITE, hint))
            painter.setFont(icon_font(30))
            painter.drawText(area, Qt.AlignmentFlag.AlignCenter, EXPAND)
        painter.setClipping(False)
        draw_edge(painter, area, self.radius, 1.3)

    def draw_picture(self, painter, area, pixmap):
        if not pixmap.isNull():
            painter.drawPixmap(area, pixmap, QRectF(pixmap.rect()))
            return
        # No cover, so draw a record in the current colours.
        first, second = self.theme.ambient
        dark = QColor(BASE)
        gradient = QLinearGradient(area.topLeft(), area.bottomRight())
        gradient.setColorAt(0, mix(dark, first, 0.55))
        gradient.setColorAt(1, mix(dark, second, 0.22))
        painter.fillRect(area, gradient)
        centre, size = area.center(), area.width()
        painter.setBrush(faded(dark, 0.55))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(centre, size * 0.36, size * 0.36)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(faded(QColor(TEXT), 0.10))
        if size > 100:  # The grooves would be too fine on a tiny picture
            for ring in (0.32, 0.28, 0.24, 0.20):
                painter.drawEllipse(centre, size * ring, size * ring)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(mix(dark, first, 0.8))
        painter.drawEllipse(centre, size * 0.14, size * 0.14)
        painter.setPen(QColor(TEXT))
        painter.setFont(icon_font(max(9, round(size * 0.12))))
        painter.drawText(area, Qt.AlignmentFlag.AlignCenter, MUSIC_NOTE)


class StatusChip(QWidget):
    """The small Playing or Paused badge."""

    def __init__(self, theme):
        super().__init__()
        self.theme = theme
        self.status = ""
        self.setFixedHeight(30)
        theme.colours_changed.connect(self.update)

    def set_status(self, status):
        self.status = status
        self.setAccessibleName(status)
        self.setVisible(bool(status))
        self.updateGeometry()
        self.update()

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self.status) + 50, 30)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        playing = self.status == "Playing"
        accent = self.theme.accent_now
        draw_glass(painter, self.rect(), 15, accent, 2.0 if playing else 1.5)
        painter.setPen(Qt.PenStyle.NoPen)
        if playing:
            draw_glow(painter, QPointF(19, 15), 15, accent, 0.5)
        painter.setBrush(mix(accent, WHITE, 0.25) if playing else QColor(TEXT))
        if playing:
            painter.drawPolygon(
                QPolygonF([QPointF(15, 9.5), QPointF(15, 20.5), QPointF(24.5, 15)])
            )
        elif self.status == "Paused":
            painter.drawRoundedRect(QRectF(15, 10, 3, 10), 1, 1)
            painter.drawRoundedRect(QRectF(21, 10, 3, 10), 1, 1)
        else:
            painter.drawEllipse(QPointF(19, 15), 3.5, 3.5)
        painter.setPen(QColor(TEXT))
        painter.drawText(
            self.rect().adjusted(33, 0, 0, -1), Qt.AlignmentFlag.AlignVCenter, self.status
        )


class TransportRow(QWidget):
    """Previous, play or pause, and next."""

    command = Signal(str)  # Sends "previous", "play_pause" or "next"

    def __init__(self):
        super().__init__()
        self.previous = RoundButton(PREVIOUS, "Previous", 46)
        self.play = RoundButton(PLAY, "Play", 60)
        self.next = RoundButton(NEXT, "Next", 46)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        for button, name in (
            (self.previous, "previous"),
            (self.play, "play_pause"),
            (self.next, "next"),
        ):
            button.clicked.connect(lambda checked, name=name: self.command.emit(name))
            layout.addWidget(button)

    def set_status(self, status):
        """An empty status means that there is nothing to control."""
        for button in (self.previous, self.play, self.next):
            button.setEnabled(bool(status))
        if status == "Playing":
            self.play.set_icon(PAUSE, "Pause")
        else:
            self.play.set_icon(PLAY, "Play")


class PlayerCard(QWidget):
    """The large "now playing" area at the top of the dashboard."""

    GAP = 48  # Between the cover and the words

    def __init__(self, theme, margins):
        super().__init__()
        self.artwork = Artwork(theme, 300, 18, frame=11)
        self.artwork.setToolTip("Expand the cover")
        self.transport = TransportRow()
        self.note = make_label("caption")
        self.note.setMinimumHeight(18)
        self.note_timer = QTimer(self)
        self.note_timer.setSingleShot(True)
        self.note_timer.setInterval(NOTE_MS)
        self.note_timer.timeout.connect(self.note.clear)
        self.status_label = StatusChip(theme)
        self.song_label = SongText("song", max_lines=3)
        self.artist_label = SongText("artist")
        self.album_label = SongText("album")

        details = QVBoxLayout()
        details.setSpacing(6)
        details.addStretch()
        details.addWidget(self.status_label, alignment=Qt.AlignmentFlag.AlignLeft)
        details.addSpacing(12)
        details.addWidget(self.song_label)
        details.addSpacing(4)
        details.addWidget(self.artist_label)
        details.addWidget(self.album_label)
        details.addSpacing(18)
        details.addWidget(self.transport, alignment=Qt.AlignmentFlag.AlignLeft)
        details.addWidget(self.note)
        details.addStretch()

        layout = QHBoxLayout(self)
        layout.setContentsMargins(*margins)
        layout.setSpacing(self.GAP)
        layout.addWidget(self.artwork)
        layout.addLayout(details, 1)

        self.set_details("", "Looking for music...", "")

    def set_big(self, big):
        """Larger words and buttons, for full screen."""
        for label in (self.song_label, self.artist_label, self.album_label):
            label.setProperty("big", big)
            label.style().unpolish(label)
            label.style().polish(label)
            label.fit_text()
        row = self.transport
        for button, size in ((row.previous, 46), (row.play, 60), (row.next, 46)):
            size = round(size * 1.3) if big else size
            button.setFixedSize(size, size)

    def show_media(self, media):
        """Display a MediaInfo, or a friendly message if it is None."""
        if media is None:
            self.set_details(
                "", "Nothing is playing", "Start a song in any app and it appears here."
            )
        else:
            self.set_details(
                media.status,
                media.title or "Unknown title",
                media.artist or "Unknown artist",
                media.album,
                media.artwork,
            )

    def show_error(self, message):
        self.set_details("", "Couldn't read media information", message)

    def show_note(self, text):
        """Show a short message under the buttons for a few seconds."""
        self.note.setText(text)
        self.note_timer.start()

    def set_status(self, status):
        self.status_label.set_status(status)
        self.transport.set_status(status)

    def set_details(self, status, song, artist, album="", artwork=None):
        self.set_status(status)
        self.song_label.set_full_text(song)
        self.artist_label.set_full_text(artist)
        self.album_label.set_full_text(album)
        self.artwork.set_image(artwork)


class MiniPlayer(QAbstractButton):
    """A small version of the player, shown in the top bar. Click it to go back."""

    def __init__(self, theme):
        super().__init__()
        self.theme = theme
        self.setFixedHeight(46)
        self.setAccessibleName("Now playing")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.hover = HoverFade(self)
        theme.colours_changed.connect(self.update)
        self.artwork = Artwork(theme, 34, 17)
        self.artwork.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.title = SongText("miniTitle")
        self.artist = SongText("miniArtist")
        words = QVBoxLayout()
        words.setSpacing(0)
        words.addStretch()
        words.addWidget(self.title)
        words.addWidget(self.artist)
        words.addStretch()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 0, 16, 0)
        layout.setSpacing(10)
        layout.addWidget(self.artwork)
        layout.addLayout(words, 1)

    def show_media(self, media):
        self.title.set_full_text(media.title or "Unknown title")
        self.artist.set_full_text(media.artist or "Unknown artist")
        self.artwork.set_image(media.artwork)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        draw_panel(painter, self.rect(), 23)
        if self.hover.amount:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(faded(WHITE, 0.08 * self.hover.amount))
            painter.drawRoundedRect(QRectF(self.rect()), 23, 23)
        draw_focus(painter, self, 23)
