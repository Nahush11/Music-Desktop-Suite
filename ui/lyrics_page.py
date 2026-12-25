"""The Lyrics page: watch each lyric style, adjust it, and try it on the desktop.

While a song with timed lyrics plays, everything here follows it. Otherwise the
page plays some sample words, so that the styles can still be compared.
"""

from dataclasses import replace

from PySide6.QtCore import QElapsedTimer, QEvent, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QPainter
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from ui.backdrop import Light
from ui.colour_picker import ColourPicker
from ui.colours import faded, mix
from ui.controls import (
    PillButton,
    RoundButton,
    Segmented,
    SettingRow,
    Switch,
    ValueSlider,
    draw_focus,
    make_label,
)
from ui.icons import LEFT, RIGHT, TICK, icon_font
from ui.lyric_styles import SAMPLE, SAMPLE_SECONDS, STYLES, Look
from ui.overlay import OverlayWindow
from ui.surfaces import WHITE, Fade, HoverFade
from ui.theme import TEXT
from ui.tiles import FeaturePage, FloatingPanel, PictureTile, TileGrid

FONTS = (
    ("Segoe UI Variable Display", "Segoe"),
    ("Georgia", "Georgia"),
    ("Bahnschrift", "Bahnschrift"),
    ("Trebuchet MS", "Trebuchet"),
    ("Century Gothic", "Century Gothic"),
    ("Constantia", "Constantia"),
    ("Consolas", "Consolas"),
)


class LyricStage(QWidget):
    """Plays a style, over and over, on the page."""

    def __init__(self, page):
        super().__init__(page.hero)
        self.page = page
        self.setAccessibleName("Lyric style preview")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.clock = QElapsedTimer()
        self.clock.start()
        self.appear = Fade(self, 1.0, 350)
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.next_frame)

    def restart(self):
        self.clock.restart()
        self.appear.amount = 0.0
        self.appear.go(True)

    def showEvent(self, event):
        super().showEvent(event)
        self.timer.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.timer.stop()

    def next_frame(self):
        if not self.window().isMinimized() and not self.visibleRegion().isEmpty():
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setOpacity(self.appear.amount)
        engine = self.page.engine
        if engine.live:
            track, seconds = engine.lyrics.track, engine.position()
        else:
            track, seconds = SAMPLE, self.clock.elapsed() / 1000 % SAMPLE_SECONDS
        self.page.shown.draw(
            painter, QRectF(self.rect()), track, seconds, self.page.look
        )


class DesktopLyrics(OverlayWindow):
    """The song's words, floating over the desktop. Clicks pass through."""

    def __init__(self, engine):
        super().__init__()
        self.engine = engine
        self.style = STYLES[0]
        self.look = Look()
        self.place = "Right"
        self.on = False
        self.appear = Fade(self, duration=450)  # Hides the words during a pause
        self.track = ()
        self.seconds = 0.0
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.next_frame)
        engine.changed.connect(self.song_changed)

    def set_on(self, on):
        self.on = on
        if on:
            self.move_into_place()
            self.show()
            self.bring_to_front()
            self.song_changed()
        else:
            self.timer.stop()
            self.appear.stop()
            self.appear.amount = 0.0
            self.hide()

    def set_place(self, place):
        self.place = place
        self.move_into_place()

    def move_into_place(self):
        screen = QGuiApplication.primaryScreen().availableGeometry()
        w, h = round(screen.width() * 0.54), round(screen.height() * 0.56)
        left = {
            "Left": screen.left() + 40,
            "Centre": screen.center().x() - w // 2,
            "Right": screen.right() - w - 40,
        }[self.place]
        self.setGeometry(QRect(left, screen.bottom() - h - 30, w, h))

    def song_changed(self):
        if self.on:
            self.appear.go(self.engine.live)
            if self.engine.live:
                self.bring_to_front()
                self.timer.start()

    def next_frame(self):
        if self.engine.live:
            self.track = self.engine.lyrics.track
            self.seconds = self.engine.position()
        elif self.appear.amount == 0:
            self.timer.stop()  # Nothing to show until the music starts again
        self.update()

    def paintEvent(self, event):
        if not self.track or self.appear.amount == 0:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setOpacity(self.appear.amount)
        self.style.draw(
            painter, QRectF(self.rect()), self.track, self.seconds, self.look
        )


class PageDots(QWidget):
    """Small dots that show which style is being previewed."""

    def __init__(self, count):
        super().__init__()
        self.count, self.current = count, 0
        self.setFixedSize(count * 16, 16)

    def set_current(self, index):
        self.current = index
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        for index in range(self.count):
            painter.setBrush(faded(WHITE, 1.0 if index == self.current else 0.3))
            painter.drawEllipse(QRectF(index * 16 + 5, 5, 6, 6))


class FontButton(QPushButton):
    """One typeface, written in itself."""

    def __init__(self, family, name):
        super().__init__(name)
        self.family = family
        self.setCheckable(True)
        self.setFixedHeight(38)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.hover = HoverFade(self)
        self.picked = Fade(self)
        self.toggled.connect(self.picked.go)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = QRectF(self.rect())
        light = max(0.14 * self.picked.amount, 0.07 * self.hover.amount)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(faded(WHITE, light))
        painter.drawRoundedRect(area, 11, 11)
        draw_focus(painter, self, 11)
        font = QFont(self.family)
        font.setPixelSize(15)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(TEXT))
        painter.drawText(
            area.adjusted(14, 0, -30, 0), Qt.AlignmentFlag.AlignVCenter, self.text()
        )
        if self.isChecked():
            painter.setFont(icon_font(12))
            painter.drawText(
                area.adjusted(0, 0, -14, 0),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                TICK,
            )


class LyricsPage(FeaturePage):
    relight = Signal()  # The preview's background colours have changed

    def __init__(self, theme, engine, top):
        super().__init__(top)
        self.theme = theme
        self.engine = engine
        self.was_live = False
        self.also_wanted = False  # The live lyrics screen is open
        self.look = Look()
        self.shown = STYLES[0]  # The style being previewed
        self.selected = STYLES[0]  # The style that would be used on the desktop
        self.match_album = False
        self.highlight = self.look.highlight
        self.desktop = DesktopLyrics(engine)

        self.stage = LyricStage(self)
        self.hero.installEventFilter(self)
        self.build_hero()
        self.build_panels()

        self.tiles = []
        self.group = QButtonGroup(self)
        for style in STYLES:
            tile = PictureTile(
                style.name, style.description, self.painter_for(style), style.tile_time
            )
            tile.set_colours(style.colours)
            tile.clicked.connect(lambda checked, style=style: self.preview(style))
            self.group.addButton(tile)
            self.tiles.append(tile)
        self.add_section("All styles", TileGrid(self.tiles))
        self.column.addStretch()
        theme.colours_changed.connect(self.colours_changed)
        self.preview(STYLES[0])
        engine.changed.connect(self.song_changed)
        self.show_note()

    # ----- Building the page -----

    def build_hero(self):
        self.overline = make_label("overline")
        self.name = make_label("heading")
        self.description = make_label("description")
        self.description.setFixedWidth(300)
        self.select = PillButton("Select")
        self.select.clicked.connect(self.select_shown)
        self.show_button = PillButton("Show on desktop", main=False)
        self.show_button.clicked.connect(self.toggle_desktop)
        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        buttons.addWidget(self.select)
        buttons.addWidget(self.show_button)
        self.full_button = PillButton("Live lyrics screen", main=False)
        self.full_button.setToolTip("Touching anything there locks the PC.")
        buttons.addWidget(self.full_button)
        buttons.addStretch()

        self.dots = PageDots(len(STYLES))
        back = RoundButton(LEFT, "Previous style", 32, clear=True)
        forward = RoundButton(RIGHT, "Next style", 32, clear=True)
        back.clicked.connect(lambda: self.step(-1))
        forward.clicked.connect(lambda: self.step(1))
        self.arrows = (back, forward)
        browse = QHBoxLayout()
        browse.setSpacing(6)
        browse.addWidget(back)
        browse.addWidget(self.dots)
        browse.addWidget(forward)
        browse.addStretch()
        browse.setContentsMargins(0, 0, 0, 0)
        self.adjust = QHBoxLayout()
        self.adjust.setSpacing(8)
        browse.addLayout(self.adjust)

        hero = QVBoxLayout(self.hero)
        hero.setContentsMargins(0, 0, 0, 6)
        hero.setSpacing(6)
        hero.addStretch()
        hero.addWidget(self.overline)
        hero.addWidget(self.name)
        hero.addWidget(self.description)
        hero.addSpacing(12)
        hero.addLayout(buttons)
        hero.addSpacing(2)
        self.note = make_label("caption")
        hero.addWidget(self.note)
        hero.addSpacing(14)
        hero.addLayout(browse)

    def build_panels(self):
        size = FloatingPanel(self, 330)
        self.size_slider = ValueSlider(self.theme, "Lyric size", 60, 140, 100, "%")
        self.size_slider.changed.connect(
            lambda value: self.change_look(size=value / 100)
        )
        size.body.addWidget(make_label("section", "Size"))
        size.body.addWidget(self.size_slider)
        self.place = Segmented(
            self.theme, ("Left", "Centre", "Right"), self.desktop.place, "of the screen"
        )
        self.place.chosen.connect(self.desktop.set_place)
        size.body.addWidget(make_label("section", "Place on the desktop"))
        size.body.addWidget(self.place, alignment=Qt.AlignmentFlag.AlignLeft)

        timing = FloatingPanel(self, 350)
        self.timing_slider = ValueSlider(self.theme, "Lyric timing", -30, 30, 0)
        self.timing_slider.changed.connect(self.show_timing)
        self.show_timing(0)
        timing.body.addWidget(make_label("section", "Timing"))
        timing.body.addWidget(self.timing_slider)
        timing.body.addWidget(
            make_label("muted", "Move right if the words come too late.")
        )

        font = FloatingPanel(self, 260)
        font.body.setSpacing(2)
        self.fonts = QButtonGroup(self)
        installed = set(QFontDatabase.families())
        for family, name in FONTS:
            if family in installed or family == self.look.font:
                button = FontButton(family, name)
                button.setChecked(family == self.look.font)
                button.clicked.connect(
                    lambda checked, family=family: self.change_look(font=family)
                )
                self.fonts.addButton(button)
                font.body.addWidget(button)

        colours = FloatingPanel(self, 350)
        self.album_switch = Switch(self.theme, "Use album colours", False)
        self.album_switch.toggled.connect(self.set_match_album)
        colours.body.addWidget(
            SettingRow(
                "Use album colours", "Taken from the current song's artwork.",
                self.album_switch,
            )
        )
        self.part = Segmented(self.theme, ("Highlight", "Lyric text"), "Highlight", "colour")
        self.part.chosen.connect(self.show_part)
        self.picker = ColourPicker(self.theme, "Colour")
        self.picker.set_colour(self.highlight)
        self.picker.changed.connect(self.change_colour)
        middle = Qt.AlignmentFlag.AlignHCenter
        colours.body.addWidget(self.part, alignment=middle)
        colours.body.addWidget(self.picker, alignment=middle)

        self.panels = {}
        for name, panel in (
            ("Size", size), ("Font", font), ("Colours", colours), ("Timing", timing)
        ):
            button = PillButton(name, main=False, small=True)
            button.clicked.connect(lambda checked, name=name: self.toggle_panel(name))
            self.adjust.addWidget(button)
            self.panels[name] = (button, panel)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.close_panels()

    def eventFilter(self, watched, event):
        """Keep the preview filling the right side of the hero."""
        if watched is self.hero and event.type() == QEvent.Type.Resize:
            self.place_stage()
        return super().eventFilter(watched, event)

    def place_stage(self):
        w, h = self.hero.width(), self.hero.height()
        self.stage.setGeometry(round(w * 0.30), 0, round(w * 0.70), h - 52)
        self.stage.lower()

    # ----- Panels -----

    def toggle_panel(self, name):
        button, panel = self.panels[name]
        opening = panel.isHidden()
        self.close_panels()
        if opening:
            panel.adjustSize()
            corner = button.mapTo(self, button.rect().topRight())
            panel.move(corner.x() - panel.width(), corner.y() - panel.height() - 12)
            panel.show()
            panel.raise_()

    def close_panels(self):
        for _, panel in getattr(self, "panels", {}).values():
            panel.hide()

    def mousePressEvent(self, event):
        self.close_panels()
        super().mousePressEvent(event)

    # ----- Styles -----

    def preview(self, style):
        self.shown = style
        index = STYLES.index(style)
        self.tiles[index].setChecked(True)
        self.dots.set_current(index)
        self.overline.setText(style.group)
        self.name.setText(style.name)
        self.description.setText(style.description)
        self.stage.restart()
        self.show_buttons()
        self.relight.emit()

    def step(self, amount):
        self.preview(STYLES[(STYLES.index(self.shown) + amount) % len(STYLES)])

    def select_shown(self):
        self.selected = self.desktop.style = self.shown
        self.show_buttons()

    def show_buttons(self):
        if self.shown is self.selected:
            self.select.set_look("Selected", main=False, icon=TICK)
        else:
            self.select.set_look("Select", main=True)
        if self.desktop.on:
            self.show_button.set_look("On desktop", main=False, icon=TICK)
        else:
            self.show_button.set_look("Show on desktop", main=False)
        for style, tile in zip(STYLES, self.tiles):
            tile.set_in_use(style is self.selected)

    def toggle_desktop(self):
        self.desktop.set_on(not self.desktop.on)
        self.update_wanted()
        self.show_buttons()

    # ----- The song -----

    def showEvent(self, event):
        super().showEvent(event)
        self.update_wanted()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.close_panels()
        self.update_wanted()

    def update_wanted(self):
        """Only look for lyrics while they can be seen."""
        self.engine.set_wanted(
            self.isVisible() or self.desktop.on or self.also_wanted
        )

    def song_changed(self):
        if self.engine.live != self.was_live:
            self.was_live = self.engine.live
            self.stage.restart()  # Fade between the sample words and the song
        self.show_note()

    def show_note(self):
        """Say exactly what the words on this page are."""
        engine = self.engine
        if engine.moment is None:
            text = "Nothing is playing, so these are sample words."
        elif engine.lyrics.status == "found" and not engine.playing:
            text = "Lyrics are ready. Press play to see them."
        else:
            text = {
                "found": "Live from your song. "
                + (
                    "Every word is timed."
                    if engine.lyrics.word_timed
                    else "Lines are timed; words are estimated."
                ),
                "searching": "Looking for this song's lyrics...",
                "instrumental": "This song has no words. Showing a sample.",
                "error": "Can't reach the lyrics service. Trying again soon.",
            }.get(
                engine.lyrics.status,
                "No timed lyrics found for this one. Showing a sample.",
            )
        self.note.setText(text)

    def show_timing(self, tenths):
        self.engine.offset = tenths / 10
        self.timing_slider.number.setText(f"{tenths / 10:+.1f} s" if tenths else "0 s")

    # ----- Looks -----

    def change_look(self, **changes):
        self.look = replace(self.look, **changes)
        self.desktop.look = replace(self.look, shadow=True)
        for tile in self.tiles:
            tile.update()

    def set_match_album(self, match):
        self.match_album = match
        self.colours_changed()
        self.relight.emit()

    def colours_changed(self):
        if self.match_album:
            soft = mix(self.theme.ambient[0], WHITE, 0.35)
            self.change_look(highlight=soft)
        elif self.look.highlight != self.highlight:
            self.change_look(highlight=self.highlight)

    def show_part(self, name):
        colour = self.highlight if name == "Highlight" else self.look.text
        self.picker.set_colour(colour)

    def change_colour(self, colour):
        if self.part.group.checkedButton().text() == "Highlight":
            self.highlight = colour
            self.album_switch.setChecked(False)
            self.change_look(highlight=colour)
        else:
            self.change_look(text=colour)

    def painter_for(self, style):
        def draw(painter, area, seconds):
            style.draw(painter, area, SAMPLE, seconds % SAMPLE_SECONDS, self.look)

        return draw

    def palette_colours(self):
        return None if self.match_album else self.shown.colours

    def lights(self):
        return (
            Light(0.62, 0.24, 0.60, 0.58),
            Light(1.02, 0.42, 0.42, 0.62),
            Light(0.0, 0.0, 0.42, 0.14),
        )
