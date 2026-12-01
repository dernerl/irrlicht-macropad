"""Boot and home screen: the project's own 16x16 will-o'-the-wisp.

Hardware-free, so tools/make_assets.py can draw the logo and icons from the
same sprite on a desktop. Must sit next to code.py on MACROPAD.

On the home screen the wisp shows the mood of all sessions together, like the
little figure of a weather station: calm, busy (flickering) or alarmed.
"""

# "#" = pixel on, "o" = eye (off while open, lid while blinking).
WISP = [
    "........#.......",
    ".......##...#...",
    "......###..##...",
    ".....####.###...",
    "....#########...",
    "...###########..",
    "..#############.",
    "..#############.",
    ".###oo####oo###.",
    ".###oo####oo###.",
    ".##############.",
    ".######..######.",
    "..############..",
    "...##########...",
    "....########....",
    "......####......",
]

# Flame tips leaning the other way; swapped with WISP's top rows to flicker.
FLICKER_TOP = [
    ".........#......",
    "...#....##......",
    "...##..###......",
    "...###.####.....",
    "...#########....",
]

SCALE = 3
SIZE = len(WISP) * SCALE  # 48 px
X = 8
Y = 8
TITLE_X = 66
TITLE_LINES = (("irrlicht", 22), ("macropad", 36))  # (text, top y)

BLINK_INTERVAL = 3.5
BLINK_DURATION = 0.18
# Slow vertical float, one step per BOB_INTERVAL.
BOB_INTERVAL = 0.3
BOB_OFFSETS = (0, -1, -2, -1)


# Home screen: the frames in the sprite sheet (render_frames) ...
FRAMES = ("open", "half", "shut", "flicker")
# ... and per mood the resting frame, the frames it alternates with, how often,
# and the float (seconds per step, pixel offsets).
MOODS = {
    # Nothing running: sleepy half-closed eyes, a slow float, a rare full blink.
    "calm": {"frames": ("half", "half", "half", "shut"), "every": 0.9,
             "bob": 0.6, "offsets": (0, -1, -1, 0)},
    # Working: the flame flickers, eyes open.
    "busy": {"frames": ("open", "flicker"), "every": 0.25,
             "bob": 0.3, "offsets": BOB_OFFSETS},
    # Someone waits or something failed: wide eyes, quick hops.
    "alarmed": {"frames": ("open",), "every": 1.0,
                "bob": 0.12, "offsets": (0, -2, -4, -2)},
}


def mood(counts):
    """Mood of all sessions together, from the snapshot's state counts."""
    if not counts:
        return "calm"
    if counts["waiting"] or counts["error"]:
        return "alarmed"
    if counts["working"]:
        return "busy"
    return "calm"


def render_frames(bitmap):
    """All FRAMES side by side, SIZE px each."""
    for index, frame in enumerate(FRAMES):
        render_wisp(bitmap, index * SIZE, eyes_open=frame in ("open", "flicker"),
                    shut=frame == "shut", flicker=frame == "flicker")


def render_wisp(bitmap, x_offset, eyes_open, shut=False, flicker=False):
    """Draw one frame into anything with bitmap[x, y] = value.

    Blinking closes the upper eye row; the lower row stays dark as a slit.
    shut closes both rows; flicker swaps in FLICKER_TOP.
    """
    rows = FLICKER_TOP + WISP[len(FLICKER_TOP):] if flicker else WISP
    for row, line in enumerate(rows):
        for col, char in enumerate(line):
            on = char == "#" or (char == "o" and (shut or (not eyes_open and row == 8)))
            for dy in range(SCALE):
                for dx in range(SCALE):
                    bitmap[x_offset + col * SCALE + dx, row * SCALE + dy] = 1 if on else 0
