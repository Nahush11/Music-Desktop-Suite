"""Finds a sharp cover for the current song.

Windows only hands over a small picture: 300 pixels wide from Spotify, and as
little as 150 from a browser. So the title and artist are sent to Apple's public
music search, and to Deezer's if Apple doesn't know the song. A cover is only
used if it looks like the small picture. Without one, the small picture is
enlarged as gently as possible.
"""

import io
import json
import re
import threading
import time
import urllib.parse
import urllib.request
from collections import OrderedDict

from PIL import Image, ImageDraw, ImageFilter
from PySide6.QtCore import QObject, Signal

from lyrics_engine import alike, main_artist, plain, possible_names, tidy_title

APPLE = "https://itunes.apple.com/search?media=music&entity=song&limit=15&term="
DEEZER = "https://api.deezer.com/search?limit=15&q="
PICTURE_HOSTS = (".mzstatic.com", ".dzcdn.net")
HEADERS = {"User-Agent": "cover-client/1.0"}
WEB_TIMEOUT_SECONDS = 12
MAX_BYTES = 8 * 1024 * 1024
SETTLE_SECONDS = 0.6  # Don't search for songs that are being skipped past
RETRY_SECONDS = 45
KEEP = 40  # How many covers to remember

SIDE = 1000  # Width and height of a finished cover
SHARP_ENOUGH = 640
NEARLY_SQUARE = 1.12
BRACKETS = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")
VERSIONS = re.compile(
    r"\b(remix|live|acoustic|instrumental|karaoke|cover|slowed|sped)\b", re.IGNORECASE
)


# ----- Improving the small picture -----


def to_jpeg(image):
    file = io.BytesIO()
    image.save(file, "JPEG", quality=93, subsampling=0)
    return file.getvalue()


def enlarge(image, width, height):
    """Enlarge smoothly, then bring back some crispness along the edges."""
    grown = width / image.width
    image = image.resize((width, height), Image.Resampling.LANCZOS)
    if grown > 1.2:
        image = image.filter(
            ImageFilter.UnsharpMask(radius=grown * 0.8, percent=70, threshold=2)
        )
    return image


def is_wide(image):
    return max(image.size) / min(image.size) > NEARLY_SQUARE


def show_whole(image):
    """Place a video's wide picture on a soft, blurred copy of itself."""
    middle = min(image.size)
    left, top = (image.width - middle) // 2, (image.height - middle) // 2
    square = image.crop((left, top, left + middle, top + middle)).resize((100, 100))
    behind = square.filter(ImageFilter.GaussianBlur(9)).resize(
        (SIDE, SIDE), Image.Resampling.BICUBIC
    )
    behind = Image.blend(behind, Image.new("RGB", behind.size), 0.35)

    fit = SIDE * 0.86 / max(image.size)
    width, height = round(image.width * fit), round(image.height * fit)
    corner = (SIDE - width) // 2, (SIDE - height) // 2
    shape = Image.new("L", (width * 2, height * 2))
    ImageDraw.Draw(shape).rounded_rectangle(
        (0, 0, width * 2 - 1, height * 2 - 1), 56, fill=255
    )
    shape = shape.resize((width, height), Image.Resampling.LANCZOS)
    # The shadow is soft, so a quarter of the size is plenty. It's much faster.
    shadow = Image.new("L", (SIDE // 4, SIDE // 4))
    shadow.paste(
        shape.resize((width // 4, height // 4)).point(lambda value: value * 0.6),
        (corner[0] // 4, corner[1] // 4 + 4),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(6.5)).resize(behind.size)
    behind.paste((0, 0, 0), (0, 0), shadow)
    behind.paste(enlarge(image, width, height), corner, shape)
    return behind


def polish(data):
    """Make the best of the picture that Windows gave us."""
    if not data:
        return None
    try:
        image = Image.open(io.BytesIO(data)).convert("RGB")
        if is_wide(image):
            return to_jpeg(show_whole(image))
        if min(image.size) >= SHARP_ENOUGH:
            return data
        return to_jpeg(enlarge(image, SIDE, round(SIDE * image.height / image.width)))
    except Exception:
        return data  # An unusual file. Qt may still be able to read it.


# ----- Finding a better one -----


def fetch(address):
    request = urllib.request.Request(address, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=WEB_TIMEOUT_SECONDS) as reply:
        return reply.read(MAX_BYTES)


def fetch_picture(address):
    parts = urllib.parse.urlsplit(address)
    if parts.scheme != "https" or not (parts.hostname or "").endswith(PICTURE_HOSTS):
        raise ValueError("Unexpected picture address")
    return fetch(address)


def ask_apple(words):
    for song in json.loads(fetch(APPLE + words)).get("results", []):
        small = song.get("artworkUrl100") or ""
        if small:
            large = small.replace("100x100bb", f"{SIDE}x{SIDE}bb")
            yield song.get("trackName"), song.get("artistName"), small, large


def ask_deezer(words):
    for song in json.loads(fetch(DEEZER + words)).get("data", []):
        album = song.get("album") or {}
        if album.get("cover_medium") and album.get("cover_xl"):
            artist = (song.get("artist") or {}).get("name")
            yield song.get("title"), artist, album["cover_medium"], album["cover_xl"]


def same_song(found_title, found_artist, title, artist):
    theirs, ours = plain(found_artist or ""), plain(main_artist(artist))
    if not theirs or not ours:
        return False
    if not (ours in theirs or theirs in plain(artist) or alike(ours, theirs) > 0.8):
        return False
    found_title = tidy_title(found_title or "")
    versions = [
        {word.lower() for word in VERSIONS.findall(name)} for name in (found_title, title)
    ]
    if versions[0] != versions[1]:
        return False
    # Try the full titles, then without notes such as "(Theme Song)".
    return any(
        plain(a) and alike(plain(a), plain(b)) > 0.85
        for a, b in (
            (found_title, title),
            (BRACKETS.sub("", found_title), BRACKETS.sub("", title)),
        )
    )


def looks_alike(first, second):
    """Compare two pictures as tiny mosaics, so size and quality don't matter."""
    mosaics = [
        image.convert("RGB").resize((16, 16), Image.Resampling.BOX).tobytes()
        for image in (first, second)
    ]
    count = len(mosaics[0])
    if sum(abs(a - b) for a, b in zip(*mosaics)) / count > 20:  # Out of 255
        return False
    means = [sum(mosaic) / count for mosaic in mosaics]
    spread = [
        sum((value - mean) ** 2 for value in mosaic)
        for mosaic, mean in zip(mosaics, means)
    ]
    if min(spread) / count < 9:  # Almost one plain colour, so nothing to compare
        return max(spread) / count < 30
    together = sum((a - means[0]) * (b - means[1]) for a, b in zip(*mosaics))
    return together / (spread[0] * spread[1]) ** 0.5 > 0.85


def find_cover(title, artist, small):
    """Return a sharp cover, or None if there isn't one that we can trust."""
    known = Image.open(io.BytesIO(small)) if small else None
    if known and is_wide(known):
        known = None  # A video's picture never looks like the album cover
    seen = set()
    for name, by in possible_names(title, artist):
        words = urllib.parse.quote(f"{name} {main_artist(by)}")
        for ask in (ask_apple, ask_deezer):
            for found_title, found_artist, preview, large in ask(words):
                if large in seen or not same_song(found_title, found_artist, name, by):
                    continue
                seen.add(large)
                if known is None or looks_alike(
                    known, Image.open(io.BytesIO(fetch_picture(preview)))
                ):
                    data = fetch_picture(large)
                    Image.open(io.BytesIO(data)).load()  # Fails if it's damaged
                    return data
    return None


class CoverFinder(QObject):
    """Gives the best cover so far, and announces when a sharper one arrives."""

    improved = Signal()
    _finished = Signal(object, object, bool)  # From the search thread to this one

    def __init__(self, online=True, parent=None):
        super().__init__(parent)
        self.online = online
        self.covers = OrderedDict()  # The best cover for each song
        self.searched = {}  # When each song may be searched for again
        self.wanted = None
        self._finished.connect(self.finish)

    def set_online(self, online):
        self.online = online
        self.covers.clear()
        self.searched.clear()
        self.improved.emit()

    def cover_for(self, media):
        """Called every time there is news, so it answers straight away."""
        if media is None:
            self.wanted = None
            return None
        key = self.wanted = (media.title, media.artist, media.artwork)
        if key not in self.covers:
            self.covers[key] = polish(media.artwork)
            while len(self.covers) > KEEP:
                self.searched.pop(self.covers.popitem(last=False)[0], None)
        self.covers.move_to_end(key)
        if self.online and media.title and time.monotonic() >= self.searched.get(key, 0):
            self.searched[key] = float("inf")  # Only one search at a time
            threading.Thread(target=self.search, args=(key,), daemon=True).start()
        return self.covers[key]

    def search(self, key):
        """Runs in its own thread, because the internet can be slow."""
        time.sleep(SETTLE_SECONDS)
        data, answered = None, False
        try:
            if key == self.wanted and self.online:
                data, answered = find_cover(*key), True
        except Exception:
            pass  # Offline, or an unusual reply. It tries again later.
        try:
            self._finished.emit(key, data, answered)
        except RuntimeError:
            pass  # The app closed in the meantime

    def finish(self, key, data, answered):
        if key not in self.covers:
            return
        if not answered:
            skipped = key != self.wanted
            self.searched[key] = time.monotonic() + (0 if skipped else RETRY_SECONDS)
        elif data and self.online:
            self.covers[key] = data
            if key == self.wanted:
                self.improved.emit()
