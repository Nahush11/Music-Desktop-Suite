"""A slow gradient in the colours of the song's cover.

It is drawn by the graphics card, either live or as one still picture.
"""

import time

from PySide6.QtCore import QSize, QTimer
from PySide6.QtGui import QImage, QOffscreenSurface, QOpenGLContext, QVector2D, QVector3D
from PySide6.QtOpenGL import (
    QOpenGLFramebufferObject,
    QOpenGLShader,
    QOpenGLShaderProgram,
    QOpenGLVertexArrayObject,
)
from PySide6.QtOpenGLWidgets import QOpenGLWidget

from ui.album_colours import default_palette
from ui.background_shaders import HEADER, VERTEX
from ui.colours import mix
from ui.live_background import GL_BLEND, GL_TRIANGLES, animations_allowed, surface_format

FRAME_MS = 33  # Everything here is slow, so 30 frames a second is plenty
COLOUR_SECONDS = 2.5  # How long a new song's colours take to arrive
STILL_MOMENT = 7.0  # A good-looking moment for the still picture

FRAGMENT = HEADER + """
in vec2 uv;
out vec4 result;
uniform vec2 size;       // In real pixels
uniform float seconds;
uniform vec3 wash[4];    // From the cover, with the most important one first

float glow(vec2 place, vec2 centre, float reach) {
    vec2 gap = (place - centre) / reach;
    return exp(-dot(gap, gap));
}

void main() {
    float t = seconds;
    vec2 place = (uv - 0.5) * size / min(size.x, size.y);
    vec2 bent = place + 0.16 * vec2(
        sin(place.y * 2.3 + t * 0.16), cos(place.x * 1.9 - t * 0.13));
    vec3 colour = vec3(0.024, 0.020, 0.032);
    float a = glow(bent, vec2(-0.66 + 0.15 * sin(t * 0.09), 0.24), 0.78);
    float b = glow(bent, vec2(0.70, -0.26 + 0.14 * sin(t * 0.11 + 2.0)), 0.74);
    float c = glow(bent, vec2(0.10 + 0.14 * cos(t * 0.07), -0.58), 0.62);
    float d = glow(bent, vec2(0.52 + 0.10 * sin(t * 0.08 + 4.0), 0.56), 0.60);
    // Blend like paint instead of adding light, so the colours stay true.
    float reach = 1.0 - (1.0 - a) * (1.0 - b) * (1.0 - c) * (1.0 - d);
    a *= a; b *= b; c *= c; d *= d;  // Let each colour have a place of its own
    float all_of = a + b + c + d + 0.0001;
    vec3 paint = (wash[0] * a + wash[1] * b + wash[2] * c + wash[3] * d) / all_of;
    colour = mix(colour, paint * 0.80, reach * reach);
    colour *= 1.0 - 0.30 * smoothstep(-0.1, 0.9, -place.y);  // Darker lower down
    colour *= 1.0 - 0.22 * dot(uv - 0.5, uv - 0.5) * 2.0;

    // A little grain stops the smooth colours from showing stripes.
    float grain = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);
    result = vec4(colour + (grain - 0.5) * 0.016, 1.0);
}
"""


class Drawing:
    """The shader itself. It needs a current OpenGL context."""

    def __init__(self):
        self.program = QOpenGLShaderProgram()
        kinds = QOpenGLShader.ShaderTypeBit
        if not (
            self.program.addShaderFromSourceCode(kinds.Vertex, VERTEX)
            and self.program.addShaderFromSourceCode(kinds.Fragment, FRAGMENT)
            and self.program.link()
        ):
            raise RuntimeError(self.program.log())
        self.vao = QOpenGLVertexArrayObject()
        self.vao.create()

    def draw(self, gl, width, height, seconds, colours):
        gl.glViewport(0, 0, width, height)
        gl.glDisable(GL_BLEND)
        program = self.program
        program.bind()
        program.setUniformValue("size", QVector2D(width, height))
        program.setUniformValue1f("seconds", seconds)
        for index, colour in enumerate(colours):
            program.setUniformValue(
                f"wash[{index}]",
                QVector3D(colour.redF(), colour.greenF(), colour.blueF()),
            )
        self.vao.bind()
        gl.glDrawArrays(GL_TRIANGLES, 0, 3)
        self.vao.release()
        program.release()

    def destroy(self):
        self.vao.destroy()
        self.vao = self.program = None


def still_gradient(width, height, colours):
    """One finished picture, for the real lock screen. None if it isn't possible."""
    context = QOpenGLContext()
    context.setFormat(surface_format())
    if not context.create():
        return None
    surface = QOffscreenSurface()
    surface.setFormat(context.format())
    surface.create()
    if not context.makeCurrent(surface):
        return None
    drawing = target = None
    try:
        drawing = Drawing()
        target = QOpenGLFramebufferObject(QSize(width, height))
        target.bind()
        drawing.draw(
            context.functions(), width, height, STILL_MOMENT, colours
        )
        target.release()
        return target.toImage().convertToFormat(QImage.Format.Format_RGB32)
    except RuntimeError:
        return None
    finally:
        if drawing is not None:
            drawing.destroy()
        target = None  # Must go while the context is still current
        context.doneCurrent()


class SongGlow(QOpenGLWidget):
    """The live version. It only runs while it can be seen."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.drawing = None
        self.wanted = self.before = default_palette("#8b7cf6", "#c084f0")
        self.changed = -99.0
        self.seconds, self.last = STILL_MOMENT, 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(FRAME_MS)
        self.timer.timeout.connect(self.next_frame)

    def set_colours(self, colours):
        """Fade to a new song's colours."""
        if colours != self.wanted:
            self.before, self.wanted = self.colours(), colours
            self.changed = time.monotonic()

    def colours(self):
        amount = min(1.0, (time.monotonic() - self.changed) / COLOUR_SECONDS)
        amount = amount * amount * (3 - 2 * amount)
        return tuple(mix(a, b, amount) for a, b in zip(self.before, self.wanted))

    def next_frame(self):
        now = time.monotonic()
        if animations_allowed():
            self.seconds += min(now - self.last, 0.1)
        self.last = now
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self.last = time.monotonic()
        self.timer.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.timer.stop()

    def initializeGL(self):
        self.context().aboutToBeDestroyed.connect(self.release)
        self.drawing = Drawing()

    def paintGL(self):
        if self.drawing is not None:
            ratio = self.devicePixelRatioF()
            self.drawing.draw(
                self.context().functions(),
                round(self.width() * ratio), round(self.height() * ratio),
                self.seconds, self.colours(),
            )

    def release(self):
        """Hand everything back to the graphics card before its context goes."""
        self.timer.stop()
        if self.drawing is not None:
            self.makeCurrent()
            self.drawing.destroy()
            self.drawing = None
            self.doneCurrent()
