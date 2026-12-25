"""Holds the pages, and fades smoothly from one to the next."""

from PySide6.QtCore import QPoint, QPointF, Qt, QVariantAnimation
from PySide6.QtGui import QPainter, QPixmap, QRegion
from PySide6.QtWidgets import QStackedWidget, QWidget

FADE_MS = 300
RISE = 14  # The new page floats up by this many pixels


def take_picture(page):
    """A picture of a page with a see-through background."""
    page.ensurePolished()
    if page.layout():
        page.layout().activate()  # Make sure everything is in place first
    ratio = page.devicePixelRatioF()
    picture = QPixmap(page.size() * ratio)
    picture.setDevicePixelRatio(ratio)
    picture.fill(Qt.GlobalColor.transparent)
    page.render(picture, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
    return picture


class PageStack(QStackedWidget):
    def __init__(self, backdrop):
        super().__init__()
        self.curtain = Curtain(self, backdrop)

    def fade_to(self, index):
        if index == self.currentIndex():
            return
        if not self.isVisible():
            self.setCurrentIndex(index)
            return
        before = take_picture(self.currentWidget())
        self.setCurrentIndex(index)
        self.curtain.play(before, take_picture(self.currentWidget()))


class Curtain(QWidget):
    """Covers the pages for a moment, showing pictures of the old and new one."""

    def __init__(self, stack, backdrop):
        super().__init__(stack)
        self.backdrop = backdrop
        self.before = self.after = QPixmap()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()
        self.fade = QVariantAnimation(self)
        self.fade.setDuration(FADE_MS)
        self.fade.setStartValue(0.0)
        self.fade.setEndValue(1.0)
        self.fade.valueChanged.connect(self.update)
        self.fade.finished.connect(self.finish)

    def play(self, before, after):
        self.fade.stop()
        self.before, self.after = before, after
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.fade.start()

    def finish(self):
        self.hide()
        self.before = self.after = QPixmap()  # Free the memory

    def paintEvent(self, event):
        amount = self.fade.currentValue() or 0.0
        painter = QPainter(self)
        # First wipe away the real page, so that only the background is left.
        self.backdrop.uncover(painter, self)
        # The old page is almost gone before the new one starts to appear.
        painter.setOpacity(max(0.0, 1 - amount * 3))
        painter.drawPixmap(0, 0, self.before)
        arrived = max(0.0, (amount - 0.25) / 0.75)
        painter.setOpacity(arrived)
        painter.drawPixmap(QPointF(0, RISE * (1 - arrived) ** 3), self.after)
