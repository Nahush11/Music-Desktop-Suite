"""Sends play, pause and skip commands to whichever app is playing.

Like media_detector.py, this uses the media controls built into Windows, so it
works with any app that supports them. It never touches the sound itself.
"""

import asyncio
import threading

from PySide6.QtCore import QObject, Signal
from winrt.windows.media.control import (
    GlobalSystemMediaTransportControlsSessionManager as SessionManager,
)

TIMEOUT_SECONDS = 4


async def send_command(command) -> bool:
    """Return True if the media app accepted the command."""
    manager = await SessionManager.request_async()
    session = manager.get_current_session()
    if session is None:
        return False
    if command == "play_pause":
        return await session.try_toggle_play_pause_async()
    if command == "next":
        return await session.try_skip_next_async()
    if command == "previous":
        return await session.try_skip_previous_async()
    raise ValueError(f"Unknown command: {command}")


class MediaControls(QObject):
    finished = Signal(str, bool)  # Sends the command, and whether it worked

    def send(self, command):
        """Send a command without making the window wait for the answer."""
        threading.Thread(target=self._run, args=(command,), daemon=True).start()

    def _run(self, command):
        try:
            worked = asyncio.run(
                asyncio.wait_for(send_command(command), TIMEOUT_SECONDS)
            )
        except Exception:
            worked = False  # For example, the media app has just closed
        try:
            self.finished.emit(command, worked)
        except RuntimeError:
            pass  # Our own window closed while we were waiting
