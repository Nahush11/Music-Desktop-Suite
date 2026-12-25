"""The Lighting page: one set of controls for the screen edges and the LED strip."""

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from light_engine import MODES, MOVEMENTS, PATHS, PRESETS, Motion
from ui.backdrop import Light, paint_lights
from ui.colour_picker import ColourPicker
from ui.colours import faded, mix
from ui.controls import (
    PillButton,
    Segmented,
    SettingRow,
    SettingsCard,
    Switch,
    ValueSlider,
    make_label,
)
from ui.edge_lighting import GLOW_SCALE, LightEffect
from ui.icons import TICK
from ui.surfaces import draw_edge, draw_glow
from ui.tiles import FeaturePage, PictureTile, TileGrid

STRIP_HELP = "BJ_LED strips only. Close the BojiaLed app on your phone first."
CONNECTING = "Connecting to your strip. This can take up to 10 seconds..."
MUSIC_NOTE = (
    "The app can't hear your music yet, so nothing here reacts for now. Your "
    "choices will be used by the Music Sync movement once it can."
)
SCREEN_LIGHTS = (
    Light(0.3, 0.2, 0.7, 0.20), Light(1.0, 0.9, 0.6, 0.18), Light(0, 1, 0.5, 0.08)
)
DIRECTIONS = {"Anti-clockwise": -1, "Clockwise": 1}
COUNTS = ("One", "Two", "Many")
# Each test is a movement, chosen because it shows one ability of the strip.
TESTS = {
    "Static colour": (
        "Still", "The strip should hold your primary colour, without flickering.",
    ),
    "Colour transition": (
        "Wave", "The whole strip should glide between your two colours.",
    ),
    "Travelling wave": (
        "Travel",
        "A wave crosses the screen. The whole strip should light up as the wave "
        "reaches the end of its path, then fade.",
    ),
}
TEST_HELP = "Each test uses both lights, and switches the strip on if needed."


def paint_effect(painter, effect, level=1.0):
    """Draw the light at its natural size. Scale the painter first to shrink it."""
    sides = effect.inner_edge()
    blend = effect.colour_blend()
    image = effect.draw_glow(sides, blend)
    painter.setOpacity(level)
    painter.drawImage(
        QRectF(0, 0, image.width() * GLOW_SCALE, image.height() * GLOW_SCALE), image
    )
    painter.setOpacity(0.35 * level)
    painter.fillPath(effect.ring(sides, 2.5), blend)
    painter.setOpacity(level)
    painter.fillPath(effect.ring(sides), blend)
    painter.setOpacity(1)


class LightPreview(QWidget):
    """A small screen, with the strip below it, showing what both are doing."""

    WIDTH, HEIGHT = 1000, 584  # The pretend screen's size
    STRIP_ROOM = 58  # Space under the screen for the strip

    def __init__(self, engine, lighting, strip_light):
        super().__init__()
        self.engine = engine
        self.lighting = lighting
        self.strip_light = strip_light
        self.effect = LightEffect(engine.motion)
        self.effect.width, self.effect.height = self.WIDTH, self.HEIGHT
        self.background = None
        self.key = None
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAccessibleName("Lighting preview")
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(33)  # Slow movement, so 30 frames a second is plenty
        self.timer.timeout.connect(self.next_frame)

    def showEvent(self, event):
        super().showEvent(event)
        self.timer.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.timer.stop()

    def next_frame(self):
        if self.window().isMinimized() or self.visibleRegion().isEmpty():
            return  # Nobody can see it, so save the effort
        self.engine.tick()
        self.effect.thickness = self.lighting.effect.thickness
        self.effect.glow = self.lighting.effect.glow
        self.update()

    def screen_area(self):
        room = self.height() - self.STRIP_ROOM
        width = min(self.width(), room * self.WIDTH / self.HEIGHT)
        height = width * self.HEIGHT / self.WIDTH
        return QRectF(
            (self.width() - width) / 2, (room - height) / 2, width, height
        )

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        area = self.screen_area()
        self.draw_strip(painter, area)
        shape = QPainterPath()
        shape.addRoundedRect(area, 14, 14)
        painter.setClipPath(shape)
        palette = self.engine.palette
        colours = palette[0], palette[-1]
        key = (round(area.width()), *(colour.rgb() for colour in colours))
        if key != self.key:
            self.key = key
            self.background = paint_lights(
                area.width(), area.height(), self.devicePixelRatioF(), colours,
                SCREEN_LIGHTS,
            )
        painter.drawPixmap(area.topLeft(), self.background)
        painter.save()
        painter.translate(area.topLeft())
        painter.scale(area.width() / self.WIDTH, area.height() / self.HEIGHT)
        level = self.engine.motion.level * self.engine.screen_brightness
        paint_effect(painter, self.effect, level)
        painter.restore()
        painter.setClipping(False)
        draw_edge(painter, area, 14, 1.6)

    def calm_area(self):
        """The live background holds back behind the strip and its name."""
        area = self.screen_area()
        return QRectF(
            area.center().x() - 50, area.bottom() + 18, 100, self.STRIP_ROOM - 20
        ).toRect()

    def draw_strip(self, painter, area):
        """The strip is a single bar, because it can only show one colour."""
        colour, level = self.engine.strip_light()
        on = self.strip_light.state == "connected"
        level = level if on else 0.0
        bar = QRectF(area.left() + area.width() * 0.12, area.bottom() + 26, area.width() * 0.76, 5)
        if level > 0:
            painter.save()
            painter.translate(bar.center())
            painter.scale(bar.width() / 84, 1)  # Stretch a round glow sideways
            draw_glow(painter, QPointF(0, 0), 46, colour, 0.75 * level)
            painter.restore()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(mix(QColor("#2a2a31"), colour, level))
        painter.drawRoundedRect(bar, 2.5, 2.5)
        painter.setPen(faded(QColor("#ffffff"), 0.45))
        font = self.font()
        font.setPixelSize(12)
        painter.setFont(font)
        painter.drawText(
            QRectF(area.left(), bar.bottom() + 6, area.width(), 18),
            Qt.AlignmentFlag.AlignCenter,
            "LED strip" if on else "LED strip off",
        )


class LightPage(FeaturePage):
    def __init__(self, theme, engine, lighting, strip_light, hotkey, top):
        super().__init__(top)
        self.engine = engine
        self.lighting = lighting
        self.strip_light = strip_light
        self.refreshing = False  # True while we move controls ourselves

        self.build_hero(hotkey)
        self.build_presets()
        self.build_lights(theme)
        self.build_tests()
        self.build_movement(theme)
        self.build_colour(theme)
        self.build_shape(theme)
        self.build_music(theme)
        self.column.addStretch()

        lighting.enabled_changed.connect(self.show_enabled)
        strip_light.strip.state_changed.connect(self.show_strip)
        engine.changed.connect(self.refresh)
        self.refresh()

    # ----- Building the page -----

    def build_hero(self, hotkey):
        self.button = PillButton("Turn on")
        self.button.clicked.connect(self.lighting.toggle)
        if hotkey.available:
            shortcut = f"Or press {hotkey.name} in any app."
        else:
            shortcut = f"{hotkey.name} is already used by another app."
        words = QVBoxLayout()
        words.setSpacing(6)
        words.addStretch()
        words.addWidget(make_label("overline", "Screen and room"))
        words.addWidget(make_label("heading", "Lighting"))
        words.addWidget(
            make_label(
                "description",
                "One light, flowing around your screen and out into the room.",
            )
        )
        words.addSpacing(16)
        words.addWidget(self.button, alignment=Qt.AlignmentFlag.AlignLeft)
        words.addSpacing(4)
        words.addWidget(make_label("caption", shortcut))
        words.addStretch()
        self.preview = LightPreview(self.engine, self.lighting, self.strip_light)
        hero = QHBoxLayout(self.hero)
        hero.setContentsMargins(0, 8, 0, 0)
        hero.setSpacing(48)
        hero.addLayout(words, 4)
        hero.addWidget(self.preview, 7)

    def build_presets(self):
        self.presets = QButtonGroup(self)
        self.preset_tiles = {}
        for name, preset in PRESETS.items():
            colours = tuple(QColor(colour) for colour in preset.colours)
            tile = PictureTile(
                name, preset.description,
                self.painter_for(preset.mode, preset.speed, colours), 1.2,
            )
            if colours:
                tile.set_colours((colours[0], colours[-1]))
            tile.clicked.connect(lambda checked, name=name: self.engine.use_preset(name))
            self.presets.addButton(tile)
            self.preset_tiles[name] = tile
        self.add_section("Presets", TileGrid(list(self.preset_tiles.values()), 4))

    def build_lights(self, theme):
        self.screen_switch = Switch(theme, "Screen edges", False)
        self.screen_switch.toggled.connect(self.lighting.set_enabled)
        self.strip_switch = Switch(theme, "LED strip", False)
        self.strip_switch.toggled.connect(self.switch_strip)
        self.sync_switch = Switch(theme, "Keep both in sync", self.engine.synced)
        self.sync_switch.toggled.connect(lambda on: self.engine.set(synced=on))
        self.strip_picker = ColourPicker(theme, "Strip colour")
        self.strip_picker.set_colour(self.engine.strip_colour)
        self.strip_picker.changed.connect(
            lambda colour: self.engine.set(strip_colour=QColor(colour))
        )
        strip_row = SettingRow("LED strip", STRIP_HELP, self.strip_switch)
        self.strip_message = strip_row.description
        self.strip_row = SettingRow(
            "The strip's own colour", "A steady light, while the two are not in sync.",
            self.strip_picker,
        )
        self.add_section(
            "Lights",
            SettingsCard(
                theme,
                SettingRow(
                    "Screen edges", "Clicks pass straight through the light.",
                    self.screen_switch,
                ),
                strip_row,
                SettingRow(
                    "Keep both in sync",
                    "The strip can only show one colour at a time, so it follows "
                    "the light passing the bottom of your screen.",
                    self.sync_switch,
                ),
                self.strip_row,
            ),
        )

        self.master = self.percent(theme, "Master brightness", "master")
        self.screen_level = self.percent(theme, "Screen brightness", "screen_level")
        self.strip_level = self.percent(theme, "LED strip brightness", "strip_level")
        self.add_section(
            "Brightness",
            SettingsCard(
                theme,
                SettingRow("Master", "Changes both lights together.", self.master),
                SettingRow("Screen edges", "", self.screen_level),
                SettingRow("LED strip", "", self.strip_level),
            ),
        )

    def build_tests(self):
        self.tests = {}
        buttons = QHBoxLayout()
        buttons.setSpacing(12)
        for name in TESTS:
            button = PillButton(name, main=False)
            button.clicked.connect(lambda checked, name=name: self.run_test(name))
            buttons.addWidget(button)
            self.tests[name] = button
        buttons.addStretch()
        self.test_note = make_label("muted", TEST_HELP)
        self.add_section("Strip tests", self.test_note)
        self.column.addLayout(buttons)

    def build_movement(self, theme):
        self.modes = QButtonGroup(self)
        self.tiles = {}
        for mode in MODES:
            tile = PictureTile(mode, MOVEMENTS[mode].note, self.painter_for(mode), 1.0)
            tile.clicked.connect(lambda checked, mode=mode: self.engine.set(mode=mode))
            self.modes.addButton(tile)
            self.tiles[mode] = tile
        self.mode_note = make_label("muted")
        self.add_section("Movement", TileGrid(list(self.tiles.values()), 4))
        self.column.addWidget(self.mode_note)
        self.speed = ValueSlider(theme, "Animation speed", 10, 300, 100, "%")
        self.speed.changed.connect(lambda value: self.change(speed=value / 100))
        self.direction = Segmented(
            theme, DIRECTIONS, "Anti-clockwise", "movement"
        )
        self.direction.chosen.connect(
            lambda name: self.engine.set(direction=DIRECTIONS[name])
        )
        self.path = Segmented(theme, PATHS, self.engine.path, "path")
        self.path.chosen.connect(lambda name: self.engine.set(path=name))
        self.path_row = SettingRow("Path", "Where each wave starts and ends.", self.path)
        self.column.addWidget(
            SettingsCard(
                theme,
                SettingRow("Speed", "", self.speed),
                self.path_row,
                SettingRow(
                    "Direction",
                    "Screen edges only, and not for Travel, which follows its path.",
                    self.direction,
                ),
            )
        )

    def build_colour(self, theme):
        self.album_switch = Switch(theme, "Use album colours", self.engine.match_album)
        self.album_switch.toggled.connect(lambda on: self.change(match_album=on))
        self.count = Segmented(theme, COUNTS, self.engine.count, "colours")
        self.count.chosen.connect(lambda name: self.engine.set(count=name))
        self.first = ColourPicker(theme, "Primary")
        self.second = ColourPicker(theme, "Secondary")
        self.first.changed.connect(self.choose_colours)
        self.second.changed.connect(self.choose_colours)
        pickers = QWidget()
        row = QHBoxLayout(pickers)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(28)
        row.addWidget(self.first)
        row.addWidget(self.second)
        self.add_section(
            "Colour",
            SettingsCard(
                theme,
                SettingRow(
                    "Use album colours", "Taken from the current song's artwork.",
                    self.album_switch,
                ),
                SettingRow(
                    "Colours in the gradient",
                    "Many adds matching colours in between.",
                    self.count,
                ),
                SettingRow(
                    "Your colours",
                    "Both lights use these. Moving a wheel stops using the album.",
                    pickers,
                ),
            ),
        )

    def build_shape(self, theme):
        effect = self.lighting.effect
        self.thickness = ValueSlider(theme, "Thickness", 2, 30, effect.thickness, " px")
        self.glow = ValueSlider(theme, "Glow", 0, 100, round(effect.glow * 100), "%")
        self.thickness.changed.connect(self.lighting.set_thickness)
        self.glow.changed.connect(self.lighting.set_glow)
        self.add_section(
            "Screen edge shape",
            SettingsCard(
                theme,
                SettingRow("Thickness", "Width of the bright line.", self.thickness),
                SettingRow("Glow", "How far the light spills inwards.", self.glow),
            ),
        )

    def build_music(self, theme):
        music = self.engine.music
        rows = []
        for name, title, note in (
            ("sensitivity", "Sensitivity", "How strongly the light reacts."),
            ("smoothness", "Smoothness", "Low is sharp and lively. High is soft."),
        ):
            slider = ValueSlider(
                theme, title, 0, 100, round(getattr(music, name) * 100), "%"
            )
            slider.changed.connect(
                lambda value, name=name: setattr(music, name, value / 100)
            )
            setattr(self, name, slider)
            rows.append(SettingRow(title, note, slider))
        self.music_switches = {}
        for name, title, note in (
            ("brightness", "Loudness changes brightness", ""),
            ("intensity", "Loudness changes colour strength", ""),
            ("beats", "Pulse on every beat", ""),
            ("bass", "Bass swells and speeds up the light", ""),
        ):
            switch = Switch(theme, title, getattr(music, name))
            switch.toggled.connect(lambda on, name=name: setattr(music, name, on))
            self.music_switches[name] = switch
            rows.append(SettingRow(title, note, switch))
        self.add_section("Music", make_label("muted", MUSIC_NOTE))
        self.column.addWidget(SettingsCard(theme, *rows))

    def percent(self, theme, title, setting):
        value = round(getattr(self.engine, setting) * 100)
        slider = ValueSlider(theme, title, 0, 100, value, "%")
        slider.changed.connect(
            lambda value: self.engine.set(**{setting: value / 100})
        )
        return slider

    # ----- Choices -----

    def change(self, **settings):
        """Pass on a person's choice, but not our own updates of the controls."""
        if not self.refreshing:
            self.engine.set(**settings)

    def choose_colours(self):
        self.engine.choose_colours(
            self.first.wheel.colour(), self.second.wheel.colour()
        )

    def run_test(self, name):
        self.engine.set(synced=True, mode=TESTS[name][0])
        self.sync_switch.setChecked(True)
        if not self.strip_light.wanted:
            self.strip_switch.setChecked(True)
        self.lighting.set_enabled(True)

    def switch_strip(self, on):
        if not self.refreshing:
            self.strip_light.set_enabled(on)
            if on:
                self.strip_message.setText(CONNECTING)

    def show_enabled(self, on):
        self.screen_switch.setChecked(on)
        if on:
            self.button.set_look("On", main=False, icon=TICK)
        else:
            self.button.set_look("Turn on", main=True)

    def show_strip(self, state, message):
        self.refreshing = True
        self.strip_switch.setChecked(self.strip_light.wanted)
        self.refreshing = False
        if state == "off" and self.strip_light.wanted:
            message = CONNECTING  # Switched on again before it had finished
        self.strip_message.setText(message or STRIP_HELP)
        self.show_test()

    def show_test(self):
        """Mark the test that is running, and say what to look for."""
        note = TEST_HELP
        for name, button in self.tests.items():
            mode, expected = TESTS[name]
            running = (
                self.strip_light.state == "connected"
                and self.engine.synced
                and self.engine.mode == mode
            )
            button.set_look(name, main=running)
            if running:
                note = expected
        self.test_note.setText(note)

    def refresh(self):
        """Make every control and picture match the engine."""
        engine = self.engine
        self.refreshing = True
        self.tiles[engine.mode].setChecked(True)
        self.mode_note.setText(MOVEMENTS[engine.mode].note)
        self.speed.slider.setValue(round(engine.speed * 100))
        self.album_switch.setChecked(engine.match_album)
        self.count.buttons()[COUNTS.index(engine.count)].setChecked(True)
        self.second.setEnabled(engine.count != "One")
        self.strip_row.setVisible(not engine.synced)
        self.path_row.setVisible(engine.mode == "Travel")
        self.show_test()
        first, second = engine.main_colours
        for picker, colour in ((self.first, first), (self.second, second)):
            if picker.wheel.colour().rgb() != QColor(colour).rgb():
                picker.set_colour(colour)
        # A button group insists on one choice, unless we ask it not to.
        self.presets.setExclusive(False)
        for name, tile in self.preset_tiles.items():
            tile.setChecked(name == engine.preset)
            if not PRESETS[name].colours:
                tile.set_colours((first, second))
        self.presets.setExclusive(True)
        for tile in self.tiles.values():
            tile.set_colours((first, engine.palette[-1]))
        self.refreshing = False

    # ----- Pictures -----

    def painter_for(self, mode, speed=1.0, colours=()):
        """Return something that draws a small moving picture for a tile."""
        motion = Motion(colours or self.engine.palette)
        for _ in range(90):  # Move past the first moments, to a typical one
            motion.advance(1 / 30, mode, colours or self.engine.palette, speed)
        effect = LightEffect(motion)
        effect.width, effect.height, effect.thickness = 520, 291, 9
        effect.glow = 0.7
        state = {"time": 0.0}

        def draw(painter, area, seconds):
            palette = colours or self.engine.palette
            step = seconds - state["time"]
            state["time"] = seconds
            if 0 < step < 0.2:
                motion.advance(
                    step, mode, palette, speed, self.engine.direction,
                    path=self.engine.path,
                )
            else:  # A still picture, so use the new colours at once
                motion.advance(0.5, mode, palette, 0.0)
            painter.fillRect(area, QColor(0, 0, 0, 130))
            painter.save()
            painter.translate(area.topLeft())
            painter.scale(area.width() / effect.width, area.height() / effect.height)
            paint_effect(painter, effect, max(0.45, motion.level))
            painter.restore()

        return draw

    def lights(self):
        return (
            Light(0.70, 0.34, 0.62, 0.46),
            Light(1.02, 0.95, 0.50, 0.34),
            Light(0.0, 0.05, 0.42, 0.20),
        )
