# irrlicht-macropad — main firmware (breadboard prototype)
#
# Boot sequence: 5 s boot screen (the project's own pixel wisp, blinking and
# floating), then an automatic switch to the first page. The same wisp is the
# home screen (button 1, or 5 minutes without input): there it shows the mood
# of all sessions (calm, busy, alarmed), the Mac's clock and the state counts. The encoder turns
# through the pages (display_protocol.PAGES): usage (5h/7d bars + session
# summary), sessions (one row per Claude session), detail (one session with
# task, branch, model, mode and context), forecast (the 5-hour curve and when
# the limit will be reached), audio and a focus timer. Dots at the right
# edge show which page is up. Pressing the encoder enters a page: on the
# session list turning then moves the selection and pressing brings that
# session to the front; on the detail page turning flips through the sessions
# and pressing brings the one shown to the front; on the audio page turning changes the volume and
# pressing again leaves. A few seconds without input leave the page too.
#
# Values arrive live as soon as the Mac host daemon
# (../mac-host-daemon/irrlicht_daemon.py) sends JSON lines over the usb_cdc
# data port — see boot.py for the second serial port and
# ../mac-host-daemon/README.md for the daemon.
#
# Data format, one JSON object + "\n" per line:
#   {"windows": [{"label": "5h", "pct": 11, "reset": "13:50"},
#                {"label": "7d", "pct": 5,  "reset": "Th 19:00"}],
#    "sessions": {"working": 3, "ready": 2, "waiting": 0,
#                 "error": 0, "unknown": 0}, "attention": null,
#    "page": {"name": "sessions", "total": 1, "rows": [{"id": "...",
#             "state": "working", "name": "my-project", "age": "23m"}]}}
#
# "page" carries the data of the page the board asked for with {"page": name}
# (the detail page adds "index").
# attention != null takes priority over every page (state=waiting in Irrlicht).
# With several waiting questions the encoder turns through them
# ({"question": N}); turning past the first or last one shows the pages.
# display_protocol.py, boot_screen.py, icons.py, chart.py and focus_timer.py must
# sit next to code.py on MACROPAD.
# On-device language: MACROPAD_LANG = "de" in MACROPAD/settings.toml, default English.
#
# Required libraries in MACROPAD/lib/ (from the Adafruit CircuitPython bundle):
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
import chart
import focus_timer
import icons
from display_protocol import (
    PAGES, SerialParser, attention_is_news, attention_lines, count_text, detail_header,
    detail_last_line, forecast_header, forecast_line, page_data, scroll_start, session_row_text,
    sessions_header, sessions_text, text, window_reset_text)

WIDTH = 128
HEIGHT = 64
I2C_ADDRESS = 0x3C  # confirmed by I2C scan on this hardware

MASCOT_DURATION = 5  # seconds the boot screen stays up
# After this long without key or encoder input the wisp comes back, even over an
# open question. The next input brings the question or usage back; a new
# question shows up right away and restarts the timer.
IDLE_TIMEOUT_S = 5 * 60
# An entered page (session selection, volume) is left after this long without input.
MODE_TIMEOUT_S = 6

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
# Icons on a selected (white) row.
INVERTED = displayio.Palette(2)
INVERTED[0] = 0xFFFFFF
INVERTED[1] = 0x000000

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
    the last call (clockwise = positive). The encoder push counts as button 7
    and never leaves the board as such.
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


# --- Boot and home screen: own pixel wisp (boot_screen.py) ---
# Beside the wisp: the project name while booting, afterwards the home screen
# with the Mac's clock and the session counts.
HOME_X = 64
HOME_COUNT_ROWS = ((34, ("working", "waiting")), (49, ("ready", "error")))


def build_mascot_group():
    """Sprite sheet with all boot_screen.FRAMES, the title and the home parts."""
    sheet = displayio.Bitmap(boot_screen.SIZE * len(boot_screen.FRAMES), boot_screen.SIZE, 2)
    boot_screen.render_frames(sheet)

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
    title = displayio.Group()
    for line, y in boot_screen.TITLE_LINES:
        title.append(top_label(line, boot_screen.TITLE_X, y))
    group.append(title)

    home = displayio.Group()
    home.hidden = True
    clock = label.Label(terminalio.FONT, text="--:--", scale=2, anchor_point=(0.0, 0.0))
    clock.anchored_position = (HOME_X, 4)
    home.append(clock)
    counts = {}
    for y, states in HOME_COUNT_ROWS:
        for column, state in enumerate(states):
            x = HOME_X + column * 32
            icon = make_icon(x, y + 2)
            icon[0] = icons.ICON_ORDER.index(state)
            icon.hidden = False
            value = top_label("-", x + 11, y)
            home.append(icon)
            home.append(value)
            counts[state] = value
    group.append(home)
    return group, wisp_grid, {"title": title, "home": home, "clock": clock, "counts": counts}


def set_home(parts, on):
    """Swap the project name for clock and counts (after booting)."""
    parts["title"].hidden = on
    parts["home"].hidden = not on


def apply_home(payload, parts):
    """Clock and counts from a snapshot; {} shows dashes (no daemon)."""
    parts["clock"].text = payload.get("clock") or "--:--"
    counts = payload.get("sessions")
    for state, value in parts["counts"].items():
        value.text = count_text(counts[state] if counts else None)


# --- Usage screen ---

BAR_X = 26
# Was 86: near 100% the bar reached x=112 and ran into the percentage. The
# percentage starts at PCT_X; "100%" ends at x 122, so x 125-127 stay free for
# the page dots. 66 leaves 6 px of air between bar and percentage.
PCT_X = 98
BAR_WIDTH = 66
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
        pct_label = top_label(pct_text(entry["pct"]), PCT_X, row_y)
        group.append(pct_label)

        bar = make_bar(BAR_WIDTH, BAR_HEIGHT, entry["pct"])
        bar.x = BAR_X
        bar.y = row_y + 6
        group.append(bar)

        reset_label = top_label(window_reset_text(entry), 4, row_y + RESET_OFFSET)
        group.append(reset_label)

        rows.append({"pct_label": pct_label, "reset_label": reset_label, "bar": bar})

    sessions_label = top_label(sessions_text(payload.get("sessions")), 4, SESSIONS_Y)
    group.append(sessions_label)

    return group, rows, sessions_label


def apply_usage_payload(payload, usage_rows, sessions_label):
    for row, entry in zip(usage_rows, payload["windows"]):
        row["pct_label"].text = pct_text(entry["pct"])
        row["reset_label"].text = window_reset_text(entry)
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


# --- Page dots (right edge, see icons.py) ---
def build_dots(active):
    """Static per page: each page carries its own column with its dot filled."""
    group = displayio.Group()
    for index, (x, y) in enumerate(icons.dot_positions(len(PAGES))):
        dot = displayio.Bitmap(icons.DOT, icons.DOT, 2)
        if index == active:
            dot.fill(1)
        else:
            dot[1, 1] = 1  # centre pixel only
        group.append(displayio.TileGrid(dot, pixel_shader=PALETTE, x=x, y=y))
    return group


# --- Session list page ---
ROW_YS = (13, 26, 39, 52)
ROW_TEXT_X = 10
ROW_WIDTH = icons.DOTS_X - 3  # highlight stops before the page dots


ICON_SHEET = displayio.Bitmap(icons.SIZE * len(icons.ICON_ORDER), icons.SIZE, 2)
icons.render_icons(ICON_SHEET)


def make_icon(x, y):
    icon = displayio.TileGrid(ICON_SHEET, pixel_shader=PALETTE, width=1, height=1,
                              tile_width=icons.SIZE, tile_height=icons.SIZE, x=x, y=y)
    icon.hidden = True
    return icon


def make_highlight(y):
    """White bar behind a row; shown for a selected row or an entered header."""
    bar = displayio.Bitmap(ROW_WIDTH, 12, 2)
    bar.fill(1)
    grid = displayio.TileGrid(bar, pixel_shader=PALETTE, y=y)
    grid.hidden = True
    return grid


def build_sessions_group():
    group = displayio.Group()
    header = top_label(sessions_header(None), 4, 0)
    group.append(header)
    rows = []
    for y in ROW_YS:
        highlight_grid = make_highlight(y)
        icon = make_icon(1, y + 2)
        row_label = top_label("", ROW_TEXT_X, y)
        for item in (highlight_grid, icon, row_label):
            group.append(item)
        rows.append({"highlight": highlight_grid, "icon": icon, "label": row_label})
    return group, header, rows


def render_sessions(page, selected, header, rows):
    """page = daemon data or None (not yet / disconnected); selected = row
    index while the page is entered, else None."""
    entries = page["rows"] if page else []
    header.text = sessions_header(page["total"] if page else None)
    start = scroll_start(selected, len(rows)) if selected is not None else 0
    for offset, row in enumerate(rows):
        index = start + offset
        chosen = index == selected
        row["highlight"].hidden = not chosen
        row["label"].color = 0x000000 if chosen else 0xFFFFFF
        row["icon"].pixel_shader = INVERTED if chosen else PALETTE
        if index < len(entries):
            entry = entries[index]
            row["icon"][0] = icons.ICON_ORDER.index(entry["state"])
            row["icon"].hidden = False
            row["label"].text = session_row_text(entry)
        else:
            row["icon"].hidden = True
            row["label"].text = ""
    if not entries:
        rows[0]["label"].text = text("no_sessions") if page else "--"


# --- Detail page: one session ---
CTX_BAR_X = 28
CTX_BAR_WIDTH = 46
CTX_PCT_X = 76
AGE_X = 98  # four characters, right-aligned, end at x 122


def build_detail_group():
    group = displayio.Group()
    banner = make_highlight(0)
    icon = make_icon(1, 2)
    header = top_label("--", ROW_TEXT_X, 0)
    rows = [top_label("", 1, y) for y in (13, 26, 39)]
    ctx_label = top_label(text("ctx"), 1, 52)
    ctx_bar = make_bar(CTX_BAR_WIDTH, BAR_HEIGHT, 0)
    ctx_bar.x = CTX_BAR_X
    ctx_bar.y = 52 + 4
    pct_label = top_label("", CTX_PCT_X, 52)
    age_label = top_label("", AGE_X, 52)
    for item in [banner, icon, header] + rows + [ctx_label, ctx_bar, pct_label, age_label]:
        group.append(item)
    return group, {"banner": banner, "icon": icon, "header": header, "rows": rows,
                   "ctx": ctx_label, "bar": ctx_bar, "pct": pct_label, "age": age_label}


def render_detail(page, entered_, parts):
    """page = daemon data or None; entered_ inverts the header row."""
    parts["banner"].hidden = not entered_
    parts["header"].color = 0x000000 if entered_ else 0xFFFFFF
    parts["icon"].pixel_shader = INVERTED if entered_ else PALETTE
    if not page or not page["total"]:
        parts["icon"].hidden = True
        parts["header"].text = text("no_sessions") if page else "--"
        values = ("", "", "", "", "")
        pct = None
    else:
        parts["icon"][0] = icons.ICON_ORDER.index(page["state"])
        parts["icon"].hidden = False
        parts["header"].text = detail_header(page)
        values = (page["meta"], page["lines"][0], detail_last_line(page),
                  pct_text(page["ctx"]), "{:>4}".format(page["age"]))
        pct = page["ctx"]
    for label_, value in zip(parts["rows"] + [parts["pct"], parts["age"]], values):
        label_.text = value
    parts["ctx"].text = text("ctx") + ("!" if page and page["total"] and page["warn"] else "")
    set_bar_pct(parts["bar"], CTX_BAR_WIDTH, BAR_HEIGHT, pct)


# --- Forecast page: the 5-hour curve (chart.py) ---
def build_forecast_group():
    group = displayio.Group()
    header = top_label("--", 1, 0)
    bitmap = displayio.Bitmap(chart.WIDTH, chart.HEIGHT, 2)
    group.append(header)
    group.append(displayio.TileGrid(bitmap, pixel_shader=PALETTE, x=0, y=13))
    line = top_label("--", 1, 52)
    group.append(line)
    return group, {"header": header, "bitmap": bitmap, "line": line, "drawn": None}


def render_forecast(page, window, parts):
    """page = daemon data or None; window = the 5h entry of the usage snapshot."""
    parts["header"].text = forecast_header(window)
    if page is None:
        parts["line"].text = "--"
        key = None
    else:
        parts["line"].text = forecast_line(page, window["pct"])
        key = (tuple(page["points"]), page["now"], page["end"], window["pct"])
    if key != parts["drawn"]:  # the curve changes once a minute at most
        if key is None:
            parts["bitmap"].fill(0)
        else:
            chart.plot(parts["bitmap"], page["points"], page["now"], page["end"], window["pct"])
        parts["drawn"] = key


# --- Focus timer page (focus_timer.py) ---
TIMER_BAR_WIDTH = 116


def build_timer_group():
    group = displayio.Group()
    banner = make_highlight(0)
    title = top_label(text("timer_title"), 4, 0)
    time_label = label.Label(terminalio.FONT, text="25:00", scale=2, anchor_point=(0.0, 0.0))
    time_label.anchored_position = (31, 16)
    bar = make_bar(TIMER_BAR_WIDTH, BAR_HEIGHT, 100)
    bar.x = 4
    bar.y = 43
    hint = top_label("", 4, 52)
    for item in (banner, title, time_label, bar, hint):
        group.append(item)
    return group, {"banner": banner, "title": title, "time": time_label, "bar": bar,
                   "hint": hint, "shown": None}


def render_timer(timer, entered_, done, now, parts):
    """Only touches the display when something visible changed."""
    if timer.running:
        state = (focus_timer.clock_text(timer.remaining(now)), round(timer.fraction(now) * 100),
                 text("timer_stop"))
    else:
        hint = text("timer_start" if entered_ else "timer_done" if done else "timer_enter")
        shown = 0 if done and not entered_ else timer.minutes * 60
        state = (focus_timer.clock_text(shown), 0 if shown == 0 else 100, hint)
    state += (entered_,)
    if state == parts["shown"]:
        return
    parts["shown"] = state
    parts["time"].text, pct, parts["hint"].text = state[:3]
    set_bar_pct(parts["bar"], TIMER_BAR_WIDTH, BAR_HEIGHT, pct)
    parts["banner"].hidden = not entered_
    parts["title"].color = 0x000000 if entered_ else 0xFFFFFF


def build_timer_indicator():
    """Thin bar at the right edge, over every page and the home screen."""
    bitmap = displayio.Bitmap(icons.DOT, icons.TIMER_HEIGHT, 2)
    grid = displayio.TileGrid(bitmap, pixel_shader=PALETTE, x=icons.DOTS_X, y=icons.TIMER_Y)
    grid.hidden = True
    return grid, {"bitmap": bitmap, "rows": None}


def render_timer_indicator(timer, now, grid, parts):
    rows = round(timer.fraction(now) * icons.TIMER_HEIGHT) if timer.running else 0
    grid.hidden = not timer.running
    if rows == parts["rows"]:
        return
    parts["rows"] = rows
    bitmap = parts["bitmap"]
    for y in range(icons.TIMER_HEIGHT):
        for x in range(icons.DOT):
            bitmap[x, y] = 1 if y >= icons.TIMER_HEIGHT - rows else 0


# --- Audio page ---
def build_audio_group():
    group = displayio.Group()
    banner = displayio.Bitmap(ROW_WIDTH, 12, 2)
    banner.fill(1)
    banner_grid = displayio.TileGrid(banner, pixel_shader=PALETTE)
    banner_grid.hidden = True
    group.append(banner_grid)
    title = top_label(text("audio_title"), 4, 0)
    group.append(title)
    lines = [top_label("", 4, 26), top_label("", 4, 39)]
    for line in lines:
        group.append(line)
    return group, {"banner": banner_grid, "title": title, "lines": lines}


def render_audio(entered, audio):
    audio["banner"].hidden = not entered
    audio["title"].color = 0x000000 if entered else 0xFFFFFF
    texts = (text("audio_turn"), text("audio_press")) if entered else (text("audio_enter"), "")
    for line, value in zip(audio["lines"], texts):
        line.text = value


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


# Button 1 stays local (mascot, leave an entered page); the daemon on the Mac
# handles 2-6. The encoder push (7) acts on the visible page, see the main loop.
DAEMON_BUTTONS = (2, 3, 4, 5, 6)
# Hold buttons also report the release: button 2 = push-to-talk for Handy.
HOLD_BUTTONS = (2,)


def send_event(event):
    """One JSON line to the daemon; dropped while no daemon listens."""
    if serial_data is None or not serial_data.connected:
        print("Daemon not connected:", event)
        return
    serial_data.write((json.dumps(event) + "\n").encode("utf-8"))


def send_button(number, released=False):
    """For button 6 the daemon picks the next session itself (round robin)."""
    event = {"button": number}
    if released:
        event["released"] = True
    send_event(event)


# --- Main loop ---
# No shapes are redrawn in here: during the boot screen only the frame index /
# position changes (cheap), afterwards only label text, colours, visibility and
# bar fill. Without an endless loop CircuitPython drops back to the REPL,
# which actively overwrites the screen.

print("=== irrlicht-macropad: boot ===")
print("Serial data port:", "active" if serial_data is not None else "NOT active (boot.py missing or no hard reset yet)")

latest_payload = INITIAL_PAYLOAD

# Build all screens right away (not after 5 s): button 1 and the encoder must
# be able to switch at any time, even while the boot animation is still running.
mascot_group, wisp_grid, home_parts = build_mascot_group()
usage_group, usage_rows, sessions_label = build_usage_group(latest_payload)
sessions_group, sessions_title, session_rows = build_sessions_group()
audio_group, audio_parts = build_audio_group()
detail_group, detail_parts = build_detail_group()
forecast_group, forecast_parts = build_forecast_group()
timer_group, timer_parts = build_timer_group()
page_groups = {"usage": usage_group, "sessions": sessions_group, "detail": detail_group,
               "forecast": forecast_group, "audio": audio_group, "timer": timer_group}
for page_index, name in enumerate(PAGES):
    page_groups[name].append(build_dots(page_index))
attention_group, attention_fields = build_attention_group()
attention = None
attention_hidden = False  # the open question was switched away for the pages
question_index = 0  # which waiting question is shown, oldest = 0
# Go straight to the "disconnected" state instead of leaving INITIAL_PAYLOAD
# (0%/--) uncommented -- both look the same, but this way only one place
# defines the disconnected text.
set_disconnected_state(usage_rows, sessions_label)
sessions_page = None  # daemon data for the session list, None = none yet
render_sessions(sessions_page, None, sessions_title, session_rows)
render_audio(False, audio_parts)
detail_page = None  # daemon data for the detail page
detail_index = 0  # session the detail page asks for
render_detail(detail_page, False, detail_parts)
render_forecast(None, latest_payload["windows"][0], forecast_parts)
timer = focus_timer.FocusTimer()
timer_done = False  # the last timer ran out; the page says so until the next one
blink_until = 0  # the end of a timer blinks the timer page until then or any input
render_timer(timer, False, False, 0, timer_parts)
last_serial_update = None

page = 0  # index into PAGES
entered = None  # name of the entered page, or None
entered_until = 0
selected = 0  # session row while the list is entered
selected_id = None

splash = displayio.Group()
display.root_group = splash
current_screen = "mascot"  # or "page"
splash.append(mascot_group)
timer_indicator, timer_indicator_parts = build_timer_indicator()
splash.append(timer_indicator)  # stays on top; show() swaps only splash[0]


def show(screen):
    """Swap the splash content: the mascot or the current page."""
    global current_screen
    current_screen = screen
    group = mascot_group if screen == "mascot" else page_groups[PAGES[page]]
    # Setting the group that is already there raises "Layer already in a group",
    # e.g. when a question is left for the page it covered.
    if splash[0] is not group:
        splash[0] = group


def request_page():
    """Ask the daemon for the visible page's data (answered right away)."""
    event = {"page": PAGES[page]}
    if PAGES[page] == "detail":
        event["index"] = detail_index
    send_event(event)


def leave_page():
    global entered
    if entered == "sessions":
        render_sessions(sessions_page, None, sessions_title, session_rows)
    elif entered == "audio":
        render_audio(False, audio_parts)
    elif entered == "timer":
        entered = None
        render_timer(timer, False, timer_done, time.monotonic(), timer_parts)
    elif entered == "detail":
        render_detail(detail_page, False, detail_parts)
    entered = None


def select_row(index):
    global selected, selected_id
    entries = sessions_page["rows"] if sessions_page else []
    selected = max(0, min(index, len(entries) - 1))
    selected_id = entries[selected]["id"] if entries else None
    render_sessions(sessions_page, selected, sessions_title, session_rows)


def on_page_input(steps, push):
    """Encoder on a visible page: turn pages, or act inside an entered page."""
    global page, entered, entered_until, detail_index, timer_done
    now_ = time.monotonic()
    if entered is not None:
        entered_until = now_ + MODE_TIMEOUT_S
    if entered == "sessions":
        if steps:
            select_row(selected + steps)
        if push:
            if selected_id is not None:
                send_event({"focus": selected_id})
                print("Encoder: focus", selected_id)
            leave_page()
    elif entered == "detail":
        if steps:
            detail_index = max(0, min(detail_index + steps, detail_page["total"] - 1))
            request_page()
        if push:
            send_event({"focus": detail_page["id"]})
            print("Encoder: focus", detail_page["id"])
            leave_page()
    elif entered == "timer":
        if steps:
            timer.select(steps)
            render_timer(timer, True, False, now_, timer_parts)
        if push:
            timer.start(now_)
            timer_done = False
            print("Timer: start", timer.minutes, "min")
            leave_page()
    elif entered == "audio":
        if steps:
            send_event({"encoder": steps})
        if push:
            leave_page()  # play/pause lives on key 3
    else:
        if steps:
            page = (page + steps) % len(PAGES)
            detail_index = 0  # the detail page starts with the most urgent session
            show("page")
            request_page()
            print("Encoder: page", PAGES[page])
        if push and PAGES[page] == "sessions" and sessions_page and sessions_page["rows"]:
            entered = "sessions"
            entered_until = now_ + MODE_TIMEOUT_S
            select_row(0)
        elif push and PAGES[page] == "detail" and detail_page and detail_page["total"]:
            entered = "detail"
            entered_until = now_ + MODE_TIMEOUT_S
            render_detail(detail_page, True, detail_parts)
        elif push and PAGES[page] == "timer" and timer.running:
            timer.stop()
            print("Timer: stop")
            render_timer(timer, False, timer_done, now_, timer_parts)
        elif push and PAGES[page] == "timer":
            entered = "timer"
            entered_until = now_ + MODE_TIMEOUT_S
            timer_done = False
            render_timer(timer, True, False, now_, timer_parts)
        elif push and PAGES[page] == "audio":
            entered = "audio"
            entered_until = now_ + MODE_TIMEOUT_S
            render_audio(True, audio_parts)


boot_time = time.monotonic()
manual_override = False  # once button 1 or the encoder was used, the boot timer no longer switches
next_blink = boot_time + boot_screen.BLINK_INTERVAL
blinking_until = 0
last_bob = boot_time
bob_index = 0
home_on = False  # boot is over: clock and counts instead of the project name
last_frame = boot_time
frame_step = 0
last_heartbeat = boot_time
last_input = boot_time
idle_mascot = False  # wisp is up because of IDLE_TIMEOUT_S, not because of button 1

while True:
    now = time.monotonic()

    if now - last_heartbeat >= 10:
        print("running for {}s".format(round(now - boot_time)))
        last_heartbeat = now

    pressed, released, steps = poll_controls()
    push = 7 in pressed
    if blink_until and (pressed or steps):
        # The first input after a timer ran out only stops the blinking.
        blink_until = 0
        timer_group.hidden = False
        pressed = [number for number in pressed if number not in (1, 7)]
        push = False
        steps = 0
        last_input = now
    if pressed or released or steps:
        last_input = now
        # Wake up only if the idle wisp is actually on screen.
        if idle_mascot and current_screen == "mascot" and display.root_group is splash:
            # Button 1, the push and the turn are used up for waking, otherwise
            # they would switch right on; 2-6 work as usual.
            pressed = [number for number in pressed if number not in (1, 7)]
            push = False
            steps = 0
            show("page")
            if attention is not None and not attention_hidden:
                display.root_group = attention_group
            print("Input: back from the wisp")
        idle_mascot = False
    for number in pressed:
        if number in DAEMON_BUTTONS:
            send_button(number)
    for number in released:
        if number in HOLD_BUTTONS:
            send_button(number, released=True)

    if steps or push:
        manual_override = True
        if display.root_group is attention_group:
            # Turning goes through the waiting questions, past either end to
            # the pages; pressing brings the shown session to the front (the
            # question stays until it is answered).
            if push:
                send_event({"focus": attention["session_id"]})
                print("Encoder: focus", attention["session_id"])
            if steps and 0 <= question_index + steps < attention["count"]:
                question_index += steps
                send_event({"question": question_index})
            elif steps:
                attention_hidden = True
                show("page")
                display.root_group = splash
                request_page()
        elif current_screen == "mascot":
            show("page")
            request_page()
        else:
            on_page_input(steps, push)

    if entered is not None and now >= entered_until:
        leave_page()

    if timer.finished(now):
        # Time is up: bring the timer page to the front and let it blink.
        print("Timer: done")
        timer_done = True
        leave_page()
        page = PAGES.index("timer")
        show("page")
        request_page()  # the daemon need not send data for the old page any more
        display.root_group = splash
        idle_mascot = False
        last_input = now
        blink_until = now + focus_timer.BLINK_S
    if blink_until:
        if now >= blink_until:
            blink_until = 0
            timer_group.hidden = False
        else:
            timer_group.hidden = int(now * 2) % 2 == 1
    render_timer(timer, entered == "timer", timer_done, now, timer_parts)
    render_timer_indicator(timer, now, timer_indicator, timer_indicator_parts)

    payload = poll_serial()
    if payload is not None:
        latest_payload = payload
        was_disconnected = last_serial_update is None
        last_serial_update = now
        print("Serial update:", latest_payload)
        apply_usage_payload(latest_payload, usage_rows, sessions_label)
        apply_home(latest_payload, home_parts)
        new_sessions = page_data(payload, "sessions")
        if new_sessions is not None:
            sessions_page = new_sessions
            if entered == "sessions":
                # Keep the selection on the same session while the list reorders.
                ids = [row["id"] for row in sessions_page["rows"]]
                if not ids:
                    leave_page()
                else:
                    select_row(ids.index(selected_id) if selected_id in ids else selected)
            else:
                render_sessions(sessions_page, None, sessions_title, session_rows)
        new_detail = page_data(payload, "detail")
        if new_detail is not None:
            detail_page = new_detail
            if detail_index >= detail_page["total"]:
                detail_index = detail_page["index"]  # fewer sessions than before
            if entered == "detail" and not detail_page["total"]:
                leave_page()
            render_detail(detail_page, entered == "detail", detail_parts)
        new_forecast = page_data(payload, "forecast")
        if new_forecast is not None:
            render_forecast(new_forecast, payload["windows"][0], forecast_parts)
        if PAGES[page] in ("sessions", "detail", "forecast") and page_data(payload, PAGES[page]) is None:
            request_page()  # daemon (re)started or still on another page
        new_attention = payload.get("attention")
        news = attention_is_news(attention, new_attention)
        if new_attention is None and attention is not None:
            attention = None
            attention_hidden = False
            question_index = 0
            display.root_group = splash
            print("No open question")
        elif new_attention is not None:
            if new_attention != attention:
                apply_attention(new_attention, attention_fields)
            attention = new_attention
            if question_index >= attention["count"]:
                question_index = attention["index"]  # fewer questions than before
            if news:
                # A new question is news: show it over the wisp, restart the
                # timer, start again with the oldest one.
                attention_hidden = False
                last_input = now
                idle_mascot = False
                leave_page()
                display.root_group = attention_group
                if question_index:
                    question_index = 0
                    send_event({"question": 0})
                print("Question:", attention["project"], attention["session_id"])
        if was_disconnected:
            print("Daemon connected")
            request_page()
            send_event({"question": question_index})
    elif last_serial_update is not None and now - last_serial_update >= SERIAL_TIMEOUT_S:
        print("No serial update for {}s -- showing 'disconnected'".format(SERIAL_TIMEOUT_S))
        set_disconnected_state(usage_rows, sessions_label)
        apply_home({}, home_parts)
        last_serial_update = None
        attention = None
        question_index = 0
        leave_page()
        sessions_page = None
        render_sessions(None, None, sessions_title, session_rows)
        detail_page = None
        render_detail(None, False, detail_parts)
        render_forecast(None, {"label": "5h", "pct": None, "reset": "--"}, forecast_parts)
        show("page")
        display.root_group = splash

    # Button 1 leaves an entered page; otherwise it goes round: pages -> home
    # -> the waiting question (if there is one) -> pages. Nothing is
    # acknowledged: a new question (see above) shows up again by itself.
    if 1 in pressed and entered is not None:
        leave_page()
        print("Button 1: leave page")
    elif 1 in pressed:
        manual_override = True
        if display.root_group is attention_group:
            attention_hidden = True
            show("page")
            display.root_group = splash
            print("Button 1: question -> pages")
        elif current_screen == "page":
            show("mascot")
            print("Button 1: pages -> home")
        elif attention is not None:
            attention_hidden = False
            display.root_group = attention_group
            print("Button 1: home -> question")
        else:
            show("page")
            print("Button 1: home -> pages")

    if not idle_mascot and now - last_input >= IDLE_TIMEOUT_S:
        idle_mascot = True
        leave_page()
        if current_screen != "mascot":
            show("mascot")
        display.root_group = splash
        print("{}s without input: wisp".format(IDLE_TIMEOUT_S))

    if not home_on and (manual_override or idle_mascot or now - boot_time >= MASCOT_DURATION):
        if current_screen == "mascot" and not manual_override and not idle_mascot:
            show("page")  # end of the boot screen, not the idle wisp
            print("Boot timer: switch to the first page")
        home_on = True
        set_home(home_parts, True)

    if current_screen == "mascot" and home_on:
        # Home: frames and float follow the mood of all sessions.
        counts = latest_payload.get("sessions") if last_serial_update is not None else None
        spec = boot_screen.MOODS[boot_screen.mood(counts)]
        if now - last_frame >= spec["every"]:
            frame_step += 1
            frames = spec["frames"]
            wisp_grid[0] = boot_screen.FRAMES.index(frames[frame_step % len(frames)])
            last_frame = now
        if now - last_bob >= spec["bob"]:
            bob_index += 1
            offsets = spec["offsets"]
            wisp_grid.y = boot_screen.Y + offsets[bob_index % len(offsets)]
            last_bob = now

    elif current_screen == "mascot":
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

    time.sleep(0.05)
