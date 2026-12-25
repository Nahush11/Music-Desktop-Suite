# Design specification

Studied on 23 December 2026 from public material only: both websites (every
section, hover states), both hero videos frame by frame, the Lumn 1.3 update
page, three Verci guides, and the Windows screenshots on the Microsoft Store.
Everything in Music Desktop Suite is our own code, wording and artwork.

"Measured" means read from pixels or the page's visible styles. "Seen" means
judged by eye. Values are in normal (unscaled) pixels unless noted.

## Lumn

| Topic | Finding | How |
|---|---|---|
| Edge light | A solid bright line hugging the screen edge, its inner side rippling in slow, long waves | Seen |
| Thickness | About 2.5 to 11 px along the line, with the slider at the middle | Measured |
| Glow | Half as bright 11 px from the edge, a tenth by about 35 px, gone by about 110 px (glow slider at maximum) | Measured |
| Lit part | About 55% of the border is lit with two colours; the rest is nearly black | Measured |
| Movement | Anti-clockwise. In Music Sync the speed follows the music, from about 0.15 to 0.42 laps a second. Idle takes about 30 s a lap | Measured |
| Corners | The inner side of the line curves through the corners | Seen |
| Colours | Two from the album cover ("Primary 60%", "Secondary 40%"), or your own pair. Purple blends smoothly into blue or pink | Seen |
| Modes | Music Sync and Idle shown in the video | Seen |
| Controls | Gradient (1 or 2 colours), animation, thickness, glow, album override, two colour wheels with brightness, display picker | Seen |
| Player | Small view: artwork in a thick glass frame, centred title, round glass buttons. Expanded view: the cover fills the window | Seen |
| Expanded cover | The square cover is mirrored outwards at both sides, blurred towards the edges, and darkened at the bottom behind the controls | Seen |
| Cover styles | Original, Microdots, Codestyle, Headliner, Stitch | Seen |
| Settings 1.3 | A sidebar of pages, with small picture tiles for choices | Described only |

## Verci

| Topic | Finding | How |
|---|---|---|
| Overlay | Words float over the desktop in a layer that never takes a click | Described, seen |
| Word arrival | Starts below the line, small and blurred; sharp within about 0.15 s; overshoots slightly up and larger; settles by about 0.4 s | Measured |
| Bubbles | Full width is reserved at once. A bubble arrives tilted about 6 degrees, small and blurred, with a thin outline rippling outwards. Older ones slide up and fade out at the top. Dark grey on the left, blue on the right | Measured |
| Stacked words | Slight tilts, mixed sizes; the current word sits on a light plate with dark text; sung words are about 70% white | Seen |
| Wall | Capital letters, justified; thin before being sung and heavy after, letter by letter | Seen |
| Constellation | A star for each word, joined by thin lines | Seen |
| Window | A large live preview over a colour gradient, serif style name, one-line description, Select and Pin, arrows, page dots, then picture tiles | Seen |
| Controls | Size, Font, Screen, Aesthetics; each opens a small dark glass panel | Seen |
| Colours | Match the album cover, or choose lyric text, highlight and secondary text | Seen |
| Styles | 16 on Windows, in four groups | Described |

## Shared by both

| Topic | Finding | How |
|---|---|---|
| Background | Black, with two or three wide radial colour lights off-centre, fading to pure black at the bottom | Measured |
| Example tones | Blue preview: `#155076` at its brightest, `#b07657` warm corner, black at the bottom. Lumn tour: `#651c34`, `#403044`, `#371a11` | Measured |
| Grain | Clearly visible; strongest where the light is brightest, absent on black | Measured |
| Glass | White at 8%, with an 18% white hairline inside the edge | Measured |
| Hover | White rises from 8% to 14-16% in 0.20-0.25 s; some buttons rise 1 px | Measured |
| Main button | White with near-black text | Measured |
| Text | White headings, `#a1a1aa` for body text, weights 400/600/700 | Measured |
| Titles | Websites use a heavy sans-serif. The Windows apps use a serif at regular weight | Seen |
| Radii | Buttons fully round; panels about 20-24; tiles about 14-16 | Seen |
| Selected tile | White 2 px outline; Verci adds a white "Selected" pill | Seen |

## What we could not see

- Lumn's redesigned Windows settings (described in words, not pictured).
- Most Verci styles in motion. Only the bubbles appear in a video, so the
  movement of our other styles is our own design.
- Anything needing a purchase or an installed copy. Neither app was installed.

## Feature plan

| Feature | Lumn | Verci | Us |
|---|---|---|---|
| Rippling edge light from album colours | Yes | | Now |
| One or two colours, colour wheels | Yes | | Now |
| Glass player with playback buttons | Yes | | Now |
| Expanding cover with drawn styles | Yes | | Now |
| Live style preview and picture tiles | Yes | Yes | Now |
| Lyric styles: size, font, colours | | Yes | Done |
| Click-through words over the desktop | | Yes | Now, as a preview |
| Light that hears the music | Yes | | Later: audio engine |
| Real lyrics for the current song | | Yes | Done, using LRCLIB |
| Choosing displays, tray menu, saved settings | Yes | Yes | Later |
| Visualiser (the live background), Bluetooth LED strip | | | Ours, kept |

## Our identity

One window, one light source. The colours of the current cover (or lyric style)
light every page from behind. Navigation floats at the top as a glass pill.
Every feature page has the same shape: a live preview, a serif name, one main
button, then picture tiles.

## Lighting system

`light_engine.py` holds the colours, brightness, movement and clock. The screen
edges (`ui/edge_lighting.py`) and the strip (`devices/led_strip.py`) only show it.

What the BJ_LED strip can do, checked on the real one on 24 December 2026:

| Ability | Supported | How we use it |
|---|---|---|
| On and off | Yes | "On" must be `69 96 06 01 01 ff ff ff 7f`. The shorter "on" command was ignored after an "off" |
| One colour for the whole strip | Yes | `69 96 05 02 RR GG BB XX`, where XX is the strongest of the three |
| Brightness | No command | Sent as a darker colour |
| Fades | Not for our own colours | We send about 10 small colour steps a second |
| Built-in effects | 22 documented. 4 tried (00, 08, 0B at two speeds, 14), all working | Not used: fixed colours, and they can't follow our clock |
| Single LEDs or sections | No known command. In the 4 effects tried, the whole strip was always one colour | The strip shows one colour at a time |
| A chase (a few LEDs lit, moving along) | No, for the same reason | Travel lights the whole strip as a wave leaves the screen. The user tried it and it did not feel like a chase |
| `03 04`, `06 05`, `06 07` | Seen in recordings of the phone app. Probably microphone and timer features | Never sent |
| Reporting its state | No | Only a person can check what it really shows |

## Live background

`ui/live_background.py` runs the graphics card, `ui/background_shaders.py` holds the
GLSL programs, and `ui/style_picker.py` is the chooser on the Visualiser page. It uses
OpenGL 3.3, the desktop counterpart of WebGL2, because this is not a web app.

- Order of drawing: mouse liquid (256 wide), gradient, then the chosen style.
- All the tuning numbers are in `BackgroundConfig`.
- The light holds back behind text, cards and buttons. A widget that paints its own
  text should have a `calm_area()` method, which says where that text is.
- To hide what lies behind a widget, call `backdrop.uncover()`. Never copy the
  background, because it is always moving.
- Without OpenGL 3.3, the older still background is used and the chooser is hidden.

## Desktop program

`build_app.py` packs the app with PyInstaller, copies it to
`%LOCALAPPDATA%\Programs\Music Desktop Suite` and adds the shortcuts. The installed
copy doesn't follow code changes, so run it again after each change. Only one copy
can be open: opening it again brings the first one forward (`main.py`).

## Covers and the lock screen

- Windows only gives 300 pixel covers from Spotify and 150 from Chrome. `cover_finder.py`
  finds a 1000 pixel one from Apple's music search or Deezer, and only trusts it if the
  title, artist and (for square covers) the picture match. Wide video pictures are shown
  whole, on a blurred copy of themselves.
- Apps can't draw on the Windows lock screen, so `lock_screen.py` sets a still picture in
  each song's colours. It is off by default. The usual picture, and Spotlight, come back
  on closing.
- `ui/song_screen.py` is the live version (Ctrl+Alt+J): poster, lyrics and the usual edge
  light, over `ui/song_glow.py`. Left and right change the lyric style.
  It does not lock the PC by itself. The first touch calls Windows' own lock.
- `ui/window_frame.py`: use its `FullScreen`, never Qt's. Qt's lets OpenGL pictures freeze.
- `song_palette` gives four natural colours from the cover, for gradients and the live
  background. `album_colours` gives two neon ones, for the edge light and LED strip.
