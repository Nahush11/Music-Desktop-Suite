"""The coloured light that fills the window behind every page.

It is black, with three wide coloured lights, fading back to black at the
bottom. A film-like grain sits on top and is strongest where it is brightest.
"""

import math
import os
from dataclasses import dataclass

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import QWidget

from ui.colours import faded, mix
from ui.live_background import LiveBackground, graphics_ready
from ui.surfaces import draw_glow
from ui.theme import BASE

SCALE = 4  # Drawn this many times smaller, then enlarged, which is much faster
GRAIN_SIZE = 256
GRAIN_STRENGTH = 64  # From 0 to 255
MOVE_MS = 650


@dataclass(frozen=True)
class Light:
    """One light. All its numbers are fractions, so it suits any window size."""

    x: float  # 0 is the left edge, 1 is the right
    y: float  # 0 is the top, 1 is the bottom
    size: float  # Compared with the width
    strength: float


# The first two lights use the two colours, and the third is a mixture.
TILE_LIGHTS = (Light(0.40, 0.45, 0.62, 0.62), Light(1.02, 0.15, 0.55, 0.75), Light(0.05, 0.0, 0.4, 0.12))


def make_grain():
    """A tile of random black specks. They darken bright areas and leave black alone."""
    specks = bytes(value * GRAIN_STRENGTH // 255 for value in os.urandom(GRAIN_SIZE**2))
    image = QImage(
        specks, GRAIN_SIZE, GRAIN_SIZE, GRAIN_SIZE, QImage.Format.Format_Alpha8
    )
    return QPixmap.fromImage(
        image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    )


def paint_lights(width, height, ratio, colours, lights, dusk=0.0):
    """Return a finished picture of the lights. dusk is how dark the bottom gets."""
    first, second = colours
    small = QImage(
        math.ceil(width / SCALE) + 1,
        math.ceil(height / SCALE) + 1,
        QImage.Format.Format_RGB32,
    )
    small.fill(QColor(BASE))
    painter = QPainter(small)
    painter.scale(1 / SCALE, 1 / SCALE)
    for light, colour in zip(lights, (first, second, mix(first, second, 0.5))):
        draw_glow(
            painter,
            QPointF(width * light.x, height * light.y),
            max(1.0, width * light.size),
            colour,
            min(1.0, light.strength),
        )
    if dusk:
        shade = QLinearGradient(0, height * 0.35, 0, height)
        shade.setColorAt(0, faded(QColor(BASE), 0))
        shade.setColorAt(0.65, faded(QColor(BASE), dusk * 0.8))
        shade.setColorAt(1, faded(QColor(BASE), dusk))
        painter.fillRect(
            QRectF(0, 0, width + SCALE * 2, height + SCALE * 2), shade
        )
    painter.end()

    full = QPixmap(math.ceil(width * ratio), math.ceil(height * ratio))
    painter = QPainter(full)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.drawImage(
        QRectF(0, 0, small.width() * SCALE * ratio, small.height() * SCALE * ratio),
        small,
    )
    painter.drawTiledPixmap(full.rect(), grain())
    painter.end()
    full.setDevicePixelRatio(ratio)
    return full


def grain():
    if grain.tile is None:
        grain.tile = make_grain()
    return grain.tile


grain.tile = None  # Made the first time it is needed, then kept


class Backdrop(QWidget):
    """The window's background: a live one, or a still picture as a fallback.

    The live one (live_background.py) needs a fairly modern graphics card. Without
    it, the picture is used, and each page says how it would like to be lit.

    A page has lights(), which returns three Lights, and palette_colours(), which
    returns two colours, or None to use the album's.
    """

    redrawn = Signal()

    def __init__(self, theme):
        super().__init__()
        self.theme = theme
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.live = None
        if graphics_ready():
            self.live = LiveBackground(self)
            self.live.failed.connect(self.use_picture)
        self.picture = QPixmap()
        self.page = None
        self.shown = None  # What was drawn last
        self.old = None  # The lights and colours we are moving away from
        self.glide = QVariantAnimation(self)
        self.glide.setDuration(MOVE_MS)
        self.glide.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.glide.setStartValue(0.0)
        self.glide.setEndValue(1.0)
        self.glide.valueChanged.connect(self.redraw)
        theme.colours_changed.connect(self.redraw)

    def use_picture(self):
        """The live background failed, so go back to the still picture."""
        self.live.hide()
        self.live.close_background()
        self.live = None
        self.redraw()

    def uncover(self, painter, widget, brush=None):
        """Wipe what has been painted so far, showing the background again.

        painter belongs to widget, which lies on top of the background. A brush
        that fades out gives the wiped area a soft edge.
        """
        area = QRectF(widget.rect())
        brush = brush or QColor("black")
        if self.live:
            # The live background lies below everything, so simply erase.
            painter.setCompositionMode(
                QPainter.CompositionMode.CompositionMode_DestinationOut
            )
            painter.fillRect(area, brush)
            painter.setCompositionMode(
                QPainter.CompositionMode.CompositionMode_SourceOver
            )
            return
        # Copy that part of the picture, then fade the copy with the brush.
        ratio = self.picture.devicePixelRatio()
        piece = QPixmap(widget.size() * ratio)
        piece.setDevicePixelRatio(ratio)
        piece.fill(Qt.GlobalColor.transparent)
        copy = QPainter(piece)
        copy.drawPixmap(-widget.mapTo(self, QPoint(0, 0)), self.picture)
        copy.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        copy.fillRect(area, brush)
        copy.end()
        painter.drawPixmap(0, 0, piece)

    def light_page(self, page):
        """Glide to the lights and colours that this page asks for."""
        old = self.current() if self.page else None
        self.page = page
        self.relight(old)

    def relight(self, old=None):
        """Call this when the current page wants different lights or colours."""
        if self.live:  # It has its own colours, but must find the new text
            self.live.finder.searched = -9.0
            return
        self.old = old or self.shown
        self.glide.stop()
        self.glide.start()

    def current(self):
        """The lights and colours to draw now, even halfway through a glide."""
        lights = self.page.lights()
        colours = self.page.palette_colours() or self.theme.ambient
        if self.old and self.glide.state() == QVariantAnimation.State.Running:
            amount = self.glide.currentValue()
            old_lights, old_colours = self.old
            blend = lambda a, b: a + (b - a) * amount
            lights = tuple(
                Light(
                    blend(a.x, b.x),
                    blend(a.y, b.y),
                    blend(a.size, b.size),
                    blend(a.strength, b.strength),
                )
                for a, b in zip(old_lights, lights)
            )
            colours = tuple(mix(a, b, amount) for a, b in zip(old_colours, colours))
        return lights, colours

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.live:
            self.live.setGeometry(self.rect())
        self.redraw()

    def redraw(self):
        """Prepare the picture once. Painting it afterwards costs almost nothing."""
        if self.live or self.page is None or not self.width() or not self.height():
            return
        self.shown = lights, colours = self.current()
        self.picture = paint_lights(
            self.width(), self.height(), self.devicePixelRatioF(), colours, lights, 0.92
        )
        self.update()
        self.redrawn.emit()

    def top_colour(self):
        """The average colour along the top edge, used for the title bar."""
        if self.live:
            return QColor(BASE)
        strip = self.picture.copy(0, 0, self.picture.width(), 8).toImage()
        return strip.scaled(
            1, 1, mode=Qt.TransformationMode.SmoothTransformation
        ).pixelColor(0, 0)

    def paintEvent(self, event):
        if self.live:
            return
        painter = QPainter(self)
        painter.setClipRect(event.rect())
        painter.drawPixmap(0, 0, self.picture)
