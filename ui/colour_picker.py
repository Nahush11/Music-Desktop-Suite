"""A colour wheel with a brightness slider."""

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QConicalGradient,
    QPainter,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ui.colours import faded
from ui.controls import GlowSlider, make_label
from ui.surfaces import WHITE, draw_glow

WHEEL_SIZE = 132
EDGE = 8  # Room round the wheel for its glow


class ColourWheel(QWidget):
    """Hue goes round the wheel. Paler colours are nearer the middle."""

    picked = Signal()

    def __init__(self, name):
        super().__init__()
        self.setFixedSize(WHEEL_SIZE, WHEEL_SIZE)
        self.setAccessibleName(name)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.hue = 0.0
        self.saturation = 1.0
        self.brightness = 1.0

    @property
    def radius(self):
        return WHEEL_SIZE / 2 - EDGE

    def colour(self):
        return QColor.fromHsvF(self.hue, self.saturation, self.brightness)

    def pick(self, position):
        offset = QPointF(position) - QPointF(WHEEL_SIZE / 2, WHEEL_SIZE / 2)
        self.hue = (math.atan2(-offset.y(), offset.x()) / math.tau) % 1.0
        self.saturation = min(1.0, math.hypot(offset.x(), offset.y()) / self.radius)
        self.update()
        self.picked.emit()

    def mousePressEvent(self, event):
        self.pick(event.position())

    def mouseMoveEvent(self, event):
        self.pick(event.position())

    def keyPressEvent(self, event):
        """The arrow keys work too: left and right for hue, up and down for paleness."""
        steps = {
            Qt.Key.Key_Left: (-0.02, 0),
            Qt.Key.Key_Right: (0.02, 0),
            Qt.Key.Key_Up: (0, 0.05),
            Qt.Key.Key_Down: (0, -0.05),
        }
        if event.key() not in steps:
            super().keyPressEvent(event)
            return
        turn, stronger = steps[event.key()]
        self.hue = (self.hue + turn) % 1.0
        self.saturation = min(1.0, max(0.0, self.saturation + stronger))
        self.update()
        self.picked.emit()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(1.0 if self.isEnabled() else 0.35)
        centre = QPointF(WHEEL_SIZE / 2, WHEEL_SIZE / 2)
        hues = QConicalGradient(centre, 0)
        for step in range(13):
            hues.setColorAt(
                step / 12, QColor.fromHsvF(step / 12 % 1, 0.92, 0.25 + 0.75 * self.brightness)
            )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(hues)
        painter.drawEllipse(centre, self.radius, self.radius)
        pale = QRadialGradient(centre, self.radius)
        level = round(255 * (0.25 + 0.75 * self.brightness))
        pale.setColorAt(0, QColor(level, level, level))
        pale.setColorAt(1, QColor(level, level, level, 0))
        painter.setBrush(pale)
        painter.drawEllipse(centre, self.radius, self.radius)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(faded(WHITE, 0.8 if self.hasFocus() else 0.18), 1.2))
        painter.drawEllipse(centre, self.radius, self.radius)

        angle, away = self.hue * math.tau, self.saturation * self.radius
        spot = centre + QPointF(math.cos(angle) * away, -math.sin(angle) * away)
        draw_glow(painter, spot, 15, QColor("#000000"), 0.45)
        painter.setPen(QPen(WHITE, 2.2))
        painter.setBrush(self.colour())
        painter.drawEllipse(QRectF(spot.x() - 8, spot.y() - 8, 16, 16))


class ColourPicker(QWidget):
    changed = Signal(QColor)

    def __init__(self, theme, name):
        super().__init__()
        self.wheel = ColourWheel(name)
        self.slider = GlowSlider(theme)
        self.slider.setRange(5, 100)
        self.slider.setFixedWidth(WHEEL_SIZE)
        self.slider.setAccessibleName(f"{name} brightness")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.label = make_label("muted", name)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.label)
        layout.addWidget(self.wheel)
        layout.addWidget(self.slider)
        self.setFixedWidth(WHEEL_SIZE)
        self.wheel.picked.connect(self.tell)
        self.slider.valueChanged.connect(self.change_brightness)

    def set_colour(self, colour):
        """Show a colour without announcing it as a new choice."""
        hue, saturation, value, _ = QColor(colour).getHsvF()
        self.wheel.hue, self.wheel.saturation = max(hue, 0.0), saturation
        self.wheel.brightness = value
        self.slider.blockSignals(True)
        self.slider.setValue(round(value * 100))
        self.slider.blockSignals(False)
        self.wheel.update()

    def change_brightness(self, value):
        self.wheel.brightness = value / 100
        self.wheel.update()
        self.tell()

    def tell(self):
        self.changed.emit(self.wheel.colour())
