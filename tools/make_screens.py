#!/usr/bin/env python3
"""Draw the README pictures of the display by running the real firmware.

    python3 tools/make_screens.py <ter-u12n.bdf>

Runs firmware/code.py with fake hardware and made-up sessions, turns the knob
and writes what the display shows to assets/pages.svg (overview) and
assets/pages-demo.svg (animated). The font is the one CircuitPython uses:
https://github.com/adafruit/circuitpython/blob/main/tools/fonts/ter-u12n.bdf
"""

import json
import sys
import time as real_time
import types
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FIRMWARE = REPO / "firmware"
WIDTH, HEIGHT = 128, 64
CYAN, DARK, FRAME = "#4fe3ff", "#05080c", "#1b3a6b"


def read_font(path):
    """{character: 12 rows of 6 bits} from a 6x12 BDF file."""
    glyphs, code, box, rows = {}, None, None, None
    for line in Path(path).read_text(encoding="latin-1").splitlines():
        word = line.split()
        if line.startswith("ENCODING"):
            code = int(word[1])
        elif line.startswith("BBX"):
            box = [int(value) for value in word[1:]]
        elif line == "BITMAP":
            rows = []
        elif line == "ENDCHAR":
            width, height, left, bottom = box
            cells = set()
            top = 10 - bottom - height  # ascent 10, descent 2
            for y, bits in enumerate(rows):
                value = int(bits, 16) << 8 >> (len(bits) * 4)
                for x in range(width):
                    if value >> (7 - x) & 1:
                        cells.add((x + left, y + top))
            if 32 <= code <= 126:
                glyphs[chr(code)] = cells
            rows = None
        elif rows is not None:
            rows.append(line.strip())
    return glyphs


# --- Fake hardware: only what the firmware touches ---
class Bitmap:
    def __init__(self, width, height, _colors):
        self.width, self.height, self.on = width, height, {}

    def fill(self, value):
        self.on = {(x, y): 1 for x in range(self.width) for y in range(self.height)} if value else {}

    def __setitem__(self, key, value):
        self.on[key] = value


class TileGrid:
    def __init__(self, bitmap, pixel_shader=None, width=1, height=1, tile_width=None,
                 tile_height=None, x=0, y=0):
        self.bitmap, self.pixel_shader, self.x, self.y = bitmap, pixel_shader, x, y
        self.tile_width, self.tile_height = tile_width or bitmap.width, tile_height or bitmap.height
        self.hidden, self.tile = False, 0

    def __setitem__(self, _index, value):
        self.tile = value

    def __getitem__(self, _index):
        return self.tile


class Group(list):
    def __init__(self):
        super().__init__()
        self.hidden, self.x, self.y = False, 0, 0

    def __setitem__(self, index, layer):
        if any(layer is item for item in self):
            raise ValueError("Layer already in a group")  # like CircuitPython
        super().__setitem__(index, layer)


class Label:
    def __init__(self, _font, text="", anchor_point=None, scale=1):
        self.text, self.scale, self.color, self.hidden = text, scale, 0xFFFFFF, False
        self.anchored_position = (0, 0)


def draw(item, canvas, font, x0=0, y0=0):
    """Paint item like displayio: later items cover earlier ones."""
    if item.hidden:
        return
    if isinstance(item, Group):
        for child in item:
            draw(child, canvas, font, x0 + item.x, y0 + item.y)
    elif isinstance(item, Label):
        left, top = item.anchored_position
        for index, char in enumerate(item.text):
            for x, y in font[char]:
                for dx in range(item.scale):
                    for dy in range(item.scale):
                        canvas[x0 + left + (index * 6 + x) * item.scale + dx,
                               y0 + top + y * item.scale + dy] = bool(item.color)
    else:
        for x in range(item.tile_width):
            for y in range(item.tile_height):
                value = item.bitmap.on.get((x + item.tile * item.tile_width, y), 0)
                canvas[x0 + item.x + x, y0 + item.y + y] = bool(item.pixel_shader[value])


# --- Made-up sessions, sent through the real protocol check ---
COUNTS = {"working": 2, "ready": 2, "waiting": 1, "error": 0, "unknown": 0}
ROWS = [("s1", "waiting", "web-shop", "4m"), ("s2", "working", "macropad", "23m"),
        ("s3", "working", "api-server", "8m"), ("s4", "ready", "docs", "3m"),
        ("s5", "ready", "my-notes", "1h")]
NOW_BUCKET = 38  # 13:12 in a window from 10:00 to 15:00
CURVE = [0, 1, 1, 2, 4, 5, 5, 6, 8, 9, 9, 10, 12, 13, 15, 15, 16, 18, 20, 21, 22, 24, 26, 27, 29,
         31, 32, 34, 37, 39, 41, 43, 46, 49, 51, 54, 56, 59, 62]
PAGE_DATA = {
    "sessions": {"total": len(ROWS), "rows": [dict(zip(("id", "state", "name", "age"), row)) for row in ROWS]},
    "detail": {"index": 1, "total": len(ROWS), "id": "s2", "state": "working", "project": "macropad",
               "age": "23m", "meta": "main opus-5.5 auto", "lines": ["Build the pages for", "the rotary knob"],
               "error": "", "ctx": 46, "warn": False},
    "forecast": {"points": CURVE + [-1] * (60 - len(CURVE)), "now": NOW_BUCKET, "end": 100,
                 "eta": "14:47", "safe": False},
}


def payload(page, question):
    attention = {"session_id": "s1", "project": "web-shop", "lines": ["Run the database", "migration now?"],
                 "count": 1, "index": 0, "age": "4m", "latest": 1}
    return {"windows": [{"label": "5h", "pct": 62, "reset": "15:00"},
                        {"label": "7d", "pct": 31, "reset": "Th 19:00"}],
            "sessions": COUNTS, "clock": "13:12", "attention": attention if question else None,
            "page": dict(PAGE_DATA.get(page, {}), name=page)}


def run_firmware(font):
    """Screen name -> set of lit pixels."""
    sys.path.insert(0, str(FIRMWARE))
    sys.dont_write_bytecode = True
    clock, shots = [0.0], {}
    state = {"page": "usage", "question": False}
    pins = {name: object() for name in "A0 A1 D2 D3 D4 D5 D6 D7 D8 D9 D10".split()}
    pressed = set()
    knob = types.SimpleNamespace(position=0)

    class Input:
        def __init__(self, pin):
            self.pin = pin

        @property
        def value(self):
            return self.pin not in pressed

    class Serial:
        connected, inbox = True, b""

        @property
        def in_waiting(self):
            return len(self.inbox)

        def read(self, count):
            data, self.inbox = self.inbox[:count], self.inbox[count:]
            return data

        def write(self, data):
            event = json.loads(data)
            if "page" in event:
                state["page"] = event["page"]
                feed()

    serial = Serial()

    def feed():
        line = payload(state["page"], state["question"])
        import display_protocol
        assert display_protocol.valid_payload(line), line
        serial.inbox += (json.dumps(line) + "\n").encode()

    def shot(name):
        canvas = {}
        draw(sim["hardware"].display.root_group, canvas, font)
        shots[name] = {(x, y) for (x, y), lit in canvas.items() if lit and 0 <= x < WIDTH and 0 <= y < HEIGHT}

    def press(pin):
        pressed.add(pins[pin])

    def turn(steps=1):
        knob.position += steps

    def question(on):
        state["question"] = on
        feed()

    script = [(5.5, feed), (7, lambda: shot("usage")),
              (8, turn), (9, lambda: press("D10")), (9.2, pressed.clear), (9.5, turn),
              (10, lambda: shot("sessions")),
              (17, turn), (18, lambda: shot("detail")),
              (19, turn), (20, lambda: shot("forecast")),
              (21, turn), (22, lambda: shot("audio")),
              (23, turn), (24, lambda: press("D10")), (24.2, pressed.clear), (25, lambda: press("D10")),
              (25.2, pressed.clear),
              (26, feed), (34, feed), (42, feed), (50, feed), (58, feed), (66, feed), (74, feed), (82, feed),
              (90, feed), (98, feed), (106, feed), (114, feed), (122, feed), (130, feed), (138, feed),
              (146, feed), (148, lambda: shot("timer")),
              (149, lambda: press("D10")), (149.2, pressed.clear),
              (150, lambda: press("D2")), (150.2, pressed.clear), (151, feed), (152, lambda: shot("home")),
              (153, lambda: question(True)), (154, lambda: shot("question"))]

    def sleep(seconds):
        clock[0] += seconds
        while script and script[0][0] <= clock[0]:
            script.pop(0)[1]()
        if not script:
            raise SystemExit

    modules = {
        "board": pins,
        "busio": {"I2C": lambda *a, **k: None},
        "i2cdisplaybus": {"I2CDisplayBus": lambda *a, **k: None},
        "terminalio": {"FONT": None},
        "digitalio": {"DigitalInOut": Input, "Direction": types.SimpleNamespace(INPUT=0),
                      "Pull": types.SimpleNamespace(UP=0)},
        "rotaryio": {"IncrementalEncoder": lambda a, b: knob},
        "displayio": {"Bitmap": Bitmap, "Palette": lambda n: [0] * n, "TileGrid": TileGrid, "Group": Group,
                      "release_displays": lambda: None},
        "adafruit_display_text": {"label": types.SimpleNamespace(Label=Label)},
        "adafruit_displayio_sh1106": {"SH1106": lambda *a, **k: types.SimpleNamespace(root_group=None)},
        "usb_cdc": {"data": serial},
        "time": {"monotonic": lambda: clock[0], "sleep": sleep, "time": real_time.time},
    }
    saved = sys.modules["time"]
    import display_protocol  # with the real modules; English texts
    display_protocol.LANG = "en"
    for name, attrs in modules.items():
        module = types.ModuleType(name)
        module.__dict__.update(attrs)
        sys.modules[name] = module
    sim = {"__name__": "firmware", "print": lambda *a: None}
    try:
        exec(compile((FIRMWARE / "code.py").read_text(), "code.py", "exec"), sim)
    except SystemExit:
        pass
    sys.modules["time"] = saved
    return shots


# --- SVG ---
def pixels_path(lit):
    parts = []
    for y in range(HEIGHT):
        x = 0
        while x < WIDTH:
            start = x
            while (x, y) in lit:
                x += 1
            if x > start:
                parts.append("M{} {}h{}v1h-{}z".format(start, y, x - start, x - start))
            x += 1
    return '<path fill="{}" shape-rendering="crispEdges" d="{}"/>'.format(CYAN, "".join(parts))


def panel(lit, x, y, scale):
    return ('<g transform="translate({} {}) scale({})"><rect x="-4" y="-4" width="136" height="72" rx="3" '
            'fill="{}"/><rect width="128" height="64" fill="{}"/>{}</g>'
            .format(x, y, scale, FRAME, DARK, pixels_path(lit)))


def svg(width, height, label, body):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img" aria-label="{label}" '
            'font-family="system-ui, sans-serif">\n<rect width="{w}" height="{h}" rx="14" fill="#14171c"/>\n{body}\n</svg>\n'
            .format(w=width, h=height, label=label, body=body))


SCREENS = [("usage", "Usage", "How much of your limits is gone"),
           ("sessions", "Sessions", "Pick one, press, jump to it"),
           ("detail", "Detail", "Task, model and context"),
           ("forecast", "Forecast", "When you will hit the limit"),
           ("audio", "Audio", "The knob becomes the volume"),
           ("timer", "Focus", "Timer from 1 to 90 minutes"),
           ("home", "Home", "Clock, counts and a moody wisp"),
           ("question", "Question", "Comes up by itself")]


def caption(x, y, title, text):
    return ('<text x="{x}" y="{y}" fill="#fff" font-size="17" font-weight="600" text-anchor="middle">{title}</text>'
            '<text x="{x}" y="{y2}" fill="#a9b2bd" font-size="14" text-anchor="middle">{text}</text>'
            .format(x=x, y=y, y2=y + 21, title=title, text=text))


def overview(shots):
    body = []
    for index, (name, title, text) in enumerate(SCREENS):
        x, y = 30 + index % 2 * 410, 30 + index // 2 * 262
        body += [panel(shots[name], x + 8, y, 2.75), caption(x + 184, y + 212, title, text)]
    return svg(836, 30 + 4 * 262, "All eight screens: " + ", ".join(s[1] for s in SCREENS), "\n".join(body))


def demo(shots):
    seconds = 2.5
    total, share = seconds * len(SCREENS), 100 / len(SCREENS)
    style = ("<style>.f{{opacity:0;animation:show {t}s step-end infinite}}.f0{{opacity:1}}"
             "@keyframes show{{0%{{opacity:1}}{s}%{{opacity:0}}100%{{opacity:0}}}}"
             "@media (prefers-reduced-motion:reduce){{.f{{animation:none}}}}</style>").format(t=total, s=share)
    body = [style]
    for index, (name, title, text) in enumerate(SCREENS):
        # A negative delay starts every frame in the middle of its cycle.
        body.append('<g class="f f{i}" style="animation-delay:{d}s">{p}{c}</g>'.format(
            i=index, d=index * seconds - total if index else 0,
            p=panel(shots[name], 72, 36, 4.5), c=caption(360, 378, title, text)))
    return svg(720, 420, "The display going through its screens as the knob turns", "\n".join(body))


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    shots = run_firmware(read_font(sys.argv[1]))
    for name, content in (("pages", overview(shots)), ("pages-demo", demo(shots))):
        (REPO / "assets" / (name + ".svg")).write_text(content, encoding="utf-8")
        print("Wrote assets/{}.svg".format(name))


if __name__ == "__main__":
    main()
