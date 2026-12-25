"""Music Desktop Suite - run this file to start the application."""

import ctypes
import sys

from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from ui.main_window import MainWindow

DOORBELL = "MusicDesktopSuite.OneCopy"  # How a second copy reaches the first
ANY_PROGRAM = -1


def already_running():
    """If the app is already open, ask it to come to the front."""
    socket = QLocalSocket()
    socket.connectToServer(DOORBELL)
    if not socket.waitForConnected(500):
        return False
    # Windows only lets the first copy come forward if this one agrees.
    ctypes.windll.user32.AllowSetForegroundWindow(ANY_PROGRAM)
    socket.write(b"show")
    socket.waitForBytesWritten(500)
    socket.waitForDisconnected(1000)
    return True


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Music Desktop Suite")
    # Two copies would fight over the shortcuts and the LED strip.
    if already_running():
        return

    window = MainWindow()

    def answer():
        visitor = doorbell.nextPendingConnection()

        def come_forward():
            window.come_forward()
            visitor.disconnectFromServer()

        visitor.disconnected.connect(visitor.deleteLater)
        visitor.readyRead.connect(come_forward)
        if visitor.bytesAvailable():
            come_forward()

    doorbell = QLocalServer()
    doorbell.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    doorbell.newConnection.connect(answer)
    doorbell.listen(DOORBELL)

    window.show()
    result = app.exec()
    doorbell.close()
    sys.exit(result)


if __name__ == "__main__":
    main()
