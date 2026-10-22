#!/usr/bin/env python3
"""Irrlicht sessions from the local API -> JSON lines over USB CDC.

Questions are derived from state=waiting, independent of the usage data.
Using the live API instead of leftover instance files keeps a stopped
Irrlicht from reporting waiting states that look current.

In the other direction the board sends key presses as {"button": N}; the
daemon runs an action on the Mac for each (BUTTON_ACTIONS). Encoder detents
arrive as {"encoder": N} (clockwise positive) and change the Mac volume.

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
ADAFRUIT_VID = 0x239A
POLL_INTERVAL_S = 3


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


def build_attention(instances):
    # question_headline alone is not enough: it often survives into ready.
    waiting = {data["session_id"]: data for data in instances if data.get("state") == "waiting"}
    if not waiting:
        return None
    # Oldest open question first, stable while new samples arrive.
    chosen = min(waiting.values(), key=lambda data: (
        number(data.get("waiting_start_time"), number(data.get("updated_at"))), data["session_id"]))
    question = display_text(metrics_of(chosen).get("question_headline"))
    # No question text or project name -> empty strings; the board shows a
    # fallback in its own language.
    lines = textwrap.wrap(question, width=20)
    if len(lines) > 2:
        lines[1] = clip(lines[1] + " ...")
    return {
        "session_id": chosen["session_id"][:160],
        "project": clip(display_text(chosen.get("project_name"))),
        "lines": [lines[0] if lines else "", lines[1] if len(lines) > 1 else ""],
        "count": len(waiting),
    }


def build_session_counts(instances):
    """All sessions in the snapshot, without duplicate IDs or rate-limit dependency."""
    counts = {state: 0 for state in ("working", "ready", "waiting", "error", "unknown")}
    for data in {data["session_id"]: data for data in instances}.values():
        state = data.get("state")
        counts[state if isinstance(state, str) and state in counts else "unknown"] += 1
    return counts


def build_payload(instances):
    chosen = pick_instance(instances)
    rate_limit = rate_limit_of(chosen) if chosen else {}
    now = datetime.now()
    by_minutes = {w.get("window_minutes"): w for w in rate_limit.get("windows", [])
                  if isinstance(w, dict) and type(w.get("window_minutes")) is int}
    windows = []
    for minutes, label in WINDOW_LABELS.items():
        window = by_minutes.get(minutes, {})
        pct = number(window.get("used_percent"), None)
        windows.append({"label": label, "pct": None if pct is None else max(0, min(100, round(pct))),
                        "reset": format_reset(window.get("resets_at"), now)})
    return {"windows": windows, "sessions": build_session_counts(instances),
            "attention": build_attention(instances)}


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


def play_playlist(event):
    osascript('tell application "Spotify" to play track "{}"'.format(SPOTIFY_PLAYLIST))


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


def play_pause(event):
    osascript('tell application "Spotify" to playpause')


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


def focus_session(event):
    """Irrlicht brings forward the terminal of the session whose question the OLED shows."""
    session_id = event.get("session_id")
    if not isinstance(session_id, str) or not session_id:
        print("Key 6: no open question", flush=True)
        return
    url = "{}/{}/focus".format(SESSIONS_URL, quote(session_id, safe=""))
    with urlopen(Request(url, method="POST"), timeout=2):
        pass


BUTTON_ACTIONS = {
    2: start_dictation,
    3: play_playlist,
    4: open_claude_here,
    5: lock_screen,
    6: focus_session,
    7: play_pause,  # encoder push button
}
RELEASE_ACTIONS = {
    2: stop_dictation,
}


def parse_events(buffer):
    """Complete lines from the buffer as events; the rest waits for the next read."""
    *lines, rest = buffer.split(b"\n")
    events = []
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and (type(event.get("button")) is int
                                        or type(event.get("encoder")) is int):
            events.append(event)
    return events, rest[-MAX_EVENT_BUFFER:]


def handle_events(events):
    """Keys right away, encoder detents to the volume thread."""
    for event in events:
        if "button" in event:
            handle_event(event)
        else:
            queue_volume(event["encoder"])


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
    except (OSError, subprocess.SubprocessError) as exc:
        print("Key {} failed: {}".format(event["button"], exc), flush=True)


def find_data_port(override=None):
    if override:
        return override
    from serial.tools import list_ports
    candidates = sorted(p.device for p in list_ports.comports() if p.vid == ADAFRUIT_VID)
    # Heuristic: the data interface comes after the console. --port overrides it.
    return candidates[-1] if len(candidates) >= 2 else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", help="choose the data port explicitly")
    parser.add_argument("--interval", type=float, default=POLL_INTERVAL_S)
    parser.add_argument("--dry-run", action="store_true", help="print one API snapshot, no USB")
    parser.add_argument("--button", type=int, choices=sorted(BUTTON_ACTIONS),
                        help="trigger a key's action without the board")
    parser.add_argument("--session-id", help="with --button 6: bring this session forward")
    args = parser.parse_args()
    if args.button is not None:
        handle_event({"button": args.button, "session_id": args.session_id})
        if args.button in RELEASE_ACTIONS:  # hold key: hold for 3 s, then release
            time.sleep(3)
            handle_event({"button": args.button, "released": True})
        return
    if not 0 < args.interval < 10:
        parser.error("--interval must be > 0 and < 10 seconds (board timeout: 12 s)")
    if args.dry_run:
        try:
            print(json.dumps(build_payload(load_instances()), ensure_ascii=True))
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
                    last_error = None
                # Read keys at a short interval, send snapshots only every args.interval.
                if time.monotonic() >= next_send:
                    payload = build_payload(load_instances())
                    line = json.dumps(payload, separators=(",", ":")) + "\n"
                    ser.write(line.encode("utf-8"))
                    next_send = time.monotonic() + args.interval
                events, events_buffer = parse_events(events_buffer + ser.read(256))
                handle_events(events)
            except (OSError, ValueError, serial.SerialException) as exc:
                # No heartbeat with stale data: the board falls back to "disconnected"
                # after 12 s. Log the same error only once: under launchd the daemon
                # also runs without a board, otherwise the log grows every few seconds.
                if str(exc) != last_error:
                    print("Data/serial error: {}. Retrying every {}s".format(exc, args.interval), flush=True)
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
