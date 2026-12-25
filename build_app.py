"""Turns the project into a Windows program, with an icon on the desktop.

Run it again after changing the code, with the app closed:

    .venv\\Scripts\\python.exe build_app.py
"""

import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import PyInstaller.__main__
from PySide6.QtCore import QBuffer, QIODevice, QStandardPaths, Qt
from PySide6.QtGui import QColor, QGuiApplication

from ui.icons import logo

NAME = "Music Desktop Suite"
PROJECT = Path(__file__).resolve().parent
BUILD = PROJECT / "build"
MADE = PROJECT / "dist" / NAME
HOME = Path(os.environ["LOCALAPPDATA"]) / "Programs" / NAME
ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)
VIOLET = QColor("#8b7cf6"), QColor("#c084f0")


def make_icon(path):
    """Save the logo in every size that Windows asks for, in one .ico file."""
    pictures = []
    for size in ICON_SIZES:
        picture = logo(*VIOLET, size).scaled(
            size, size, mode=Qt.TransformationMode.SmoothTransformation
        )
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        picture.save(buffer, "PNG")
        pictures.append(bytes(buffer.data()))
    # An .ico file is a short list of the pictures, then the pictures.
    header = struct.pack("<HHH", 0, 1, len(pictures))
    place = len(header) + 16 * len(pictures)
    for size, data in zip(ICON_SIZES, pictures):
        side = size % 256  # In this list, 0 means 256
        header += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(data), place)
        place += len(data)
    path.write_bytes(header + b"".join(pictures))


def build(icon):
    PyInstaller.__main__.run([
        str(PROJECT / "main.py"),
        "--name", NAME,
        "--icon", str(icon),
        "--windowed",  # No black text window behind the app
        "--noconfirm",
        "--clean",
        "--log-level", "WARN",
        # These parts load each other by name, so PyInstaller can't spot them.
        "--collect-all", "winrt",
        "--paths", str(PROJECT),
        "--distpath", str(MADE.parent),
        "--workpath", str(BUILD),
        "--specpath", str(BUILD),
    ])


def install():
    """Swap in the new copy. The old one stays if anything goes wrong."""
    new, old = HOME.with_name(NAME + ".new"), HOME.with_name(NAME + ".old")
    for leftover in (new, old):
        if leftover.exists():
            shutil.rmtree(leftover)
    shutil.copytree(MADE, new)
    if HOME.exists():
        try:
            HOME.rename(old)
        except PermissionError:
            shutil.rmtree(new)
            sys.exit(f"{NAME} is open. Close it, then run this again.")
    new.rename(HOME)
    shutil.rmtree(old, ignore_errors=True)


def add_shortcut(folder):
    """Ask Windows to make a shortcut. The names travel as environment values."""
    program = HOME / f"{NAME}.exe"
    script = (
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:LINK);"
        "$s.TargetPath = $env:PROGRAM; $s.WorkingDirectory = $env:FOLDER;"
        "$s.Description = 'Now playing, lyrics and lighting'; $s.Save()"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", "$ErrorActionPreference='Stop';" + script],
        env={
            **os.environ,
            "LINK": str(Path(folder) / f"{NAME}.lnk"),
            "PROGRAM": str(program),
            "FOLDER": str(HOME),
        },
        check=True,
    )


def main():
    app = QGuiApplication(sys.argv)  # Needed for drawing the icon
    BUILD.mkdir(exist_ok=True)
    icon = BUILD / "app.ico"
    make_icon(icon)
    print("Building. This takes a minute or two...")
    build(icon)
    install()
    places = QStandardPaths.StandardLocation
    for place in (places.DesktopLocation, places.ApplicationsLocation):
        add_shortcut(QStandardPaths.writableLocation(place))
    print(f"Done. {NAME} is on your desktop and in the Start menu.")
    del app


if __name__ == "__main__":
    main()
