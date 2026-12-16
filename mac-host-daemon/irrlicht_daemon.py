#!/usr/bin/env python3
"""Irrlicht sessions from the local API -> JSON lines over USB CDC.

Questions are derived from state=waiting, independent of the usage data.
Using the live API instead of leftover instance files keeps a stopped
Irrlicht from reporting waiting states that look current.

In the other direction the board sends key presses as {"button": N}; the
daemon runs an action on the Mac for each (BUTTON_ACTIONS). Encoder detents
arrive as {"encoder": N} (clockwise positive) and change the Mac volume.
{"page": name} says which page the board shows (the detail page adds
"index"); every snapshot then carries that page's data (build_page).
{"question": N} picks which waiting question the board shows (oldest = 0). {"focus": session_id} brings a session chosen
on the board to the front.

Usage: python3 irrlicht_daemon.py [--port /dev/cu.usbmodemXXXX] [--dry-run]
       python3 irrlicht_daemon.py --button N   (trigger an action without the
                                                board; key 2 is held for 3 s)

Settings (environment variables, the installer writes them into the LaunchAgent):
  MACROPAD_CLAUDE_DIR        folder key 4 opens claude in (default: home folder)
  MACROPAD_SPOTIFY_PLAYLIST  Spotify URI for key 3
"""

import argparse
import json
import math
import os
import signal
import subprocess
import sys
import textwrap
import threading
import time
import unicodedata
from datetime import datetime
from urllib.parse import quote
from urllib.request import Request, urlopen

SESSIONS_URL = "http://127.0.0.1:7837/api/v1/sessions"
# Key 3. The author's public playlist; set MACROPAD_SPOTIFY_PLAYLIST to your own.
SPOTIFY_PLAYLIST = os.environ.get("MACROPAD_SPOTIFY_PLAYLIST",
                                  "spotify:playlist:5pz5guAvviCj8qbdMu604V")
# Key 4: fixed folder rather than the frontmost Finder window.
CLAUDE_DIR = os.path.expanduser(os.environ.get("MACROPAD_CLAUDE_DIR", "~"))
MAX_EVENT_BUFFER = 1024
VOLUME_STEP = 5  # percent per encoder detent; 20 detents = one turn = 0..100

# Reset times on other days carry an English weekday ("Th 19:00"); the board
# translates it, its settings.toml holds the only language switch.
WEEKDAY_ABBR = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]

# Press and release Option+Space separately (CGEvent via JXA, no pyobjc).
# Handy runs in push-to-talk mode: it records only while the keys are down --
# a System Events "keystroke" starts and stops in the same instant.
DICTATION_KEYS_JS = """
ObjC.import('CoreGraphics');
function run(argv) {
  const ALT = 0x80000;
  const post = (code, down, flags) => {
    const e = $.CGEventCreateKeyboardEvent(null, code, down);
    $.CGEventSetFlags(e, flags);
    $.CGEventPost(0, e);
  };
  if (argv[0] === 'down') { post(58, true, ALT); post(49, true, ALT); }
  else { post(49, false, ALT); post(58, false, 0); }
}
"""
# Keys 2 and 5 simulate key presses. Under launchd macOS never asks for that
# by itself -- the keys just do nothing. This call adds the daemon (shown as
# "Irrlicht Macropad") to Accessibility and shows the prompt while it is missing.
ACCESSIBILITY_PROMPT_JS = """
ObjC.import('ApplicationServices');
$.AXIsProcessTrustedWithOptions($({AXTrustedCheckOptionPrompt: true}));
"""
WINDOW_LABELS = {300: "5h", 10080: "7d"}
# Must match firmware/display_protocol.py (PAGES, MAX_SESSION_ROWS).
PAGES = ("usage", "sessions", "detail", "forecast", "audio", "timer")
MAX_DETAIL_INDEX = 99
MAX_SESSION_ROWS = 8
# Session list order: what needs you first, finished sessions last.
STATE_RANK = {"waiting": 0, "error": 1, "working": 2, "unknown": 3, "ready": 4}
# Forecast page: the 5-hour window as 60 points of 5 minutes (firmware/chart.py).
WINDOW_S = 300 * 60
FORECAST_POINTS = 60
BUCKET_S = WINDOW_S // FORECAST_POINTS
STALE_S = 60 * 60  # an older usage sample is shown with its age
TREND_S = 60 * 60  # the projection looks at the last hour ...
MIN_TREND_S = 10 * 60  # ... and needs at least 10 minutes of it
# Short names for the detail page; "default" says nothing and is left out.
PERMISSION_MODES = {"default": "", "plan": "plan", "acceptEdits": "edits", "auto": "auto",
                    "bypassPermissions": "bypass", "dontAsk": "dontask"}
ADAFRUIT_VID = 0x239A
POLL_INTERVAL_S = 3
MAX_LINE_BYTES = 2048  # board limit (display_protocol.MAX_LINE_BYTES)


def load_instances():
    """Current API snapshot; errors must NOT be reported as 'no questions'."""
    with urlopen(SESSIONS_URL, timeout=2) as response:
        data = json.load(response)
    if not isinstance(data, dict) or not isinstance(data.get("groups"), list):
        raise ValueError("Unexpected Irrlicht API format")
    instances = []
    for group in data["groups"]:
        if not isinstance(group, dict) or not isinstance(group.get("agents"), list):
            raise ValueError("Unexpected session group")
        for agent in group["agents"]:
            if not isinstance(agent, dict) or not isinstance(agent.get("session_id"), str):
                raise ValueError("Unexpected session")
            instances.append(agent)
    return instances


def metrics_of(data):
    metrics = data.get("metrics")
    return metrics if isinstance(metrics, dict) else {}


def rate_limit_of(data):
    rate = metrics_of(data).get("rate_limit")
    return rate if isinstance(rate, dict) else {}


def number(value, default=0):
    return value if type(value) in (int, float) and math.isfinite(value) else default


def pick_instance(instances):
    """Usage only: the newest account-wide rate-limit sample."""
    candidates = [data for data in instances if rate_limit_of(data).get("windows")]
    return max(candidates, key=lambda data: number(rate_limit_of(data).get("sampled_at")), default=None)


def format_reset(resets_at, now):
    try:
        reset_dt = datetime.fromtimestamp(resets_at)
    except (TypeError, ValueError, OverflowError, OSError):
        return "--"
    time_str = reset_dt.strftime("%H:%M")
    if reset_dt.date() == now.date():
        return time_str
    return "{} {}".format(WEEKDAY_ABBR[reset_dt.weekday()], time_str)


def display_text(value):
    """Limited ASCII for terminalio.FONT, no control characters."""
    if not isinstance(value, str):
        return ""
    for old, new in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("Ä", "Ae"),
                     ("Ö", "Oe"), ("Ü", "Ue"), ("ß", "ss"), ("…", "...")):
        value = value.replace(old, new)
    value = unicodedata.normalize("NFKD", value).encode("ascii", "replace").decode("ascii")
    return " ".join(value.split())


def clip(text, width=20):
    return text if len(text) <= width else text[:width - 3] + "..."


def waiting_since(data):
    return number(data.get("waiting_start_time"), number(data.get("updated_at"), None))


def build_attention(instances, index=0, now=None):
    """The waiting question at index, oldest first; index is clamped."""
    # question_headline alone is not enough: it often survives into ready.
    waiting = {data["session_id"]: data for data in instances if data.get("state") == "waiting"}
    if not waiting:
        return None
    now = time.time() if now is None else now
    # Oldest open question first, stable while new samples arrive.
    ordered = sorted(waiting.values(), key=lambda data: (
        waiting_since(data) if waiting_since(data) is not None else now, data["session_id"]))
    index = max(0, min(index, len(ordered) - 1))
    chosen = ordered[index]
    since = waiting_since(chosen)
    starts = [waiting_since(data) for data in ordered if waiting_since(data) is not None]
    question = display_text(metrics_of(chosen).get("question_headline"))
    # No question text or project name -> empty strings; the board shows a
    # fallback in its own language.
    return {
        "session_id": chosen["session_id"][:160],
        "project": clip(display_text(chosen.get("project_name"))),
        "lines": two_lines(question),
        "count": len(ordered),
        "index": index,
        "age": "--" if since is None else age_text(now - since),
        # Start of the newest wait: rises only when a question is new, so the
        # board brings the question screen back for news, not for a ticking age.
        "latest": max(0, int(max(starts))) if starts else 0,
    }


def two_lines(text):
    """Text wrapped to two rows of 20 characters, "..." if it goes on."""
    lines = textwrap.wrap(text, width=20)
    if len(lines) > 2:
        lines[1] = clip(lines[1] + " ...")
    return [lines[0] if lines else "", lines[1] if len(lines) > 1 else ""]


def build_session_counts(instances):
    """All sessions in the snapshot, without duplicate IDs or rate-limit dependency."""
    counts = {state: 0 for state in ("working", "ready", "waiting", "error", "unknown")}
    for data in {data["session_id"]: data for data in instances}.values():
        state = data.get("state")
        counts[state if isinstance(state, str) and state in counts else "unknown"] += 1
    return counts


def age_text(seconds):
    """At most 4 characters: 0m..59m, 1h..23h, 1d..99d."""
    minutes = max(0, int(seconds)) // 60
    if minutes < 60:
        return "{}m".format(minutes)
    if minutes < 24 * 60:
        return "{}h".format(minutes // 60)
    return "{}d".format(min(99, minutes // (24 * 60)))


def state_since(data):
    """Start of the current state: the wait, the working stretch, or the last event."""
    state = data.get("state")
    if state == "waiting" and number(data.get("waiting_start_time"), None) is not None:
        return data["waiting_start_time"]
    if state == "working" and number(data.get("autonomy_span_start"), None) is not None:
        return data["autonomy_span_start"]
    return number(data.get("updated_at"), number(data.get("first_seen"), None))


def state_of(data):
    state = data.get("state")
    return state if state in STATE_RANK else "unknown"


def ordered_sessions(instances, now):
    """List and detail order: what needs you first; oldest first within a state
    (the longest wait, the longest run)."""
    unique = {data["session_id"]: data for data in instances}.values()

    def key(data):
        since = state_since(data)
        return (STATE_RANK[state_of(data)], since if since is not None else now, data["session_id"])

    return sorted(unique, key=key)


def session_basics(data, now):
    since = state_since(data)
    return {
        "id": data["session_id"][:160],
        "state": state_of(data),
        # Uncut: the board shortens to its row width without "...".
        "name": display_text(data.get("project_name"))[:20],
        "age": "--" if since is None else age_text(now - since),
    }


def build_session_rows(instances, now):
    ordered = ordered_sessions(instances, now)
    return {"name": "sessions", "total": len(ordered),
            "rows": [session_basics(data, now) for data in ordered[:MAX_SESSION_ROWS]]}


def model_text(name):
    """claude-opus-5-5 -> opus-5.5; unknown formats pass through shortened."""
    name = display_text(name)
    if name.startswith("claude-"):
        name = name[len("claude-"):]
        head, _, minor = name.rpartition("-")
        if minor.isdigit() and head[-1:].isdigit():
            name = head + "." + minor
    return name[:10]


def meta_text(data):
    """Branch, model and permission mode in 20 characters; the branch gives way."""
    metrics = metrics_of(data)
    mode = metrics.get("permission_mode")
    mode = PERMISSION_MODES.get(mode, display_text(mode)[:8]) if isinstance(mode, str) else ""
    tail = " ".join(part for part in (model_text(metrics.get("model_name")), mode) if part)
    branch = display_text(data.get("git_branch"))
    if not tail:
        return branch[:20]
    room = 20 - len(tail) - 1
    # A branch cut to a stub says nothing; then only model and mode.
    return branch[:room] + " " + tail if branch and room >= 4 else tail[:20]


def build_detail(instances, index, now):
    """One session in list order; the index is clamped to the sessions there are."""
    ordered = ordered_sessions(instances, now)
    if not ordered:
        return {"name": "detail", "index": 0, "total": 0}
    index = max(0, min(index, len(ordered) - 1))
    data = ordered[index]
    metrics = metrics_of(data)
    ctx = number(metrics.get("context_utilization_percentage"), None)
    error = metrics.get("session_error")
    error = display_text(error.get("class")) if isinstance(error, dict) else ""
    pressure = metrics.get("pressure_level")
    return dict(session_basics(data, now), **{
        "name": "detail",
        "index": index,
        "total": len(ordered),
        "project": display_text(data.get("project_name"))[:20],
        "meta": meta_text(data),
        "lines": two_lines(display_text(metrics.get("task_summary"))),
        "error": (error or ("error" if data.get("state") == "error" else ""))[:18],
        "ctx": None if ctx is None else max(0, min(100, round(ctx))),
        "warn": isinstance(pressure, str) and pressure not in ("", "safe"),
    })


# The 5-hour usage as Irrlicht measured it: (sample time, percent), at most one
# sample per minute, only the current window. Keyed by Irrlicht's sampled_at,
# not by when the daemon asked, so an old value never shows up as a fresh
# point. Lives in memory only: after a restart the curve starts empty.
usage_history = []


def record_usage(pct, resets_at, sampled_at):
    if pct is None or number(resets_at, None) is None or number(sampled_at, None) is None:
        return
    start = resets_at - WINDOW_S
    usage_history[:] = [(t, p) for t, p in usage_history if t >= start]
    if sampled_at < start:
        return
    if usage_history and int(usage_history[-1][0] // 60) == int(sampled_at // 60):
        usage_history[-1] = (sampled_at, pct)
    elif not usage_history or sampled_at > usage_history[-1][0]:
        usage_history.append((sampled_at, pct))


def trend(samples):
    """Least-squares slope in percent per second, or None without enough data."""
    if len(samples) < 2 or samples[-1][0] - samples[0][0] < MIN_TREND_S:
        return None
    mean_t = sum(t for t, _ in samples) / len(samples)
    mean_p = sum(p for _, p in samples) / len(samples)
    spread = sum((t - mean_t) ** 2 for t, _ in samples)
    return sum((t - mean_t) * (p - mean_p) for t, p in samples) / spread


def build_forecast(pct, resets_at, now):
    page = {"name": "forecast", "points": [-1] * FORECAST_POINTS, "now": 0, "end": -1,
            "eta": "", "safe": False}
    if pct is None or number(resets_at, None) is None:
        return page
    start = resets_at - WINDOW_S
    for t, p in usage_history:
        bucket = int((t - start) // BUCKET_S)
        if 0 <= bucket < FORECAST_POINTS:
            page["points"][bucket] = p
    page["now"] = max(0, min(FORECAST_POINTS - 1, int((now - start) // BUCKET_S)))
    slope = trend([(t, p) for t, p in usage_history if t >= now - TREND_S])
    if slope is None or pct >= 100:
        return page
    projected = pct + max(0, slope) * (resets_at - now)
    page["end"] = max(0, min(100, round(projected)))
    if projected >= 100:
        page["eta"] = format_reset(now + (100 - pct) / slope, datetime.fromtimestamp(now))
    else:
        page["safe"] = True
    return page


def build_page(page, instances, now, index=0, five_hour=(None, None)):
    if page == "sessions":
        return build_session_rows(instances, now)
    if page == "detail":
        return build_detail(instances, index, now)
    if page == "forecast":
        return build_forecast(five_hour[0], five_hour[1], now)
    return {"name": page}


def build_payload(instances, page="usage", index=0, question=0, now=None):
    """One snapshot for the board; also records the 5-hour usage for the curve."""
    now = time.time() if now is None else now
    chosen = pick_instance(instances)
    rate_limit = rate_limit_of(chosen) if chosen else {}
    by_minutes = {w.get("window_minutes"): w for w in rate_limit.get("windows", [])
                  if isinstance(w, dict) and type(w.get("window_minutes")) is int}
    sampled_at = number(rate_limit.get("sampled_at"), None)
    windows = []
    raw = {}
    for minutes, label in WINDOW_LABELS.items():
        window = by_minutes.get(minutes, {})
        pct = number(window.get("used_percent"), None)
        pct = None if pct is None else max(0, min(100, round(pct)))
        resets_at = number(window.get("resets_at"), None)
        if resets_at is not None and resets_at <= now:
            # The sample belongs to a window that has already been reset.
            pct, resets_at = None, None
        raw[label] = (pct, resets_at)
        entry = {"label": label, "pct": pct,
                 "reset": format_reset(resets_at, datetime.fromtimestamp(now))}
        if pct is not None and sampled_at is not None and now - sampled_at > STALE_S:
            entry["age"] = age_text(now - sampled_at)
        windows.append(entry)
    record_usage(raw["5h"][0], raw["5h"][1], sampled_at)
    return {"windows": windows, "sessions": build_session_counts(instances),
            # The board has no clock of its own; the home screen shows this one.
            "clock": datetime.fromtimestamp(now).strftime("%H:%M"),
            "attention": build_attention(instances, question, now),
            "page": build_page(page, instances, now, index, raw["5h"])}


def encode_line(payload):
    """One JSON line within the board limit; drops session rows from the end
    rather than sending a line the board would discard as a whole."""
    while True:
        line = json.dumps(payload, separators=(",", ":")) + "\n"
        rows = payload.get("page", {}).get("rows")
        if len(line.encode("utf-8")) <= MAX_LINE_BYTES or not rows:
            return line
        rows.pop()


# --- Key actions (key 1 only switches the screen on the board) ---

def osascript(script):
    subprocess.Popen(["osascript", "-e", script])


dictation_held = False


def dictation_keys(direction):
    # run instead of Popen: "up" must never arrive before "down".
    subprocess.run(["osascript", "-l", "JavaScript", "-e", DICTATION_KEYS_JS, direction],
                   check=False, timeout=3)


def start_dictation(event):
    """Hold Option+Space while key 2 is down (Handy push-to-talk).
    Start Handy only if it is not running: open on a running app triggers
    "reopen", Handy then shows its window and steals focus from the target app
    (even with -g)."""
    global dictation_held
    if subprocess.run(["pgrep", "-xq", "handy"], check=False).returncode != 0:
        subprocess.run(["open", "-g", "-a", "Handy"], check=False, timeout=5)
    dictation_keys("down")
    dictation_held = True


def stop_dictation(event):
    global dictation_held
    dictation_held = False
    dictation_keys("up")


def spotify(event):
    """Key 3: if Spotify is not running, start it with the playlist; after
    that the key plays/pauses whatever is playing. Either way Spotify comes to
    the front, so a press is never invisible."""
    if subprocess.run(["pgrep", "-xq", "Spotify"], check=False).returncode == 0:
        command = "playpause"
    else:
        command = 'play track "{}"'.format(SPOTIFY_PLAYLIST)
    osascript('tell application "Spotify"\nactivate\n{}\nend tell'.format(command))


# Ghostty AppleScript (1.3+): a normal shell in the target folder with "claude"
# as input. "open -na Ghostty --args -e ..." asked "Allow Ghostty to execute"
# and only typed "/bin/zsh; exit" into a shell in /bin.
# The path goes in as argv, never into the script text (quotes in folder names).
GHOSTTY_CLAUDE_SCRIPT = """
on run argv
  tell application "Ghostty"
    set cfg to new surface configuration
    set initial working directory of cfg to item 1 of argv
    set initial input of cfg to "claude" & linefeed
    new window with configuration cfg
    activate
  end tell
end run
"""


def open_claude_here(event):
    """New Ghostty window in CLAUDE_DIR running claude; the shell stays afterwards.
    Falls back to the home folder if CLAUDE_DIR does not exist."""
    folder = CLAUDE_DIR if os.path.isdir(CLAUDE_DIR) else os.path.expanduser("~")
    subprocess.Popen(["osascript", "-e", GHOSTTY_CLAUDE_SCRIPT, folder])


def change_volume(steps):
    """Change system volume by steps detents; AppleScript clamps to 0..100 itself."""
    script = "set volume output volume ((output volume of (get volume settings)) + {})".format(
        int(steps) * VOLUME_STEP)
    subprocess.run(["osascript", "-e", script], check=False, timeout=15)


# Volume runs in its own thread: a sleeping USB audio device (e.g. a Logi
# Dock) takes several seconds to wake up, which must not block snapshots or
# keys. Detents arriving meanwhile are collected and applied in one call --
# one after another, never in parallel, or the read-modify-write cycles clash.
volume_pending = 0
volume_lock = threading.Lock()
volume_wake = threading.Event()


def queue_volume(steps):
    global volume_pending
    with volume_lock:
        volume_pending += steps
    volume_wake.set()


def apply_pending_volume():
    global volume_pending
    with volume_lock:
        steps, volume_pending = volume_pending, 0
    if not steps:
        return
    print("Encoder: volume {:+d}".format(steps * VOLUME_STEP), flush=True)
    try:
        change_volume(steps)
    except (OSError, subprocess.SubprocessError) as exc:
        print("Volume change failed:", exc, flush=True)


def volume_worker():
    while True:
        volume_wake.wait()
        volume_wake.clear()
        apply_pending_volume()


def lock_screen(event):
    osascript('tell application "System Events" to keystroke "q" using {control down, command down}')


# Key 6 moves one session further on every press. Ordered by first_seen, so new
# sessions queue up at the end and the round stays stable.
last_focused = None


def session_cycle(instances):
    unique = {data["session_id"]: data for data in instances}.values()
    return [data["session_id"] for data in sorted(
        unique, key=lambda data: (number(data.get("first_seen")), data["session_id"]))]


def next_session(order, current):
    """The session after current; starts over if current is missing or has ended."""
    if not order:
        return None
    if current in order:
        return order[(order.index(current) + 1) % len(order)]
    return order[0]


def focus(session_id):
    """Irrlicht brings the session's terminal to the front. Key 6 continues
    its round from here."""
    global last_focused
    # Advance before the POST: otherwise a session that cannot be focused blocks the round.
    last_focused = session_id
    url = "{}/{}/focus".format(SESSIONS_URL, quote(session_id, safe=""))
    with urlopen(Request(url, method="POST"), timeout=2):
        pass


def focus_session(event):
    """Key 6: the next open session, one per press."""
    session_id = next_session(session_cycle(load_instances()), last_focused)
    if session_id is None:
        print("Key 6: no open session", flush=True)
        return
    print("Key 6: session", session_id, flush=True)
    focus(session_id)


BUTTON_ACTIONS = {
    2: start_dictation,
    3: spotify,
    4: open_claude_here,
    5: lock_screen,
    6: focus_session,
}
RELEASE_ACTIONS = {
    2: stop_dictation,
}


def valid_index(value):
    return type(value) is int and 0 <= value <= MAX_DETAIL_INDEX


def parse_events(buffer):
    """Complete lines from the buffer as events; the rest waits for the next read."""
    *lines, rest = buffer.split(b"\n")
    events = []
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        if (type(event.get("button")) is int or type(event.get("encoder")) is int
                or (event.get("page") in PAGES and valid_index(event.get("index", 0)))
                or ("question" in event and valid_index(event["question"]))
                or (isinstance(event.get("focus"), str) and 0 < len(event["focus"]) <= 160)):
            events.append(event)
    return events, rest[-MAX_EVENT_BUFFER:]


current_page = "usage"
current_index = 0  # session shown on the detail page
current_question = 0  # waiting question shown on the board, oldest = 0


def handle_events(events):
    """Keys right away, encoder detents to the volume thread. Returns True if
    the board switched pages or questions, so the next snapshot goes out
    right away."""
    global current_page, current_index, current_question
    page_changed = False
    for event in events:
        if "button" in event:
            handle_event(event)
        elif "encoder" in event:
            queue_volume(event["encoder"])
        elif "page" in event:
            index = event.get("index", 0)
            page_changed = page_changed or (event["page"], index) != (current_page, current_index)
            current_page, current_index = event["page"], index
        elif "question" in event:
            page_changed = page_changed or event["question"] != current_question
            current_question = event["question"]
        else:
            print("Encoder: focus", event["focus"], flush=True)
            try:
                focus(event["focus"])
            except OSError as exc:
                print("Focus failed:", exc, flush=True)
    return page_changed


def handle_event(event):
    actions = RELEASE_ACTIONS if event.get("released") is True else BUTTON_ACTIONS
    action = actions.get(event["button"])
    if action is None and actions is RELEASE_ACTIONS:
        return
    if action is None:
        print("Unknown key:", event["button"], flush=True)
        return
    print("Key {}: {}".format(event["button"], action.__name__), flush=True)
    try:
        action(event)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print("Key {} failed: {}".format(event["button"], exc), flush=True)


def _port_order(device):
    # usbmodem112201 < usbmodem112203, ttyACM9 < ttyACM10
    return (len(device), device)


def find_data_port(override=None, ports=None):
    """Data port of the one board that has console + data, else None.

    Ports are grouped by USB serial number, one group per board. On macOS
    pyserial reports no interface and the same location for both ports, so
    inside a board the console (interface 0) sorts before data (interface 2).
    Boards with a single port (no boot.py, other devices) are skipped; with
    several macropads the choice is left to --port.
    """
    if override:
        return override
    if ports is None:
        from serial.tools import list_ports
        ports = list_ports.comports()
    boards = {}
    for p in ports:
        if p.vid == ADAFRUIT_VID:
            boards.setdefault(p.serial_number or p.location or p.device, []).append(p.device)
    with_data = [sorted(devices, key=_port_order) for devices in boards.values()
                 if len(devices) >= 2]
    return with_data[0][1] if len(with_data) == 1 else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", help="choose the data port explicitly")
    parser.add_argument("--interval", type=float, default=POLL_INTERVAL_S)
    parser.add_argument("--dry-run", action="store_true", help="print one API snapshot, no USB")
    parser.add_argument("--button", type=int, choices=sorted(BUTTON_ACTIONS),
                        help="trigger a key's action without the board")
    args = parser.parse_args()
    if args.button is not None:
        handle_event({"button": args.button})
        if args.button in RELEASE_ACTIONS:  # hold key: hold for 3 s, then release
            time.sleep(3)
            handle_event({"button": args.button, "released": True})
        return
    if not 0 < args.interval < 10:
        parser.error("--interval must be > 0 and < 10 seconds (board timeout: 12 s)")
    if args.dry_run:
        try:
            print(json.dumps(build_payload(load_instances(), "detail"), ensure_ascii=True))
        except (OSError, ValueError) as exc:
            parser.exit(1, "Cannot read Irrlicht: {}\n".format(exc))
        return

    import serial
    # launchd stops us with SIGTERM; as SystemExit the finally below still runs
    # and releases a held key 2.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    subprocess.run(["osascript", "-l", "JavaScript", "-e", ACCESSIBILITY_PROMPT_JS],
                   check=False, timeout=10, stdout=subprocess.DEVNULL)
    threading.Thread(target=volume_worker, daemon=True).start()
    ser = None
    next_send = 0
    events_buffer = b""
    last_error = None
    last_irrlicht_error = None
    try:
        while True:
            try:
                if ser is None:
                    port = find_data_port(args.port)
                    if port is None:
                        raise OSError("No Adafruit data port found")
                    ser = serial.Serial(port, baudrate=115200, write_timeout=2, timeout=0)
                    print("Connected to", port, flush=True)
                    events_buffer = b""
                    # The board asks again for its page as soon as it sees our data.
                    last_error = None
                # Read keys at a short interval, send snapshots only every args.interval.
                if time.monotonic() >= next_send:
                    # Irrlicht being down must not close the port: the keys still work.
                    # Nothing is sent then, so the board falls back to "disconnected".
                    try:
                        line = encode_line(build_payload(load_instances(), current_page, current_index,
                                                         current_question))
                        last_irrlicht_error = None
                    except (OSError, ValueError) as exc:
                        line = None
                        if str(exc) != last_irrlicht_error:
                            print("Cannot read Irrlicht: {}. Retrying every {}s".format(exc, args.interval),
                                  flush=True)
                            last_irrlicht_error = str(exc)
                    if line is not None:
                        ser.write(line.encode("utf-8"))
                    next_send = time.monotonic() + args.interval
                events, events_buffer = parse_events(events_buffer + ser.read(256))
                if handle_events(events):
                    next_send = 0  # answer a page switch right away
            except (OSError, ValueError, serial.SerialException) as exc:
                # No heartbeat with stale data: the board falls back to "disconnected"
                # after 12 s. Log the same error only once: under launchd the daemon
                # also runs without a board, otherwise the log grows every few seconds.
                if str(exc) != last_error:
                    print("Serial error: {}. Retrying every {}s".format(exc, args.interval), flush=True)
                    last_error = str(exc)
                if ser is not None:
                    ser.close()
                    ser = None
                if dictation_held:
                    # The release is lost with the port -- don't leave Option stuck.
                    handle_event({"button": 2, "released": True})
                time.sleep(args.interval)
                continue
            time.sleep(0.05)
    except KeyboardInterrupt:
        pass
    finally:
        if dictation_held:
            handle_event({"button": 2, "released": True})
        if ser is not None:
            ser.close()


if __name__ == "__main__":
    main()
