"""Shows the current song on the Windows lock screen.

Apps can't draw on the lock screen, but they can choose its picture. So this
sets a new still picture for each song. The usual picture is kept safe, and put back
when the app closes or this is switched off.
"""

import asyncio
import os
import threading
import winreg
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QGuiApplication
from winrt.windows.storage import StorageFile
from winrt.windows.storage.streams import DataReader
from winrt.windows.system.userprofile import LockScreen

FOLDER = Path(os.environ["LOCALAPPDATA"]) / "Music Desktop Suite" / "lock screen"
USUAL = FOLDER / "usual picture.jpg"
SPOTLIGHT_KEY = r"Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager"
SPOTLIGHT = "RotatingLockScreenEnabled"  # Windows' daily changing pictures
SETTLE_SECONDS = 1.0  # Don't make pictures for songs that are being skipped
CLOSE_SECONDS = 6


# ----- Talking to Windows -----


async def read_usual_picture():
    stream = LockScreen.get_image_stream()
    with DataReader(stream.get_input_stream_at(0)) as reader:
        data = bytearray(await reader.load_async(stream.size))
        reader.read_bytes(data)
        return bytes(data)


def usual_place(data):
    """The usual picture's own file, or our copy if that file can't be used."""
    try:
        path = Path.from_uri(LockScreen.original_image_file.absolute_uri)
        if path.parent != FOLDER and path.read_bytes() == data:
            return path
    except Exception:
        pass  # Some lock screens, such as slideshows, have no single file
    return USUAL


def ours_already():
    """Never mistake one of our own pictures for the usual one."""
    try:
        place = Path.from_uri(LockScreen.original_image_file.absolute_uri)
        return place.parent == FOLDER and USUAL.exists()
    except Exception:
        return False


async def set_picture(path):
    file = await StorageFile.get_file_from_path_async(str(path))
    await LockScreen.set_image_file_async(file)


def spotlight_on():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, SPOTLIGHT_KEY) as key:
            return bool(winreg.QueryValueEx(key, SPOTLIGHT)[0])
    except OSError:
        return False


def turn_spotlight_on():
    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER, SPOTLIGHT_KEY, 0, winreg.KEY_SET_VALUE
    ) as key:
        winreg.SetValueEx(key, SPOTLIGHT, 0, winreg.REG_DWORD, 1)


class SongLockScreen(QObject):
    """Keeps the lock screen up to date. All the slow work is in one thread."""

    failed = Signal(str)

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings  # Remembers things after the app closes
        self.enabled = False
        self.song = None  # What it should show. None is the usual picture.
        self.picture = None
        self.turn = 0
        self.wake = threading.Condition()
        self.closing = False
        self.thread = None
        screen = QGuiApplication.primaryScreen()
        size = screen.size() * screen.devicePixelRatio()
        self.size = max(size.width(), size.height()), min(size.width(), size.height())
        if self.borrowed():  # The app was stopped suddenly last time
            self.start()

    def borrowed(self):
        return self.settings.value("lock/borrowed", "") != ""

    def start(self):
        if self.thread is None:
            self.thread = threading.Thread(target=self.work, daemon=True)
            self.thread.start()

    def set_enabled(self, enabled):
        self.enabled = enabled
        if not enabled:
            self.show_song(None, None)

    def show_song(self, song, make_picture):
        """Without a song, the usual lock screen comes back.

        make_picture is only called for a new song, and returns a QImage.
        """
        if not self.enabled:
            song = None
        if song == self.song:
            return
        picture = make_picture() if song else None
        if picture is None:
            song = None  # The graphics card can't draw it
        with self.wake:
            self.song, self.picture = song, picture
            self.wake.notify()
        if song:
            self.start()

    def close(self):
        """Put the usual lock screen back before the app closes."""
        with self.wake:
            self.closing = True
            self.song = None
            self.wake.notify()
        if self.thread:
            self.thread.join(CLOSE_SECONDS)

    def work(self):
        """Runs in the background, always moving towards the newest song."""
        while True:
            with self.wake:
                song, picture = self.song, self.picture
            try:
                if song is None:
                    if self.borrowed():
                        self.put_back()
                else:
                    with self.wake:  # Wait a moment, in case the song is skipped
                        if self.wake.wait_for(lambda: self.song != song, SETTLE_SECONDS):
                            continue
                    self.present(picture)
            except Exception as error:
                try:
                    self.failed.emit(str(error) or type(error).__name__)
                except RuntimeError:
                    pass  # The app has already gone
            # Whatever happened, wait for something new before trying again.
            with self.wake:
                if self.closing and song is None:
                    return
                self.wake.wait_for(lambda: self.closing or self.song != song)

    def present(self, picture):
        FOLDER.mkdir(parents=True, exist_ok=True)
        # Two names take turns, because Windows ignores a name it already has.
        self.turn = 1 - self.turn
        path = FOLDER / f"song {self.turn}.jpg"
        if not picture.save(str(path), "JPEG", 94):
            raise OSError("The lock screen picture could not be saved.")
        if not self.borrowed():
            if not ours_already():
                usual = asyncio.run(read_usual_picture())
                USUAL.write_bytes(usual)
                self.settings.setValue("lock/usual", str(usual_place(usual)))
            self.settings.setValue(
                "lock/borrowed", "spotlight" if spotlight_on() else "picture"
            )
            self.settings.sync()
        asyncio.run(set_picture(path))

    def put_back(self):
        usual = Path(self.settings.value("lock/usual", "") or USUAL)
        asyncio.run(set_picture(usual if usual.exists() else USUAL))
        if self.settings.value("lock/borrowed", "") == "spotlight":
            turn_spotlight_on()
        self.settings.remove("lock/borrowed")
        self.settings.sync()
