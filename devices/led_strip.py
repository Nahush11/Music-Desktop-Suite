"""Controls a BJ_LED Bluetooth light strip (used with the BojiaLed app).

The commands are publicly documented by the open-source project
https://github.com/8none1/bj_led

What this controller can do, checked on a real strip:
  * switch on and off
  * show one colour on the whole strip
  * play 22 built-in effects, whose colours can't be changed

It has no brightness command, so a dimmer light is simply a darker colour. It
can't light single LEDs or sections, so nothing can travel along the strip. It
also never reports back what it is showing.
"""

import asyncio
import threading
import time

from bleak import BleakClient, BleakScanner
from PySide6.QtCore import QObject, QThread, QTimer, Signal

NAME_PREFIX = "BJ_LED"  # Never connect to any other kind of device
COMMANDS = "0000ee01-0000-1000-8000-00805f9b34fb"  # Where commands are sent
SCAN_SECONDS = 12
CHOOSE_SECONDS = 1.5  # After finding one strip, wait this long for a closer one
CONNECT_SECONDS = 15
SEND_INTERVAL = 0.07  # Never send faster than this, or cheap strips fall behind
REPEAT_SECONDS = 20  # Repeating the colour stops the connection going to sleep
ON_REPEATS = 3  # The strip never confirms a command, so "on" is sent a few times
ON_PAUSE = 0.15  # Seconds before each of them
RETRY_SECONDS = (1, 2, 4, 8, 15, 30)  # Longer waits after each failed attempt

# "69 96 02 01 01" is often listed as "on" too, but a real strip ignored it after
# being switched off. This longer one, as sent by the phone app, does work.
POWER_ON = bytes.fromhex("69 96 06 01 01 ff ff ff 7f")
POWER_OFF = bytes.fromhex("69 96 02 01 00")

# LEDs look much brighter than a screen at the same number, which makes colours
# pale. This correction makes both look alike. (Checked by eye on a real strip.)
GAMMA = 2.2
# Dimming needs a gentler correction, or a dim strip would look switched off.
DIMMING = 1.3
FAINTEST = 14  # The strongest colour is never sent lower than this, unless off


def colour_command(red, green, blue):
    # The phone app always ends with the strongest of the three.
    strongest = max(red, green, blue)
    return bytes.fromhex("69 96 05 02") + bytes((red, green, blue, strongest))


def led_numbers(colour, level):
    """Turn a colour (three parts from 0 to 1) and a brightness into LED values."""
    parts = [part**GAMMA for part in colour]
    strongest = max(parts)
    if level < 0.01 or strongest < 0.001:
        return 0, 0, 0
    scale = 255 * level**DIMMING
    scale = max(scale, FAINTEST / strongest)
    return tuple(min(255, round(part * scale)) for part in parts)


class StripError(Exception):
    """A problem that can be explained to the user."""


class LedStrip(QThread):
    """Talks to the strip in the background, so the window never freezes."""

    # Sends "searching", "connected", "reconnecting", "off" or "error", and a message
    state_changed = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._lock = threading.Lock()
        self._loop = self._task = self._news = None
        self._stopping = False
        self._colour = (0, 0, 0)
        self.commands_sent = 0

    # ----- Called by the window -----

    def connect_strip(self):
        if not self.isRunning():
            self._stopping = False
            self.start()

    def disconnect_strip(self):
        """Switch the strip off and let go of it. This returns immediately."""
        with self._lock:
            self._stopping = True
            if self._task is not None:
                self._loop.call_soon_threadsafe(self._task.cancel)

    def close(self):
        self.disconnect_strip()
        self.wait(5000)

    def set_colour(self, red, green, blue):
        """Choose the colour. Only the newest one is sent, so nothing queues up."""
        if (red, green, blue) == self._colour:
            return
        self._colour = (red, green, blue)
        with self._lock:
            if self._news is not None:
                self._loop.call_soon_threadsafe(self._news.set)

    # ----- Background work -----

    def run(self):
        try:
            asyncio.run(self._start())
        except asyncio.CancelledError:
            pass
        except StripError as error:
            self.state_changed.emit("error", str(error))
            return
        except Exception as error:
            message = str(error) or type(error).__name__
            self.state_changed.emit("error", f"Bluetooth problem: {message}")
            return
        self.state_changed.emit("off", "")

    async def _start(self):
        with self._lock:
            if self._stopping:
                return
            self._loop = asyncio.get_running_loop()
            self._task = asyncio.current_task()
            self._news = asyncio.Event()  # Set when there is a new colour
        try:
            await self._stay_connected()
        finally:
            with self._lock:
                self._loop = self._task = self._news = None

    async def _stay_connected(self):
        """Connect, and keep reconnecting until someone switches the strip off."""
        address, failures = None, 0  # The address is known after the first success
        while True:
            try:
                if address is None:
                    self.state_changed.emit("searching", "Connecting to your strip. This can take up to 10 seconds...")
                device = await self._find(address)
                async with BleakClient(
                    device,
                    timeout=CONNECT_SECONDS,
                    # Wake up at once if the connection is lost.
                    disconnected_callback=lambda client: self._news.set(),
                ) as client:
                    if client.services.get_characteristic(COMMANDS) is None:
                        address = None
                        raise StripError("This strip uses commands the app doesn't know.")
                    for _ in range(ON_REPEATS):
                        await asyncio.sleep(ON_PAUSE)
                        await self._send(client, POWER_ON)
                    address, failures = device.address, 0
                    self.state_changed.emit("connected", "Connected")
                    await self._send_colours(client)
            except Exception:
                # Give up only if this strip has never worked. Afterwards the
                # cause is usually distance or power, so keep trying.
                if address is None:
                    raise
            pause = RETRY_SECONDS[min(failures, len(RETRY_SECONDS) - 1)]
            failures += 1
            self.state_changed.emit(
                "reconnecting", "Lost the strip. Reconnecting automatically..."
            )
            await asyncio.sleep(pause)

    async def _find(self, address):
        """Find the closest strip, or the same one again if we know its address."""
        strips, seen = {}, asyncio.Event()

        def found(device, advert):
            name = advert.local_name or device.name or ""
            if name.upper().startswith(NAME_PREFIX) and address in (
                None, device.address,
            ):
                strips[device.address] = (advert.rssi, device)
                seen.set()

        async with BleakScanner(found):
            try:
                await asyncio.wait_for(seen.wait(), SCAN_SECONDS)
            except TimeoutError:
                raise StripError(
                    "No BJ_LED strip found. Check that it has power, close the "
                    "BojiaLed app on your phone, then try again."
                ) from None
            if address is None:
                await asyncio.sleep(CHOOSE_SECONDS)
        # The strongest signal is the closest strip.
        return max(strips.values(), key=lambda strip: strip[0])[1]

    async def _send(self, client, command):
        await asyncio.wait_for(
            client.write_gatt_char(COMMANDS, command, response=False), 5
        )
        self.commands_sent += 1

    async def _send_colours(self, client):
        try:
            sent, sent_at = None, 0.0
            while client.is_connected:
                self._news.clear()
                colour = self._colour
                if colour != sent or time.monotonic() - sent_at > REPEAT_SECONDS:
                    await self._send(client, colour_command(*colour))
                    sent, sent_at = colour, time.monotonic()
                await asyncio.sleep(SEND_INTERVAL)
                try:  # Sleep until there is news, or it is time to repeat
                    await asyncio.wait_for(self._news.wait(), REPEAT_SECONDS)
                except TimeoutError:
                    pass
        except asyncio.CancelledError:
            if client.is_connected:  # Asked to stop, so leave the strip dark
                await self._send(client, POWER_OFF)
                await asyncio.sleep(0.15)  # Let the command leave first
            raise


class StripLight(QObject):
    """Shows the shared light on the strip."""

    UPDATE_MS = 80  # About 12 colours a second

    def __init__(self, engine, strip, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.strip = strip
        self.wanted = False
        self.state = "off"
        self.colour = [0.0, 0.0, 0.0]  # These ease towards the engine's light
        self.level = 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(self.UPDATE_MS)
        self.timer.timeout.connect(self.update)
        strip.state_changed.connect(self.state_updated)
        strip.finished.connect(self.strip_finished)

    def set_enabled(self, enabled):
        self.wanted = enabled
        if enabled:
            self.strip.connect_strip()
        else:
            self.strip.disconnect_strip()

    def strip_finished(self):
        """The strip has let go. Start again if it was switched on meanwhile."""
        if self.wanted:
            self.strip.connect_strip()

    def state_updated(self, state, message):
        self.state = state
        if state == "connected":
            self.level = 0.0  # Fade in from dark
            self.timer.start()
        else:
            self.timer.stop()
        if state == "error":
            self.wanted = False

    def update(self):
        self.engine.tick()
        colour, level = self.engine.strip_light()
        # A little easing hides sudden steps, such as dragging a slider.
        self.colour = [
            now + (part - now) * 0.45
            for now, part in zip(self.colour, colour.getRgbF()[:3])
        ]
        self.level += (level - self.level) * 0.45
        self.strip.set_colour(*led_numbers(self.colour, self.level))
