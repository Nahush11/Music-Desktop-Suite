"""Where the lights will get their information about the music.

The audio engine doesn't exist yet, so there is nothing to listen to and
MusicInput.levels() returns None. The lights then simply don't react. When the
audio engine is built, it only has to call MusicInput.update() many times a
second. Everything after that, in this file and in light_engine.py, is ready.
"""

import math
import time
from dataclasses import dataclass

STALE_SECONDS = 0.5  # Older measurements than this are ignored


@dataclass(frozen=True)
class MusicLevels:
    """One measurement of the sound. Every number runs from 0 to 1."""

    loudness: float
    bass: float
    beat: bool = False  # True only at the moment a beat lands


class MusicInput:
    """Holds the newest measurement of the music, if there is one."""

    def __init__(self):
        self._levels = None
        self._time = 0.0

    def update(self, levels):
        """The future audio engine will call this."""
        self._levels, self._time = levels, time.monotonic()

    def levels(self):
        if time.monotonic() - self._time > STALE_SECONDS:
            return None
        return self._levels

    @property
    def available(self):
        return self.levels() is not None


@dataclass
class MusicSettings:
    sensitivity: float = 0.5  # 0 ignores the music, 1 reacts the most
    smoothness: float = 0.5  # 0 is sharp and lively, 1 is slow and soft
    brightness: bool = True  # Louder is brighter
    intensity: bool = True  # Louder is more colourful
    beats: bool = True  # Every beat makes a pulse
    bass: bool = True  # Bass makes the light swell and move faster


class MusicResponse:
    """Turns measurements of the music into gentle changes of the light."""

    def __init__(self):
        self.loudness = self.bass = self.pulse = 0.0
        self.active = 0.0  # Fades between "not reacting" (0) and "reacting" (1)

    def advance(self, elapsed, levels, settings):
        gain = settings.sensitivity * 2
        # Rise quickly and fall slowly, which looks natural for light.
        fall_seconds = 0.10 + 0.70 * settings.smoothness
        rise_seconds = 0.02 + 0.10 * settings.smoothness

        def follow(now, target):
            seconds = rise_seconds if target > now else fall_seconds
            return now + (target - now) * (1 - math.exp(-elapsed / seconds))

        self.active += ((levels is not None) - self.active) * min(1, elapsed * 3)
        loudness = min(1.0, levels.loudness * gain) if levels else 0.0
        bass = min(1.0, levels.bass * gain) if levels else 0.0
        self.loudness = follow(self.loudness, loudness)
        self.bass = follow(self.bass, bass)
        self.pulse *= math.exp(-elapsed / fall_seconds)
        if levels and levels.beat:
            self.pulse = max(self.pulse, min(1.0, gain))

    def _change(self, wanted, value):
        return 1 + (value - 1) * self.active if wanted else 1.0

    def level(self, settings):
        """How bright the light should be, from 0 to 1."""
        level = self._change(settings.brightness, 0.35 + 0.65 * self.loudness)
        if settings.beats:
            level *= 0.8 + 0.2 * self.pulse if self.active > 0.5 else 1.0
        return level

    def intensity(self, settings):
        """How colourful the light should be, from 0 to 1."""
        return self._change(settings.intensity, 0.55 + 0.45 * self.loudness)

    def swell(self, settings):
        """How thick the line of light should be. 1 is normal."""
        swell = self._change(settings.bass, 0.75 + 0.7 * self.bass)
        return swell + (0.4 * self.pulse * self.active if settings.beats else 0)

    def extra_laps(self, settings):
        return 0.25 * self.bass * self.active if settings.bass else 0.0
