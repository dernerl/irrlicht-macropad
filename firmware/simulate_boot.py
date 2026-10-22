#!/usr/bin/env python3
"""Render the boot screen on a desktop, without a board.

    python3 firmware/simulate_boot.py [out.png]

Uses the same sprite and layout as the firmware (boot_screen.py). The title
is drawn with Menlo (macOS), so its glyphs only approximate terminalio;
position and size match. Needs `magick` (ImageMagick).
"""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boot_screen  # noqa: E402

WIDTH, HEIGHT, ZOOM = 128, 64, 6


class Grid:
    def __init__(self, width, height):
        self.width = width
        self.pixels = [[0] * width for _ in range(height)]

    def __setitem__(self, xy, value):
        x, y = xy
        self.pixels[y][x] = value


def frame(eyes_open):
    sheet = Grid(boot_screen.SIZE, boot_screen.SIZE)
    boot_screen.render_wisp(sheet, 0, eyes_open)
    screen = Grid(WIDTH, HEIGHT)
    for y, row in enumerate(sheet.pixels):
        for x, value in enumerate(row):
            screen[boot_screen.X + x, boot_screen.Y + y] = value
    return screen


def write_png(screen, path):
    pbm = "P1\n{} {}\n".format(WIDTH, HEIGHT) + "\n".join(
        " ".join(str(v) for v in row) for row in screen.pixels)
    # terminalio glyphs are 6x12 px; scale the title to match.
    draw = []
    for title, y in boot_screen.TITLE_LINES:
        draw += ["-annotate", "+{}+{}".format(boot_screen.TITLE_X * ZOOM, (y + 10) * ZOOM), title]
    subprocess.run(["magick", "pbm:-", "-negate", "-scale", "{}%".format(ZOOM * 100),
                    "-fill", "white", "-font", "/System/Library/Fonts/Menlo.ttc",
                    "-pointsize", str(10 * ZOOM),
                    *draw, str(path)], input=pbm.encode(), check=True)


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "boot.png")
    write_png(frame(eyes_open=True), out)
    write_png(frame(eyes_open=False), out.with_name(out.stem + "-blink" + out.suffix))
    print("Wrote", out)
