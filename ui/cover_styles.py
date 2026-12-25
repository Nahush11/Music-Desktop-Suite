"""Redraws an album cover to fill a wide window, in several styles.

Each style takes the wide cover and returns a new picture. They are drawn once
per song and window size, then kept, so they cost nothing while showing.
"""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QImage,
    QLinearGradient,
    QPainter,
    QPen,
    QRadialGradient,
)

FORMAT = QImage.Format.Format_ARGB32_Premultiplied
SMOOTH = Qt.TransformationMode.SmoothTransformation
STRETCH = Qt.AspectRatioMode.IgnoreAspectRatio
LETTERS = " .,:;-=+*o#%@"  # From darkest to brightest


def widen(cover, size):
    """Mirror a square cover outwards until it fills a wide space, blurring the sides."""
    w, h = size.width(), size.height()
    side = max(h, round(w * 0.62))  # The part that stays sharp
    square = cover.scaled(
        side, side, Qt.AspectRatioMode.KeepAspectRatioByExpanding, SMOOTH
    )
    square = square.copy(
        (square.width() - side) // 2, (square.height() - side) // 2, side, side
    )
    left, top = (w - side) // 2, (h - side) // 3
    wide = QImage(size, FORMAT)
    wide.fill(Qt.GlobalColor.black)
    painter = QPainter(wide)
    mirrored = square.flipped(Qt.Orientation.Horizontal)
    painter.drawImage(left - side, top, mirrored)
    painter.drawImage(left + side, top, mirrored)
    painter.drawImage(left, top, square)

    # Shrinking and enlarging a picture blurs it. Show the blur only at the sides.
    tiny = wide.scaled(max(2, w // 48), max(2, h // 48), STRETCH, SMOOTH)
    blurred = tiny.scaled(w // 6, h // 6, STRETCH, SMOOTH).scaled(size, STRETCH, SMOOTH)
    blurred = blurred.convertToFormat(FORMAT)
    mask = QLinearGradient(0, 0, w, 0)
    solid, clear = QColor(0, 0, 0, 255), QColor(0, 0, 0, 0)
    for place, colour in ((0, solid), (0.06, solid), (0.2, clear), (0.8, clear), (0.94, solid), (1, solid)):
        mask.setColorAt(place, colour)
    shaping = QPainter(blurred)
    shaping.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
    shaping.fillRect(blurred.rect(), mask)
    shaping.end()
    painter.drawImage(0, 0, blurred)
    painter.end()
    return wide


def cells(wide, across, down):
    """The average colour of each cell in a grid laid over the cover."""
    small = wide.scaled(across, down, STRETCH, SMOOTH)
    for row in range(down):
        for column in range(across):
            yield column, row, small.pixelColor(column, row)


def blank(size):
    image = QImage(size, FORMAT)
    image.fill(QColor("#050507"))
    return image


def lift(colour, amount=1.25):
    """Brighten a colour, because black gaps make a picture look darker."""
    hue, saturation, value, _ = colour.getHsvF()
    return QColor.fromHsvF(
        max(hue, 0), min(1, saturation * 1.12), min(1, value * amount)
    )


def original(wide, scale):
    return wide


def dots(wide, scale):
    """Round dots in a honeycomb, larger where the cover is brighter."""
    step = 9 * scale
    result = blank(wide.size())
    painter = QPainter(result)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    across, down = int(wide.width() / step) + 1, int(wide.height() / (step * 0.87)) + 1
    for column, row, colour in cells(wide, across, down):
        radius = step * (0.16 + 0.34 * colour.lightnessF() ** 0.6)
        painter.setBrush(lift(colour))
        painter.drawEllipse(
            QPointF((column + 0.5 * (row % 2) + 0.25) * step, (row + 0.5) * step * 0.87),
            radius,
            radius,
        )
    painter.end()
    return result


def letters(wide, scale):
    """Typed characters. Busier characters stand for brighter parts."""
    step_x, step_y = 7.5 * scale, 12.5 * scale
    result = blank(wide.size())
    painter = QPainter(result)
    font = QFont("Consolas")
    font.setPixelSize(round(13 * scale))
    font.setBold(True)
    painter.setFont(font)
    across, down = int(wide.width() / step_x) + 1, int(wide.height() / step_y) + 1
    for column, row, colour in cells(wide, across, down):
        letter = LETTERS[min(len(LETTERS) - 1, int(colour.lightnessF() * 1.35 * len(LETTERS)))]
        if letter != " ":
            painter.setPen(lift(colour, 1.6))
            painter.drawText(QPointF(column * step_x, (row + 0.85) * step_y), letter)
    painter.end()
    return result


def lamps(wide, scale):
    """A wall of small square lamps, each with a bright centre."""
    step = 15 * scale
    result = blank(wide.size())
    painter = QPainter(result)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    across, down = int(wide.width() / step) + 1, int(wide.height() / step) + 1
    for column, row, colour in cells(wide, across, down):
        area = QRectF(column * step, row * step, step, step).adjusted(
            step * 0.11, step * 0.11, -step * 0.11, -step * 0.11
        )
        bulb = QRadialGradient(area.center(), step * 0.6)
        bulb.setColorAt(0, lift(colour, 1.7))
        bulb.setColorAt(1, lift(colour, 0.75))
        painter.setBrush(bulb)
        painter.drawRoundedRect(area, step * 0.16, step * 0.16)
    painter.end()
    return result


def stitches(wide, scale):
    """Cross-stitch: two threads crossing in every square of the cloth."""
    step = 12 * scale
    result = blank(wide.size())
    painter = QPainter(result)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen()
    pen.setWidthF(step * 0.27)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    across, down = int(wide.width() / step) + 1, int(wide.height() / step) + 1
    gap = step * 0.23
    for column, row, colour in cells(wide, across, down):
        left, top = column * step + gap, row * step + gap
        right, bottom = left + step - 2 * gap, top + step - 2 * gap
        pen.setColor(lift(colour, 0.95))
        painter.setPen(pen)
        painter.drawLine(QPointF(left, bottom), QPointF(right, top))
        pen.setColor(lift(colour, 1.4))
        painter.setPen(pen)
        painter.drawLine(QPointF(left, top), QPointF(right, bottom))
    painter.end()
    return result


STYLES = {
    "Original": original,
    "Dots": dots,
    "Letters": letters,
    "Lamps": lamps,
    "Stitches": stitches,
}


def draw_cover(cover, name, width, height, scale):
    """Return the finished picture. scale is the display scaling, such as 1.25."""
    size = QSize(round(width * scale), round(height * scale))
    picture = STYLES[name](widen(cover, size), scale)
    picture.setDevicePixelRatio(scale)
    return picture
