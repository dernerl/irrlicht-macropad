"""Boot screen: the project's own 16x16 will-o'-the-wisp (docs/adr/0006).

Hardware-free, so firmware/simulate_boot.py renders exactly the same frames
on a desktop. Must sit next to code.py on CIRCUITPY.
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


def render_wisp(bitmap, x_offset, eyes_open):
    """Draw one frame into anything with bitmap[x, y] = value.

    Blinking closes the upper eye row; the lower row stays dark as a slit.
    """
    for row, line in enumerate(WISP):
        for col, char in enumerate(line):
            on = char == "#" or (char == "o" and not eyes_open and row == 8)
            for dy in range(SCALE):
                for dx in range(SCALE):
                    bitmap[x_offset + col * SCALE + dx, row * SCALE + dy] = 1 if on else 0
