"""8x8 state icons for session rows and the page dots.

Hardware-free like boot_screen.py, so tests and tools/make_assets.py can use
them on a desktop. Must sit next to code.py on MACROPAD.
"""

SIZE = 8

# "#" = pixel on. Shapes follow the summary line: working fills, waiting asks,
# ready ticks, error warns, unknown stays a dot.
STATE_ICONS = {
    "working": [
        "..####..",
        ".######.",
        "########",
        "########",
        "########",
        "########",
        ".######.",
        "..####..",
    ],
    "waiting": [
        "..####..",
        ".##..##.",
        ".....##.",
        "....##..",
        "...##...",
        "...##...",
        "........",
        "...##...",
    ],
    "ready": [
        "........",
        ".......#",
        "......##",
        ".....##.",
        "#...##..",
        "##.##...",
        ".###....",
        "..#.....",
    ],
    "error": [
        "...##...",
        "...##...",
        "...##...",
        "...##...",
        "...##...",
        "........",
        "...##...",
        "...##...",
    ],
    "unknown": [
        "........",
        "........",
        "........",
        "...##...",
        "...##...",
        "........",
        "........",
        "........",
    ],
}
ICON_ORDER = ("working", "waiting", "ready", "error", "unknown")

# Page dots: a vertical column at the right edge (x 125-127 is free on every
# page). One 3x3 cell per page with 1 px gaps: the current page fills its
# cell, the others show only the centre pixel. Below it, from TIMER_Y, a
# running focus timer shows its remaining time as a shrinking bar.
DOT = 3
DOT_GAP = 1
DOTS_X = 125
DOTS_Y = 20
TIMER_Y = 46
TIMER_HEIGHT = 18


def render_icons(bitmap):
    """All icons side by side as tiles (ICON_ORDER), into bitmap[x, y]. A
    selected row inverts them through its palette, not through the pixels."""
    for tile, state in enumerate(ICON_ORDER):
        for y, line in enumerate(STATE_ICONS[state]):
            for x, char in enumerate(line):
                bitmap[tile * SIZE + x, y] = 1 if char == "#" else 0


def dot_positions(count):
    """Top-left corner of every page dot cell."""
    return [(DOTS_X, DOTS_Y + index * (DOT + DOT_GAP)) for index in range(count)]
