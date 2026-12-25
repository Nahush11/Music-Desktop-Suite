"""Picture tiles, floating panels and the scrolling layout for feature pages."""

from PySide6.QtCore import QElapsedTimer, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QGridLayout,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ui.backdrop import TILE_LIGHTS, paint_lights
from ui.colours import faded, mix
from ui.controls import make_label
from ui.icons import TICK, icon_font
from ui.surfaces import WHITE, Fade, HoverFade, ShadowCanvas, draw_edge, draw_panel
from ui.theme import BASE, MUTED_TEXT, TEXT

SIDE_MARGIN = 56
LABEL_HEIGHT = 30
RADIUS = 16


class PictureTile(QAbstractButton):
    """A choice shown as a small picture. The picture moves while hovered."""

    def __init__(self, name, description, draw, still_time=0.0):
        super().__init__()
        self.draw = draw  # Called with (painter, area, seconds)
        self.still_time = still_time
        self.colours = (QColor("#8b7cf6"), QColor("#c084f0"))
        self.background = None
        self.key = None
        self.in_use = False  # Shows the "Selected" badge
        self.setText(name)
        self.setAccessibleName(name)
        self.setAccessibleDescription(description)
        self.setToolTip(description)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.hover = HoverFade(self)
        self.picked = Fade(self)
        self.toggled.connect(self.picked.go)
        self.clock = QElapsedTimer()
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self.update)

    def calm_area(self):
        """Where the live background should hold back: behind the name."""
        width = self.fontMetrics().horizontalAdvance(self.text())
        return QRect(4, self.height() - LABEL_HEIGHT + 4, width, LABEL_HEIGHT - 8)

    def set_colours(self, colours):
        if colours != self.colours:
            self.colours = colours
            self.update()

    def set_in_use(self, in_use):
        self.in_use = in_use
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.setFixedHeight(round(self.width() * 0.56) + LABEL_HEIGHT)

    def enterEvent(self, event):
        super().enterEvent(event)
        self.clock.start()
        self.timer.start()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.timer.stop()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.timer.stop()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        area = QRectF(1, 1, self.width() - 2, self.height() - LABEL_HEIGHT - 2)
        key = (area.width(), area.height(), *(c.rgb() for c in self.colours))
        if key != self.key:
            self.key = key
            self.background = paint_lights(
                area.width(), area.height(), self.devicePixelRatioF(),
                self.colours, TILE_LIGHTS,
            )
        painter.save()
        shape = QPainterPath()
        shape.addRoundedRect(area, RADIUS, RADIUS)
        painter.setClipPath(shape)
        painter.drawPixmap(area.topLeft(), self.background)
        moving = self.clock.elapsed() / 1000 if self.timer.isActive() else 0
        self.draw(painter, area, self.still_time + moving)
        painter.restore()
        if self.hover.amount:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(faded(WHITE, 0.05 * self.hover.amount))
            painter.drawRoundedRect(area, RADIUS, RADIUS)
        draw_edge(painter, area, RADIUS, 1.4 + 1.5 * self.hover.amount)
        outline = max(self.picked.amount, 0.6 if self.hasFocus() else 0)
        if outline:
            painter.setPen(QPen(faded(WHITE, outline), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(area, RADIUS, RADIUS)
        if self.in_use:
            self.draw_badge(painter, area)

        font = self.font()
        font.setPixelSize(13)
        if self.isChecked():
            font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        bright = max(self.picked.amount, self.hover.amount)
        painter.setPen(mix(QColor(MUTED_TEXT), QColor(TEXT), bright))
        painter.drawText(
            QRectF(4, area.bottom() + 5, self.width() - 8, LABEL_HEIGHT - 6),
            Qt.AlignmentFlag.AlignVCenter,
            self.text(),
        )

    def draw_badge(self, painter, area):
        badge = QRectF(area.right() - 90, area.top() + 10, 80, 24)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(WHITE)
        painter.drawRoundedRect(badge, 12, 12)
        painter.setPen(QColor(BASE))
        painter.setFont(icon_font(10))
        painter.drawText(badge.adjusted(9, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, TICK)
        font = self.font()
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.drawText(
            badge.adjusted(24, 0, 0, -1), Qt.AlignmentFlag.AlignVCenter, "Selected"
        )


class TileGrid(QWidget):
    def __init__(self, tiles, columns=3):
        super().__init__()
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setHorizontalSpacing(18)
        layout.setVerticalSpacing(12)
        for column in range(columns):
            layout.setColumnStretch(column, 1)
        for index, tile in enumerate(tiles):
            layout.addWidget(tile, index // columns, index % columns)


class FloatingPanel(QFrame):
    """A small dark glass panel that opens over the page."""

    def __init__(self, parent, width):
        super().__init__(parent)
        self.setFixedWidth(width)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(20, 18, 20, 18)
        self.body.setSpacing(12)
        self.hide()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        draw_panel(painter, self.rect(), 22)

    def mousePressEvent(self, event):
        event.accept()  # Clicks here must not close the panel


class SoftEdge(QWidget):
    """Fades the scrolling content away just below the top bar."""

    HEIGHT = 34

    def __init__(self, page):
        super().__init__(page)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, event):
        fade = QLinearGradient(0, 0, 0, self.height())
        fade.setColorAt(0, QColor(0, 0, 0, 255))
        fade.setColorAt(1, QColor(0, 0, 0, 0))
        self.window().backdrop.uncover(QPainter(self), self, fade)


class FeaturePage(QWidget):
    """A page with a tall preview at the top, and choices below it."""

    HERO_SHARE = 0.74  # Part of the visible height that the preview takes

    def __init__(self, top):
        super().__init__()
        self.hero = QWidget()
        self.content = ShadowCanvas()
        self.content.setObjectName("scrollContent")
        self.column = QVBoxLayout(self.content)
        self.column.setContentsMargins(SIDE_MARGIN, 0, SIDE_MARGIN - 10, 44)
        self.column.setSpacing(12)
        self.column.addWidget(self.hero)

        # Scrolling keeps everything reachable in a small window.
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.scroll.viewport().setAutoFillBackground(False)
        self.scroll.setWidget(self.content)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, top, 0, 0)
        layout.addWidget(self.scroll)
        self.soft_edge = SoftEdge(self)
        self.soft_edge.hide()
        # Only needed once something has scrolled up behind it.
        self.scroll.verticalScrollBar().valueChanged.connect(
            lambda value: self.soft_edge.setVisible(value > 0)
        )

    def add_section(self, title, widget):
        self.column.addSpacing(14)
        self.column.addWidget(make_label("section", title))
        self.column.addWidget(widget)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.layout().activate()
        self.soft_edge.setGeometry(
            0, self.scroll.y(), self.width() - 14, SoftEdge.HEIGHT
        )
        self.hero.setFixedHeight(round(self.scroll.height() * self.HERO_SHARE))

    def lights(self):
        raise NotImplementedError

    def palette_colours(self):
        """Two background colours, or None to use the album's."""
        return None
