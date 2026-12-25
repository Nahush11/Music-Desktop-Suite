"""Timed words: what they are, and how to read them from lyric files.

A track is a tuple of Lines. A Line holds Words, and every Word knows when it
starts and ends, in seconds from the beginning of the song.
"""

import re
from dataclasses import dataclass

import yaml

# Very long lines are split, because every style needs to fit them on screen.
MOST_WORDS, MOST_LETTERS = 7, 38
STAMP = re.compile(r"\[(\d+):(\d+(?:[.:]\d+)?)\]")
WORD_STAMP = re.compile(r"<\d+:\d+(?:[.:]\d+)?>")
# Chinese and Japanese don't put spaces between words.
NO_SPACES = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]")


@dataclass(frozen=True)
class Word:
    text: str
    start: float  # Seconds
    end: float


@dataclass(frozen=True)
class Line:
    words: tuple

    @property
    def start(self):
        return self.words[0].start

    @property
    def end(self):
        return self.words[-1].end

    @property
    def text(self):
        return " ".join(word.text for word in self.words)


def split_words(text):
    """Split a line into words, or into small pieces if it has no spaces."""
    pieces = []
    for word in text.split():
        if len(word) > 4 and NO_SPACES.search(word):
            pieces += [word[i : i + 3] for i in range(0, len(word), 3)]
        else:
            pieces.append(word)
    return pieces


def weight(text):
    """Roughly how long a word takes to sing. Longer words take longer."""
    return 0.7 + 0.09 * len(text)


def estimate_words(text, start, limit):
    """Share a line's time between its words. limit is when the next line starts."""
    words = split_words(text)
    total = sum(weight(word) for word in words)
    # Nobody sings a short line for the whole of a long gap.
    length = min((limit - start) * 0.92, total * 0.55)
    length = max(length, 0.15)
    result, now = [], start
    for word in words:
        share = length * weight(word) / total
        result.append(Word(word, now, now + share))
        now += share
    return result


def split_line(words):
    """Turn a list of words into one Line, or several if it is too long."""
    letters = sum(len(word.text) + 1 for word in words)
    parts = max(
        -(-len(words) // MOST_WORDS),  # Division that rounds up
        min(-(-letters // MOST_LETTERS), len(words)),
    )
    lines, start = [], 0
    for part in range(1, parts + 1):
        end = round(len(words) * part / parts)
        if end > start:
            lines.append(Line(tuple(words[start:end])))
        start = end
    return lines


def make_track(lines, pace=0.36, pause=0.75):
    """Give every word a simple, steady timing. Used for the sample words."""
    now, track = 0.4, []
    for line in lines:
        words = []
        for text in line.split():
            length = pace * weight(text)
            words.append(Word(text, now, now + length))
            now += length
        track.append(Line(tuple(words)))
        now += pause
    return tuple(track)


def read_lrc(text):
    """Read LRC lyrics, where each line starts with a time such as [01:23.45]."""
    rows = []
    for row in text.splitlines():
        stamps = STAMP.findall(row)
        words = WORD_STAMP.sub("", STAMP.sub("", row)).strip()
        for minutes, seconds in stamps:  # A repeated line can have several
            rows.append((int(minutes) * 60 + float(seconds.replace(":", ".")), words))
    rows.sort(key=lambda row: row[0])
    track = []
    for index, (start, words) in enumerate(rows):
        if not words:
            continue  # An empty line only marks where the one before it ends
        limit = rows[index + 1][0] if index + 1 < len(rows) else start + 6
        track += split_line(estimate_words(words, start, limit))
    return tuple(track)


def read_timed_words(line, limit):
    """Read a line that has a time for every word."""
    end_of_line = min((line.get("end_ms") or limit * 1000) / 1000, limit)
    joined = []  # Some files split words into syllables, so join those up
    for piece in line["words"]:
        text, start = str(piece["text"]), piece["start_ms"] / 1000
        if joined and not joined[-1][0].endswith(" ") and not text.startswith(" "):
            joined[-1][0] += text
        else:
            joined.append([text, start, piece.get("end_ms")])
    words = []
    for index, (text, start, end) in enumerate(joined):
        following = joined[index + 1][1] if index + 1 < len(joined) else end_of_line
        end = min(end / 1000, following) if end else following
        if text.strip():
            words.append(Word(text.strip(), start, max(end, start + 0.05)))
    return words


def read_lyricsfile(text):
    """Read LRCLIB's own format. Returns the track, and whether words are timed."""
    lines = yaml.load(text, Loader=yaml.CSafeLoader).get("lines") or []
    lines = [line for line in lines if line.get("start_ms") is not None]
    lines.sort(key=lambda line: line["start_ms"])
    track, timed = [], 0
    for index, line in enumerate(lines):
        start = line["start_ms"] / 1000
        limit = start + 6
        if index + 1 < len(lines):
            limit = lines[index + 1]["start_ms"] / 1000
        words = read_timed_words(line, limit) if line.get("words") else []
        timed += bool(words)
        text = str(line.get("text") or "").strip()
        if not words and text:
            words = estimate_words(text, start, limit)
        if words:
            track += split_line(words)
    return tuple(track), timed > len(lines) / 2
