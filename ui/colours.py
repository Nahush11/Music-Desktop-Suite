"""Small helpers for working with colours."""

from PySide6.QtGui import QColor


def mix(start, end, amount):
    """Return a colour part of the way from start to end."""
    return QColor.fromRgbF(
        *(
            a + (b - a) * amount
            for a, b in zip(start.getRgbF()[:3], end.getRgbF()[:3])
        )
    )


def faded(colour, opacity):
    """Return a see-through copy. 0 is invisible and 1 is solid."""
    colour = QColor(colour)
    colour.setAlphaF(opacity)
    return colour


def make_vivid(colour):
    """Turn a soft or dark colour into a bright, neon one. Greys stay grey."""
    hue, saturation, value, _ = QColor(colour).getHsvF()
    if saturation < 0.12:
        return QColor.fromHsvF(max(hue, 0), saturation, 1.0)
    return QColor.fromHsvF(max(hue, 0), min(1.0, 0.55 + saturation * 0.5), 1.0)


def soften(colour):
    """Calm a neon colour down, for use over large areas."""
    hue, saturation, value, _ = QColor(colour).getHsvF()
    return QColor.fromHsvF(max(hue, 0), min(saturation, 0.62), min(value, 0.95))


def bridge(first, second):
    """A bright colour halfway between two others.

    Plain mixing can turn muddy and grey in the middle, so brighten the result.
    """
    middle = mix(first, second, 0.5)
    hue, saturation, value, _ = middle.getHsvF()
    brightest = max(first.valueF(), second.valueF())
    return QColor.fromHsvF(max(hue, 0), min(1.0, saturation * 1.15), brightest)


def neighbour(colour):
    """A colour slightly further round the colour wheel, to pair with this one."""
    hue, saturation, value, _ = QColor(colour).getHsvF()
    # Orange and yellow look better beside red and pink than beside green.
    step = -0.11 if 0.04 <= hue < 0.22 else 0.11
    return QColor.fromHsvF((max(hue, 0) + step) % 1.0, saturation, value)
