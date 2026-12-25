"""The buttons, switches and sliders used across the app."""

from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QStyle,
    QStyleOptionSlider,
    QVBoxLayout,
    QWidget,
)

from ui.colours import faded, mix
from ui.icons import icon_font
from ui.surfaces import (
    WHITE,
    Fade,
    GlassCard,
    HoverFade,
    across,
    draw_edge,
    draw_glow,
)
from ui.theme import ACCENT_PRESETS, BASE, MUTED_TEXT, TEXT

MOVE_MS = 240


def make_label(name, text=""):
    label = QLabel(text)
    label.setObjectName(name)
    label.setWordWrap(True)
    return label


class Marker(QWidget):
    """A softly coloured highlight that slides behind the selected button."""

    def __init__(self, theme, parent, radius):
        super().__init__(parent)
        self.theme = theme
        self.radius = radius
        self.lower()  # Behind the buttons
        self.slide = QPropertyAnimation(self, b"geometry", self)
        self.slide.setDuration(MOVE_MS)
        self.slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        theme.colours_changed.connect(self.update)

    def move_to(self, button, animate=True):
        self.slide.stop()
        if animate and self.isVisible():
            self.slide.setStartValue(self.geometry())
            self.slide.setEndValue(button.geometry())
            self.slide.start()
        else:
            self.setGeometry(button.geometry())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = QRectF(self.rect())
        accent, partner = self.theme.accent_now, self.theme.partner_now
        painter.setPen(Qt.PenStyle.NoPen)
        # White glass, warmed by a little of the accent colour.
        painter.setBrush(
            across(
                area,
                faded(mix(accent, WHITE, 0.45), 0.34),
                faded(mix(partner, WHITE, 0.45), 0.20),
            )
        )
        painter.drawRoundedRect(area, self.radius, self.radius)
        draw_edge(painter, area, self.radius, 1.6)


def draw_focus(painter, widget, radius):
    """An outline for people using the Tab key."""
    if widget.hasFocus():
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(faded(QColor(TEXT), 0.8), 1.5))
        area = QRectF(widget.rect()).adjusted(1, 1, -1, -1)
        painter.drawRoundedRect(area, radius, radius)


class ChoiceButton(QPushButton):
    """A text button that sits on top of a Marker."""

    def __init__(self, theme, name, text, radius):
        super().__init__(text)
        self.radius = radius
        self.setObjectName(name)
        self.setAccessibleName(text)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.hover = HoverFade(self)
        self.picked = Fade(self, duration=MOVE_MS)
        self.toggled.connect(self.picked.go)
        theme.colours_changed.connect(self.update)

    def sizeHint(self):
        hint = super().sizeHint()
        return QSize(hint.width() + 8, hint.height())  # Room for bold text

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = QRectF(self.rect())
        hover, picked = self.hover.amount, self.picked.amount
        if hover and picked < 1:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(faded(WHITE, 0.08 * hover * (1 - picked)))
            painter.drawRoundedRect(area, self.radius, self.radius)
        draw_focus(painter, self, self.radius)
        font = self.font()
        if self.isChecked():
            font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(mix(QColor(MUTED_TEXT), QColor(TEXT), max(hover, picked)))
        painter.drawText(area, Qt.AlignmentFlag.AlignCenter, self.text())


class PillButton(QPushButton):
    """A rounded button: solid white for the main action, glass for the rest."""

    def __init__(self, text, main=True, icon="", small=False):
        super().__init__(text)
        self.main = main
        self.icon_character = icon
        self.setObjectName("smallPill" if small else "pill")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.hover = HoverFade(self)

    def set_look(self, text, main, icon=""):
        """Change what the button says and whether it is the main action."""
        self.main, self.icon_character = main, icon
        self.setText(text)
        self.updateGeometry()
        self.update()

    def sizeHint(self):
        hint = super().sizeHint()
        return QSize(hint.width() + (22 if self.icon_character else 0), hint.height())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = QRectF(self.rect())
        radius = area.height() / 2
        hover = self.hover.amount if self.isEnabled() else 0
        painter.setPen(Qt.PenStyle.NoPen)
        if self.main and self.isEnabled():
            painter.setBrush(faded(WHITE, 0.94 + 0.06 * hover - 0.12 * self.isDown()))
            painter.drawRoundedRect(area, radius, radius)
            text = QColor(BASE)
        else:
            painter.setBrush(faded(WHITE, 0.09 + 0.08 * hover))
            painter.drawRoundedRect(area, radius, radius)
            draw_edge(painter, area, radius, 1.5)
            text = QColor(TEXT if self.isEnabled() else MUTED_TEXT)
        draw_focus(painter, self, radius)
        painter.setPen(text)
        painter.setFont(self.font())
        words = self.fontMetrics().horizontalAdvance(self.text())
        if self.icon_character:
            left = (area.width() - words - 22) / 2
            painter.drawText(
                area.adjusted(left + 22, 0, 0, 0),
                Qt.AlignmentFlag.AlignVCenter,
                self.text(),
            )
            painter.setFont(icon_font(13))
            painter.drawText(
                area.adjusted(left, 1, 0, 0),
                Qt.AlignmentFlag.AlignVCenter,
                self.icon_character,
            )
        else:
            painter.drawText(area, Qt.AlignmentFlag.AlignCenter, self.text())


class RoundButton(QAbstractButton):
    """A round glass button with an icon."""

    def __init__(self, icon, name, size=46, clear=False):
        super().__init__()
        self.icon_character = icon
        self.clear = clear  # No glass, just the icon
        self.setAccessibleName(name)
        self.setToolTip(name)
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.hover = HoverFade(self)

    def set_icon(self, icon, name):
        if icon != self.icon_character:
            self.icon_character = icon
            self.setAccessibleName(name)
            self.setToolTip(name)
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = QRectF(self.rect())
        if self.isDown():  # Shrinks a touch while pressed
            area = area.adjusted(1.5, 1.5, -1.5, -1.5)
        radius = area.height() / 2
        hover = self.hover.amount if self.isEnabled() else 0
        if not self.clear or hover:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(faded(WHITE, (0 if self.clear else 0.09) + 0.09 * hover))
            painter.drawRoundedRect(area, radius, radius)
            draw_edge(painter, area, radius, hover if self.clear else 1.5)
        draw_focus(painter, self, radius)
        strength = 1.0 if self.isEnabled() else 0.35
        if self.clear:
            strength *= 0.65 + 0.35 * hover
        painter.setPen(faded(QColor(TEXT), strength))
        painter.setFont(icon_font(round(self.width() * 0.36)))
        painter.drawText(area, Qt.AlignmentFlag.AlignCenter, self.icon_character)


def draw_knob(painter, centre, radius, colour, glow):
    """The round handle of a switch or slider, with a shadow and a soft halo."""
    if glow:
        draw_glow(painter, centre, radius * 1.9, colour, glow)
    draw_glow(painter, centre + QPointF(0, 1.5), radius * 1.4, QColor("#000000"), 0.5)
    shine = QLinearGradient(centre - QPointF(0, radius), centre + QPointF(0, radius))
    shine.setColorAt(0, WHITE)
    shine.setColorAt(1, QColor("#dcdae8"))
    painter.setBrush(shine)
    painter.drawEllipse(centre, radius, radius)


class Switch(QAbstractButton):
    """An on/off switch with a sliding knob."""

    def __init__(self, theme, name, on=False):
        super().__init__()
        self.theme = theme
        self.setAccessibleName(name)
        self.setCheckable(True)
        self.setChecked(on)
        self.setFixedSize(50, 32)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.hover = HoverFade(self)
        self.position = Fade(self, 1.0 if on else 0.0, MOVE_MS)  # 0 left, 1 right
        self.position.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self.position.go)
        theme.colours_changed.connect(self.update)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        on, off = self.position.amount, QColor("#34323f")
        track = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        radius = track.height() / 2
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(
            across(
                track,
                mix(off, self.theme.accent_now, on),
                mix(off, self.theme.partner_now, on),
            )
        )
        painter.drawRoundedRect(track, radius, radius)
        draw_edge(painter, track, radius, 1.2)
        draw_focus(painter, self, radius + 2)
        painter.setPen(Qt.PenStyle.NoPen)
        travel = track.width() - track.height()
        centre = QPointF(track.left() + radius + travel * on, track.center().y())
        draw_knob(painter, centre, radius - 3, WHITE, 0.25 * self.hover.amount)


class Segmented(QFrame):
    """A row of choices where one is always selected."""

    chosen = Signal(str)  # Sends the name of the chosen button

    def __init__(self, theme, names, selected, description):
        super().__init__()
        self.setObjectName("segmented")
        self.group = QButtonGroup(self)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(2)
        for name in names:
            button = ChoiceButton(theme, "segment", name, 14)
            button.setAccessibleName(f"{name} {description}")
            button.setChecked(name == selected)
            # "name=name" stores this button's own name for when it is clicked.
            button.clicked.connect(lambda checked, name=name: self.chosen.emit(name))
            self.group.addButton(button)
            layout.addWidget(button)
        self.marker = Marker(theme, self, 14)
        self.group.buttonToggled.connect(
            lambda button, on: self.marker.move_to(button) if on else None
        )

    def buttons(self):
        return self.group.buttons()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.layout().activate()  # Make sure the buttons are in place first
        self.marker.move_to(self.group.checkedButton(), animate=False)


class Swatch(QAbstractButton):
    """One round colour choice."""

    def __init__(self, name, colour, description):
        super().__init__()
        self.colour = QColor(colour)
        self.setText(name)
        self.setAccessibleName(f"{name} {description}")
        self.setToolTip(name)
        self.setCheckable(True)
        self.setFixedSize(36, 36)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.hover = HoverFade(self)
        self.picked = Fade(self)
        self.toggled.connect(self.picked.go)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        centre = QRectF(self.rect()).center()
        hover, picked = self.hover.amount, self.picked.amount
        draw_glow(painter, centre, 18, self.colour, 0.18 + 0.3 * max(hover, picked))
        ring = 1.0 if self.hasFocus() else max(picked, 0.3 * hover)
        if ring:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(faded(QColor(TEXT), ring), 1.8))
            painter.drawEllipse(centre, 14.5, 14.5)
        size = 10 + hover * (1 - picked)
        shade = QLinearGradient(centre - QPointF(0, size), centre + QPointF(0, size))
        shade.setColorAt(0, mix(self.colour, WHITE, 0.22))
        shade.setColorAt(1, mix(self.colour, QColor(BASE), 0.16))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(shade)
        painter.drawEllipse(centre, size, size)


class SwatchRow(QWidget):
    """The colour presets, with the name of the selected one."""

    chosen = Signal(str)

    def __init__(self, selected, description):
        super().__init__()
        self.group = QButtonGroup(self)
        self.name = QLabel(selected)
        self.name.setObjectName("muted")
        self.name.setFixedWidth(48)  # So nothing moves when the name changes
        self.name.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(self.name)
        layout.addSpacing(8)
        for name, colour in ACCENT_PRESETS.items():
            swatch = Swatch(name, colour, description)
            swatch.setChecked(name == selected)
            swatch.clicked.connect(lambda checked, name=name: self.chosen.emit(name))
            self.group.addButton(swatch)
            layout.addWidget(swatch)
        self.group.buttonToggled.connect(
            lambda button, on: self.name.setText(button.text()) if on else None
        )

    def buttons(self):
        return self.group.buttons()


class GlowSlider(QSlider):
    """A slider whose filled part glows from the accent colour to its partner."""

    def __init__(self, theme):
        super().__init__(Qt.Orientation.Horizontal)
        self.theme = theme
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hover = HoverFade(self)
        theme.colours_changed.connect(self.update)

    def wheelEvent(self, event):
        # Otherwise, scrolling the page could change a setting by accident.
        event.ignore()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        # Ask Qt where the handle is, so the picture always matches the mouse.
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        handle = self.style().subControlRect(
            QStyle.ComplexControl.CC_Slider,
            option,
            QStyle.SubControl.SC_SliderHandle,
            self,
        )
        centre = QRectF(handle).center()
        groove = QRectF(3, centre.y() - 2, self.width() - 6, 4)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(faded(WHITE, 0.12))
        painter.drawRoundedRect(groove, 2, 2)
        accent, partner = self.theme.accent_now, self.theme.partner_now
        filled = QRectF(groove)
        filled.setRight(centre.x())
        halo = filled.adjusted(-2, -3, 2, 3)
        painter.setBrush(across(halo, faded(accent, 0.10), faded(partner, 0.22)))
        painter.drawRoundedRect(halo, 5, 5)
        painter.setBrush(across(filled, accent, partner))
        painter.drawRoundedRect(filled, 2, 2)
        active = self.hasFocus() or self.isSliderDown()
        glow = 0.65 if active else 0.25 + 0.3 * self.hover.amount
        draw_knob(painter, centre, 8, partner, glow)


class ValueSlider(QWidget):
    """A slider that also shows its value."""

    changed = Signal(int)

    def __init__(self, theme, name, low, high, value, unit=""):
        super().__init__()
        self.unit = unit
        self.slider = GlowSlider(theme)
        self.slider.setAccessibleName(name)
        self.slider.setRange(low, high)
        self.slider.setValue(value)
        self.slider.setFixedWidth(220)
        self.number = QLabel()
        self.number.setObjectName("muted")
        self.number.setFixedWidth(46)
        self.number.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.slider)
        layout.addWidget(self.number)
        self.slider.valueChanged.connect(self.show_value)
        self.slider.valueChanged.connect(self.changed)
        self.show_value(value)

    def show_value(self, value):
        self.number.setText(f"{value}{self.unit}")

    def value(self):
        return self.slider.value()

    def setValue(self, value):
        self.slider.setValue(value)


class SettingRow(QWidget):
    """A setting's name and explanation on the left, with its control on the right."""

    def __init__(self, title, description, control):
        super().__init__()
        self.description = make_label("muted", description)
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addStretch()
        words.addWidget(QLabel(title))
        words.addWidget(self.description)
        self.description.setVisible(bool(description))
        words.addStretch()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(28)
        layout.addLayout(words, 1)
        layout.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)


class SettingsCard(GlassCard):
    """A group of related settings."""

    def __init__(self, theme, *rows):
        super().__init__(theme)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(24)
        for row in rows:
            layout.addWidget(row)
