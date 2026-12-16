"""Everything that is drawn: one build and one render function per screen.

Knows nothing about pins, keys or when a screen is due (app.py decides that).
Must sit next to code.py on MACROPAD.
"""

import displayio
import terminalio
from adafruit_display_text import label

import boot_screen
import chart
import focus_timer
import icons
from display_protocol import (
    PAGES, attention_lines, count_text, detail_header, detail_last_line, forecast_header,
    forecast_line, scroll_start, session_row_text, sessions_header, sessions_text, text,
    window_reset_text)

WIDTH = 128

PALETTE = displayio.Palette(2)
PALETTE[0] = 0x000000
PALETTE[1] = 0xFFFFFF
# Icons on a selected (white) row.
INVERTED = displayio.Palette(2)
INVERTED[0] = 0xFFFFFF
INVERTED[1] = 0x000000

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
# by Screens.disconnected() (see below). Deliberately holds no plausible
# percentages: made-up numbers that look real were exactly the problem once
# (seen on the display, never sent by the daemon, which was not running).
INITIAL_PAYLOAD = {
    "windows": [
        {"label": "5h", "pct": 0, "reset": "--"},
        {"label": "7d", "pct": 0, "reset": "--"},
    ],
    # No counts before the first snapshot; the display stays 'disconnected'.
}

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
    that nothing fresh is arriving -- see SERIAL_TIMEOUT_S in app.py."""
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


class Screens:
    """All screens, built once. No shapes are redrawn afterwards, except bar
    fills and the curve: only label text, colours, visibility and positions."""

    def __init__(self, display):
        self.display = display
        self.mascot_group, self.wisp, self.home_parts = build_mascot_group()
        usage_group, self.usage_rows, self.sessions_label = build_usage_group(INITIAL_PAYLOAD)
        sessions_group, self.sessions_title, self.session_rows = build_sessions_group()
        audio_group, self.audio_parts = build_audio_group()
        detail_group, self.detail_parts = build_detail_group()
        forecast_group, self.forecast_parts = build_forecast_group()
        self.timer_group, self.timer_parts = build_timer_group()
        self.page_groups = {"usage": usage_group, "sessions": sessions_group, "detail": detail_group,
                            "forecast": forecast_group, "audio": audio_group, "timer": self.timer_group}
        for index, name in enumerate(PAGES):
            self.page_groups[name].append(build_dots(index))
        self.attention_group, self.attention_fields = build_attention_group()
        self.splash = displayio.Group()
        self.splash.append(self.mascot_group)
        self.indicator, self.indicator_parts = build_timer_indicator()
        self.splash.append(self.indicator)  # stays on top; show() swaps only splash[0]
        self.disconnected()
        self.audio(False)
        display.root_group = self.splash

    def show(self, name):
        """Put "mascot" or a page under the timer indicator."""
        group = self.mascot_group if name == "mascot" else self.page_groups[name]
        # Setting the group that is already there raises "Layer already in a group",
        # e.g. when a question is left for the page it covered.
        if self.splash[0] is not group:
            self.splash[0] = group

    def cover(self, question):
        """Cover everything with the question screen, or uncover it."""
        self.display.root_group = self.attention_group if question else self.splash

    def disconnected(self):
        set_disconnected_state(self.usage_rows, self.sessions_label)
        self.home({})
        self.sessions(None, None)
        self.detail(None, False)
        self.forecast(None, {"label": "5h", "pct": None, "reset": "--"})

    def usage(self, payload):
        apply_usage_payload(payload, self.usage_rows, self.sessions_label)

    def home(self, payload):
        apply_home(payload, self.home_parts)

    def boot_over(self):
        set_home(self.home_parts, True)

    def attention(self, attention):
        apply_attention(attention, self.attention_fields)

    def sessions(self, page, selected):
        render_sessions(page, selected, self.sessions_title, self.session_rows)

    def detail(self, page, entered):
        render_detail(page, entered, self.detail_parts)

    def forecast(self, page, window):
        render_forecast(page, window, self.forecast_parts)

    def audio(self, entered):
        render_audio(entered, self.audio_parts)

    def timer(self, timer, entered, done, now):
        render_timer(timer, entered, done, now, self.timer_parts)

    def timer_indicator(self, timer, now):
        render_timer_indicator(timer, now, self.indicator, self.indicator_parts)

    def hide_timer(self, hidden):
        """For the blinking at the end of a timer."""
        self.timer_group.hidden = hidden

    def wisp_frame(self, name):
        self.wisp[0] = boot_screen.FRAMES.index(name)

    def wisp_offset(self, offset):
        self.wisp.y = boot_screen.Y + offset
