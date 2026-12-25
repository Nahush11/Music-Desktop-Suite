"""Chooses the background's style, from small live pictures of each one."""

from PySide6.QtCore import QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QButtonGroup, QGridLayout, QRadioButton, QSizePolicy, QWidget

from ui.background_shaders import STYLES
from ui.colours import faded
from ui.surfaces import WHITE

SIZE = 175
RADIUS = 16
GAP = 20
LABEL_HEIGHT = 32


class StyleThumbnail(QRadioButton):
    """One style. Being a real radio button gives it arrow keys and screen readers."""

    def __init__(self, name, background):
        super().__init__(name)
        self.background = background
        self.setAccessibleName(f"{name} background")
        self.setFixedSize(SIZE, SIZE + LABEL_HEIGHT)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def sizeHint(self):
        return QSize(SIZE, SIZE + LABEL_HEIGHT)

    def calm_area(self):
        """Where the background should hold back, so the label is easy to read."""
        return QRect(0, SIZE + 6, self.fontMetrics().horizontalAdvance(self.text()), 22)

    def hitButton(self, place):
        return self.rect().contains(place)

    def enterEvent(self, event):
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        area = QRectF(0, 0, SIZE, SIZE)
        shape = QPainterPath()
        shape.addRoundedRect(area.adjusted(0.5, 0.5, -0.5, -0.5), RADIUS, RADIUS)
        painter.fillPath(shape, QColor("#08050c"))
        if not self.background.previews.isNull():
            painter.setClipPath(shape)
            painter.drawImage(area, self.background.preview(self.text()))
            painter.setClipping(False)
        chosen, hovered = self.isChecked(), self.underMouse()
        width = 3 if chosen else 1
        colour = WHITE if chosen else faded(WHITE, 0.42 if hovered else 0.2)
        painter.setPen(QPen(colour, width))
        inset = width / 2
        painter.drawRoundedRect(
            area.adjusted(inset, inset, -inset, -inset), RADIUS - inset, RADIUS - inset
        )
        if self.hasFocus():  # A second ring inside, for people using the keyboard
            painter.setPen(QPen(QColor("#08050c"), 2))
            painter.drawRoundedRect(area.adjusted(4, 4, -4, -4), RADIUS - 4, RADIUS - 4)
            painter.setPen(QPen(WHITE, 2))
            painter.drawRoundedRect(area.adjusted(6, 6, -6, -6), RADIUS - 6, RADIUS - 6)
        font = self.font()
        font.setPixelSize(14)
        font.setWeight(QFont.Weight.Bold if chosen else QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(WHITE if chosen or hovered else QColor("#b9b9c2"))
        painter.drawText(
            QRectF(0, SIZE + 6, SIZE, LABEL_HEIGHT - 8),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.text(),
        )


class StylePicker(QWidget):
    chosen = Signal(str)

    def __init__(self, background):
        super().__init__()
        self.background = background
        self.setAccessibleName("Background style")
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.group = QButtonGroup(self)
        self.thumbnails = {}
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 4, 0, 0)
        self.grid.setHorizontalSpacing(GAP)
        self.grid.setVerticalSpacing(12)
        self.columns = 0
        for name in STYLES:
            thumbnail = StyleThumbnail(name, background)
            thumbnail.setChecked(name == background.style_name)
            thumbnail.toggled.connect(
                lambda on, name=name: self.chosen.emit(name) if on else None
            )
            self.group.addButton(thumbnail)
            self.thumbnails[name] = thumbnail
        self.arrange(3)
        self.chosen.connect(background.set_style)
        background.style_changed.connect(
            lambda name: self.thumbnails[name].setChecked(True)
        )
        background.previews_ready.connect(self.refresh)

    def refresh(self):
        for thumbnail in self.thumbnails.values():
            thumbnail.update()

    def arrange(self, columns):
        """Three in a row, or two when there is little room."""
        if columns == self.columns:
            return
        self.columns = columns
        for index, thumbnail in enumerate(self.thumbnails.values()):
            self.grid.addWidget(thumbnail, index // columns, index % columns)
        for column in range(4):  # Spare room goes to the right of the pictures
            self.grid.setColumnStretch(column, int(column == columns))
        rows = -(-len(STYLES) // columns)
        self.setFixedHeight(4 + rows * (SIZE + LABEL_HEIGHT) + (rows - 1) * 12)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange(3 if self.width() >= 3 * SIZE + 2 * GAP else 2)

    def showEvent(self, event):
        super().showEvent(event)
        self.background.show_previews(round(SIZE * min(self.devicePixelRatioF(), 2)))

    def hideEvent(self, event):
        super().hideEvent(event)
        self.background.show_previews(None)
