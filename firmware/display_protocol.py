"""Hardware-free USB protocol and OLED texts; runs on CircuitPython and CPython."""

import os

MAX_LINE_BYTES = 2048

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
        "more": "more",
        "disconnected": "waiting for daemon",
        "attention_title": "WAITING FOR YOU",
        "unknown_project": "Unknown project",
        "check_mac": "Check the Mac",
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
        "more": "weitere",
        "disconnected": "warte auf Daemon...",
        "attention_title": "WARTET AUF DICH",
        "unknown_project": "Unbekanntes Projekt",
        "check_mac": "Bitte am Mac ansehen",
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
                or not short_text(entry.get("reset"), 20)):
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
    attention = payload.get("attention")
    if attention is None:  # compatible with an old daemon without attention
        return True
    if not isinstance(attention, dict):
        return False
    lines = attention.get("lines")
    return (short_text(attention.get("session_id"), 160)
            and bool(attention["session_id"])
            and short_text(attention.get("project"), 20)
            and isinstance(lines, list) and len(lines) == 2
            and all(short_text(line, 20) for line in lines)
            and type(attention.get("count")) is int and attention["count"] > 0)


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
    count = attention["count"]
    suffix = " +{} {}".format(count - 1, text("more", lang)) if count > 1 else ""
    return ("#" + attention["session_id"][-8:] + suffix)[:20]
