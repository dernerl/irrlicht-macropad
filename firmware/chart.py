"""The 5-hour usage curve of the forecast page.

Hardware-free like icons.py, so tests can draw into a fake bitmap on a desktop.
Must sit next to code.py on MACROPAD.
"""

WIDTH = 120  # px; the page dots sit right of it
HEIGHT = 38
BUCKETS = 60  # one point per 5 minutes of the 5-hour window
BUCKET_PX = WIDTH // BUCKETS


def y_of(pct):
    """0 % on the bottom row, 100 % on the top row."""
    return HEIGHT - 1 - round(min(100, max(0, pct)) * (HEIGHT - 1) / 100)


def vertical(bitmap, x, y0, y1, step=1):
    for y in range(min(y0, y1), max(y0, y1) + 1, step):
        bitmap[x, y] = 1


def plot(bitmap, points, now, end, pct):
    """Draw the window into bitmap (WIDTH x HEIGHT, needs fill() and [x, y]).

    points: BUCKETS values 0..100, -1 = no sample; now: bucket of the present;
    end: projected percentage at the reset, -1 = no projection; pct: now,
    None = no 5-hour value at all (then only the frame, no "now" line).
    """
    bitmap.fill(0)
    for x in range(0, WIDTH, 4):  # 100 % line, dotted
        bitmap[x, 0] = 1
    for x in range(WIDTH):  # 0 % baseline
        bitmap[x, HEIGHT - 1] = 1
    now_x = now * BUCKET_PX + BUCKET_PX - 1
    if pct is not None:
        vertical(bitmap, now_x, 0, HEIGHT - 1, step=3)  # "now", dotted

    previous = None
    for index, value in enumerate(points):
        if value < 0:
            previous = None
            continue
        y = y_of(value)
        for x in range(index * BUCKET_PX, (index + 1) * BUCKET_PX):
            vertical(bitmap, x, y if previous is None else previous, y)
            previous = y

    if end >= 0 and pct is not None and now_x < WIDTH - 1:
        # Dashed straight line from the present value to the projected end.
        y0, y1 = y_of(pct), y_of(end)
        span = WIDTH - 1 - now_x
        for x in range(now_x + 1, WIDTH):
            if (x - now_x) % 4 < 2:
                bitmap[x, round(y0 + (y1 - y0) * (x - now_x) / span)] = 1
