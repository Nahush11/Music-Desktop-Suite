"""Finds the colours in an album cover."""

import io
import math

from PIL import Image

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage

from ui.colours import make_vivid, mix, neighbour

HUE_GROUPS = 24  # The colour wheel is split into this many slices
MINIMUM_VIVID_SHARE = 0.02  # Ignore covers that are almost entirely grey


def album_colours(data):
    """Return two vivid colours from image bytes, or None if there aren't any."""
    image = QImage.fromData(data) if data else QImage()
    if image.isNull():
        return None
    # A tiny copy has the same main colours and is much quicker to read.
    image = image.scaled(
        48, 48, Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )

    scores = [0.0] * HUE_GROUPS
    totals = [[0.0, 0.0, 0.0] for _ in range(HUE_GROUPS)]
    for y in range(image.height()):
        for x in range(image.width()):
            colour = image.pixelColor(x, y)
            hue, saturation, value, _ = colour.getHsvF()
            strength = saturation * saturation * value  # Vivid pixels count most
            if hue < 0 or strength < 0.06:
                continue
            group = int(hue * HUE_GROUPS) % HUE_GROUPS
            scores[group] += strength
            for i, part in enumerate((colour.redF(), colour.greenF(), colour.blueF())):
                totals[group][i] += part * strength

    if sum(scores) < image.width() * image.height() * MINIMUM_VIVID_SHARE:
        return None

    def average(group):
        return make_vivid(QColor.fromRgbF(*(t / scores[group] for t in totals[group])))

    first = max(range(HUE_GROUPS), key=scores.__getitem__)

    def distance(group):  # Around the colour wheel, so red is next to pink
        gap = abs(group - first)
        return min(gap, HUE_GROUPS - gap)

    others = [g for g in range(HUE_GROUPS) if distance(g) >= 3]
    second = max(others, key=scores.__getitem__)
    if scores[second] >= scores[first] * 0.04:
        return average(first), average(second)
    # A one-colour cover: pair it with a close neighbour on the colour wheel.
    main = average(first)
    return main, neighbour(main)


DIFFERENT = 62  # How far apart two colours must be, out of about 440


def song_palette(data):
    """Four colours that are really in the cover, for large soft gradients.

    Unlike album_colours, these are not made neon. Returns None without a cover.
    """
    try:
        small = Image.open(io.BytesIO(data)).convert("RGB").resize((96, 96))
    except Exception:
        return None
    found = small.quantize(24).convert("RGB").getcolors(96 * 96)

    def score(entry):
        count, colour = entry
        strongest, weakest = max(colour) / 255, min(colour) / 255
        # Large areas count, but colourful ones count more than grey ones.
        return (count / 9216) ** 0.42 * (0.03 + (strongest - weakest) + 0.05 * strongest)

    chosen = []
    for _, colour in sorted(found, key=score, reverse=True):
        if all(math.dist(colour, other) > DIFFERENT for other in chosen):
            chosen.append(colour)
        if len(chosen) == 4:
            break
    palette = [lifted(QColor(*colour)) for colour in chosen]
    while len(palette) < 4:  # A cover with very few colours
        last = palette[-1]
        palette.append(mix(neighbour(last), last, 0.4))
    return with_variety(palette)


def lifted(colour):
    """Bright enough to glow, without changing what colour it is."""
    hue, saturation, value, _ = colour.getHsvF()
    if saturation > 0.15:  # Printed colours look dull once they're spread out
        saturation = min(0.95, saturation * 1.2 + 0.1)
        value = max(value, 0.78)
    return QColor.fromHsvF(max(hue, 0), saturation, max(value, 0.5))


def with_variety(palette):
    """A gradient needs more than one hue, so give a one-colour cover some company."""
    main = palette[0]
    hue, saturation, value, _ = main.getHsvF()
    if saturation < 0.15:
        return tuple(palette)  # Black and white covers should stay that way

    # Greys look like smudges between strong colours, so give them some colour.
    palette = [
        colour if colour.saturationF() > 0.25 else mix(colour, palette[i % 2], 0.65)
        for i, colour in enumerate(palette)
    ]

    def far(colour):
        gap = abs(colour.hueF() - hue)
        return colour.saturationF() > 0.25 and min(gap, 1 - gap) > 0.07

    if not any(far(colour) for colour in palette[1:]):
        step = -0.10 if hue < 0.22 else 0.10  # Warm colours turn to red, not green
        palette[1] = QColor.fromHsvF((hue + step) % 1.0, saturation, value * 0.95)
        palette[2] = QColor.fromHsvF((hue + step * 2.1) % 1.0, saturation * 0.9, value * 0.8)
    return tuple(palette)


def default_palette(first, second):
    """The same four places, made from the app's accent colours."""
    first, second = QColor(first), QColor(second)
    return first, second, mix(first, second, 0.5), neighbour(second)
