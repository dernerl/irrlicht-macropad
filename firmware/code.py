# irrlicht-macropad — main firmware (breadboard prototype)
#
# Boot sequence: 5 s boot screen (the project's own pixel wisp, blinking and
# floating), then an automatic switch to the usage screen (5h/7d bars +
# session summary). The usage screen starts without values and is updated
# live as soon as the Mac host daemon (../mac-host-daemon/irrlicht_daemon.py)
# sends JSON lines over the usb_cdc data port — see boot.py for the second
# serial port and ../mac-host-daemon/README.md for the daemon.
#
# Data format, one JSON object + "\n" per line:
#   {"windows": [{"label": "5h", "pct": 11, "reset": "13:50"},
#                {"label": "7d", "pct": 5,  "reset": "Th 19:00"}],
#    "sessions": {"working": 3, "ready": 2, "waiting": 0,
#                 "error": 0, "unknown": 0}, "attention": null}
#
# attention != null takes priority over both screens (state=waiting in Irrlicht).
# display_protocol.py and boot_screen.py must sit next to code.py on CIRCUITPY.
# On-device language: MACROPAD_LANG = "de" in CIRCUITPY/settings.toml, default English.
#
# Required libraries in CIRCUITPY/lib/ (from the Adafruit CircuitPython bundle):
#   - adafruit_displayio_sh1106
#   - adafruit_display_text

import json
import time

import board
import busio
import digitalio
import displayio
import i2cdisplaybus
import rotaryio
import terminalio
import usb_cdc
from adafruit_display_text import label
from adafruit_displayio_sh1106 import SH1106

import boot_screen
from display_protocol import SerialParser, attention_lines, reset_text, sessions_text, text

WIDTH = 128
HEIGHT = 64
I2C_ADDRESS = 0x3C  # confirmed by I2C scan on this hardware

MASCOT_DURATION = 5  # seconds the boot screen stays up

# --- Display bring-up ---
displayio.release_displays()

# Not board.I2C(): that is GPIO12/13 and only on the STEMMA QT connector.
# The OLED hangs off A0/A1 (I2C1). Argument order: (scl, sda).
i2c = busio.I2C(board.A1, board.A0)
display_bus = i2cdisplaybus.I2CDisplayBus(i2c, device_address=I2C_ADDRESS)
# colstart=2: the SH1106 has 132 columns internally, 128 visible. Without the
# offset a garbage stripe appears at the edge (confirmed on hardware).
display = SH1106(display_bus, width=WIDTH, height=HEIGHT, colstart=2)

PALETTE = displayio.Palette(2)
PALETTE[0] = 0x000000
PALETTE[1] = 0xFFFFFF

# --- Buttons/encoder ---
BUTTON_PINS = {
    1: board.D2,
    2: board.D3,
    3: board.D4,
    4: board.D5,
    5: board.D6,
    6: board.D7,
}

buttons = {}
for name, pin in BUTTON_PINS.items():
    io = digitalio.DigitalInOut(pin)
    io.direction = digitalio.Direction.INPUT
    io.pull = digitalio.Pull.UP
    buttons[name] = io

# Encoder moved up by one so button 6 sits on D7 next to the others.
# rotaryio on the RP2040 needs two GPIOs with consecutive numbers:
# D8/D9 = GPIO8/9. The push switch can go anywhere, D10 = back row.
encoder = rotaryio.IncrementalEncoder(board.D8, board.D9)
encoder_sw = digitalio.DigitalInOut(board.D10)
encoder_sw.direction = digitalio.Direction.INPUT
encoder_sw.pull = digitalio.Pull.UP

last_position = encoder.position
last_sw_state = True
last_button_state = {name: True for name in buttons}


def poll_controls():
    """Read buttons/encoder, log changes to the console and return the buttons
    pressed and released since the last call, plus the encoder detents since
    the last call (clockwise = positive). The encoder push counts as button 7.
    """
    global last_position, last_sw_state

    pressed = []
    released = []

    position = encoder.position
    steps = position - last_position
    if steps:
        print("Encoder:", position)
        last_position = position

    sw_state = encoder_sw.value
    if sw_state != last_sw_state:
        if not sw_state:
            print("Encoder push pressed")
            pressed.append(7)
        last_sw_state = sw_state

    for name, io in buttons.items():
        state = io.value
        if state != last_button_state[name]:
            if not state:
                print("Button {} pressed".format(name))
                pressed.append(name)
            else:
                released.append(name)
            last_button_state[name] = state

    return pressed, released, steps


# --- Boot screen: own pixel wisp (boot_screen.py) beside the project name ---


def build_mascot_group():
    """Two-frame sprite sheet (eyes open / closed) plus the title."""
    sheet = displayio.Bitmap(boot_screen.SIZE * 2, boot_screen.SIZE, 2)
    boot_screen.render_wisp(sheet, 0, eyes_open=True)
    boot_screen.render_wisp(sheet, boot_screen.SIZE, eyes_open=False)

    wisp_grid = displayio.TileGrid(
        sheet,
        pixel_shader=PALETTE,
        width=1,
        height=1,
        tile_width=boot_screen.SIZE,
        tile_height=boot_screen.SIZE,
        x=boot_screen.X,
        y=boot_screen.Y,
    )
    wisp_grid[0] = 0

    group = displayio.Group()
    group.append(wisp_grid)
    for title, y in boot_screen.TITLE_LINES:
        group.append(top_label(title, boot_screen.TITLE_X, y))
    return group, wisp_grid


# --- Usage screen ---

BAR_X = 26
# Was 86: near 100% the bar reached x=112 and ran into the percentage (text
# starts at x=104, see the top_label calls below). 72 leaves 6 px of air,
# also for "100%".
BAR_WIDTH = 72
BAR_HEIGHT = 5
# Five text rows of 12 px height + 1 px gap each: 0, 13, 26, 39, 52.
ROW_Y = (0, 26)
RESET_OFFSET = 13
SESSIONS_Y = 52

# Only used to build the label/bar objects at boot; immediately overwritten
# by set_disconnected_state() (see below). Deliberately holds no plausible
# percentages: made-up numbers that look real were exactly the problem once
# (seen on the display, never sent by the daemon, which was not running).
INITIAL_PAYLOAD = {
    "windows": [
        {"label": "5h", "pct": 0, "reset": "--"},
        {"label": "7d", "pct": 0, "reset": "--"},
    ],
    # No counts before the first snapshot; the display stays 'disconnected'.
}

# How long without a new serial line before the screen falls back to
# "disconnected". The daemon polls every 3 s (POLL_INTERVAL_S in
# irrlicht_daemon.py); four times that absorbs normal jitter/latency without
# showing stale values for long after a real connection loss.
SERIAL_TIMEOUT_S = 12


def top_label(text, x, y):
    """Label with a guaranteed top-left anchor at (x, y).

    Without anchor_point/anchored_position, label.Label does not document
    whether x/y means top, baseline or center of the text box. Reproduced on
    hardware: with plain x=/y= the first row was cut off at the top.
    anchor_point=(0, 0) is unambiguous per the Adafruit API: the top-left of
    the text box sits exactly on anchored_position.
    """
    lbl = label.Label(terminalio.FONT, text=text, anchor_point=(0.0, 0.0))
    lbl.anchored_position = (x, y)
    return lbl


def make_bar_fill(width, height, pct):
    fill_width = max(1, round(width * (pct or 0) / 100))
    fill = displayio.Bitmap(fill_width, height, 2)
    fill.fill(1)
    return displayio.TileGrid(fill, pixel_shader=PALETTE)


def make_bar(width, height, pct, track_height=1):
    """Bar as two stacked bitmaps: a thin line across the full width (track,
    index 0) + a solid bar up to the fill level (fill, index 1). The index is
    fixed: set_bar_pct() replaces index 1."""
    group = displayio.Group()

    track = displayio.Bitmap(width, track_height, 2)
    track.fill(1)
    track_y = (height - track_height) // 2
    group.append(displayio.TileGrid(track, pixel_shader=PALETTE, y=track_y))
    group.append(make_bar_fill(width, height, pct))

    return group


def set_bar_pct(bar_group, width, height, pct):
    """Update the fill level. Bitmap sizes are fixed in displayio, so the fill
    TileGrid is replaced instead of resized in place."""
    bar_group[1] = make_bar_fill(width, height, pct)


def pct_text(pct):
    return "--" if pct is None else "{}%".format(pct)


def build_usage_group(payload):
    group = displayio.Group()
    rows = []

    for row_y, entry in zip(ROW_Y, payload["windows"]):
        group.append(top_label(entry["label"], 4, row_y))
        pct_label = top_label(pct_text(entry["pct"]), 104, row_y)
        group.append(pct_label)

        bar = make_bar(BAR_WIDTH, BAR_HEIGHT, entry["pct"])
        bar.x = BAR_X
        bar.y = row_y + 6
        group.append(bar)

        reset_label = top_label(reset_text(entry["reset"]), 4, row_y + RESET_OFFSET)
        group.append(reset_label)

        rows.append({"pct_label": pct_label, "reset_label": reset_label, "bar": bar})

    sessions_label = top_label(sessions_text(payload.get("sessions")), 4, SESSIONS_Y)
    group.append(sessions_label)

    return group, rows, sessions_label


def apply_usage_payload(payload, usage_rows, sessions_label):
    for row, entry in zip(usage_rows, payload["windows"]):
        row["pct_label"].text = pct_text(entry["pct"])
        row["reset_label"].text = reset_text(entry["reset"])
        set_bar_pct(row["bar"], BAR_WIDTH, BAR_HEIGHT, entry["pct"])
    sessions_label.text = sessions_text(payload.get("sessions"))


def set_disconnected_state(usage_rows, sessions_label):
    """Rather than the last known (possibly long stale) values, show clearly
    that nothing fresh is arriving -- see SERIAL_TIMEOUT_S."""
    for row in usage_rows:
        row["pct_label"].text = "--"
        row["reset_label"].text = "--"
        set_bar_pct(row["bar"], BAR_WIDTH, BAR_HEIGHT, 0)
    sessions_label.text = text("disconnected")


# --- Priority question screen (20 characters per line, no blinking) ---
def build_attention_group():
    group = displayio.Group()
    banner = displayio.Bitmap(WIDTH, 12, 2)
    banner.fill(1)
    group.append(displayio.TileGrid(banner, pixel_shader=PALETTE))
    title = top_label(text("attention_title"), 4, 0)
    title.color = 0x000000
    group.append(title)
    # terminalio label: 20 characters = 120 px, 12 px high (measured on the board).
    fields = [top_label("", 1, y) for y in (13, 26, 39, 52)]
    for field in fields:
        group.append(field)
    return group, fields


def apply_attention(attention, fields):
    for field, value in zip(fields, attention_lines(attention)):
        field.text = value


# --- Serial: live values from the Mac host daemon (see boot.py) ---
serial_data = usb_cdc.data
if serial_data is not None:
    serial_data.timeout = 0  # non-blocking
    serial_data.write_timeout = 0.1  # never stall the main loop

serial_parser = SerialParser()


def poll_serial():
    """Only validated snapshots; bounded memory even with broken lines."""
    if serial_data is None or not serial_data.in_waiting:
        return None
    return serial_parser.feed(serial_data.read(min(serial_data.in_waiting, 256)))


# Button 1 stays local (switch screens); the daemon on the Mac handles 2-7
# (7 = encoder push: play/pause).
DAEMON_BUTTONS = (2, 3, 4, 5, 6, 7)
# Hold buttons also report the release: button 2 = push-to-talk for Handy.
HOLD_BUTTONS = (2,)


def send_button(number, attention, released=False):
    """Report a button press to the daemon. Button 6 carries the question
    currently shown, so the Mac brings exactly that session to the front."""
    if serial_data is None or not serial_data.connected:
        print("Button {}: daemon not connected".format(number))
        return
    event = {"button": number}
    if released:
        event["released"] = True
    elif number == 6 and attention is not None:
        event["session_id"] = attention["session_id"]
    serial_data.write((json.dumps(event) + "\n").encode("utf-8"))


def send_encoder(steps):
    """Encoder detents to the daemon (volume). Without a daemon they are dropped."""
    if serial_data is None or not serial_data.connected:
        return
    serial_data.write((json.dumps({"encoder": steps}) + "\n").encode("utf-8"))


# --- Main loop ---
# No shapes are redrawn in here: during the boot screen only the frame index /
# position changes (cheap), afterwards only label text and bar fill on new
# serial data. Without an endless loop CircuitPython drops back to the REPL,
# which actively overwrites the screen.

print("=== irrlicht-macropad: boot ===")
print("Serial data port:", "active" if serial_data is not None else "NOT active (boot.py missing or no hard reset yet)")

latest_payload = INITIAL_PAYLOAD

# Build all screens right away (not after 5 s): button 1 must be able to
# switch at any time, even while the boot animation is still running.
mascot_group, wisp_grid = build_mascot_group()
usage_group, usage_rows, sessions_label = build_usage_group(latest_payload)
attention_group, attention_fields = build_attention_group()
attention = None
attention_hidden = False  # button 1 switched the open question away for usage
# Go straight to the "disconnected" state instead of leaving INITIAL_PAYLOAD
# (0%/--) uncommented -- both look the same, but this way only one place
# defines the disconnected text.
set_disconnected_state(usage_rows, sessions_label)
last_serial_update = None

splash = displayio.Group()
display.root_group = splash
current_screen = "mascot"
splash.append(mascot_group)

boot_time = time.monotonic()
manual_override = False  # once button 1 was pressed, the boot timer no longer switches
next_blink = boot_time + boot_screen.BLINK_INTERVAL
blinking_until = 0
last_bob = boot_time
bob_index = 0
last_heartbeat = boot_time

while True:
    now = time.monotonic()

    if now - last_heartbeat >= 10:
        print("running for {}s".format(round(now - boot_time)))
        last_heartbeat = now

    pressed, released, steps = poll_controls()
    if steps:
        send_encoder(steps)
    for number in pressed:
        if number in DAEMON_BUTTONS:
            send_button(number, attention)
    for number in released:
        if number in HOLD_BUTTONS:
            send_button(number, attention, released=True)

    payload = poll_serial()
    if payload is not None:
        latest_payload = payload
        was_disconnected = last_serial_update is None
        last_serial_update = now
        print("Serial update:", latest_payload)
        apply_usage_payload(latest_payload, usage_rows, sessions_label)
        new_attention = payload.get("attention")
        if new_attention != attention:
            attention = new_attention
            attention_hidden = False
            if attention is not None:
                apply_attention(attention, attention_fields)
                display.root_group = attention_group
                print("Question:", attention["project"], attention["session_id"])
            else:
                display.root_group = splash
                print("No open question")
        if was_disconnected:
            print("Daemon connected")
    elif last_serial_update is not None and now - last_serial_update >= SERIAL_TIMEOUT_S:
        print("No serial update for {}s -- showing 'disconnected'".format(SERIAL_TIMEOUT_S))
        set_disconnected_state(usage_rows, sessions_label)
        last_serial_update = None
        attention = None
        current_screen = "usage"
        splash.pop()
        splash.append(usage_group)
        display.root_group = splash

    # With an open question, button 1 shows usage; pressing again brings the
    # question back. Nothing is acknowledged: a new/changed question (see
    # above) resets attention_hidden and shows up again.
    if 1 in pressed and attention is not None:
        manual_override = True
        attention_hidden = not attention_hidden
        if attention_hidden:
            current_screen = "usage"
            splash.pop()
            splash.append(usage_group)
            display.root_group = splash
            print("Button 1: usage instead of question")
        else:
            display.root_group = attention_group
            print("Button 1: back to the question")
    elif 1 in pressed:
        manual_override = True
        splash.pop()
        if current_screen == "mascot":
            current_screen = "usage"
            splash.append(usage_group)
        else:
            current_screen = "mascot"
            splash.append(mascot_group)
        print("Button 1: switch to", current_screen)

    if current_screen == "mascot":
        if blinking_until == 0 and now >= next_blink:
            wisp_grid[0] = 1
            blinking_until = now + boot_screen.BLINK_DURATION
            next_blink = now + boot_screen.BLINK_INTERVAL

        if blinking_until and now >= blinking_until:
            wisp_grid[0] = 0
            blinking_until = 0

        if now - last_bob >= boot_screen.BOB_INTERVAL:
            bob_index += 1
            wisp_grid.y = boot_screen.Y + boot_screen.BOB_OFFSETS[bob_index % len(boot_screen.BOB_OFFSETS)]
            last_bob = now

        if not manual_override and now - boot_time >= MASCOT_DURATION:
            current_screen = "usage"
            splash.pop()
            splash.append(usage_group)
            print("Boot timer: switch to usage screen")

    time.sleep(0.05)
