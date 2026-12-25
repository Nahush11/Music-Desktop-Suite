"""The expanded album cover, which grows to fill the whole window."""

import math

from PySide6.QtCore import QEasingCurve, QElapsedTimer, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QGraphicsOpacityEffect, QHBoxLayout, QVBoxLayout, QWidget

from ui.controls import RoundButton, Segmented
from ui.cover_styles import STYLES, draw_cover
from ui.icons import SHRINK
from ui.player_card import SongText, TransportRow

GROW_MS = 420
DRIFT_SECONDS = 32  # The cover slowly moves closer, then away again
DRIFT = 0.05


class CoverView(QWidget):
    def __init__(self, theme, parent):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.style_name = "Original"
        self.cover = None  # The QPixmap being shown
        self.picture = QPixmap()
        self.start_area = QRectF()
        self.hide()

        self.title = SongText("coverTitle")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.artist = SongText("coverArtist")
        self.artist.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.transport = TransportRow()
        self.styles = Segmented(theme, STYLES, self.style_name, "cover style")
        self.styles.chosen.connect(self.set_style)
        close = RoundButton(SHRINK, "Close the large cover", 36)
        close.clicked.connect(self.collapse)

        bottom = QHBoxLayout()
        bottom.setSpacing(10)
        bottom.addStretch()
        bottom.addWidget(self.styles)
        bottom.addWidget(close)
        bottom.addStretch()
        self.controls = QWidget(self)
        layout = QVBoxLayout(self.controls)
        layout.setContentsMargins(32, 0, 32, 28)
        layout.setSpacing(4)
        layout.addWidget(self.title)
        layout.addWidget(self.artist)
        layout.addSpacing(14)
        layout.addWidget(self.transport, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addSpacing(16)
        layout.addLayout(bottom)
        self.controls_fade = QGraphicsOpacityEffect(self.controls)
        self.controls.setGraphicsEffect(self.controls_fade)

        self.amount = 0.0  # 0 is the small artwork, 1 fills the window
        self.grow = QVariantAnimation(self)
        self.grow.setDuration(GROW_MS)
        self.grow.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.grow.setStartValue(0.0)
        self.grow.setEndValue(1.0)
        self.grow.valueChanged.connect(self.grown)
        self.grow.finished.connect(self.settled)
        self.clock = QElapsedTimer()
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self.update)
        # Redrawing the cover takes a moment, so wait until resizing stops.
        self.redraw_soon = QTimer(self)
        self.redraw_soon.setSingleShot(True)
        self.redraw_soon.setInterval(120)
        self.redraw_soon.timeout.connect(self.redraw)

    # ----- Opening and closing -----

    def expand(self, cover, area):
        """Grow from the small artwork, which is at the given place."""
        self.cover = cover
        self.start_area = QRectF(area)
        self.setGeometry(self.parentWidget().rect())
        self.redraw()
        self.controls_fade.setOpacity(0.0)
        self.controls.show()
        self.show()
        self.raise_()
        self.setFocus()
        self.clock.start()
        self.grow.setDirection(QVariantAnimation.Direction.Forward)
        self.grow.start()

    def collapse(self):
        self.timer.stop()
        self.grow.setDirection(QVariantAnimation.Direction.Backward)
        if self.grow.state() != QVariantAnimation.State.Running:
            self.grow.start()

    def grown(self, amount):
        self.amount = amount
        self.controls_fade.setOpacity(max(0.0, (amount - 0.6) / 0.4))
        self.update()

    def settled(self):
        if self.grow.direction() == QVariantAnimation.Direction.Backward:
            self.hide()
            return
        self.clock.restart()
        self.start_drifting()

    def start_drifting(self):
        # The drawn styles have a fine grid, which would shimmer if it moved.
        if self.isVisible() and self.style_name == "Original":
            self.timer.start()
        else:
            self.timer.stop()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.collapse()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        event.accept()  # Don't let clicks reach the page underneath

    # ----- The picture -----

    def show_song(self, title, artist, status, cover):
        self.title.set_full_text(title)
        self.artist.set_full_text(artist)
        self.transport.set_status(status)
        if not self.isVisible():
            return
        if cover.isNull():
            self.collapse()
        elif cover.cacheKey() != self.cover.cacheKey():
            self.cover = cover
            self.redraw()

    def set_style(self, name):
        self.style_name = name
        self.clock.restart()
        self.start_drifting()
        self.redraw()

    def redraw(self):
        if self.cover is not None and not self.cover.isNull():
            self.picture = QPixmap.fromImage(
                draw_cover(
                    self.cover.toImage(),
                    self.style_name,
                    self.width(),
                    self.height(),
                    self.devicePixelRatioF(),
                )
            )
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        height = self.controls.sizeHint().height()
        self.controls.setGeometry(0, self.height() - height, self.width(), height)
        if self.isVisible():
            self.redraw_soon.start()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        amount = self.amount
        full, start = QRectF(self.rect()), self.start_area
        area = QRectF(
            start.x() + (full.x() - start.x()) * amount,
            start.y() + (full.y() - start.y()) * amount,
            start.width() + (full.width() - start.width()) * amount,
            start.height() + (full.height() - start.height()) * amount,
        )
        source = QRectF(self.picture.rect())
        if amount < 1:
            shape = QPainterPath()
            shape.addRoundedRect(area, 18 * (1 - amount), 18 * (1 - amount))
            painter.setClipPath(shape)
            # Show the same part of the cover that the small artwork shows.
            shown = area.width() / area.height()
            wanted = min(source.width(), source.height() * shown)
            source = QRectF(
                source.center().x() - wanted / 2, 0, wanted, source.height()
            )
        elif self.timer.isActive():
            turn = self.clock.elapsed() / 1000 / DRIFT_SECONDS
            zoom = DRIFT * (0.5 - 0.5 * math.cos(turn * math.tau))
            source.adjust(
                source.width() * zoom / 2,
                source.height() * zoom / 2,
                -source.width() * zoom / 2,
                -source.height() * zoom / 2,
            )
        painter.drawPixmap(area, self.picture, source)
        # Darken the bottom, so the song's name and buttons are easy to read.
        dusk = QLinearGradient(0, area.y() + area.height() * 0.42, 0, area.bottom())
        dusk.setColorAt(0, QColor(0, 0, 0, 0))
        dusk.setColorAt(0.6, QColor(0, 0, 0, round(165 * amount)))
        dusk.setColorAt(1, QColor(0, 0, 0, round(225 * amount)))
        painter.fillRect(area, dusk)
