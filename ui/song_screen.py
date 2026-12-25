"""The live lyrics screen: the song's poster and words, over its own colours.

Windows doesn't let apps draw on its lock screen. So this covers the screen
instead, and locks the PC the moment somebody touches the mouse or keyboard.
Until that touch, the PC is NOT locked.
"""

import ctypes
import time
from dataclasses import replace

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QGuiApplication,
    QImage,
    QPainter,
    QPainterPath,
    QPixmap,
)
from PySide6.QtWidgets import QWidget

from ui.colours import faded, mix
from ui.edge_lighting import StillLight, paint_light
from ui.lyric_styles import Look
from ui.song_glow import SongGlow, still_gradient
from ui.surfaces import WHITE, Fade
from ui.window_frame import hide_outline

GRACE_SECONDS = 1.2  # Time to let go of the shortcut and the mouse
MOVED = 14  # Pixels. A nudge of the desk should not lock the PC.
QUIET_SECONDS = 300  # Lock by itself this long after the music stops
LOCKED_MS = 2500  # Windows needs a moment to cover the screen

# Changing the volume or the song shouldn't lock the PC.
MEDIA_KEYS = {
    Qt.Key.Key_VolumeUp, Qt.Key.Key_VolumeDown, Qt.Key.Key_VolumeMute,
    Qt.Key.Key_MediaPlay, Qt.Key.Key_MediaPause, Qt.Key.Key_MediaTogglePlayPause,
    Qt.Key.Key_MediaNext, Qt.Key.Key_MediaPrevious, Qt.Key.Key_MediaStop,
}


def lock_windows():
    """Returns False if Windows refused."""
    return bool(ctypes.windll.user32.LockWorkStation())


def keep_awake(on):
    """Stop the screen from going dark while the lyrics are showing."""
    continuous, system, display = 0x80000000, 0x1, 0x2
    ctypes.windll.kernel32.SetThreadExecutionState(
        ctypes.c_uint(continuous | (system | display if on else 0))
    )


class Poster:
    """The cover with the song's name below it. Also used for the still picture."""

    def __init__(self):
        self.title = self.artist = ""
        self.cover = QImage()
        self.data = None
        self.picture, self.key = QImage(), None  # The right size for the screen
        self.finished, self.finished_key = QPixmap(), None

    def set_song(self, title, artist, data):
        self.title, self.artist = title, artist
        if data != self.data:
            self.data = data
            self.cover = QImage.fromData(data) if data else QImage()
            self.key = None
        self.finished_key = None

    def sized(self, pixels):
        """Resized once, very smoothly, and with its corners already rounded."""
        if self.key != pixels:
            self.key = pixels
            self.picture = QImage(pixels, pixels, QImage.Format.Format_ARGB32_Premultiplied)
            self.picture.fill(Qt.GlobalColor.transparent)
            painter = QPainter(self.picture)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            shape = QPainterPath()
            shape.addRoundedRect(QRectF(0, 0, pixels, pixels), pixels * 0.045, pixels * 0.045)
            painter.setClipPath(shape)
            large = self.cover.scaled(
                pixels, pixels, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            painter.drawImage((pixels - large.width()) // 2, (pixels - large.height()) // 2, large)
            painter.end()
        return self.picture

    def draw_ready(self, painter, middle, centre, size, ratio, font):
        """Like draw, but it only does the work once. For moving pictures."""
        key = (round(size), ratio, font)
        side = round(size * 1.9)
        if key != self.finished_key:
            self.finished_key = key
            self.finished = QPixmap(round(side * ratio), round(side * ratio))
            self.finished.setDevicePixelRatio(ratio)
            self.finished.fill(Qt.GlobalColor.transparent)
            inner = QPainter(self.finished)
            inner.setRenderHint(QPainter.RenderHint.Antialiasing)
            inner.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            self.draw(inner, side / 2, side / 2, size, ratio, font)
            inner.end()
        x, y = middle - side / 2, centre - side / 2
        painter.drawPixmap(
            QPointF(round(x * ratio) / ratio, round(y * ratio) / ratio), self.finished
        )

    def draw(self, painter, middle, centre, size, ratio, font="Segoe UI"):
        """middle is across the screen, and centre is down it."""
        has_cover = not self.cover.isNull()
        top = centre - size * 0.60 if has_cover else centre - size * 0.12
        area = QRectF(middle - size / 2, top, size, size)
        # Whole pixels keep the picture perfectly sharp.
        area.moveTo(round(area.x() * ratio) / ratio, round(area.y() * ratio) / ratio)
        if has_cover:
            painter.setPen(Qt.PenStyle.NoPen)
            for step in range(26, 0, -2):  # A soft shadow
                spread = step * size / 420
                painter.setBrush(QColor(0, 0, 0, 7))
                painter.drawRoundedRect(
                    area.adjusted(-spread, -spread * 0.6, spread, spread * 1.7),
                    size * 0.045 + spread, size * 0.045 + spread,
                )
            painter.drawImage(area, self.sized(round(size * ratio)))
        y = area.bottom() + size * 0.055 if has_cover else top
        for text, share, weight, light in (
            (self.title, 0.068, QFont.Weight.Bold, 1.0),
            (self.artist, 0.044, QFont.Weight.Normal, 0.72),
        ):
            letters = QFont(font)
            letters.setPixelSize(max(12, round(size * share)))
            letters.setWeight(weight)
            painter.setFont(letters)
            painter.setPen(faded(WHITE, light))
            room = size * (1.0 if has_cover else 1.6)
            text = painter.fontMetrics().elidedText(
                " ".join(text.split()), Qt.TextElideMode.ElideRight, int(room)
            )
            row = QRectF(middle - room / 2, y, room, size * share * 1.5)
            painter.drawText(row, Qt.AlignmentFlag.AlignCenter, text)
            y += row.height()


def still_picture(width, height, ratio, colours, poster, lighting):
    """The same look as one still picture, for Windows' own lock screen."""
    picture = still_gradient(width, height, colours)
    if picture is None:
        return None
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.scale(ratio, ratio)
    w, h = width / ratio, height / ratio
    # On the left, clear of Windows' clock and media buttons.
    poster.draw(painter, w * 0.205, h * 0.50, h * 0.44, ratio)
    paint_light(painter, StillLight(lighting, w, h), 1.0)
    painter.end()
    return picture


class Words(QWidget):
    """The poster and the lyrics. Without lyrics, the poster moves to the middle."""

    def __init__(self, parent, page):
        super().__init__(parent)
        self.page = page
        self.poster = Poster()
        self.highlight = None  # From the song, unless someone picked their own
        self.singing = Fade(self, duration=900)  # 0 is only the poster, 1 has words
        self.hint = Fade(self, duration=500)
        self.hint_text = ""
        self.has_words = False
        self.track, self.moment = (), 0.0
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.next_frame)
        self.hint_timer = QTimer(self)
        self.hint_timer.setSingleShot(True)
        self.hint_timer.timeout.connect(lambda: self.hint.go(False))

    def show_hint(self, text, seconds):
        self.hint_text = text
        self.hint.go(True)
        self.hint_timer.start(round(seconds * 1000))

    def showEvent(self, event):
        super().showEvent(event)
        self.timer.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.timer.stop()

    def next_frame(self):
        engine = self.page.engine
        # A paused song keeps its words, standing still.
        ready = engine.lyrics.status == "found" and engine.moment is not None
        if ready:
            self.track, self.moment = engine.lyrics.track, engine.position()
        if self.has_words != ready:
            self.has_words = ready
            self.singing.go(ready)
        if self.singing.amount not in (0.0, 1.0):
            self.update()
        elif engine.live:  # Only the words are moving
            self.update(self.stage().adjusted(-60, -90, 60, 90).toRect())

    def stage(self):
        w, h = self.width(), self.height()
        return QRectF(w * 0.43, h * 0.16, w * 0.52, h * 0.68)

    def look(self):
        look = self.page.look
        untouched = look.highlight == Look().highlight
        if self.highlight is not None and untouched:
            return replace(look, highlight=self.highlight)
        return look

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        amount = self.singing.amount
        glide = amount * amount * (3 - 2 * amount)
        self.poster.draw_ready(
            painter, w * (0.5 - 0.27 * glide), h * 0.5, h * 0.50,
            self.devicePixelRatioF(), self.page.look.font,
        )
        if amount > 0 and self.track:
            painter.setOpacity(max(0.0, amount * 2 - 1))
            self.page.selected.draw(painter, self.stage(), self.track, self.moment, self.look())
        if self.hint.amount > 0:
            painter.setOpacity(self.hint.amount * 0.7)
            font = QFont("Segoe UI")
            font.setPixelSize(15)
            painter.setFont(font)
            painter.setPen(WHITE)
            painter.drawText(
                QRectF(0, h * 0.90, w, 30), Qt.AlignmentFlag.AlignCenter, self.hint_text
            )


class SongScreen(QWidget):
    opened = Signal()
    closed = Signal()

    def __init__(self, page, live, lock=lock_windows):
        super().__init__(
            None,
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.NoDropShadowWindowHint,
        )
        self.setWindowTitle("Live lyrics")
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setCursor(Qt.CursorShape.BlankCursor)
        self.page = page
        self.lock = lock
        self.on = self.locking = self.was_active = False
        self.since = self.last_music = 0.0
        self.start = None  # Where the mouse was
        self.covers = []  # Black windows for any other screens
        self.glow = SongGlow(self) if live else None
        self.words = Words(self, page)
        self.watch = QTimer(self)
        self.watch.setInterval(80)
        self.watch.timeout.connect(self.look_around)
        self.finish = QTimer(self)
        self.finish.setSingleShot(True)
        self.finish.setInterval(LOCKED_MS)
        self.finish.timeout.connect(self.leave)

    def show_song(self, title, artist, cover, colours):
        self.words.poster.set_song(title, artist, cover)
        self.words.highlight = mix(colours[0], WHITE, 0.55)
        self.words.update()
        if self.glow:
            self.glow.set_colours(colours)

    def change_style(self, step):
        """The arrow keys try the other lyric styles, without locking the PC."""
        self.page.step(step)
        self.page.select_shown()
        self.words.show_hint(self.page.selected.name, 1.6)
        self.words.update()

    # ----- Opening and closing -----

    def enter(self):
        if self.on:
            return
        self.on, self.locking, self.was_active = True, False, False
        self.since = self.last_music = time.monotonic()
        self.start = QCursor.pos()
        screen = QGuiApplication.primaryScreen()  # The edge light is there too
        # One extra row stops Windows from giving the whole screen to OpenGL,
        # which can leave old pictures stuck. It is just below the screen.
        self.setGeometry(screen.geometry().adjusted(0, 0, 0, 1))
        for other in QGuiApplication.screens():
            if other is not screen:
                self.covers.append(self.cover(other))
        self.opened.emit()
        self.show()
        hide_outline(self)
        self.come_forward()
        keep_awake(True)
        self.words.show_hint(
            "\u2190  \u2192  change the lyric style.   Anything else locks your PC.", 5
        )
        self.watch.start()

    def cover(self, screen):
        cover = QWidget(None, self.windowFlags() | Qt.WindowType.WindowDoesNotAcceptFocus)
        cover.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        cover.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        cover.setStyleSheet("background: black")
        cover.setCursor(Qt.CursorShape.BlankCursor)
        cover.setGeometry(screen.geometry())
        cover.show()
        return cover

    def come_forward(self):
        self.raise_()
        self.activateWindow()
        ctypes.windll.user32.SetForegroundWindow(ctypes.c_void_p(int(self.winId())))

    def leave(self):
        if not self.on:
            return
        self.on = False
        self.watch.stop()
        self.finish.stop()
        keep_awake(False)
        self.hide()
        for cover in self.covers:
            cover.close()
            cover.deleteLater()
        self.covers.clear()
        self.closed.emit()

    def close_screen(self):
        """Stop for good. Called when the app closes."""
        self.leave()
        if self.glow:
            self.glow.release()
        self.close()

    # ----- Locking -----

    @property
    def settled(self):
        return self.on and time.monotonic() - self.since > GRACE_SECONDS

    def touched(self):
        """Lock the PC. The lyrics stay until Windows has covered them."""
        if not self.settled or self.locking:
            return
        if self.lock():
            self.locking = True
            self.finish.start()
        # If Windows refused, stay here. The next touch tries again.

    def look_around(self):
        """Notice the mouse moving, another window opening, or a long silence."""
        now = time.monotonic()
        if self.page.engine.playing:
            self.last_music = now
        if not self.settled:
            self.start = QCursor.pos()
            self.was_active = self.was_active or self.isActiveWindow()
            return
        moved = (QCursor.pos() - self.start).manhattanLength() > MOVED
        covered = self.was_active and not self.isActiveWindow()
        if moved or covered or now - self.last_music > QUIET_SECONDS:
            self.touched()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            self.change_style(1 if event.key() == Qt.Key.Key_Right else -1)
        elif event.key() not in MEDIA_KEYS and not event.isAutoRepeat():
            self.touched()

    def mousePressEvent(self, event):
        self.touched()

    def wheelEvent(self, event):
        self.touched()

    def closeEvent(self, event):
        if self.on:  # Alt+F4 must not be a way around the lock
            event.ignore()
            self.touched()

    # ----- Looks -----

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.glow:
            self.glow.setGeometry(self.rect())
        self.words.setGeometry(self.rect())
        self.words.raise_()

    def paintEvent(self, event):
        QPainter(self).fillRect(self.rect(), QColor("#08050c"))
