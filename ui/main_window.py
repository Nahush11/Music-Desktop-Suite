"""The main window: puts the pieces together and connects them."""

import ctypes
from ctypes import wintypes
from dataclasses import replace

from PySide6.QtCore import QEvent, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import QGridLayout, QMainWindow

from cover_finder import CoverFinder
from devices.led_strip import LedStrip, StripLight
from light_engine import LightEngine
from lock_screen import SongLockScreen
from lyrics_engine import LyricsEngine
from media_controls import MediaControls
from media_detector import MediaDetector, MediaInfo
from ui.album_colours import default_palette, song_palette
from ui.backdrop import Backdrop
from ui.cover_view import CoverView
from ui.edge_lighting import EdgeLighting
from ui.icons import logo
from ui.light_page import LightPage
from ui.live_background import settings
from ui.lyrics_page import LyricsPage
from ui.overlay import GlobalHotkey
from ui.page_stack import PageStack
from ui.pages import DashboardPage, VisualiserPage
from ui.settings_page import SettingsPage
from ui.song_screen import SongScreen, still_picture
from ui.theme import BASE, STYLESHEET, Theme
from ui.top_bar import BAR_HEIGHT, TopBar
from ui.window_frame import FullScreen, colour_title_bar


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Music Desktop Suite")
        self.media = None  # The latest MediaInfo
        self.full_screen = FullScreen(self)
        self.resize(1180, 760)
        self.setMinimumSize(1020, 660)
        colour_title_bar(self, QColor(BASE))

        self.theme = Theme(self)
        self.theme.accent_changed.connect(self.update_icon)
        self.backdrop = backdrop = Backdrop(self.theme)

        # One engine moves the light. The screen and the strip both follow it.
        self.light = LightEngine(self)
        self.lighting = EdgeLighting(self.light, self)
        # Works in every application, so the light can always be switched off.
        self.lighting_hotkey = GlobalHotkey("L", parent=self)
        self.lighting_hotkey.pressed.connect(self.lighting.toggle)

        self.lyrics = LyricsEngine(self)  # Rests until lyrics are on show
        self.lyrics_hotkey = GlobalHotkey("K", hotkey_id=2, parent=self)

        self.strip = LedStrip(self)  # Does nothing until it is switched on
        self.strip_light = StripLight(self.light, self.strip, self)

        self.saved = settings()
        self.covers = CoverFinder(self.saved.value("covers/online", True, bool), self)
        self.covers.improved.connect(self.refresh_media)
        self.lock_screen = SongLockScreen(self.saved, self)
        self.lock_screen.set_enabled(self.saved.value("lock/enabled", False, bool))

        self.dashboard = DashboardPage(self.theme, BAR_HEIGHT)
        self.lyrics_page = LyricsPage(self.theme, self.lyrics, BAR_HEIGHT)
        self.lyrics_hotkey.pressed.connect(self.lyrics_page.toggle_desktop)
        self.song_screen = SongScreen(self.lyrics_page, self.backdrop.live is not None)
        self.song_screen.opened.connect(self.song_screen_opened)
        self.song_screen.closed.connect(self.song_screen_closed)
        self.before_song = ()  # What was on before that screen opened
        self.palette = self.palette_cover = None
        self.lyrics_page.full_button.clicked.connect(self.song_screen.enter)
        self.song_hotkey = GlobalHotkey("J", hotkey_id=3, parent=self)
        self.song_hotkey.pressed.connect(self.song_screen.enter)
        self.light_page = LightPage(
            self.theme,
            self.light,
            self.lighting,
            self.strip_light,
            self.lighting_hotkey,
            BAR_HEIGHT,
        )
        self.visualiser_page = VisualiserPage(self.theme, BAR_HEIGHT, self.backdrop.live)
        self.settings_page = SettingsPage(
            self.theme, self.lighting_hotkey, self.lyrics_hotkey, BAR_HEIGHT,
            self.covers.online, self.lock_screen.enabled, self.song_hotkey,
        )
        self.settings_page.sharp_covers.toggled.connect(self.switch_covers)
        self.settings_page.lock_screen.toggled.connect(self.switch_lock_screen)
        self.lock_screen.failed.connect(self.settings_page.lock_screen_failed)
        self.follow_accent()
        self.theme.accent_changed.connect(self.follow_accent)

        # A page stack holds several pages but shows only one.
        # The order must match PAGES in top_bar.py.
        self.pages = PageStack(backdrop)
        for page in (
            self.dashboard,
            self.lyrics_page,
            self.light_page,
            self.visualiser_page,
            self.settings_page,
        ):
            self.pages.addWidget(page)
        self.top_bar = TopBar(self.theme)
        self.top_bar.page_selected.connect(self.pages.fade_to)
        self.pages.currentChanged.connect(
            lambda index: backdrop.light_page(self.pages.widget(index))
        )
        backdrop.light_page(self.dashboard)
        self.lyrics_page.relight.connect(self.relight_lyrics)

        # The bar floats on top of the pages, so both go in the same place.
        layout = QGridLayout(backdrop)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.pages, 0, 0)
        layout.addWidget(self.top_bar, 0, 0, Qt.AlignmentFlag.AlignTop)
        self.top_bar.raise_()

        self.cover_view = CoverView(self.theme, backdrop)
        self.dashboard.expand_cover.connect(self.expand_cover)

        self.controls = MediaControls(self)
        self.controls.finished.connect(self.command_finished)
        for row in (self.dashboard.player.transport, self.cover_view.transport):
            row.command.connect(self.send_command)

        # Tint the title bar to match, once the lights have stopped moving.
        self.tint_soon = QTimer(self)
        self.tint_soon.setSingleShot(True)
        self.tint_soon.setInterval(150)
        self.tint_soon.timeout.connect(self.tint_title_bar)
        backdrop.redrawn.connect(self.tint_soon.start)

        buttons = self.top_bar.window_buttons
        buttons.minimise.clicked.connect(self.showMinimized)
        buttons.leave.clicked.connect(self.leave_full_screen)
        buttons.close_app.clicked.connect(self.close)

        self.setCentralWidget(backdrop)
        # Start with no control highlighted. Tab still moves between controls.
        backdrop.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        backdrop.setFocus()
        self.setStyleSheet(STYLESHEET)
        self.update_icon()

        # When the detector has news, Qt calls the connected method for us.
        self.detector = MediaDetector(self)
        self.detector.media_updated.connect(self.show_media)
        self.detector.detection_failed.connect(self.show_error)
        self.detector.start()

    def update_icon(self):
        colours = QColor(self.theme.accent), QColor(self.theme.partner)
        self.setWindowIcon(QIcon(logo(*colours, 64)))

    def follow_accent(self):
        self.light.follow_accent(self.theme.accent, self.theme.partner)

    def relight_lyrics(self):
        if self.backdrop.page is self.lyrics_page:
            self.backdrop.relight()

    def tint_title_bar(self):
        colour_title_bar(self, self.backdrop.top_colour())

    def expand_cover(self, place):
        corner = self.dashboard.mapTo(self.backdrop, place.topLeft())
        self.cover_view.expand(
            self.dashboard.player.artwork.original, QRect(corner, place.size())
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.cover_view.setGeometry(self.backdrop.rect())

    # ----- Full screen -----

    def nativeEvent(self, kind, message):
        """Go straight to full screen, without showing a maximised window first."""
        system_command, maximise = 0x0112, 0xF030
        sent = wintypes.MSG.from_address(int(message))
        if sent.message == system_command and sent.wParam & 0xFFF0 == maximise:
            QTimer.singleShot(0, lambda: self.set_full_screen(True))
            return True, 0
        return False, 0

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and self.isMaximized():
            # Maximised windows leave the taskbar showing, so go all the way.
            if not self.isMinimized():
                QTimer.singleShot(0, self.replace_maximised)

    def replace_maximised(self):
        if self.isMaximized() and not self.isMinimized():
            self.showNormal()
            self.set_full_screen(True)

    def set_full_screen(self, on):
        self.full_screen.set_on(on)
        self.top_bar.window_buttons.setVisible(on)
        self.dashboard.player.set_big(on)

    def leave_full_screen(self):
        self.set_full_screen(False)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_F11 and not event.isAutoRepeat():
            self.set_full_screen(not self.full_screen.on)
        elif event.key() == Qt.Key.Key_Escape and self.full_screen.on:
            self.leave_full_screen()
        else:
            super().keyPressEvent(event)

    # ----- Playback buttons -----

    def send_command(self, command):
        self.controls.send(command)

    def command_finished(self, command, worked):
        if not worked:
            self.dashboard.player.show_note("The media app didn't accept that.")
        elif command == "play_pause" and self.media is not None:
            # Update the button now. The detector confirms it within 2 seconds.
            playing = self.media.status == "Playing"
            self.show_media(replace(self.media, status="Paused" if playing else "Playing"))

    # ----- News from the detector -----

    def show_media(self, media: MediaInfo | None):
        """Display the latest details from the detector."""
        self.media = media
        if media is not None:  # Swap the small cover for the best one so far
            media = replace(media, artwork=self.covers.cover_for(media))
        else:
            self.covers.cover_for(None)
        self.light.set_artwork(media.artwork if media else None)
        self.theme.set_album_colours(self.light.album)
        self.colour_screens(media)
        self.dashboard.player.show_media(media)
        self.top_bar.show_media(media)
        self.cover_view.show_song(
            media.title or "Unknown title" if media else "",
            media.artist or "Unknown artist" if media else "",
            media.status if media else "",
            self.dashboard.player.artwork.original,
        )

    def colour_screens(self, media):
        """Give the background, lyrics screen and lock screen the song's look."""
        cover = media.artwork if media else None
        if cover != self.palette_cover:  # Reading the colours takes a moment
            self.palette_cover = cover
            self.palette = song_palette(cover) if cover else None
        colours = self.palette or default_palette(self.theme.accent, self.theme.partner)
        if self.backdrop.live:
            self.backdrop.live.set_palette(self.palette)
        title = (media.title or "Unknown title") if media else "Nothing is playing"
        artist = media.artist if media else ""
        self.song_screen.show_song(title, artist, cover, colours)
        self.lock_screen.show_song(
            (title, artist, cover) if media else None,
            lambda: still_picture(
                *self.lock_screen.size, self.screen().devicePixelRatio(), colours,
                self.song_screen.words.poster, self.lighting,
            )
            if self.backdrop.live else None,
        )

    def song_screen_opened(self):
        """It uses the usual edge light, but has its own words."""
        desktop = self.lyrics_page.desktop
        self.before_song = (self.lighting.enabled, desktop.on)
        self.lighting.set_enabled(True)
        self.lighting.bring_to_front()
        desktop.set_on(False)
        if self.backdrop.live:
            self.backdrop.live.pause(True)
        self.lyrics_page.also_wanted = True
        self.lyrics_page.update_wanted()

    def song_screen_closed(self):
        edges, words = self.before_song
        self.lighting.set_enabled(edges)
        self.lyrics_page.desktop.set_on(words)
        self.lyrics_page.also_wanted = False
        self.lyrics_page.update_wanted()
        if self.backdrop.live:
            self.backdrop.live.pause(False)

    def refresh_media(self):
        """A sharper cover has arrived, so show the same song again."""
        self.show_media(self.media)

    def switch_covers(self, on):
        self.saved.setValue("covers/online", on)
        self.covers.set_online(on)

    def switch_lock_screen(self, on):
        self.saved.setValue("lock/enabled", on)
        self.lock_screen.set_enabled(on)
        self.refresh_media()

    def show_error(self, message):
        """Tell the user that detection failed. The detector keeps retrying."""
        self.dashboard.player.show_error(message)

    def come_forward(self):
        """Show the window again, for example when the app is opened twice."""
        restore = 9  # Windows' number for "undo minimise". Keeps it maximised.
        window = ctypes.c_void_p(int(self.winId()))
        if self.isMinimized():
            ctypes.windll.user32.ShowWindow(window, restore)
        ctypes.windll.user32.SetForegroundWindow(window)

    def closeEvent(self, event):
        """Switch everything off and stop the background work before closing."""
        self.song_screen.close_screen()
        self.song_hotkey.release()
        self.lyrics_page.desktop.set_on(False)
        self.lyrics_page.desktop.close()
        self.lyrics.close()
        self.lighting.close()
        self.lighting_hotkey.release()
        self.lyrics_hotkey.release()
        self.strip.close()
        if self.backdrop.live:
            self.backdrop.live.close_background()
        self.detector.stop()
        self.lock_screen.close()  # Puts the usual lock screen back
        super().closeEvent(event)
