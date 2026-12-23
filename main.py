"""Music Desktop Suite - the application's main window."""

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QVBoxLayout, QWidget

from media_detector import MediaDetector, MediaInfo

APP_NAME = "Music Desktop Suite"
TAGLINE = "Your music, your atmosphere."

# Qt Style Sheets work like CSS: they describe how widgets look.
STYLESHEET = """
QMainWindow {
    background-color: #12121a;
}
QLabel {
    font-family: "Segoe UI";
}
#title {
    color: #f5f5fa;
    font-size: 48px;
    font-weight: 600;
}
#subtitle {
    color: #a0a0b4;
    font-size: 18px;
}
#card {
    background-color: #1c1c28;
    border-radius: 16px;
}
#status {
    color: #8b7cf6;
    font-size: 14px;
    font-weight: 600;
}
#song {
    color: #f5f5fa;
    font-size: 24px;
    font-weight: 600;
}
#artist, #album {
    color: #a0a0b4;
    font-size: 16px;
}
"""


def make_label(name, text=""):
    """Create a centred label. The name links it to the stylesheet."""
    label = QLabel(text)
    label.setObjectName(name)
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setWordWrap(True)
    # Song details come from other apps, so never treat them as HTML.
    label.setTextFormat(Qt.TextFormat.PlainText)
    return label


class MainWindow(QMainWindow):
    """The main window of the application."""

    def __init__(self):
        super().__init__()

        self.setWindowTitle(APP_NAME)
        self.resize(1000, 650)

        title = make_label("title", APP_NAME)
        subtitle = make_label("subtitle", TAGLINE)

        # Stack everything vertically. The stretches above and below
        # share the empty space equally, which keeps the content centred.
        layout = QVBoxLayout()
        layout.setSpacing(12)
        layout.addStretch()
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(28)
        layout.addWidget(
            self.create_media_card(), alignment=Qt.AlignmentFlag.AlignHCenter
        )
        layout.addStretch()

        # A QMainWindow shows its content through one "central widget".
        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)

        # When the detector has news, Qt calls the connected method for us.
        self.detector = MediaDetector(self)
        self.detector.media_updated.connect(self.show_media)
        self.detector.detection_failed.connect(self.show_error)
        self.detector.start()

    def create_media_card(self):
        """Build the panel that shows the current song."""
        self.status_label = make_label("status")
        self.song_label = make_label("song", "Looking for music...")
        self.artist_label = make_label("artist")
        self.album_label = make_label("album")

        card = QWidget()
        card.setObjectName("card")
        card.setFixedWidth(560)
        card.setMinimumHeight(190)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(32, 24, 32, 24)
        layout.setSpacing(8)
        layout.addStretch()
        for label in (
            self.status_label,
            self.song_label,
            self.artist_label,
            self.album_label,
        ):
            layout.addWidget(label)
        layout.addStretch()
        return card

    def show_media(self, media: MediaInfo | None):
        """Display the latest details from the detector."""
        if media is None:
            self.set_card_text("", "Nothing is playing", "Play a song to see it here.")
        else:
            self.set_card_text(
                media.status,
                media.title or "Unknown title",
                media.artist or "Unknown artist",
                media.album or "Unknown album",
            )

    def show_error(self, message):
        """Tell the user that detection failed. The detector keeps retrying."""
        self.set_card_text("", "Couldn't read media information", message)

    def set_card_text(self, status, song, artist, album=""):
        self.status_label.setText(status)
        self.song_label.setText(song)
        self.artist_label.setText(artist)
        self.album_label.setText(album)

    def closeEvent(self, event):
        """Stop the background thread before the window closes."""
        self.detector.stop()
        super().closeEvent(event)

def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLESHEET)

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
