"""Finds the lyrics of the current song, and follows it second by second.

Windows says which song is playing and how far through it is. The lyrics come
from LRCLIB (https://lrclib.net), a free and open database. To find them, the
song's title and artist are sent to it, so this only happens while the engine
is wanted: when lyrics are actually on show.
"""

import asyncio
import difflib
import json
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone

from PySide6.QtCore import QObject, QThread, Signal
from winrt.windows.media.control import (
    GlobalSystemMediaTransportControlsSessionManager as SessionManager,
    GlobalSystemMediaTransportControlsSessionPlaybackStatus as WindowsStatus,
)

from lyric_timing import read_lrc, read_lyricsfile

SEARCH_URL = "https://lrclib.net/api/search?"
HEADERS = {"User-Agent": "lyrics-client/1.0"}
WEB_TIMEOUT_SECONDS = 15
MAX_REPLY_BYTES = 8 * 1024 * 1024

CHECK_SECONDS = 0.5  # How often to ask Windows where the song is
TIMEOUT_SECONDS = 4
SETTLE_SECONDS = 0.8  # Wait this long after a song changes before searching
RETRY_SECONDS = 20
CLOSE_ENOUGH = 3.0  # Lyrics must be for a recording of nearly the same length
JUMP_SECONDS = 0.4  # A bigger difference than this means someone skipped


@dataclass(frozen=True)
class Moment:
    """Where the current song was when Windows was last asked."""

    title: str
    artist: str
    album: str
    length: float  # Seconds, or 0 if unknown
    position: float
    playing: bool
    measured: float  # The computer's clock at that moment

    def same_song(self, other):
        return (
            other is not None
            and (self.title, self.artist) == (other.title, other.artist)
            and abs(self.length - other.length) < 1.5
        )


@dataclass(frozen=True)
class Lyrics:
    # "idle", "searching", "found", "none", "untimed", "instrumental" or "error"
    status: str
    track: tuple = ()
    word_timed: bool = False  # False means the words within a line are estimated


# ----- Finding lyrics -----

EXTRAS = re.compile(
    r"\s*[\(\[][^\)\]]*(official|video|audio|lyric|visuali[sz]er|remaster|soundtrack|"
    r"from|feat|ft\.|with|hd|4k|explicit|version)[^\)\]]*[\)\]]"
    r"|\s+-\s+(from|remaster|\d{4} remaster|single|feat|bonus|original).*$"
    r"|\s*\|.*$|\s+(feat|ft)\.?\s.*$",
    re.IGNORECASE,
)
ARTIST_EXTRAS = re.compile(r"\s+-\s+topic$|vevo$|\s+official$", re.IGNORECASE)


def tidy_title(title):
    """Remove notes such as "(Official Video)" or "- Remastered 2011"."""
    return EXTRAS.sub("", title).strip() or title.strip()


def tidy_artist(artist):
    return ARTIST_EXTRAS.sub("", artist.strip()).strip()


def main_artist(artist):
    return re.split(r"\s*(?:,|;|&|\bfeat\b|\bft\b|\bx\b)\s*", artist, flags=re.I)[0]


def plain(text):
    """Only the letters and numbers, so that small differences don't matter."""
    text = unicodedata.normalize("NFKC", text).casefold()
    if text.isascii() is False:
        text = "".join(
            letter
            for letter in unicodedata.normalize("NFD", text)
            # Drop accents on Latin letters, but keep vowel signs in Indian scripts.
            if not 0x300 <= ord(letter) <= 0x36F
        )
    return "".join(
        letter
        for letter in text
        if letter.isalnum() or unicodedata.category(letter).startswith("M")
    )


def alike(first, second):
    return difflib.SequenceMatcher(None, first, second).ratio()


def score(record, title, artist, album, length):
    """How well a search result matches the song. None means it's not the song."""
    title_match = alike(plain(tidy_title(record["trackName"])), plain(title))
    theirs, ours = plain(record["artistName"]), plain(main_artist(artist))
    same_artist = ours and (
        ours in theirs or theirs in plain(artist) or alike(theirs, ours) > 0.75
    )
    if title_match < 0.8 or not theirs or not same_artist:
        return None
    difference = abs((record.get("duration") or 0) - length) if length else 0
    if difference > CLOSE_ENOUGH:
        return None
    return (
        title_match * 2
        - difference * 0.6
        + 2.0 * bool(record.get("hasWordSync"))
        + 1.0 * bool(record.get("syncedLyrics"))
        + 0.4 * (plain(record.get("albumName") or "") == plain(album))
    )


def possible_names(title, artist):
    """The title and artist to search for, with the likeliest first."""
    title, artist = tidy_title(title), tidy_artist(artist)
    names = [(title, artist)]
    # Online videos are often called "Artist - Title".
    if " - " in title:
        left, right = title.split(" - ", 1)
        names.append((right.strip(), left.strip()))
    return [(name, by) for name, by in names if name and by]


def search(title, artist):
    query = urllib.parse.urlencode(
        {"track_name": title, "artist_name": main_artist(artist)}
    )
    request = urllib.request.Request(SEARCH_URL + query, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=WEB_TIMEOUT_SECONDS) as reply:
        return json.loads(reply.read(MAX_REPLY_BYTES))


def read_record(record):
    """Turn a search result into Lyrics."""
    if record.get("instrumental"):
        return Lyrics("instrumental")
    if record.get("hasWordSync"):
        try:
            track, word_timed = read_lyricsfile(record["lyricsfile"])
            if track:
                return Lyrics("found", track, word_timed)
        except Exception:
            pass  # A damaged file. The simpler format below may still work.
    track = read_lrc(record.get("syncedLyrics") or "")
    return Lyrics("found", track) if track else Lyrics("untimed")


def find_lyrics(title, artist, album, length):
    """Search for a song. This can take a few seconds, so run it in a thread."""
    best = Lyrics("none")
    for name, by in possible_names(title, artist):
        scored = [
            (score(record, name, by, album, length), record)
            for record in search(name, by)
        ]
        scored = [pair for pair in scored if pair[0] is not None]
        for _, record in sorted(scored, key=lambda pair: -pair[0]):
            lyrics = read_record(record)
            if lyrics.status in ("found", "instrumental"):
                return lyrics
            best = lyrics
        time.sleep(0.3)  # LRCLIB asks apps to pause between searches
    return best


# ----- Following the song -----


async def read_moment(manager):
    """Ask Windows what is playing, and how far through it is."""
    session = manager.get_current_session()
    if session is None:
        return None
    properties = await session.try_get_media_properties_async()
    playback = session.get_playback_info()
    timeline = session.get_timeline_properties()
    playing = playback.playback_status == WindowsStatus.PLAYING
    start = timeline.start_time.total_seconds()
    length = max(0.0, timeline.end_time.total_seconds() - start)
    position = timeline.position.total_seconds() - start
    if playing:
        # Apps only report now and then, so add the time since the last report.
        age = (datetime.now(timezone.utc) - timeline.last_updated_time).total_seconds()
        if 0 < age < 3600:
            position += age * (playback.playback_rate or 1.0)
    if length:
        position = min(position, length)
    return Moment(
        properties.title, properties.artist, properties.album_title,
        length, max(0.0, position), playing, time.monotonic(),
    )


class SongFollower(QThread):
    """Asks Windows about the song twice a second, but only while it's needed."""

    checked = Signal(object)  # Sends a Moment, or None

    def __init__(self, parent=None):
        super().__init__(parent)
        self.needed = threading.Event()
        self.stopping = False

    def run(self):
        while True:
            self.needed.wait()
            if self.stopping:
                return
            try:
                asyncio.run(self.follow())
            except Exception:
                time.sleep(1)  # The media app may have closed. Try again.

    async def follow(self):
        manager = await SessionManager.request_async()
        while self.needed.is_set() and not self.stopping:
            moment = await asyncio.wait_for(read_moment(manager), TIMEOUT_SECONDS)
            self.checked.emit(moment)
            await asyncio.sleep(CHECK_SECONDS)

    def stop(self):
        self.stopping = True
        self.needed.set()
        self.wait()


class LyricsEngine(QObject):
    """Always knows the current song's lyrics, and the exact time within it."""

    changed = Signal()  # The lyrics, or whether the song is playing, changed
    _searched = Signal(object, object, float)  # From the search thread to this one

    def __init__(self, parent=None):
        super().__init__(parent)
        self.lyrics = Lyrics("idle")
        self.moment = None
        self.offset = 0.0  # Seconds. Above 0 shows words sooner.
        self.known = {}  # Lyrics already found since the app opened
        self.song_since = 0.0
        self.searching = False
        self.retry_at = 0.0
        self.failures = 0
        self._place = 0.0  # The position in the song at the time _place_time
        self._place_time = 0.0
        self.follower = SongFollower(self)
        self.follower.checked.connect(self.song_checked)
        self._searched.connect(self.search_finished)
        self.follower.start()

    def set_wanted(self, wanted):
        """Work only while someone is looking at lyrics."""
        if wanted:
            self.follower.needed.set()
        else:
            self.follower.needed.clear()

    @property
    def wanted(self):
        return self.follower.needed.is_set()

    @property
    def playing(self):
        return self.moment is not None and self.moment.playing

    @property
    def live(self):
        """Whether there are words to show in time with the music right now."""
        return self.playing and self.lyrics.status == "found"

    def position(self):
        """How far through the song we are, in seconds, including the adjustment."""
        return self._exact() + self.offset

    def _exact(self):
        if not self.playing:
            return self._place
        return self._place + time.monotonic() - self._place_time

    # ----- News from Windows -----

    def song_checked(self, moment):
        if not self.wanted:
            return  # An answer that was already on its way when we stopped
        old, before = self.moment, self._exact()
        new_song = moment is None or not moment.same_song(old)
        was_playing = self.playing
        self.moment = moment
        if moment is None:
            if old is not None or self.lyrics.status != "idle":
                self.lyrics = Lyrics("idle")
                self.changed.emit()
            return

        now = time.monotonic()
        place = moment.position
        if moment.playing:
            place += now - moment.measured
        if not new_song and was_playing == moment.playing:
            error = place - before
            if abs(error) < JUMP_SECONDS:
                place = before + error * 0.2  # Drift gently instead of jumping
        self._place, self._place_time = place, now

        if new_song:
            self.song_since, self.retry_at, self.failures = now, 0.0, 0
            found = self.known.get(self.key())
            self.lyrics = found or Lyrics("searching")
            self.changed.emit()
        elif was_playing != moment.playing:
            self.changed.emit()
        self.search_if_needed(now)

    def key(self):
        return (self.moment.title, self.moment.artist, round(self.moment.length))

    # ----- Searching -----

    def search_if_needed(self, now):
        if (
            self.searching
            or self.lyrics.status not in ("searching", "error")
            or now < max(self.retry_at, self.song_since + SETTLE_SECONDS)
        ):
            return
        self.searching = True
        threading.Thread(target=self._search, args=(self.moment,), daemon=True).start()

    def _search(self, moment):
        """Runs in its own thread, so a slow connection can't freeze the window."""
        wait = 0.0
        try:
            lyrics = find_lyrics(
                moment.title, moment.artist, moment.album, moment.length
            )
        except urllib.error.HTTPError as error:
            lyrics = Lyrics("error")
            asked = error.headers.get("Retry-After", "")  # LRCLIB is busy
            wait = float(asked) * 1.2 if asked.isdigit() else 0.0
        except Exception:
            lyrics = Lyrics("error")  # Usually means there's no internet
        try:
            self._searched.emit(moment, lyrics, wait)
        except RuntimeError:
            pass  # The app closed while we were searching

    def search_finished(self, moment, lyrics, wait):
        self.searching = False
        if lyrics.status != "error":
            key = (moment.title, moment.artist, round(moment.length))
            self.known[key] = lyrics
        if self.moment is None or not moment.same_song(self.moment):
            return  # The song changed while we were searching
        if lyrics.status == "error":
            self.failures += 1
            pause = RETRY_SECONDS * 2 ** min(self.failures - 1, 4)
            self.retry_at = time.monotonic() + max(wait, pause)
        self.lyrics = lyrics
        self.changed.emit()

    def close(self):
        self.follower.stop()
