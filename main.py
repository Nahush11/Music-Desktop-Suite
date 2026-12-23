"""Music Desktop Suite - the application's main window."""

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QVBoxLayout, QWidget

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
"""


class MainWindow(QMainWindow):
    """The main window of the application."""

    def __init__(self):
        super().__init__()

        self.setWindowTitle(APP_NAME)
        self.resize(1000, 650)

        title = QLabel(APP_NAME)
        title.setObjectName("title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        subtitle = QLabel(TAGLINE)
        subtitle.setObjectName("subtitle")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Stack the labels vertically. The stretches above and below them
        # share the empty space equally, which keeps the text centred.
        layout = QVBoxLayout()
        layout.setSpacing(12)
        layout.addStretch()
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addStretch()

        # A QMainWindow shows its content through one "central widget".
        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLESHEET)

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
