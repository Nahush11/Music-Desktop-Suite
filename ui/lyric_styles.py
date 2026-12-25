"""Ways of drawing timed words.

This module knows nothing about where words come from. It is given a track (lines
of words, each with a start and end time) and the time now, and draws them.
"""

import math
import random
from dataclasses import dataclass, field, replace
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QTransform,
)

from lyric_timing import make_track
from ui.colours import faded, mix
from ui.surfaces import WHITE, draw_glow

INK = QColor("#0c0c10")
UNIT = 100  # Letters are prepared at this size, then scaled
LINGER = 5.0  # Seconds that a finished line stays when nothing follows it


@dataclass(frozen=True)
class Look:
    """The choices that people can make. They apply to every style."""

    font: str = "Segoe UI Variable Display"
    size: float = 1.0
    text: QColor = field(default_factory=lambda: QColor("#ffffff"))
    highlight: QColor = field(default_factory=lambda: QColor("#c9b8ff"))
    shadow: bool = False  # Helps the words show up over a bright desktop


# These words were written for this app, so there are no copyright worries.
SAMPLE = make_track(
    (
        "city lights are waking up",
        "one by one across the bay",
        "leave the window open wide",
        "let the evening find a way",
        "every street begins to hum",
        "a little louder than before",
        "stay until the morning comes",
        "then stay a little more",
    )
)
SAMPLE_SECONDS = SAMPLE[-1].end + 1.6


# ----- Movement -----


def spring(age, speed=9.0, bounce=13.0):
    """Goes from 0 to 1, shoots slightly past, then settles after about 0.4 s."""
    return 0.0 if age <= 0 else 1 - math.exp(-speed * age) * math.cos(bounce * age)


def smooth(amount):
    """Turn a steady 0 to 1 into one that starts and ends gently."""
    amount = min(1.0, max(0.0, amount))
    return amount * amount * (3 - 2 * amount)


def current_line(track, now):
    """The position of the newest line that has started, or -1."""
    return max((i for i, line in enumerate(track) if line.start <= now), default=-1)


def leaving(track, index, now, length=0.35):
    """How far a line has faded away to make room for the next one, from 0 to 1."""
    gone_by = track[index].end + (LINGER if index + 1 < len(track) else 1.4)
    if index + 1 < len(track):
        gone_by = min(gone_by, track[index + 1].start)
    # Fade quickly if there's no pause, so the last word isn't cut short.
    length = min(length, max(0.12, gone_by - track[index].end))
    return smooth((now - gone_by + length) / length)


# ----- Letters -----


@lru_cache(maxsize=600)
def shape_of(text, family, weight):
    """The outline of some text, and its width. Kept, because it is slow to make."""
    if any(0x0900 <= ord(letter) <= 0x0DFF for letter in text):
        family = "Nirmala UI"  # The Windows font for Indian scripts
    font = QFont(family)
    font.setPixelSize(UNIT)
    font.setWeight(QFont.Weight(weight))
    font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 98)
    path = QPainterPath()
    path.addText(0, 0, font, text)
    return path, QFontMetricsF(font).horizontalAdvance(text)


def letters_of(text):
    """Split a word into letters that are safe to draw one at a time."""
    # In scripts such as Gujarati, Hindi and Arabic, letters join or change
    # shape next to each other, so those words must stay in one piece.
    if any(0x0590 <= ord(letter) <= 0x1CFF for letter in text):
        return [text]
    return list(text)


def width_of(text, look, size, weight=700):
    return shape_of(text, look.font, weight)[1] * size / UNIT


def draw_text(
    painter, look, text, x, baseline, size, colour,
    weight=700, opacity=1.0, scale=1.0, angle=0.0, blur=0.0, squash=1.0,
):
    """Draw text with its left end at x. It scales and turns about its middle."""
    if opacity <= 0.01 or scale <= 0.01:
        return
    path, width = shape_of(text, look.font, weight)
    width *= size / UNIT
    painter.save()
    painter.setOpacity(painter.opacity() * min(1.0, opacity))
    painter.translate(x + width / 2, baseline - size * 0.32)
    painter.rotate(angle)
    painter.scale(scale * squash, scale)
    if blur > 0.4:
        # Draw it small, then enlarge it. That makes it look out of focus.
        shrink = 1 + blur
        pad = size * 0.4
        area = QRectF(-width / 2 - pad, -size * 0.9, width + 2 * pad, size * 1.8)
        small = QImage(
            max(2, math.ceil(area.width() / shrink)),
            max(2, math.ceil(area.height() / shrink)),
            QImage.Format.Format_ARGB32_Premultiplied,
        )
        small.fill(Qt.GlobalColor.transparent)
        inner = QPainter(small)
        inner.setRenderHint(QPainter.RenderHint.Antialiasing)
        inner.scale(small.width() / area.width(), small.height() / area.height())
        inner.translate(-area.x() - width / 2, -area.y() + size * 0.32)
        inner.scale(size / UNIT, size / UNIT)
        inner.fillPath(path, colour)
        inner.end()
        painter.drawImage(area, small)
    else:
        painter.translate(-width / 2, size * 0.32)
        painter.scale(size / UNIT, size / UNIT)
        if look.shadow:
            painter.translate(0, 4)
            painter.fillPath(path, QColor(0, 0, 0, 110))
            painter.translate(0, -4)
        painter.fillPath(path, colour)
    painter.restore()


def wrap(line, look, size, limit, weight=700):
    """Split a line into rows. Returns rows of (word, x), and each row's width."""
    gap = size * 0.27
    rows, row, x = [], [], 0.0
    for word in line.words:
        width = width_of(word.text, look, size, weight)
        if row and x + width > limit:
            rows.append((row, x - gap))
            row, x = [], 0.0
        row.append((word, x))
        x += width + gap
    rows.append((row, x - gap))
    return rows


# ----- The styles. Each one draws the track at one moment. -----


def draw_drift(painter, area, track, now, look):
    """Words land in a loose stack. The word being sung sits on a bright plate."""
    index = current_line(track, now)
    if index < 0:
        return
    line, gone = track[index], leaving(track, index, now)
    dice = random.Random(index * 7 + 3)  # The same "random" layout every time
    base = min(area.height() * 0.15, area.width() * 0.13) * look.size
    parts = [
        (word, base * dice.uniform(0.75, 1.15), dice.uniform(-5, 5), dice.uniform(-1, 1))
        for word in line.words
    ]
    height = sum(size * 1.08 for _, size, _, _ in parts)
    fit = min(1.0, area.height() * 0.9 / height)
    painter.save()
    painter.setOpacity(1 - gone)
    painter.translate(area.center().x(), area.center().y() - gone * base * 0.5)
    painter.rotate(1.6 * math.sin(now * 0.6))
    painter.scale(fit, fit)
    # Keep the words that have landed so far in the middle.
    landed = sum(
        size * 1.08 * min(1.0, spring(now - word.start, 8, 6))
        for word, size, _, _ in parts
    )
    y = -landed / 2
    for word, size, angle, offset in parts:
        y += size * 1.08
        age = now - word.start
        if age < 0:
            continue
        arrived = spring(age)
        width = width_of(word.text, look, size)
        x = offset * base * 0.75 - width / 2
        baseline = y - size * 0.25 + (1 - arrived) * size * 0.4
        plate = smooth(age / 0.1) * (1 - smooth((now - word.end) / 0.16))
        if plate > 0.01:
            painter.save()
            painter.translate(x + width / 2, baseline - size * 0.32)
            painter.rotate(angle)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(faded(mix(look.highlight, WHITE, 0.55), 0.92 * plate))
            wide = width * (0.7 + 0.3 * arrived) + size * 0.34
            painter.drawRect(QRectF(-wide / 2, -size * 0.58, wide, size * 1.16))
            painter.restore()
        draw_text(
            painter, look, word.text, x, baseline, size,
            mix(look.text, INK, plate), 600,
            opacity=min(1, age / 0.12) * (0.72 + 0.28 * plate),
            scale=0.65 + 0.35 * arrived,
            angle=angle,
            blur=4 * max(0, 1 - age / 0.15),
        )
    painter.restore()


def bubble_shape(width, height, right_side, tail):
    """A speech bubble with an optional tail."""
    radius = min(height / 2, 24)
    shape = QPainterPath()
    shape.addRoundedRect(QRectF(0, 0, width, height), radius, radius)
    if tail:
        point = QPainterPath()
        point.moveTo(width - radius * 1.1, height - 1)
        point.quadTo(width - radius * 0.5, height + 2, width - 2, height + 9)
        point.quadTo(width - radius * 0.35, height, width - radius * 0.3, height - radius * 0.7)
        point.closeSubpath()
        if not right_side:
            point = QTransform().translate(width, 0).scale(-1, 1).map(point)
        shape = shape.united(point)
    return shape


def draw_messages(painter, area, track, now, look):
    """A conversation. Each line arrives as a message, and its words pop in."""
    index = current_line(track, now)
    if index < 0:
        return
    size = min(area.height() * 0.062, area.width() * 0.04) * look.size
    column = min(area.width() * 0.8, size * 21)
    left = area.center().x() - column / 2
    pad_x, pad_y, step = size * 0.85, size * 0.55, size * 1.28
    # Measure every message so far, from the newest upwards.
    items = []
    for number in range(index, max(-1, index - 6), -1):
        rows = wrap(track[number], look, size, column * 0.66, 500)
        width = max(row_width for _, row_width in rows) + 2 * pad_x
        height = len(rows) * step + 2 * pad_y - size * 0.25
        same_side = number + 1 <= index and (number // 2) % 2 == ((number + 1) // 2) % 2
        items.append((number, rows, width, height, same_side))
    newest = now - track[index].start
    moved = min(1.05, spring(newest, 10, 9))
    y = area.center().y() + area.height() * 0.30
    y += (items[0][3] + size * 0.4) * (1 - moved)  # Slide the others up
    gone = leaving(track, index, now, 0.5) if index == len(track) - 1 else 0
    for number, rows, width, height, same_side in items:
        right_side = (number // 2) % 2 == 1
        y -= height + (0 if number == index else size * (0.14 if same_side else 0.55))
        age = now - track[number].start
        arrived = spring(age, 9, 11)
        fade = smooth((y - area.top()) / (area.height() * 0.22)) * (1 - gone)
        if fade <= 0:
            break
        x = left + column - width if right_side else left
        painter.save()
        painter.setOpacity(fade * min(1, age / 0.12))
        painter.translate(x + (width if right_side else 0), y + height)
        painter.rotate((1 - arrived) * (9 if right_side else -9))
        grown = 0.62 + 0.38 * arrived
        painter.scale(grown, grown)
        painter.translate(-width if right_side else 0, -height)
        if 0.05 < age < 0.65:  # A thin ring ripples outwards
            spread = (age - 0.05) / 0.6
            reach = 4 + 18 * smooth(spread)
            painter.setPen(QPen(faded(WHITE, 0.35 * (1 - spread)), 1.2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(
                QRectF(-reach, -reach, width + 2 * reach, height + 2 * reach),
                24 + reach, 24 + reach,
            )
        shape = bubble_shape(width, height, right_side, not same_side)
        if right_side:
            colour = mix(look.highlight, QColor("#3b4bd8"), 0.55)
            fill = QLinearGradient(0, 0, 0, height)
            fill.setColorAt(0, mix(colour, WHITE, 0.10))
            fill.setColorAt(1, colour)
        else:
            fill = QColor(42, 42, 48, 245)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillPath(shape, fill)
        for row_number, (row, _) in enumerate(rows):
            baseline = pad_y + size * 0.86 + row_number * step
            for word, word_x in row:
                word_age = now - word.start
                pop = spring(word_age)
                draw_text(
                    painter, replace(look, shadow=False), word.text,
                    pad_x + word_x, baseline + (1 - pop) * size * 0.45, size, WHITE, 500,
                    opacity=min(1, word_age / 0.1) if word_age > 0 else 0,
                    scale=0.65 + 0.35 * pop,
                    blur=2.5 * max(0, 1 - word_age / 0.14),
                )
        painter.restore()


def draw_focus_words(painter, area, track, now, look):
    """The whole line waits, out of focus. Each word sharpens as it is sung."""
    index = current_line(track, now + 0.35)  # Appear a little before singing
    if index < 0:
        return
    line, gone = track[index], leaving(track, index, now + 0.35)
    entering = smooth((now + 0.35 - line.start) / 0.35)
    size = min(area.height() * 0.15, area.width() * 0.085) * look.size
    rows = wrap(line, look, size, area.width() * 0.8)
    baseline = area.center().y() - len(rows) * size * 0.6 + size * 0.85
    baseline -= gone * size * 0.25
    for row, width in rows:
        left = area.center().x() - width / 2
        for word, x in row:
            sharp = smooth((now - word.start + 0.12) / 0.38)
            singing = sharp * (1 - smooth((now - word.end) / 0.35))
            draw_text(
                painter, look, word.text, left + x, baseline, size,
                mix(look.text, look.highlight, singing),
                opacity=(0.28 + 0.72 * sharp) * entering * (1 - gone),
                blur=5.5 * (1 - sharp) + 5 * gone,
                scale=1 + 0.035 * singing,
            )
        baseline += size * 1.2


def draw_poster(painter, area, track, now, look):
    """The song as a rising poster. Letters turn from thin to heavy as they're sung."""
    index = max(0, current_line(track, now))
    column = min(area.width() * 0.62, area.height() * 1.35)
    left = area.center().x() - column / 2
    size = column * 0.058 * look.size
    step = size * 1.34
    climb = index - 1 + min(1.0, spring(now - track[index].start, 7, 5))
    for number, line in enumerate(track):
        baseline = area.center().y() + (number - climb) * step
        edge = min(baseline - area.top(), area.bottom() - baseline)
        fade = smooth(edge / (area.height() * 0.30))
        if fade <= 0:
            continue
        words = [word.text.upper() for word in line.words]
        widths = [width_of(text, look, size, 800) for text in words]
        # Shrink a line that would be too wide for the column.
        needed = sum(widths) + size * 0.3 * (len(words) - 1)
        fit = min(1.0, column / needed)
        letter_size = size * fit
        widths = [width * fit for width in widths]
        spare = column - sum(widths)
        # Some lines stretch right across. Others sit to one side.
        kind = number % 3
        gap = spare / max(1, len(words) - 1) if kind == 0 else size * 0.3
        x = left
        if kind == 2:
            x += spare - gap * (len(words) - 1)
        for word, text, width in zip(line.words, words, widths):
            progress = (now - word.start) / max(0.05, word.end - word.start)
            letter_x = x
            letters = letters_of(text)
            for place, letter in enumerate(letters):
                heavy = smooth(progress * (len(letters) + 1) - place)
                advance = width_of(letter, look, letter_size, 800)
                active = heavy * (1 - smooth((now - word.end) / 0.35))
                if heavy < 1:
                    thin = width_of(letter, look, letter_size, 300)
                    draw_text(
                        painter, look, letter, letter_x + (advance - thin) / 2, baseline,
                        letter_size, look.text, 300, opacity=0.5 * (1 - heavy) * fade,
                    )
                if heavy > 0:
                    draw_text(
                        painter, look, letter, letter_x, baseline, letter_size,
                        mix(look.text, look.highlight, active), 800,
                        opacity=heavy * fade * (0.8 + 0.2 * active),
                        scale=1 + 0.16 * active,
                    )
                letter_x += advance
            x += width + gap


def star_shape(radius):
    """A star with four long points."""
    path = QPainterPath(QPointF(0, -radius))
    for corner in range(1, 5):
        angle = corner * math.pi / 2
        end = QPointF(math.sin(angle) * radius, -math.cos(angle) * radius)
        path.quadTo(QPointF(0, 0), end)
    return path


def draw_stars(painter, area, track, now, look):
    """Each word lights a star, and thin lines join them into a constellation."""
    sky = random.Random(5)
    painter.setPen(Qt.PenStyle.NoPen)
    for _ in range(46):
        x, y, beat = sky.random(), sky.random(), sky.uniform(0, 6)
        painter.setBrush(faded(look.text, 0.10 + 0.12 * (1 + math.sin(now * 1.3 + beat))))
        painter.drawEllipse(
            QPointF(area.x() + x * area.width(), area.y() + y * area.height()), 1.1, 1.1
        )
    index = current_line(track, now)
    if index < 0:
        return
    line, gone = track[index], leaving(track, index, now, 0.45)
    dice = random.Random(index + 11)
    size = min(area.height() * 0.085, area.width() * 0.05) * look.size
    count = len(line.words)
    points = []
    for place in range(count):
        across = 0.14 + 0.72 * (place / max(1, count - 1))
        side = -1 if (place + index) % 2 else 1
        down = 0.46 + side * dice.uniform(0.06, 0.20)
        points.append(
            QPointF(area.x() + across * area.width(), area.y() + down * area.height())
        )
    painter.save()
    painter.setOpacity(1 - gone)
    for place in range(count - 1):
        word, after = line.words[place], line.words[place + 1]
        length = max(0.05, after.start - word.start)
        drawn = smooth((now - word.start) / length)
        if drawn > 0:
            begin, end = points[place], points[place + 1]
            painter.setPen(QPen(faded(look.text, 0.38), 1.3))
            painter.drawLine(begin, begin + (end - begin) * drawn)
    for word, point in zip(line.words, points):
        age = now - word.start
        if age < 0:
            continue
        pop = spring(age)
        singing = 1 - smooth((now - word.end) / 0.5)
        colour = mix(look.text, look.highlight, singing)
        draw_glow(painter, point, size * (0.6 + 1.3 * singing), look.highlight, 0.5 * singing)
        painter.save()
        painter.translate(point)
        painter.fillPath(star_shape(size * (0.24 + 0.22 * singing) * pop), colour)
        painter.restore()
        width = width_of(word.text, look, size, 600)
        # Keep long words inside the picture.
        left = min(point.x() - width / 2, area.right() - width - 8)
        left = max(left, area.left() + 8)
        draw_text(
            painter, look, word.text, left, point.y() + size * 1.35,
            size, colour, 600,
            opacity=min(1, age / 0.15) * (0.6 + 0.4 * singing),
            scale=(0.62 + 0.38 * singing) * (0.7 + 0.3 * pop),
            blur=3 * max(0, 1 - age / 0.15),
        )
    painter.restore()


def draw_lens(painter, area, track, now, look):
    """One large word at a time, with its neighbours bending away above and below."""
    words = [word for line in track for word in line.words]
    index = max((i for i, word in enumerate(words) if word.start <= now + 0.08), default=0)
    # Slide quickly to each new word, then wait there.
    place = index - 1 + min(1.04, spring(now + 0.08 - words[index].start, 13, 8))
    largest = area.height() * 0.30 * look.size
    for number in range(max(0, index - 3), min(len(words), index + 4)):
        distance = number - place
        closeness = math.exp(-distance * distance * 0.9)
        width = width_of(words[number].text, look, largest)
        fit = min(1.0, area.width() * 0.78 / width)
        scale = fit * (0.26 + 0.74 * closeness)
        bend = math.tanh(distance * 0.85) * area.height() * 0.36
        opacity = max(0.0, 1 - abs(distance) / 2.6) ** 1.3
        draw_text(
            painter, look, words[number].text,
            area.center().x() - width / 2, area.center().y() + bend + largest * 0.32,
            largest, mix(look.text, look.highlight, 1 - closeness), 800,
            opacity=opacity, scale=scale, squash=1 + 0.35 * (1 - closeness),
        )


@dataclass(frozen=True)
class Style:
    name: str
    group: str
    description: str
    colours: tuple  # The two background lights of its preview
    draw: object
    tile_time: float  # A moment that looks good as a still picture


STYLES = (
    Style(
        "Drift", "Moving type",
        "A loose stack, swaying as each word lands.",
        (QColor("#2f8fcb"), QColor("#d98350")), draw_drift, 1.75,
    ),
    Style(
        "Messages", "Moments",
        "The song as a conversation, one message for every line.",
        (QColor("#5b6ee0"), QColor("#b65fc4")), draw_messages, 7.7,
    ),
    Style(
        "Focus", "Moving type",
        "A line waits in a blur, and each word sharpens as it's sung.",
        (QColor("#a36bd0"), QColor("#e8917c")), draw_focus_words, 1.3,
    ),
    Style(
        "Poster", "Moving type",
        "The whole song on one rising wall, turning bold letter by letter.",
        (QColor("#cf3f45"), QColor("#e98a4a")), draw_poster, 7.4,
    ),
    Style(
        "Stars", "Moments",
        "Every word lights a star, until the line becomes a constellation.",
        (QColor("#4457b8"), QColor("#2b8f9c")), draw_stars, 5.0,
    ),
    Style(
        "Lens", "Moving type",
        "One word fills the view while the rest bend away.",
        (QColor("#22937a"), QColor("#c9b85a")), draw_lens, 1.5,
    ),
)
