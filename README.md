# Music Desktop Suite

A little Windows app that makes my desktop glow along with whatever song is playing.

![The app showing the current song](docs/screenshots/home.jpg)

## Why does this exist?

Honestly, no big reason. It's a hobby project, fully vibe coded with Claude, and it has nothing to do with robotics.

I live with German weather. It's grey, it's dark at 4 pm, and the winter depression is real. So I ended up making lights and colours for my screen. That's it, nothing much. ☔

## What it does

- Shows the current song with a proper sharp cover
- Puts a glowing light around the edges of the screen, in the colours of the cover
- Shows lyrics word by word, in a few different styles
- Has a full-screen lyrics view that locks the PC when you touch something
- Has a live background that moves with your mouse
- Also controls my cheap Bluetooth LED strip, so the room joins in

![Live lyrics screen](docs/screenshots/live.jpg)

![Same screen, lyrics as chat messages](docs/screenshots/live2.jpg)

*(The song in the screenshots is made up. So is the cover.)*

## Try it

You need Windows 11 and Python 3.13.

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Then play something in Spotify, a browser, or any app that shows up in Windows' media controls.

| Shortcut | What it does |
| --- | --- |
| Ctrl + Alt + L | Edge light on or off |
| Ctrl + Alt + K | Lyrics on the desktop |
| Ctrl + Alt + J | Full-screen lyrics (this one locks your PC when you touch it) |

## Good to know

- Only tested on my own laptop. If it works on yours, nice.
- The LED part only works with strips named `BJ_LED...`.
- Lyrics come from [LRCLIB](https://lrclib.net), and sharper covers from Apple and Deezer. Some songs won't have either.
- The looks were inspired by Lumn and Verci. This is my own version and isn't connected to them.

Made with Python, PySide6, music and not enough sunlight.
