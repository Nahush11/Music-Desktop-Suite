"""The main window: puts the pieces together and connects them."""

from PySide6.QtWidgets import QHBoxLayout, QMainWindow, QStackedWidget, QWidget

from media_detector import MediaDetector, MediaInfo
from ui.pages import DashboardPage, LyricsPage, SettingsPage, VisualiserPage
from ui.sidebar import Sidebar
from ui.theme import Theme


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Music Desktop Suite")
        self.resize(1000, 650)
        self.setMinimumSize(820, 610)

        self.theme = Theme(self)
        self.theme.accent_changed.connect(self.apply_theme)

        self.dashboard = DashboardPage(self.theme)
        self.visualiser_page = VisualiserPage(self.theme)

        # A stacked widget holds several pages but shows only one.
        # The order must match the menu in sidebar.py.
        self.pages = QStackedWidget()
        self.pages.addWidget(self.dashboard)
        self.pages.addWidget(self.visualiser_page)
        self.pages.addWidget(LyricsPage())
        self.pages.addWidget(SettingsPage(self.theme))

        self.sidebar = Sidebar(self.theme)
        self.sidebar.page_selected.connect(self.pages.setCurrentIndex)

        container = QWidget()
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.sidebar)
        layout.addWidget(self.pages, 1)
        self.setCentralWidget(container)
        self.apply_theme()

        # When the detector has news, Qt calls the connected method for us.
        self.detector = MediaDetector(self)
        self.detector.media_updated.connect(self.show_media)
        self.detector.detection_failed.connect(self.show_error)
        self.detector.start()

    def apply_theme(self):
        self.setStyleSheet(self.theme.stylesheet())

    def show_media(self, media: MediaInfo | None):
        """Display the latest details from the detector."""
        self.dashboard.player.show_media(media)
        self.set_playing(media is not None and media.status == "Playing")

    def show_error(self, message):
        """Tell the user that detection failed. The detector keeps retrying."""
        self.dashboard.player.show_error(message)
        self.set_playing(False)

    def set_playing(self, playing):
        self.dashboard.panel.visualiser.set_playing(playing)
        self.visualiser_page.panel.visualiser.set_playing(playing)

    def closeEvent(self, event):
        """Stop the background thread before the window closes."""
        self.detector.stop()
        super().closeEvent(event)
