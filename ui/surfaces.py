"""Soft "glass" surfaces, glows and shadows, shared so every page matches."""

import math

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QFrame, QWidget

from ui.colours import faded, mix

WHITE = QColor("#ffffff")
SHADOW_SCALE = 8  # Shadows are blurry, so a tiny picture of them is enough
SHADOW_REACH = 36
SHADOW_DROP = 12


class Fade(QVariantAnimation):
    """A number that glides between 0 and 1, repainting its widget as it moves."""

    def __init__(self, widget, amount=0.0, duration=180):
        super().__init__(widget)
        self.amount = amount
        self.setDuration(duration)
        self.valueChanged.connect(self.step)

    def step(self, amount):
        self.amount = amount
        self.parent().update()

    def go(self, wanted):
        """Glide to 1 if wanted is True, or back to 0."""
        self.stop()
        self.setStartValue(self.amount)
        self.setEndValue(1.0 if wanted else 0.0)
        self.start()


class HoverFade(Fade):
    """A Fade that follows the mouse moving on and off its widget."""

    def __init__(self, widget):
        super().__init__(widget)
        widget.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Enter:
            self.go(True)
        elif event.type() == QEvent.Type.Leave:
            self.go(False)
        return False  # Let the widget handle the event as usual


def across(area, first, second):
    """A gradient running diagonally over an area."""
    blend = QLinearGradient(area.topLeft(), area.bottomRight())
    blend.setColorAt(0, first)
    blend.setColorAt(1, second)
    return blend


def draw_edge(painter, area, radius, strength=1.0):
    """A hairline that is lighter on top, as if lit from above."""
    light = QLinearGradient(area.topLeft(), area.bottomLeft())
    light.setColorAt(0, faded(WHITE, 0.15 * strength))
    light.setColorAt(0.5, faded(WHITE, 0.05 * strength))
    light.setColorAt(1, faded(WHITE, 0.03 * strength))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(light, 1))
    painter.drawRoundedRect(area.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)


def draw_glass(painter, area, radius, tint, strength=1.0):
    """A see-through panel with a hint of colour in its top-left corner."""
    area = QRectF(area)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(
        across(
            area,
            faded(mix(WHITE, tint, 0.55), 0.105 * strength),
            faded(WHITE, 0.035 * strength),
        )
    )
    painter.drawRoundedRect(area, radius, radius)
    draw_edge(painter, area, radius, strength)


def draw_panel(painter, area, radius):
    """Dark smoked glass, for things that float above other content."""
    area = QRectF(area)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(21, 21, 26, 240))
    painter.drawRoundedRect(area, radius, radius)
    draw_edge(painter, area, radius, 1.2)


def draw_glow(painter, centre, radius, colour, strength):
    """A soft round light that fades smoothly to nothing."""
    glow = QRadialGradient(centre, radius)
    # These follow a bell curve, so there is no visible outer ring.
    for place, amount in ((0, 1), (0.2, 0.86), (0.4, 0.53), (0.6, 0.23), (0.8, 0.06)):
        glow.setColorAt(place, faded(colour, strength * amount))
    glow.setColorAt(1, faded(colour, 0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(glow)
    painter.drawEllipse(QPointF(centre), radius, radius)


class GlassCard(QFrame):
    """A translucent panel. Put it on a ShadowCanvas to give it a shadow."""

    def calm_area(self):
        """The live background holds back behind the whole card."""
        return self.rect()

    def __init__(self, theme):
        super().__init__()
        self.theme = theme
        theme.colours_changed.connect(self.update)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        draw_glass(painter, self.rect(), 20, self.theme.accent_now)


class ShadowCanvas(QWidget):
    """A see-through page that paints a soft shadow under each GlassCard."""

    def __init__(self):
        super().__init__()
        self.places = None
        self.shadows = QImage()

    def paintEvent(self, event):
        places = [card.geometry() for card in self.findChildren(GlassCard)]
        if places != self.places:
            self.places = places
            self.draw_shadows()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(
            QRectF(
                0,
                0,
                self.shadows.width() * SHADOW_SCALE,
                self.shadows.height() * SHADOW_SCALE,
            ),
            self.shadows,
        )

    def draw_shadows(self):
        self.shadows = QImage(
            math.ceil(self.width() / SHADOW_SCALE),
            math.ceil(self.height() / SHADOW_SCALE),
            QImage.Format.Format_ARGB32_Premultiplied,
        )
        self.shadows.fill(Qt.GlobalColor.transparent)
        painter = QPainter(self.shadows)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(1 / SHADOW_SCALE, 1 / SHADOW_SCALE)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 9))
        # Many faint shapes, each a little larger, add up to a soft blur.
        for place in self.places:
            for grow in range(-12, SHADOW_REACH, 4):
                shape = QRectF(place).adjusted(-grow, -grow, grow, grow)
                shape.translate(0, SHADOW_DROP)
                painter.drawRoundedRect(shape, 20 + grow, 20 + grow)
        painter.end()
