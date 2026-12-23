"""Detects what is playing on this PC.

Windows collects "now playing" details from media apps through a feature called
Global System Media Transport Controls (GSMTC). This module reads them.
It knows nothing about how the information is displayed.
"""

import asyncio
import threading
from dataclasses import dataclass, field

from PySide6.QtCore import QThread, Signal
from winrt.windows.media.control import (
    GlobalSystemMediaTransportControlsSessionManager as SessionManager,
    GlobalSystemMediaTransportControlsSessionPlaybackStatus as WindowsStatus,
)
from winrt.windows.storage.streams import DataReader

REFRESH_SECONDS = 2
TIMEOUT_SECONDS = 5
ARTWORK_TIMEOUT_SECONDS = 2
MAX_ARTWORK_BYTES = 10 * 1024 * 1024

STATUS_NAMES = {
    WindowsStatus.PLAYING: "Playing",
    WindowsStatus.PAUSED: "Paused",
    WindowsStatus.STOPPED: "Stopped",
}


@dataclass(frozen=True)
class MediaInfo:
    """Details of one song or video. Text is empty if the app didn't supply it."""

    title: str
    artist: str
    album: str
    status: str
    # The bytes of an image file. Left out when printing because it is so long.
    artwork: bytes | None = field(default=None, repr=False)


async def read_artwork(thumbnail) -> bytes | None:
    """Read the album cover that the media app gave to Windows."""
    with await thumbnail.open_read_async() as stream:
        if not 0 < stream.size <= MAX_ARTWORK_BYTES:
            return None
        with DataReader(stream) as reader:
            data = bytearray(await reader.load_async(stream.size))
            reader.read_bytes(data)
            return bytes(data)


async def get_artwork(thumbnail) -> bytes | None:
    """Return the album cover, or None if it is missing or unreadable."""
    if thumbnail is None:
        return None
    try:
        return await asyncio.wait_for(
            read_artwork(thumbnail), ARTWORK_TIMEOUT_SECONDS
        )
    except Exception:
        # Artwork is optional, so a problem here must not hide the song details.
        return None


async def get_current_media() -> MediaInfo | None:
    """Return the current media details, or None if no media app is active."""
    manager = await SessionManager.request_async()
    session = manager.get_current_session()
    if session is None:
        return None

    properties = await session.try_get_media_properties_async()
    playback = session.get_playback_info()
    return MediaInfo(
        title=properties.title,
        artist=properties.artist,
        album=properties.album_title,
        status=STATUS_NAMES.get(playback.playback_status, "Unknown"),
        artwork=await get_artwork(properties.thumbnail),
    )


class MediaDetector(QThread):
    """Checks for media every few seconds without freezing the window."""

    media_updated = Signal(object)  # Sends a MediaInfo, or None
    detection_failed = Signal(str)  # Sends an error message

    def __init__(self, parent=None):
        super().__init__(parent)
        self._stop_event = threading.Event()

    def run(self):
        """Runs in the background after start() is called."""
        while not self._stop_event.is_set():
            try:
                media = asyncio.run(
                    asyncio.wait_for(get_current_media(), TIMEOUT_SECONDS)
                )
            except Exception as error:
                # An app can close while we read it, so report and try again.
                self.detection_failed.emit(str(error) or type(error).__name__)
            else:
                self.media_updated.emit(media)

            # Wait for the next check, but wake immediately if asked to stop.
            self._stop_event.wait(REFRESH_SECONDS)

    def stop(self):
        """Ask the background thread to finish, and wait until it has."""
        self._stop_event.set()
        self.wait()
