"""The living background: soft lights that move like liquid when the mouse passes.

The graphics card does all the drawing. This file decides what to draw and when.
The drawing programs themselves are in background_shaders.py.
"""

import ctypes
import math
import random
import time
from dataclasses import dataclass

from PySide6.QtCore import QCoreApplication, QEvent, QPointF, QRect, QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QImage,
    QOffscreenSurface,
    QOpenGLContext,
    QPainter,
    QSurfaceFormat,
    QVector2D,
    QVector3D,
    QVector4D,
)
from PySide6.QtOpenGL import (
    QOpenGLFramebufferObject,
    QOpenGLShader,
    QOpenGLShaderProgram,
    QOpenGLTexture,
    QOpenGLTimerQuery,
    QOpenGLVertexArrayObject,
)
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QAbstractButton, QLabel, QWidget

from ui import background_shaders as shaders
from ui.background_shaders import STYLES
from ui.colours import mix


@dataclass
class BackgroundConfig:
    """Every number worth tuning, in one place."""

    waveStrength: float = 1.0  # How far the mouse bends the light
    waveRadius: float = 0.18  # Reach of the mouse, as a share of the shorter side
    waveDecay: float = 1.5  # Seconds until a wave has settled
    pointerSmoothing: float = 0.055  # Seconds of lag. Higher is softer.
    driftSpeed: float = 1.0  # Speed of the slow movement. 0 stands still.
    grainAmount: float = 0.055  # Film grain in the Original style
    cellSize: float = 1.0  # Size of every dot, letter, tile and stitch
    glowStrength: float = 0.30  # Brightness of the coral light by the mouse
    textCalm: float = 0.86  # How far the light holds back behind text. 0 is not at all


CONFIG = BackgroundConfig()
DEFAULT_STYLE = "Microdots"
# Used when no song is playing, or when the background shouldn't follow the song
OWN_COLOURS = {
    "YELLOW": "#ffc24a", "ORANGE": "#e8792b", "PINK": "#e8306e",
    "VIOLET": "#5b2bd6", "CORAL": "#ff6b6b",
}
COLOUR_SECONDS = 2.0  # How long new colours take to arrive


def shine(colour, value=0.9):
    """The patterns are made of small shapes, so their colours must be bright."""
    hue, saturation, now, _ = colour.getHsvF()
    return QColor.fromHsvF(max(hue, 0), saturation, max(now, value))


def colours_for(palette):
    """Give each of the lights a colour: the song's, or our own."""
    if palette is None:
        colours = {name: QColor(colour) for name, colour in OWN_COLOURS.items()}
    else:
        main, second, third, _ = palette
        colours = {
            "YELLOW": mix(shine(main, 1.0), QColor("white"), 0.22),
            "ORANGE": shine(main),
            "PINK": shine(second),
            "VIOLET": shine(third, 0.8),
            "CORAL": mix(shine(main, 1.0), QColor("white"), 0.3),
        }
    return {
        name: (colour.redF(), colour.greenF(), colour.blueF())
        for name, colour in colours.items()
    }

FRAME_MS = 16  # About 60 frames a second
CALM_FRAME_MS = 33  # About 30, which is plenty while only the slow drift moves
PREVIEW_MS = 67  # About 15 a second
FADE_SECONDS = 0.4
STEP = 1 / 180  # The liquid always moves in steps of this many seconds
WAVE_SPEED = 0.75  # Short sides a second
SIMULATION_WIDTH = 256
MAX_RATIO = 2.0
QUALITIES = (1.0, 0.75, 0.5)  # Share of full size to draw at
SLOW_MS, FAST_MS = 11.0, 3.5  # Graphics time per frame that changes the quality

GL_COLOR_BUFFER_BIT = 0x4000
GL_TEXTURE_2D, GL_TEXTURE0 = 0x0DE1, 0x84C0
GL_TRIANGLES, GL_BLEND, GL_ONE = 0x0004, 0x0BE2, 1
GL_MIN_FILTER, GL_MAG_FILTER, GL_LINEAR = 0x2801, 0x2800, 0x2601
GL_CONSTANT_ALPHA, GL_ONE_MINUS_CONSTANT_ALPHA = 0x8003, 0x8004
GL_FRAMEBUFFER, GL_RGBA8, GL_RGBA16F = 0x8D40, 0x8058, 0x881A


def surface_format():
    wanted = QSurfaceFormat()
    wanted.setVersion(3, 3)
    wanted.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
    wanted.setSwapInterval(0)  # Our own timer sets the pace, so never wait
    return wanted


def graphics_ready():
    """Check for a suitable graphics card. Call this before making a window."""
    context = QOpenGLContext()
    context.setFormat(surface_format())
    if not context.create():
        return False
    surface = QOffscreenSurface()
    surface.setFormat(context.format())
    surface.create()
    if not context.makeCurrent(surface):
        return False
    good = context.format().version() >= (3, 3)
    context.doneCurrent()
    if good:
        QSurfaceFormat.setDefaultFormat(surface_format())
    return good


def animations_allowed():
    """Follow the "Animation effects" switch in the Windows settings."""
    get_client_area_animation = 0x1042
    allowed = ctypes.c_int(1)
    ctypes.windll.user32.SystemParametersInfoW(
        get_client_area_animation, 0, ctypes.byref(allowed), 0
    )
    return bool(allowed.value)


def settings():
    return QSettings(
        QSettings.Format.IniFormat, QSettings.Scope.UserScope,
        "Music Desktop Suite", "settings",
    )


class Pointer:
    """Follows the mouse smoothly, however fast or slow the app is drawing."""

    def __init__(self):
        self.place = self.glow = None  # None until the mouse first arrives
        self.speed = (0.0, 0.0)
        self.light = 0.0  # Brightness of the glow, from 0 to 1

    def move(self, target, dt, smoothing):
        """Glide towards the target. Returns the path travelled, or None."""
        wanted = 0.0 if target is None else 1.0
        self.light += (wanted - self.light) * (1 - math.exp(-dt / 0.25))
        if target is None:
            self.place, self.speed = None, (0.0, 0.0)
            return None
        if self.place is None:  # It has just arrived, so there is no path yet
            self.place = target
            if self.glow is None or self.light < 0.1:
                self.glow = target
        before = self.place
        self.place = glide(before, target, dt, smoothing)
        self.glow = glide(self.glow, self.place, dt, smoothing * 2.5)
        speed = [(b - a) / dt for a, b in zip(before, self.place)]
        fast = math.hypot(*speed)
        if fast < 0.004:
            self.speed = (0.0, 0.0)
            return None
        # Faster is stronger, but with a limit that is approached softly.
        self.speed = tuple(part / (1 + fast / 3.5) for part in speed)
        return (*before, *self.place)


def glide(now, target, dt, seconds):
    """Move part of the way. The result doesn't depend on the frame rate."""
    share = 1 - math.exp(-dt / max(seconds, 1e-4))
    return tuple(a + (b - a) * share for a, b in zip(now, target))


class TextFinder:
    """Finds the text and cards on top, so that the light can hold back there.

    Widgets that paint their own text say where it is with a calm_area() method.
    """

    SCALE = 8  # The map of the text is this many times smaller than the window
    SEARCH_SECONDS = 0.4
    LOOK_SECONDS = 0.05  # The map glides, so looking 20 times a second is plenty

    def __init__(self, root):
        self.root = root
        self.widgets, self.searched, self.looked = [], -9.0, -9.0
        self.measured = {}  # Where the words are inside each label
        self.areas = None

    def changed(self):
        """Look again. Returns True if anything has moved, appeared or gone."""
        now = time.perf_counter()
        if now - self.looked < self.LOOK_SECONDS:
            return False
        self.looked = now
        if now - self.searched > self.SEARCH_SECONDS:
            self.searched = now
            self.measured.clear()
            self.widgets = [
                widget for widget in self.root.findChildren(QWidget)
                # Hidden pages can't matter until the next search.
                if widget.isVisible() and (
                    isinstance(widget, (QLabel, QAbstractButton))
                    or hasattr(widget, "calm_area")
                )
            ]
        areas = [(self.root.width(), self.root.height())]
        for widget in self.widgets:
            try:
                if widget.isVisible():
                    key = id(widget), widget.width(), widget.height()
                    area = self.measured.get(key)
                    if area is None:
                        area = self.measured[key] = self.area_of(widget)
                    corner = widget.mapTo(self.root, area.topLeft())
                    areas.append((corner.x(), corner.y(), area.width(), area.height()))
            except RuntimeError:
                self.searched = -9.0  # It was deleted, so search again next time
        if areas == self.areas:
            return False
        self.areas = areas
        return True

    @staticmethod
    def area_of(widget):
        if hasattr(widget, "calm_area"):
            return widget.calm_area()
        if isinstance(widget, QAbstractButton):
            return widget.rect().adjusted(8, 8, -8, -8)
        if not widget.text():
            return QRect()
        flags = widget.alignment()
        if widget.wordWrap():
            flags |= Qt.TextFlag.TextWordWrap
        room = widget.contentsRect()
        words = widget.fontMetrics().boundingRect(room, int(flags), widget.text())
        return words.intersected(room)

    def picture(self):
        """A small map: white where there is text, with soft edges."""
        size = QSize(*self.areas[0]) / self.SCALE + QSize(1, 1)
        image = QImage(size, QImage.Format.Format_RGB32)
        image.fill(Qt.GlobalColor.black)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(size.width() / self.areas[0][0], size.height() / self.areas[0][1])
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Lighten)
        for grow in range(56, 3, -4):  # Large and faint, to small and strong
            nearness = 1 - (grow - 4) / 56
            shade = round(255 * nearness * nearness * (3 - 2 * nearness))
            painter.setBrush(QColor(shade, shade, shade))
            for x, y, width, height in self.areas[1:]:
                if width and height:
                    painter.drawRoundedRect(
                        x - grow, y - grow * 0.7, width + grow * 2, height + grow * 1.4,
                        grow, grow,
                    )
        painter.end()
        return image


class LiveBackground(QOpenGLWidget):
    style_changed = Signal(str)
    failed = Signal()  # The graphics card can't do it after all
    previews_ready = Signal()

    def __init__(self, parent=None, config=CONFIG):
        super().__init__(parent)
        self.config = config
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.style_name = settings().value("background/style", DEFAULT_STYLE)
        if self.style_name not in STYLES:
            self.style_name = DEFAULT_STYLE
        self.weights = [float(name == self.style_name) for name in STYLES]
        self.fade_from, self.fade = list(self.weights), 1.0
        self.follow_song = settings().value("background/follow_song", True, bool)
        self.palette_now = None  # The song's colours, if there is a song
        self.light_colours = colours_for(None)
        self.light_target = self.light_colours

        self.ready = False
        self.gl = None  # The graphics card's functions, while it is in use
        self.pointer = Pointer()
        self.finder = TextFinder(parent)
        self.touch = None  # Where a finger is, if one is on the screen
        self.watched = None
        self.drift = random.uniform(0, 500)  # Start somewhere different each time
        self.spare = 0.0  # Time that the liquid has not used yet
        self.awake = 0.0  # Seconds until the liquid is certainly still
        self.still = not animations_allowed()
        self.last = time.perf_counter()
        self.frame = 0
        self.quality = 0
        self.gpu_ms, self.settling = 0.0, 0
        self.preview_size = None  # Pixels, while the style picker is on show
        self.previews = QImage()
        self.preview_due = False

        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(FRAME_MS)
        self.timer.timeout.connect(self.next_frame)
        self.preview_timer = QTimer(self)
        self.preview_timer.setInterval(PREVIEW_MS)
        self.preview_timer.timeout.connect(self.request_preview)
        self.motion_timer = QTimer(self)
        self.motion_timer.setInterval(2000)
        self.motion_timer.timeout.connect(self.check_animations)

    # ----- Choices -----

    def set_style(self, name):
        """Fade to another style. The liquid keeps moving, whatever the style."""
        if name == self.style_name:
            return
        self.style_name = name
        self.fade_from, self.fade = list(self.weights), 0.0
        settings().setValue("background/style", name)
        self.style_changed.emit(name)
        self.update()

    def set_palette(self, palette):
        """Glide to a new song's colours. None goes back to our own."""
        self.palette_now = palette
        self.light_target = colours_for(palette if self.follow_song else None)

    def set_follow_song(self, follow):
        self.follow_song = follow
        settings().setValue("background/follow_song", follow)
        self.set_palette(self.palette_now)
        self.update()

    def move_colours(self, elapsed):
        share = 1.0 if self.still else 1 - math.exp(-elapsed * 3 / COLOUR_SECONDS)
        self.light_colours = {
            name: tuple(a + (b - a) * share for a, b in zip(now, self.light_target[name]))
            for name, now in self.light_colours.items()
        }

    def show_previews(self, size):
        """Draw a small picture of every style, size pixels wide. None stops it."""
        self.preview_size = size
        if size and self.isVisible():
            self.preview_due = True
            self.preview_timer.start()
        else:
            self.preview_timer.stop()

    def request_preview(self):
        if not self.window().isMinimized():
            self.preview_due = True
            if self.still:
                self.update()

    def preview(self, name):
        """The newest small picture of a style."""
        size = self.previews.height()
        return self.previews.copy(QRect(STYLES.index(name) * size, 0, size, size))

    # ----- Starting, stopping and watching the pointer -----

    def showEvent(self, event):
        super().showEvent(event)
        self.last = time.perf_counter()
        self.timer.start()
        self.motion_timer.start()
        window = self.window().windowHandle()
        if window is not self.watched:
            self.stop_watching()
            self.watched = window
            window.installEventFilter(self)  # Only needed for touch
        if self.preview_size:
            self.preview_timer.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.timer.stop()
        self.motion_timer.stop()
        self.preview_timer.stop()

    def stop_watching(self):
        if self.watched is not None:
            try:
                self.watched.removeEventFilter(self)
            except RuntimeError:
                pass  # That window has already gone
            self.watched = None

    def eventFilter(self, watched, event):
        """Notice fingers, but never take the event away from the controls."""
        kind = event.type()
        if kind in (QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate):
            points = event.points()
            self.touch = points[0].position() if points else None
        elif kind in (QEvent.Type.TouchEnd, QEvent.Type.TouchCancel):
            self.touch = None
        return False

    def pointer_target(self):
        """The pointer's place in short sides from the bottom left, or None."""
        window = self.window()
        if self.touch is not None:
            place = QPointF(self.mapFrom(window, self.touch.toPoint()))
        elif window.underMouse():
            # Asking for its place works over every control, and blocks nothing.
            place = QPointF(self.mapFromGlobal(QCursor.pos()))
        else:
            return None
        if not self.rect().contains(place.toPoint()):
            return None
        short = min(self.width(), self.height())
        return place.x() / short, (self.height() - place.y()) / short

    def check_animations(self):
        still = not animations_allowed()
        if still != self.still:
            self.still = still
            self.last = time.perf_counter()
            self.update()

    def next_frame(self):
        if self.window().isMinimized():
            self.last = time.perf_counter()
            return
        if (
            self.still and self.fade >= 1 and not self.preview_due
            and self.frame % 30  # Still look for moved text twice a second
        ):
            self.frame += 1
            return  # Nothing moves, so the last picture is still right
        # If the controls and the background change together, Qt redraws every
        # control in the window. So let the controls finish first, then draw this.
        QCoreApplication.sendPostedEvents(self.window(), QEvent.Type.UpdateRequest)
        self.repaint()

    # ----- The graphics card -----

    def initializeGL(self):
        """Prepare everything. Qt calls this again if the card forgets it all."""
        self.context().aboutToBeDestroyed.connect(self.release)
        self.gl = self.context().functions()
        self.programs = {}
        self.liquid = self.lights = self.small = self.sheet = None
        self.letters = self.letters_key = None
        self.words = self.words_target = None
        self.words_left = 0.0
        self.finder.areas, self.finder.looked = None, -9.0
        self.vao = QOpenGLVertexArrayObject()
        self.vao.create()
        self.query = QOpenGLTimerQuery()
        self.query_waiting = False
        self.can_time = self.query.create()
        try:
            self.programs = {
                name: self.build(name, getattr(shaders, name))
                for name in ("SIMULATION", "GRADIENT", "STYLE", "COPY")
            }
            self.ready = True
        except RuntimeError as error:
            print("The live background can't start:", error)
            self.give_up()

    def build(self, name, source):
        program = QOpenGLShaderProgram()
        kinds = QOpenGLShader.ShaderTypeBit
        if not (
            program.addShaderFromSourceCode(kinds.Vertex, shaders.VERTEX)
            and program.addShaderFromSourceCode(kinds.Fragment, source)
            and program.link()
        ):
            raise RuntimeError(f"{name}: {program.log()}")
        return program

    def give_up(self):
        self.ready = False
        self.timer.stop()
        self.preview_timer.stop()
        QTimer.singleShot(0, self.failed.emit)

    def release(self):
        """Hand everything back to the graphics card."""
        self.ready = False
        if self.gl is None:
            return
        self.makeCurrent()
        self.liquid = None
        self.lights = self.small = self.sheet = self.words = None
        if self.words_target is not None:
            self.words_target.destroy()
            self.words_target = None
        if self.letters is not None:
            self.letters.destroy()
            self.letters = None
        self.vao.destroy()
        # Forget these now. Cleaning up after the context has gone would crash.
        self.query = self.vao = self.gl = None
        self.programs.clear()
        self.doneCurrent()

    def pause(self, paused):
        """Rest while something else covers the whole screen."""
        if paused:
            self.timer.stop()
        elif self.isVisible():
            self.last = time.perf_counter()
            self.timer.start()

    def close_background(self):
        """Stop for good. Called when the window closes."""
        self.timer.stop()
        self.preview_timer.stop()
        self.motion_timer.stop()
        self.stop_watching()
        self.release()

    def canvas(self, width, height, kind=GL_RGBA16F):
        """An invisible picture on the graphics card that we can draw on."""
        picture = QOpenGLFramebufferObject(
            QSize(max(1, width), max(1, height)),
            QOpenGLFramebufferObject.Attachment.NoAttachment, GL_TEXTURE_2D, kind,
        )
        if not picture.isValid():
            raise RuntimeError("no room for a picture on the graphics card")
        self.gl.glBindTexture(GL_TEXTURE_2D, picture.texture())
        for setting in (GL_MIN_FILTER, GL_MAG_FILTER):
            self.gl.glTexParameteri(GL_TEXTURE_2D, setting, GL_LINEAR)
        picture.bind()
        self.gl.glClearColor(0, 0, 0, 0)
        self.gl.glClear(GL_COLOR_BUFFER_BIT)
        return picture

    def fit(self, name, width, height, kind=GL_RGBA16F):
        """Return the canvas with this name, making a new one if the size changed."""
        picture = getattr(self, name)
        if picture is None or picture.size() != QSize(width, height):
            picture = self.canvas(width, height, kind)
            setattr(self, name, picture)
        return picture

    def use(self, name, *textures, **values):
        """Choose a drawing program and give it its pictures and numbers."""
        program = self.programs[name]
        program.bind()
        for unit, (label, texture) in enumerate(textures):
            self.gl.glActiveTexture(GL_TEXTURE0 + unit)
            self.gl.glBindTexture(GL_TEXTURE_2D, texture)
            program.setUniformValue1i(label, unit)
        for label, value in values.items():
            if isinstance(value, float):
                program.setUniformValue1f(label, value)
            elif isinstance(value, int):
                program.setUniformValue1i(label, value)
            else:
                program.setUniformValue(label, value)

    def draw(self):
        self.gl.glDrawArrays(GL_TRIANGLES, 0, 3)

    # ----- Drawing one frame -----

    def paintGL(self):
        if not self.ready or not self.width() or not self.height():
            return
        try:
            self.paint_frame()
        except RuntimeError as error:
            print("The live background stopped:", error)
            self.give_up()

    def paint_frame(self):
        now = time.perf_counter()
        elapsed = min(now - self.last, 0.1)
        self.last = now
        self.frame += 1
        if self.can_time and self.query_waiting and self.query.isResultAvailable():
            self.query_waiting = False
            self.watch_speed(self.query.waitForResult() / 1e6)
        timing = self.can_time and not self.query_waiting
        if timing:
            self.query.begin()

        self.vao.bind()
        self.gl.glDisable(GL_BLEND)
        short = min(self.width(), self.height())
        aspect = QVector2D(self.width() / short, self.height() / short)
        if self.still:
            self.awake, self.pointer = 0.0, Pointer()
        else:
            self.drift += elapsed * self.config.driftSpeed
            self.move_liquid(elapsed, aspect)
        self.move_fade(elapsed)
        self.move_colours(elapsed)
        self.draw_lights(aspect)
        self.find_words(elapsed)
        self.draw_styles()
        if self.preview_due and self.preview_size:
            self.preview_due = False
            self.draw_previews()

        if timing:
            self.query.end()
            self.query_waiting = True
        self.vao.release()
        busy = self.awake > 0 or self.words_left > 0 or self.fade < 1 or self.pointer.light > 0.02
        pace = FRAME_MS if busy or self.touch is not None else CALM_FRAME_MS
        if self.timer.isActive() and self.timer.interval() != pace:
            self.timer.setInterval(pace)

    def move_liquid(self, elapsed, aspect):
        # A larger window keeps the same detail, so waves always look alike.
        longest = max(aspect.x(), aspect.y())
        width = round(SIMULATION_WIDTH * aspect.x() / longest)
        height = round(SIMULATION_WIDTH * aspect.y() / longest)
        if self.liquid is None or self.liquid[0].size() != QSize(width, height):
            old = self.liquid[0] if self.liquid else None
            self.liquid = [self.canvas(width, height), self.canvas(width, height)]
            if old is not None:  # Resizing the window must not stop the waves
                self.liquid[0].bind()
                self.gl.glViewport(0, 0, width, height)
                self.use("SIMULATION", ("state", old.texture()), aspect=aspect,
                         stroke=QVector4D(0, 0, 0, 0), push=QVector2D(0, 0),
                         radius=1.0, decay=1.0, speed=0.0, dt=0.0)
                self.draw()
        target = self.pointer_target()
        self.spare += elapsed
        steps = int(self.spare / STEP)
        self.spare -= steps * STEP
        if not steps:
            return
        # Waves can't safely cross a whole cell of the sheet in one step.
        speed = min(WAVE_SPEED, 0.6 * longest / SIMULATION_WIDTH / STEP)
        path = self.pointer.move(target, steps * STEP, self.config.pointerSmoothing)
        if path:
            self.awake = self.config.waveDecay * 2.5
        elif self.awake > 0:
            self.awake -= steps * STEP
            if self.awake <= 0:  # Sweep away what is too faint to see
                self.liquid = [self.canvas(width, height), self.canvas(width, height)]
        if self.awake <= 0:
            return
        self.gl.glViewport(0, 0, width, height)
        for step in range(steps):
            if path:
                x1, y1, x2, y2 = path
                a, b = step / steps, (step + 1) / steps
                stroke = QVector4D(
                    x1 + (x2 - x1) * a, y1 + (y2 - y1) * a,
                    x1 + (x2 - x1) * b, y1 + (y2 - y1) * b,
                )
                push = QVector2D(*self.pointer.speed)
            else:
                stroke, push = QVector4D(-9, -9, -9, -9), QVector2D(0, 0)
            now, after = self.liquid
            after.bind()
            self.use(
                "SIMULATION", ("state", now.texture()), aspect=aspect, stroke=stroke,
                push=push, radius=float(self.config.waveRadius),
                decay=float(self.config.waveDecay), speed=float(speed), dt=STEP,
            )
            self.draw()
            self.liquid = [after, now]

    def move_fade(self, elapsed):
        if self.fade < 1:
            self.fade = min(1.0, self.fade + elapsed / FADE_SECONDS)
            amount = self.fade * self.fade * (3 - 2 * self.fade)
            self.weights = [
                old + (float(name == self.style_name) - old) * amount
                for name, old in zip(STYLES, self.fade_from)
            ]

    def draw_lights(self, aspect):
        """Draw the gradient small. It is so soft that enlarging it is invisible."""
        if self.liquid is None:
            self.liquid = [self.canvas(4, 4), self.canvas(4, 4)]
        lights = self.fit("lights", max(2, self.width() // 3), max(2, self.height() // 3))
        lights.bind()
        self.gl.glViewport(0, 0, lights.width(), lights.height())
        x, y = self.pointer.glow or (0.0, 0.0)
        glow = self.pointer.light * self.config.glowStrength
        self.use(
            "GRADIENT", ("state", self.liquid[0].texture()), aspect=aspect,
            time=float(self.drift % 100000), glow=QVector3D(x, y, glow),
            strength=0.0 if self.still else float(self.config.waveStrength),
            **{name: QVector3D(*colour) for name, colour in self.light_colours.items()},
        )
        self.draw()

    def find_words(self, elapsed):
        """Keep a soft map of the text on top, gliding whenever the text moves."""
        if self.finder.changed():
            if self.words_target is not None:
                self.words_target.destroy()
            self.words_target = self.texture(self.finder.picture())
            self.words_left = 1.0
        if self.words_left <= 0:
            return
        first = self.words is None
        target = self.words_target
        words = self.fit("words", max(2, self.width() // 8), max(2, self.height() // 8))
        self.words_left -= elapsed
        words.bind()
        self.gl.glViewport(0, 0, words.width(), words.height())
        share = 1.0 if first or self.still else 1 - math.exp(-elapsed / 0.09)
        self.gl.glEnable(GL_BLEND)
        self.gl.glBlendColor(0, 0, 0, share)
        self.gl.glBlendFunc(GL_CONSTANT_ALPHA, GL_ONE_MINUS_CONSTANT_ALPHA)
        self.use("COPY", ("picture", target.textureId()))
        self.draw()
        self.gl.glDisable(GL_BLEND)

    @staticmethod
    def texture(image):
        """Hand a picture to the graphics card."""
        texture = QOpenGLTexture(
            image, QOpenGLTexture.MipMapGeneration.DontGenerateMipMaps
        )
        texture.setMinMagFilters(
            QOpenGLTexture.Filter.Linear, QOpenGLTexture.Filter.Linear
        )
        texture.setWrapMode(QOpenGLTexture.WrapMode.ClampToEdge)
        return texture

    def draw_styles(self):
        ratio = self.devicePixelRatioF()
        width, height = round(self.width() * ratio), round(self.height() * ratio)
        share = min(QUALITIES[self.quality], MAX_RATIO / ratio)
        self.fit_letters(ratio)
        if share < 1:
            self.fit("small", round(width * share), round(height * share), GL_RGBA8).bind()
            area = QRect(0, 0, self.small.width(), self.small.height())
        else:
            self.small = None
            self.gl.glBindFramebuffer(GL_FRAMEBUFFER, self.defaultFramebufferObject())
            area = QRect(0, 0, width, height)
        self.gl.glViewport(0, 0, area.width(), area.height())
        self.gl.glClearColor(0, 0, 0, 0)
        self.gl.glClear(GL_COLOR_BUFFER_BIT)
        self.gl.glEnable(GL_BLEND)  # The styles' weights always add up to 1
        self.gl.glBlendFunc(GL_ONE, GL_ONE)
        for index, weight in enumerate(self.weights):
            if weight > 0.002:
                self.draw_style(
                    index, area, ratio * share, weight, self.config.textCalm
                )
        self.gl.glDisable(GL_BLEND)
        if share < 1:
            self.gl.glBindFramebuffer(GL_FRAMEBUFFER, self.defaultFramebufferObject())
            self.gl.glViewport(0, 0, width, height)
            self.use("COPY", ("picture", self.small.texture()))
            self.draw()

    def draw_style(self, index, area, ratio, weight=1.0, calm=0.0):
        self.use(
            "STYLE", ("gradient", self.lights.texture()),
            ("letters", self.letters.textureId()),
            ("words", self.words.texture()), calm=float(calm), style=index, weight=float(weight),
            area=QVector4D(area.x(), area.y(), area.width(), area.height()),
            ratio=float(ratio), cell_size=float(self.config.cellSize),
            grain=float(self.config.grainAmount),
            seed=0.0 if self.still else float(self.frame % 64),
        )
        self.draw()

    def draw_previews(self):
        """Draw all the small pictures side by side, with this same renderer."""
        size = self.preview_size
        sheet = self.fit("sheet", size * len(STYLES), size, GL_RGBA8)
        sheet.bind()
        for index in range(len(STYLES)):
            area = QRect(index * size, 0, size, size)
            self.gl.glViewport(area.x(), 0, size, size)
            self.draw_style(index, area, self.devicePixelRatioF())
        self.previews = sheet.toImage().convertToFormat(QImage.Format.Format_RGB32)
        self.gl.glBindFramebuffer(GL_FRAMEBUFFER, self.defaultFramebufferObject())
        QTimer.singleShot(0, self.previews_ready.emit)

    def fit_letters(self, ratio):
        """Draw every letter once, on a sheet that the graphics card copies from."""
        key = (ratio, self.config.cellSize)
        if key == self.letters_key:
            return
        self.letters_key = key
        scale = ratio * self.config.cellSize
        width, height = max(1, round(8 * scale)), max(1, round(12 * scale))
        rows = (shaders.RAMP, *shaders.FRAGMENTS)
        sheet = QImage(
            width * shaders.BLOCK, height * len(rows), QImage.Format.Format_RGB32
        )
        sheet.fill(Qt.GlobalColor.black)
        painter = QPainter(sheet)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        font = QFont("Consolas")
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setStyleStrategy(QFont.StyleStrategy.NoSubpixelAntialias)
        font.setWeight(QFont.Weight.DemiBold)
        font.setPixelSize(max(4, round(11.5 * scale)))
        painter.setFont(font)
        painter.setPen(QColor("white"))
        for row, words in enumerate(rows):
            for column, character in enumerate(words):
                painter.drawText(
                    QRect(column * width, row * height, width, height),
                    Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextDontClip, character,
                )
        painter.end()
        if self.letters is not None:
            self.letters.destroy()
        self.letters = self.texture(sheet)

    def watch_speed(self, milliseconds):
        """Draw fewer pixels if the graphics card can't keep up, and more if it can."""
        self.gpu_ms += (milliseconds - self.gpu_ms) * 0.05
        self.settling += 1
        if self.settling < 90:  # Give each change time to show its effect
            return
        if self.gpu_ms > SLOW_MS and self.quality < len(QUALITIES) - 1:
            self.quality += 1
            self.settling = 0
        elif self.gpu_ms < FAST_MS and self.quality > 0:
            self.quality -= 1
            self.settling = 0
