"""An animated bar visualiser.

The movement is a PLACEHOLDER made from sine waves. It does not hear the music.
Later, real audio levels can replace the numbers made by placeholder_level().
"""

import math

from PySide6.QtCore import QElapsedTimer, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter
from PySide6.QtWidgets import QWidget

FRAME_MS = 16  # About 60 frames per second
BAR_SPACING = 14
BAR_WIDTH = 8
RESTING_LEVEL = 0.05


def placeholder_level(position, seconds):
    """Return a bar height from 0 to 1. Position runs from 0 (left) to 1 (right)."""
    wave = (
        math.sin(position * 9 + seconds * 2.1)
        + math.sin(position * 23 - seconds * 3.4)
        + math.sin(position * 41 + seconds * 5.2)
    ) / 3
    arch = math.sin(math.pi * position)  # Taller in the middle
    return (0.5 + 0.5 * wave) * (0.35 + 0.65 * arch)


class Visualiser(QWidget):
    def __init__(self, theme):
        super().__init__()
        self.theme = theme
        self.playing = False
        self.energy = 0.0  # Fades between 0 (resting) and 1 (full movement)
        self.seconds = 0.0
        self.setMinimumHeight(110)
        self.setAccessibleName("Visualiser preview")

        self.clock = QElapsedTimer()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(FRAME_MS)
        self.timer.timeout.connect(self.next_frame)
        theme.accent_changed.connect(self.update)

    def set_playing(self, playing):
        self.playing = playing
        self.start_if_needed()

    def start_if_needed(self):
        # Hidden or resting visualisers don't animate, which saves power.
        if self.isVisible() and (self.playing or self.energy > 0):
            if not self.timer.isActive():
                self.clock.start()
                self.timer.start()

    def showEvent(self, event):
        super().showEvent(event)
        self.start_if_needed()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.timer.stop()

    def next_frame(self):
        # Using real elapsed time keeps the speed steady on slow computers.
        elapsed = min(self.clock.restart() / 1000, 0.1)
        self.seconds += elapsed
        target = 1.0 if self.playing else 0.0
        self.energy += (target - self.energy) * min(1.0, elapsed * 4)
        if not self.playing and self.energy < 0.005:
            self.energy = 0.0
            self.timer.stop()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)

        accent = QColor(self.theme.accent)
        middle = self.height() / 2
        gradient = QLinearGradient(0, 0, 0, self.height())
        gradient.setColorAt(0, accent.lighter(135))
        gradient.setColorAt(0.5, accent)
        gradient.setColorAt(1, accent.darker(200))
        glow = QColor(accent)
        glow.setAlpha(38)

        count = max(2, self.width() // BAR_SPACING)
        left = (self.width() - (count - 1) * BAR_SPACING - BAR_WIDTH) / 2
        for index in range(count):
            level = placeholder_level(index / (count - 1), self.seconds)
            level = RESTING_LEVEL + (level - RESTING_LEVEL) * self.energy
            height = max(BAR_WIDTH, level * (self.height() - 8))
            bar = QRectF(
                left + index * BAR_SPACING, middle - height / 2, BAR_WIDTH, height
            )
            # A larger, faint bar behind each one gives a soft glow.
            painter.setBrush(glow)
            painter.drawRoundedRect(bar.adjusted(-3, -3, 3, 3), 7, 7)
            painter.setBrush(gradient)
            painter.drawRoundedRect(bar, 4, 4)
