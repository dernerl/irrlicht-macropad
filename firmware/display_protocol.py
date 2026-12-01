"""Hardware-free USB protocol and OLED texts; runs on CircuitPython and CPython."""

import os

MAX_LINE_BYTES = 2048

# Pages the encoder turns through, in this order. The board asks the daemon for
# the data of the visible page ({"page": name}); pages without data need none.
PAGES = ("usage", "sessions", "detail", "forecast", "audio", "timer")
FORECAST_POINTS = 60  # chart.BUCKETS
MAX_DETAIL_INDEX = 99
SESSION_STATES = ("working", "ready", "waiting", "error", "unknown")
MAX_SESSION_ROWS = 8
# Session row: 13 characters of project name, a space and a 4-character age
# ("23m", "2h", "12d") = 18 characters next to an 8 px state icon.
ROW_NAME_CHARS = 13
ROW_AGE_CHARS = 4

# Every text the OLED shows. Lines are at most 20 characters (120 px).
STRINGS = {
    "en": {
        "no_data": "Sessions: --",
        "no_sessions": "No sessions",
        "error": "error",
        "unknown": "unknown",
        "waiting": "waiting",
        "active": "busy",
        "working_one": "working",
        "working_many": "working",
        "ready": "ready",
        "disconnected": "waiting for daemon",
        "attention_title": "WAITING FOR YOU",
        "unknown_project": "Unknown project",
        "check_mac": "Check the Mac",
        "sessions_title": "SESSIONS",
        "audio_title": "AUDIO",
        "audio_enter": "press: volume",
        "audio_turn": "turn: volume",
        "audio_press": "press: done",
        "ctx": "ctx",
        "full_at": "full ~",
        "lasts": "lasts until reset",
        "limit_reached": "limit reached",
        "no_trend": "collecting data...",
        "no_5h": "no 5h value yet",
        "stale": "{}, {} old",
        "stale_short": "{} old",
        "timer_title": "FOCUS",
        "timer_enter": "press: set",
        "timer_turn": "turn: minutes",
        "timer_start": "press: start",
        "timer_stop": "press: stop",
        "timer_done": "done!",
    },
    "de": {
        "no_data": "Sessions: --",
        "no_sessions": "Keine Sessions",
        "error": "Fehler",
        "unknown": "unklar",
        "waiting": "wartet",
        "active": "aktiv",
        "working_one": "arbeitet",
        "working_many": "arbeiten",
        "ready": "bereit",
        "disconnected": "warte auf Daemon...",
        "attention_title": "WARTET AUF DICH",
        "unknown_project": "Unbekanntes Projekt",
        "check_mac": "Bitte am Mac ansehen",
        "sessions_title": "SESSIONS",
        "audio_title": "AUDIO",
        "audio_enter": "Druecken: Lautst.",
        "audio_turn": "Drehen: Lautstaerke",
        "audio_press": "Druecken: fertig",
        "ctx": "ctx",
        "full_at": "voll ca.",
        "lasts": "reicht bis Reset",
        "limit_reached": "Limit erreicht",
        "no_trend": "sammle Daten...",
        "no_5h": "noch kein 5h-Wert",
        "stale": "{}, vor {}",
        "stale_short": "vor {}",
        "timer_title": "FOKUS",
        "timer_enter": "Druecken: stellen",
        "timer_turn": "Drehen: Minuten",
        "timer_start": "Druecken: Start",
        "timer_stop": "Druecken: Stopp",
        "timer_done": "fertig!",
    },
}


def detect_language():
    """MACROPAD_LANG from settings.toml on the board, environment on a desktop."""
    lang = os.getenv("MACROPAD_LANG")
    return lang if lang in STRINGS else "en"


LANG = detect_language()


def text(key, lang=None):
    return STRINGS[lang or LANG][key]


def short_text(value, limit):
    return (isinstance(value, str) and len(value) <= limit
            and all(32 <= ord(char) <= 126 for char in value))


def valid_pct(value):
    return value is None or (type(value) is int and 0 <= value <= 100)


def valid_payload(payload):
    """Only complete, bounded snapshots may update the display/timeout."""
    if not isinstance(payload, dict):
        return False
    windows = payload.get("windows")
    if not isinstance(windows, list) or len(windows) != 2:
        return False
    for entry, name in zip(windows, ("5h", "7d")):
        if (not isinstance(entry, dict) or entry.get("label") != name
                or "pct" not in entry or not valid_pct(entry["pct"])
                or not short_text(entry.get("reset"), 20)
                or ("age" in entry and not short_text(entry["age"], ROW_AGE_CHARS))):
            return False
    if "sessions" in payload:
        counts = payload["sessions"]
        if not isinstance(counts, dict):
            return False
        for state in ("working", "ready", "waiting", "error", "unknown"):
            if type(counts.get(state)) is not int or counts[state] < 0:
                return False
    else:
        # Old host: keep using usage/questions, but do not derive a made-up
        # session count from its single context measurement.
        ctx = payload.get("context")
        if (not isinstance(ctx, dict) or "pct" not in ctx
                or not valid_pct(ctx["pct"]) or not short_text(ctx.get("state"), 8)):
            return False
    if "page" in payload and not valid_page(payload["page"]):
        return False
    if "clock" in payload and not short_text(payload["clock"], 5):
        return False
    attention = payload.get("attention")
    if attention is None:  # compatible with an old daemon without attention
        return True
    if not isinstance(attention, dict):
        return False
    lines = attention.get("lines")
    count, index, latest = attention.get("count"), attention.get("index"), attention.get("latest")
    return (valid_session_id(attention.get("session_id"))
            and short_text(attention.get("project"), 20)
            and isinstance(lines, list) and len(lines) == 2
            and all(short_text(line, 20) for line in lines)
            and type(count) is int and count > 0
            and type(index) is int and 0 <= index < count
            and short_text(attention.get("age"), ROW_AGE_CHARS)
            and type(latest) is int and latest >= 0)


def valid_session_id(value):
    return short_text(value, 160) and bool(value)


def valid_session_basics(entry):
    return (isinstance(entry, dict) and valid_session_id(entry.get("id"))
            and entry.get("state") in SESSION_STATES
            and short_text(entry.get("age"), ROW_AGE_CHARS))


def valid_detail(page):
    total, index = page.get("total"), page.get("index")
    if type(total) is not int or type(index) is not int or total < 0:
        return False
    if total == 0:
        return index == 0
    lines = page.get("lines")
    return (0 <= index < total and valid_session_basics(page)
            and short_text(page.get("project"), 20) and short_text(page.get("meta"), 20)
            and isinstance(lines, list) and len(lines) == 2
            and all(short_text(line, 20) for line in lines)
            and short_text(page.get("error"), 18)
            and "ctx" in page and valid_pct(page["ctx"])
            and type(page.get("warn")) is bool)


def valid_forecast(page):
    points, now, end = page.get("points"), page.get("now"), page.get("end")
    return (isinstance(points, list) and len(points) == FORECAST_POINTS
            and all(type(value) is int and -1 <= value <= 100 for value in points)
            and type(now) is int and 0 <= now < FORECAST_POINTS
            and type(end) is int and -1 <= end <= 100
            and short_text(page.get("eta"), 9) and type(page.get("safe")) is bool)


def valid_page(page):
    """Data of the page the board asked for: rows for "sessions", one session
    for "detail", the 5-hour curve for "forecast", nothing for the others."""
    if not isinstance(page, dict) or page.get("name") not in PAGES:
        return False
    if page["name"] == "detail":
        return valid_detail(page)
    if page["name"] == "forecast":
        return valid_forecast(page)
    if page["name"] != "sessions":
        return True
    rows = page.get("rows")
    if not isinstance(rows, list) or len(rows) > MAX_SESSION_ROWS:
        return False
    for row in rows:
        if not valid_session_basics(row) or not short_text(row.get("name"), 20):
            return False
    total = page.get("total")
    return type(total) is int and total >= len(rows)


def page_data(payload, name):
    """The page data in payload if it belongs to page name, else None."""
    page = payload.get("page")
    return page if isinstance(page, dict) and page.get("name") == name else None


def session_row_text(row, lang=None):
    """Project name and age in 18 characters; the icon sits in front of it."""
    name = row["name"] or text("unknown_project", lang)
    name = name[:ROW_NAME_CHARS]
    return name + " " * (ROW_NAME_CHARS + 1 + ROW_AGE_CHARS - len(name) - len(row["age"])) + row["age"]


def detail_header(page, lang=None):
    """Project and position ("3/5") in 18 characters next to the state icon."""
    position = "{}/{}".format(page["index"] + 1, page["total"])
    name = (page["project"] or text("unknown_project", lang))[:18 - len(position) - 1]
    return name + " " * (18 - len(name) - len(position)) + position


def detail_last_line(page):
    """The second task row, or the error class if there is one."""
    return "! " + page["error"] if page["error"] else page["lines"][1]


def window_reset_text(window, lang=None):
    """Reset time of a usage window, with the age of an old sample:
    "Th 18:00" or "Do 18:00, vor 3d"."""
    reset = reset_text(window["reset"], lang)
    if window.get("age"):
        return text("stale", lang).format(reset, window["age"])[:20]
    return reset


def forecast_header(window, lang=None):
    """ "5h 62%" left, the reset time right (or the age of an old sample)."""
    pct = "--" if window["pct"] is None else "{}%".format(window["pct"])
    left = "{} {}".format(window["label"], pct)
    if window.get("age"):
        reset = text("stale_short", lang).format(window["age"])
    else:
        reset = reset_text(window["reset"], lang)
    return (left + " " * max(1, 20 - len(left) - len(reset)) + reset)[:20]


def forecast_line(page, pct, lang=None):
    """Bottom row: when the 5-hour limit will be reached, if at all."""
    if pct is None:
        return text("no_5h", lang)
    if pct >= 100:
        return text("limit_reached", lang)
    if page["eta"]:
        return "{} {}".format(text("full_at", lang), reset_text(page["eta"], lang))[:20]
    return text("lasts" if page["safe"] else "no_trend", lang)


def count_text(value):
    """A state count on the home screen: at most two characters."""
    return "-" if value is None else str(value) if value <= 99 else "99"


def sessions_header(total, lang=None):
    """Page title with the number of sessions, e.g. "SESSIONS 5"."""
    title = text("sessions_title", lang)
    return title if total is None else "{} {}".format(title, total)[:20]


def scroll_start(selected, visible):
    """First visible row so that the selected row stays on screen."""
    return max(0, selected - visible + 1)


class SerialParser:
    """Bounded JSONL lines; after an overlong line, discard up to the next LF."""

    def __init__(self):
        self.buffer = b""
        self.discarding = False

    def feed(self, data):
        import json
        result = None
        # Small USB chunks; many lines and partial lines are allowed too.
        parts = data.split(b"\n")
        for index, part in enumerate(parts):
            complete = index < len(parts) - 1
            if not self.discarding:
                if len(self.buffer) + len(part) > MAX_LINE_BYTES:
                    self.buffer = b""
                    self.discarding = True
                else:
                    self.buffer += part
            if complete:
                if not self.discarding:
                    try:
                        payload = json.loads(self.buffer.decode("utf-8"))
                        if valid_payload(payload):
                            result = payload
                    except (ValueError, UnicodeError, RuntimeError):
                        pass
                self.buffer = b""
                self.discarding = False
        return result


def sessions_text(counts, lang=None):
    """One line, at most 20 characters / 120 px. No single context measurement."""
    if counts is None:
        return text("no_data", lang)
    if not any(counts.values()):
        return text("no_sessions", lang)

    def count(value):
        return str(value) if value <= 99 else "99+"

    working = count(counts["working"])
    active = text("active", lang)
    # Do not present errors/unclear states as 'ready' or done.
    for state in ("error", "unknown", "waiting"):
        if counts[state]:
            line = "{} {}, {} {}".format(count(counts[state]), text(state, lang), working, active)
            return line if len(line) <= 20 else line.replace(",", "")[:20]
    ready = count(counts["ready"])
    verb = text("working_one" if counts["working"] == 1 else "working_many", lang)
    line = "{} {}, {} {}".format(working, verb, ready, text("ready", lang))
    if len(line) > 20:
        line = "{} {} {} {}".format(working, active, ready, text("ready", lang))
    return line[:20]


# The daemon always sends English two-letter weekdays ("Th 19:00").
WEEKDAYS_DE = {"Mo": "Mo", "Tu": "Di", "We": "Mi", "Th": "Do",
               "Fr": "Fr", "Sa": "Sa", "Su": "So"}


def reset_text(value, lang=None):
    """Translate a leading weekday token of a reset time; times stay as they are."""
    if (lang or LANG) == "de" and value[:2] in WEEKDAYS_DE and value[2:3] in ("", " "):
        return WEEKDAYS_DE[value[:2]] + value[2:]
    return value


def attention_lines(attention, lang=None):
    """The four text rows under the banner. The daemon sends "" for a missing
    project or question; the board fills in the localized fallback."""
    lines = attention["lines"]
    if not any(lines):
        lines = [text("check_mac", lang), ""]
    return [attention["project"] or text("unknown_project", lang),
            lines[0], lines[1], attention_footer(attention, lang)]


def attention_footer(attention, lang=None):
    """How long it has waited, and which of how many questions: "waiting 4m  2/3"."""
    left = "{} {}".format(text("waiting", lang), attention["age"])
    if attention["count"] == 1:
        return left
    position = "{}/{}".format(attention["index"] + 1, attention["count"])
    return (left + " " * max(1, 20 - len(left) - len(position)) + position)[:20]


def attention_is_news(old, new):
    """A question appeared, or a session started waiting after the newest one
    so far. Browsing, answers and the ticking age are no news."""
    return new is not None and (old is None or new["latest"] > old["latest"])
