"""The one source of light for the whole app.

The screen edges and the Bluetooth strip both read their colours, brightness and
movement from here. Because they share one clock, they always stay together.
This module knows nothing about windows or Bluetooth.
"""

import math
from dataclasses import dataclass

from PySide6.QtCore import QElapsedTimer, QObject, QPointF, Signal
from PySide6.QtGui import QColor, QGradient, QLinearGradient

from music_input import MusicInput, MusicResponse, MusicSettings
from ui.album_colours import album_colours
from ui.colours import bridge, faded, make_vivid, mix, neighbour

COLOUR_FADE_SPEED = 2.5  # Higher is faster. This takes about a second.
BREATH_SECONDS = 6.0
# Every gradient is stored as five colours at these places along it.
STOP_PLACES = (0.0, 0.17, 0.5, 0.83, 1.0)
# How the light fades into its dark stretch: (place, opacity)
DARK_RAMP = ((0.0, 0.02), (0.54, 0.06), (0.77, 0.32), (1.0, 1.0))
# The strip never goes fully dark in the dark stretch. That would look broken.
STRIP_FLOOR = 0.5

# The travelling wave. Each path is (starts from the centre, goes forwards).
PATHS = {
    "Centre to sides": (True, True),
    "Sides to centre": (True, False),
    "Left to right": (False, True),
    "Right to left": (False, False),
}
WAVE_GAP = 1.4  # Distance between waves. 1 is the length of the whole path.
# How bright a wave is: (distance behind its front, brightness). The last part is
# the front of the next wave, which rises gently so that nothing flashes.
WAVE_SHAPE = ((0.0, 1.0), (0.2, 0.72), (0.45, 0.26), (0.7, 0.0), (0.8, 0.0), (1.0, 1.0))
WAVE_TAIL = 0.6  # The colours are spread over this much of the wave
WAVE_STOPS = 48  # Points used to draw it across the screen
WAVE_FLOOR = 0.1  # The strip's faintest light between waves


@dataclass(frozen=True)
class Movement:
    laps: float  # Trips around the screen each second, at normal speed
    dark: float  # The share of the gradient that is dark
    sweep: bool = False  # Colours cross the screen, instead of going round it
    breathes: bool = False
    travels: bool = False  # Separate waves follow a path across the screen
    note: str = ""


MOVEMENTS = {
    "Flow": Movement(0.13, 0.52, note="A stretch of light travels around you."),
    "Wave": Movement(
        0.12, 0.0, sweep=True, note="Bands of colour sweep across, one after another."
    ),
    "Travel": Movement(
        0.17, 0.0, travels=True,
        note="Waves cross the screen, then light the strip as they leave.",
    ),
    "Breathe": Movement(
        0.02, 0.0, breathes=True, note="Everything brightens and dims together."
    ),
    "Idle": Movement(0.033, 0.52, note="Barely moves. Good for working."),
    "Still": Movement(0.0, 0.0, note="Your colours, without any movement."),
    "Music Sync": Movement(
        0.16, 0.52,
        note="Will react to your music once the app can hear it. "
        "Until then it flows steadily.",
    ),
}
MODES = tuple(MOVEMENTS)


@dataclass(frozen=True)
class Preset:
    description: str
    colours: tuple  # Empty means "use the album cover"
    mode: str
    speed: float


PRESETS = {
    "Ambient": Preset("The album's colours, flowing slowly.", (), "Flow", 0.6),
    "Ocean": Preset(
        "Deep blue rolling into bright teal.",
        ("#0a34ff", "#0080ff", "#00c8e8", "#12e8b4", "#0a5cff"), "Wave", 0.5,
    ),
    "Sunset": Preset(
        "Red and amber, turning to violet.",
        ("#ff2e14", "#ff7a14", "#ffb21e", "#ff3c78", "#a62cff"), "Flow", 0.7,
    ),
    "Aurora": Preset(
        "Green and violet curtains of light.",
        ("#00ff8c", "#00e6c3", "#2f8cff", "#7d4dff", "#d74dff"), "Flow", 0.45,
    ),
    "Rainbow": Preset(
        "Every colour, sweeping past.",
        ("#ff2020", "#ffd21e", "#14e65a", "#1e78ff", "#e632ff"), "Wave", 0.8,
    ),
    "Music Pulse": Preset(
        "The album's colours, ready to follow the music.", (), "Music Sync", 1.0
    ),
    "Calm Breathing": Preset(
        "Soft violet and blue, breathing slowly.", ("#7b5cff", "#2fa8ff"),
        "Breathe", 0.7,
    ),
}


def many_colours(first, second):
    """Make a five-colour gradient from two colours."""
    return (first, neighbour(first), bridge(first, second), neighbour(second), second)


def five_stops(palette):
    """Describe one, two, three or five colours as exactly five."""
    if len(palette) == 1:
        return palette * 5
    if len(palette) == 2:
        first, second = palette
        return (first, first, bridge(first, second), second, second)
    if len(palette) == 3:
        a, b, c = palette
        return (a, bridge(a, b), b, bridge(b, c), c)
    return tuple(palette)


def between(points, place):
    """Read a value from a list of (place, value) pairs, filling in the gaps."""
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        if place <= x2:
            return y1 + (y2 - y1) * max(0.0, place - x1) / (x2 - x1)
    return points[-1][1]


class Motion:
    """The state of the light at this moment: its colours, place and brightness."""

    def __init__(self, palette):
        self.colours = five_stops(palette)
        self.turn = 0.0  # Laps travelled so far. Below 0 is anti-clockwise.
        self.flow = 0.0  # How far the ripples along the line have travelled
        self.breath = 0.0
        self.swell = 1.0  # Makes the whole line thicker or thinner
        self.level = 1.0  # Brightness, from 0 to 1
        self.intensity = 1.0
        self.dark = MOVEMENTS["Flow"].dark
        self.sweep = False
        self.path = None  # The path of the travelling wave, if there is one
        self.resting = False  # True when nothing at all is changing
        self.music = MusicResponse()

    def advance(self, elapsed, mode, palette, speed=1.0, direction=-1,
                levels=None, music=MusicSettings(), path="Centre to sides"):
        """Move everything on by a moment of time."""
        movement = MOVEMENTS[mode]
        laps, swell, level = movement.laps * speed, 1.0, 1.0
        self.breath += elapsed * speed * math.tau / BREATH_SECONDS
        self.music.advance(elapsed, levels if mode == "Music Sync" else None, music)
        if movement.breathes:
            level = 0.25 + 0.75 * (0.5 - 0.5 * math.cos(self.breath))
            swell = 0.75 + 0.25 * level
        elif mode == "Idle":
            swell = 0.72 + 0.12 * math.sin(self.breath * 0.86)
        elif mode == "Music Sync":
            level = self.music.level(music)
            swell = self.music.swell(music)
            laps += self.music.extra_laps(music) * speed
            self.intensity = self.music.intensity(music)
        if mode != "Music Sync":
            self.intensity += (1 - self.intensity) * min(1.0, elapsed * 4)

        # Different patterns can't blend, so dim, switch, then brighten again.
        path = path if movement.travels else None
        if (movement.sweep, path) != (self.sweep, self.path):
            level = 0.0
            if self.level < 0.04:
                self.sweep, self.path = movement.sweep, path
                self.dark = movement.dark
        if movement.travels:
            direction = 1  # The path already says which way to go

        # Ease towards the targets so that nothing ever jumps.
        def ease(now, target, rate):
            return now + (target - now) * min(1.0, elapsed * rate)

        target = five_stops(palette)
        fade = min(1.0, elapsed * COLOUR_FADE_SPEED)
        self.colours = tuple(
            QColor(end) if near(now, end) else mix(now, end, fade)
            for now, end in zip(self.colours, target)
        )
        self.turn += elapsed * laps * direction
        if mode != "Still":
            self.flow += elapsed * (0.7 * min(1.0, speed) + laps * 6)
        self.swell = ease(self.swell, swell, 14)
        self.level = ease(self.level, level, 10 if movement.breathes else 7)
        self.dark = ease(self.dark, movement.dark, 2.5)
        self.resting = (
            mode == "Still"
            and self.colours == target
            and abs(self.level - 1) < 0.004
            and abs(self.swell - 1) < 0.004
            and self.dark < 0.004
        )

    def colour_at(self, place):
        """The colour at a place along the gradient, from 0 to 1."""
        colour = self.colours[-1]
        stops = list(zip(STOP_PLACES, self.colours))
        for (x1, first), (x2, second) in zip(stops, stops[1:]):
            if place <= x2:
                colour = mix(first, second, max(0.0, place - x1) / (x2 - x1))
                break
        return self.tint(colour)

    def tint(self, colour):
        """Wash a colour out a little when the music is quiet."""
        if self.intensity > 0.995:
            return colour
        grey = colour.lightnessF()
        return mix(QColor.fromRgbF(grey, grey, grey), colour, self.intensity)

    def gradient(self, width, height):
        """The gradient to paint around a screen of this size."""
        if self.path:
            blend = QLinearGradient(0, 0, width, 0)
            centred, forwards = PATHS[self.path]
            for stop in range(WAVE_STOPS + 1):
                x = stop / WAVE_STOPS
                along = abs(2 * x - 1) if centred else x
                colour, light = self.wave_at(along if forwards else 1 - along)
                blend.setColorAt(x, faded(colour, light))
            return blend
        if self.sweep:
            # Half the screen from first colour to last, then back again.
            start = (self.turn % 1.0) * width
            blend = QLinearGradient(start, 0, start + width / 2, 0)
            blend.setSpread(QGradient.Spread.ReflectSpread)
        else:
            angle = self.turn * math.tau
            centre = QPointF(width / 2, height / 2)
            offset = QPointF(
                math.cos(angle) * width / 2, math.sin(angle) * height / 2
            )
            blend = QLinearGradient(centre - offset, centre + offset)
        dark = self.dark if self.dark > 0.01 else 0.0
        if dark:
            first = self.tint(self.colours[0])
            for place, opacity in DARK_RAMP[:-1]:
                blend.setColorAt(place * dark, faded(first, opacity))
        for place, colour in zip(STOP_PLACES, self.colours):
            blend.setColorAt(dark + (1 - dark) * place, self.tint(colour))
        return blend

    def wave_at(self, along):
        """The wave's colour and brightness at a place along its path (0 to 1)."""
        behind = (self.turn - along / WAVE_GAP) % 1.0
        # The front of the next wave starts with the first colour again.
        place = behind / WAVE_TAIL if behind < 0.75 else 0.0
        return self.colour_at(min(1.0, place)), between(WAVE_SHAPE, behind)

    def single_colour(self):
        """One colour for a light that can only show one at a time.

        It follows the light passing the middle of the screen's bottom edge, but
        glides evenly. (On a wide screen, the light rushes past that spot, which
        would look jerky on a whole strip.) Returns (colour, brightness).
        """
        if self.path:
            # The strip is just past the sides of the screen. Waves reach it last,
            # unless they come in from the sides, when it is where they start.
            colour, light = self.wave_at(0.0 if self.path == "Sides to centre" else 1.0)
            return colour, self.level * (WAVE_FLOOR + (1 - WAVE_FLOOR) * light)
        if self.sweep:
            place = (0.5 - self.turn % 1.0) * 2 % 2.0
            place = 2 - place if place > 1 else place
        else:
            place = 0.5 + 0.5 * math.sin(self.turn * math.tau)
        dark = self.dark if self.dark > 0.01 else 0.0
        opacity = between(DARK_RAMP, place / dark) if place < dark else 1.0
        colour = self.colour_at(max(0.0, (place - dark) / (1 - dark)))
        return colour, self.level * (STRIP_FLOOR + (1 - STRIP_FLOOR) * opacity)


def near(first, second):
    return all(
        abs(a - b) < 0.006 for a, b in zip(first.getRgbF()[:3], second.getRgbF()[:3])
    )


class LightEngine(QObject):
    """Every lighting setting, and the shared clock that moves the light."""

    changed = Signal()  # A setting changed, so controls should update

    def __init__(self, parent=None):
        super().__init__(parent)
        self.master = 1.0  # Brightness of everything
        self.screen_level = 1.0
        self.strip_level = 0.8
        self.mode = "Flow"
        self.speed = 1.0
        self.direction = -1  # -1 is anti-clockwise, 1 is clockwise
        self.path = "Centre to sides"  # Used by the Travel movement
        self.chosen = (QColor("#8b7cf6"), QColor("#38a9f5"))
        self.custom = False  # True once someone picks their own colours
        self.count = "Two"  # "One", "Two" or "Many"
        self.match_album = True
        self.album = None  # Two colours from the cover, if there are any
        self.artwork = None
        self.preset = None
        self.synced = True  # False lets the strip keep its own steady colour
        self.strip_colour = QColor("#ffb066")
        self.music = MusicSettings()
        self.music_input = MusicInput()

        self.motion = Motion(self.palette)
        self.clock = QElapsedTimer()
        self.clock.start()

    # ----- The clock -----

    def tick(self):
        """Bring the light up to date.

        Both lights and the preview call this whenever they need to draw. It only
        moves on by the time that has really passed, however many callers it has.
        """
        if self.clock.elapsed() < 4:
            return
        elapsed = min(self.clock.nsecsElapsed() / 1e9, 0.25)
        self.clock.restart()
        self.motion.advance(
            elapsed, self.mode, self.palette, self.speed, self.direction,
            self.music_input.levels(), self.music, self.path,
        )

    # ----- Colours -----

    @property
    def main_colours(self):
        """The first and last colours, before any are added in between."""
        colours = self.album if self.match_album and self.album else self.chosen
        return colours[0], colours[-1]

    @property
    def palette(self):
        """The colours that the light has, or is fading towards."""
        first, second = self.main_colours
        if self.count == "One":
            return (first,)
        if self.count == "Two":
            return first, second
        if len(self.chosen) > 2 and not (self.match_album and self.album):
            return self.chosen
        return many_colours(first, second)

    def set_artwork(self, data):
        """Read the colours of a new cover. Both lights then fade to them."""
        if data != self.artwork:
            self.artwork = data
            self.album = album_colours(data)
            self.changed.emit()

    def choose_colours(self, first, second):
        """Use exactly these colours, however dark or pale they are."""
        self.custom = True
        self.match_album = False
        self.chosen = (QColor(first), QColor(second))
        self.edited()

    def follow_accent(self, first, second):
        """Use the app's accent colours until someone picks their own."""
        if not self.custom:
            self.chosen = (make_vivid(first), make_vivid(second))
            self.changed.emit()

    # ----- Settings -----

    def set(self, **settings):
        """Change one or more settings, such as set(speed=1.5)."""
        for name, value in settings.items():
            if not hasattr(self, name):
                raise AttributeError(name)
            setattr(self, name, value)
        if settings.keys() & {"mode", "speed", "count", "match_album"}:
            self.edited()
        else:
            self.changed.emit()

    def edited(self):
        self.preset = None  # It no longer matches the preset
        self.changed.emit()

    def use_preset(self, name):
        preset = PRESETS[name]
        self.mode, self.speed = preset.mode, preset.speed
        if preset.colours:
            self.chosen = tuple(QColor(colour) for colour in preset.colours)
            self.custom, self.match_album = True, False
            self.count = "Many" if len(self.chosen) > 2 else "Two"
        else:
            self.match_album, self.count = True, "Two"
        self.preset = name
        self.changed.emit()

    # ----- What each light should show -----

    @property
    def screen_brightness(self):
        return self.master * self.screen_level

    def strip_light(self):
        """The strip's colour and brightness at this moment."""
        if self.synced and self.mode == "Still":
            colour, level = self.motion.colours[0], self.motion.level
        elif self.synced:
            colour, level = self.motion.single_colour()
        else:
            colour, level = self.strip_colour, 1.0
        return colour, level * self.master * self.strip_level
