"""The glowing, flowing light around the edges of the screen."""

import math

from PySide6.QtCore import (
    QObject,
    QPointF,
    QRect,
    QRectF,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QImage,
    QPainter,
    QPainterPath,
)

from light_engine import Motion
from ui.overlay import OverlayWindow

FRAME_MS = 16  # About 60 frames per second
SLOW_FRAME_MS = 33  # About 30, which is plenty for slow movement
POINT_SPACING = 40  # Distance between the points that shape the wavy line
GLOW_SCALE = 8  # The glow is drawn this many times smaller, then enlarged
CORNER_RADIUS = 10

FADE_IN_MS, FADE_OUT_MS = 500, 250


class LightEffect:
    """Works out the shape of the light. Its colours and movement come from motion."""

    def __init__(self, motion):
        self.motion = motion
        self.width = self.height = 1
        self.thickness = 10  # Typical thickness of the bright line, in pixels
        self.glow = 0.8  # 0 is no glow, 1 is the strongest

    @property
    def glow_depth(self):
        """How far the glow reaches into the screen."""
        return 30 + 75 * self.glow if self.glow > 0 else 0

    @property
    def reach(self):
        """The furthest any light can get from the screen edge."""
        return math.ceil(self.thickness * 2.3 + self.glow_depth + CORNER_RADIUS)

    def line_thickness(self, position):
        """Thickness at a point on the border. Position runs from 0 to 1."""
        # Whole numbers of waves make the end join up with the start.
        turn, flow = position * math.tau, self.motion.flow
        wave = (
            0.45 * math.sin(turn * 2 + flow)
            + 0.33 * math.sin(turn * 4 - flow * 1.4)
            + 0.22 * math.sin(turn * 7 + flow * 2.1)
        )
        return self.thickness * self.motion.swell * max(0.1, 0.72 + 0.85 * wave)

    def inner_edge(self):
        """Points along the wavy line for each side, plus the corner thicknesses."""
        w, h = self.width, self.height
        border = 2 * (w + h)
        sides = []
        start = 0
        for length in (w, h, w, h):  # Top, right, bottom, left
            count = max(2, round(length / POINT_SPACING))
            sides.append(
                [
                    (
                        length * i / count,
                        self.line_thickness((start + length * i / count) / border),
                    )
                    for i in range(count + 1)
                ]
            )
            start += length
        return sides

    def ring(self, sides, extra=0):
        """The area between the screen edge and the wavy line, moved in by extra."""
        w, h = self.width, self.height
        # Turns (distance along the side, distance inwards) into a screen position.
        place = (
            lambda along, inward: QPointF(along, inward),
            lambda along, inward: QPointF(w - inward, along),
            lambda along, inward: QPointF(w - along, h - inward),
            lambda along, inward: QPointF(inward, h - along),
        )
        lengths = (w, h, w, h)
        inner = QPainterPath()
        for side, points in enumerate(sides):
            first = max(0, points[0][1]) + extra  # Thickness at this corner
            last = max(0, points[-1][1]) + extra  # Thickness at the next corner
            curve = CORNER_RADIUS + extra * 0.6
            begin, end = first + curve, lengths[side] - last - curve
            corner = place[side](first, first)
            entry = place[side](begin, first)
            if side == 0:
                inner.moveTo(entry)
            else:
                inner.quadTo(corner, entry)
            for along, thickness in points:
                if begin < along < end:
                    inner.lineTo(place[side](along, max(0, thickness) + extra))
            inner.lineTo(place[side](end, last))
        first = max(0, sides[0][0][1]) + extra
        inner.quadTo(QPointF(first, first), inner.elementAt(0))
        ring = QPainterPath()  # Overlapping shapes cancel out, leaving a ring
        # Going slightly off-screen avoids a faint line at the very edge.
        ring.addRect(QRectF(-8, -8, w + 16, h + 16))
        ring.addPath(inner)
        return ring

    def colour_blend(self):
        return self.motion.gradient(self.width, self.height)

    def draw_glow(self, sides, blend):
        """Draw the soft glow as a small picture. Enlarging it blurs it for free."""
        image = QImage(
            math.ceil(self.width / GLOW_SCALE),
            math.ceil(self.height / GLOW_SCALE),
            QImage.Format.Format_ARGB32_Premultiplied,
        )
        image.fill(Qt.GlobalColor.transparent)
        if self.glow <= 0:
            return image
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.scale(1 / GLOW_SCALE, 1 / GLOW_SCALE)
        # A blurry shape needs fewer points than the sharp line, so skip some.
        sides = [[side[0], *side[4:-1:4], side[-1]] for side in sides]
        # Each layer replaces the one below: faint and wide, to bright and narrow.
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        layers = max(5, round(self.glow_depth / 8))
        strength = (0.45 + 0.55 * self.glow) * min(1.0, 0.6 + 0.4 * self.motion.swell)
        for layer in range(layers):
            nearness = (layer + 1) / layers
            # Two glows in one: a tight, bright halo and a wide, faint haze.
            light = 0.72 * nearness**8 + 0.24 * nearness**3
            painter.setBrush(QColor(255, 255, 255, round(255 * strength * light)))
            painter.drawPath(self.ring(sides, self.glow_depth * (1 - nearness)))
        # So far it is white. Colour it in without changing its transparency.
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        painter.fillRect(QRectF(0, 0, self.width, self.height), blend)
        painter.end()
        return image


class EdgeStrip(OverlayWindow):
    """One of the four windows. Each shows its own part of the same picture."""

    def __init__(self, lighting):
        super().__init__()
        self.lighting = lighting
        self.area = QRect()  # Position within the screen

    def paintEvent(self, event):
        light = self.lighting
        if light.line is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.translate(-self.area.topLeft())
        level = light.engine.motion.level * light.engine.screen_brightness
        paint_light(painter, light, level)


def paint_light(painter, light, level):
    """Draw a finished frame. light has its glow_image, line, soft_line and blend."""
    painter.setOpacity(level)
    painter.drawImage(
        QRectF(
            0, 0, light.glow_image.width() * GLOW_SCALE,
            light.glow_image.height() * GLOW_SCALE,
        ),
        light.glow_image,
    )
    # A faint, slightly wider copy softens the line where it meets the glow.
    painter.setOpacity(0.35 * level)
    painter.fillPath(light.soft_line, light.blend)
    painter.setOpacity(level)
    painter.fillPath(light.line, light.blend)
    painter.setOpacity(1.0)


class StillLight:
    """One frame of the same light, for a still picture."""

    MOMENT = 0.12  # Laps. The bright part is then near the top left.

    def __init__(self, lighting, width, height):
        motion = Motion(lighting.engine.palette)
        motion.turn, motion.flow = self.MOMENT, 1.0
        effect = LightEffect(motion)
        effect.width, effect.height = width, height
        effect.thickness, effect.glow = lighting.effect.thickness, lighting.effect.glow
        sides = effect.inner_edge()
        self.line, self.soft_line = effect.ring(sides), effect.ring(sides, 2.5)
        self.blend = effect.colour_blend()
        self.glow_image = effect.draw_glow(sides, self.blend)


class EdgeLighting(QObject):
    """Shows the shared light around the edges of the screen."""

    enabled_changed = Signal(bool)

    def __init__(self, engine, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.effect = LightEffect(engine.motion)
        self.enabled = False
        self.line = self.soft_line = self.blend = self.glow_image = None

        self.strips = [EdgeStrip(self) for _ in range(4)]
        self.frame = 0
        self.drawn_look = None
        self.fade = QVariantAnimation(self)  # Fades the light in and out
        self.fade.setStartValue(0.0)
        self.fade.setEndValue(1.0)
        self.fade.valueChanged.connect(self.set_opacity)
        self.fade.finished.connect(self.hide_if_off)
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(FRAME_MS)
        self.timer.timeout.connect(self.next_frame)
        # The taskbar can cover the light when it is used, so go back on top.
        self.on_top_timer = QTimer(self)
        self.on_top_timer.setInterval(1000)
        self.on_top_timer.timeout.connect(self.bring_to_front)

        self.screen = None
        QGuiApplication.instance().primaryScreenChanged.connect(self.follow_screen)
        self.follow_screen(QGuiApplication.primaryScreen())

    # ----- Settings -----

    def set_enabled(self, enabled):
        if enabled == self.enabled:
            return
        self.enabled = enabled
        if enabled:
            if not self.timer.isActive():  # It may still be fading out
                self.place_strips()
                self.prepare_frame()
                self.set_opacity(0.0)
                for strip in self.strips:
                    strip.show()
                self.timer.start()
                self.on_top_timer.start()
            self.fade.setDuration(FADE_IN_MS)
            self.fade.setDirection(QVariantAnimation.Direction.Forward)
        else:
            self.fade.setDuration(FADE_OUT_MS)
            self.fade.setDirection(QVariantAnimation.Direction.Backward)
        if self.fade.state() != QVariantAnimation.State.Running:
            self.fade.start()
        self.enabled_changed.emit(enabled)

    def set_opacity(self, opacity):
        for strip in self.strips:
            strip.setWindowOpacity(opacity)

    def hide_if_off(self):
        if not self.enabled:
            self.timer.stop()
            self.on_top_timer.stop()
            for strip in self.strips:
                strip.hide()

    def toggle(self):
        self.set_enabled(not self.enabled)

    def set_thickness(self, pixels):
        self.effect.thickness = pixels
        self.place_strips()

    def set_glow(self, percent):
        self.effect.glow = percent / 100
        self.place_strips()

    # ----- Windows -----

    def follow_screen(self, screen):
        if self.screen is not None:
            try:
                self.screen.geometryChanged.disconnect(self.place_strips)
            except RuntimeError:
                pass  # The old screen has already been unplugged
        self.screen = screen
        if screen is not None:
            screen.geometryChanged.connect(self.place_strips)
            self.place_strips()

    def place_strips(self):
        """Put one window along each edge, only as deep as the light needs."""
        if self.screen is None:
            return
        area = self.screen.geometry()
        w, h = area.width(), area.height()
        self.effect.width, self.effect.height = w, h
        # A multiple of 4 stays a whole number of real pixels at 125%, 150% and
        # 175% display scaling, which prevents gaps between the windows.
        depth = min(math.ceil(self.effect.reach / 4) * 4, h // 3)
        places = (
            QRect(0, 0, w, depth),
            QRect(w - depth, depth, depth, h - 2 * depth),
            QRect(0, h - depth, w, depth),
            QRect(0, depth, depth, h - 2 * depth),
        )
        for strip, place in zip(self.strips, places):
            strip.area = place
            strip.setGeometry(place.translated(area.topLeft()))

    def bring_to_front(self):
        for strip in self.strips:
            strip.bring_to_front()

    def close(self):
        self.set_enabled(False)
        self.fade.stop()  # Closing shouldn't wait for the fade
        self.hide_if_off()
        for strip in self.strips:
            strip.close()

    # ----- Animation -----

    def next_frame(self):
        self.engine.tick()
        # Nothing moves in the Still mode, so only look now and then for changes.
        resting = self.engine.motion.resting and self.look() == self.drawn_look
        slow = resting or self.engine.mode in ("Idle", "Breathe", "Still")
        frame_ms = SLOW_FRAME_MS if slow else FRAME_MS
        if self.timer.interval() != frame_ms:
            self.timer.setInterval(frame_ms)
        if resting:
            return
        self.prepare_frame()
        self.drawn_look = self.look()
        for strip in self.strips:
            strip.update()

    def look(self):
        """Settings that change the picture even when nothing is moving."""
        return (
            self.engine.screen_brightness, self.effect.thickness, self.effect.glow,
            self.effect.width, self.effect.height, self.engine.motion.turn,
        )

    def prepare_frame(self):
        """Work out the picture once, so that all four windows can share it."""
        sides = self.effect.inner_edge()
        self.line = self.effect.ring(sides)
        self.soft_line = self.effect.ring(sides, 2.5)
        self.blend = self.effect.colour_blend()
        # The glow is so soft that updating it every other frame looks the same.
        if self.frame % 2 == 0 or self.glow_image is None:
            self.glow_image = self.effect.draw_glow(sides, self.blend)
        self.frame += 1
