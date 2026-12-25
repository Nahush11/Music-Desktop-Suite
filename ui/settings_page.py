"""The Settings page: things that affect the whole app."""

from PySide6.QtCore import Qt

from ui.backdrop import Light
from ui.controls import SettingRow, SettingsCard, Switch, SwatchRow, make_label
from ui.tiles import FeaturePage

MAX_WIDTH = 860


class SettingsPage(FeaturePage):
    def __init__(
        self, theme, hotkey, lyrics_hotkey, top, sharp_covers=True, lock_screen=False,
        song_hotkey=None,
    ):
        super().__init__(top)
        self.hero.hide()  # This page has nothing to preview
        self.column.addSpacing(20)
        self.column.addWidget(make_label("heading", "Settings"))

        self.swatches = SwatchRow(theme.accent_name, "accent colour")
        self.swatches.chosen.connect(theme.set_accent)
        self.add_section(
            "Appearance",
            SettingsCard(
                theme,
                SettingRow(
                    "Accent colour",
                    "Used for controls, and for the light when there's no cover.",
                    self.swatches,
                ),
            ),
        )
        self.sharp_covers = Switch(theme, "Sharp covers", sharp_covers)
        self.lock_screen = Switch(theme, "Song colours on the lock screen", lock_screen)
        self.lock_row = SettingRow(
            "Song on the Windows lock screen",
            "A still poster and gradient, instead of your usual picture.",
            self.lock_screen,
        )
        self.add_section(
            "Covers",
            SettingsCard(
                theme,
                SettingRow(
                    "Sharp covers",
                    "Looks up each song's title and artist on Apple Music and Deezer.",
                    self.sharp_covers,
                ),
                self.lock_row,
            ),
        )
        self.add_section(
            "Keyboard",
            SettingsCard(
                theme,
                SettingRow(
                    "Screen edge light on or off",
                    "Works in every app, even when this window is hidden.",
                    self.shortcut(hotkey),
                ),
                SettingRow(
                    "Desktop lyrics on or off",
                    "Also works in every app.",
                    self.shortcut(lyrics_hotkey),
                ),
                SettingRow(
                    "Live lyrics screen",
                    "Touch the mouse or keyboard there, and your PC locks.",
                    self.shortcut(song_hotkey),
                ),
            ),
        )
        self.column.addStretch(1)
        self.scroll.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.content.setMaximumWidth(MAX_WIDTH)

    def lock_screen_failed(self, message):
        self.lock_row.description.setText(f"Windows didn't allow it. {message}")

    def shortcut(self, hotkey):
        state = "Ready" if hotkey.available else "Used by another app"
        label = make_label("muted", f"{hotkey.name}  \u00b7  {state}")
        label.setWordWrap(False)
        return label

    def lights(self):
        return (
            Light(0.82, 0.0, 0.62, 0.42),
            Light(0.0, 0.75, 0.50, 0.24),
            Light(0.15, 0.0, 0.42, 0.18),
        )
