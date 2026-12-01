"""Focus timer: runs on the board alone, the Mac knows nothing about it.

Hardware-free, so tests can drive it with made-up clocks. Must sit next to
code.py on MACROPAD.
"""

PRESETS = (1, 2, 3, 5, 10, 15, 20, 25, 30, 45, 60, 90)  # minutes
DEFAULT = 25
BLINK_S = 60  # how long the end blinks without input


class FocusTimer:
    def __init__(self):
        self.choice = PRESETS.index(DEFAULT)
        self.started = None  # monotonic start, None = not running
        self.duration = 0  # seconds of the running timer

    @property
    def minutes(self):
        return PRESETS[self.choice]

    def select(self, steps):
        """Turn through the presets; stops at both ends."""
        self.choice = max(0, min(len(PRESETS) - 1, self.choice + steps))

    def start(self, now):
        self.started = now
        self.duration = self.minutes * 60

    def stop(self):
        self.started = None

    @property
    def running(self):
        return self.started is not None

    def remaining(self, now):
        """Seconds left, 0 when over; the chosen duration while not running."""
        if not self.running:
            return self.minutes * 60
        return max(0, self.duration - (now - self.started))

    def fraction(self, now):
        """Share of the time still left, 1.0 .. 0.0."""
        if not self.running or not self.duration:
            return 1.0
        return self.remaining(now) / self.duration

    def finished(self, now):
        """True once, when a running timer has reached zero; it then stops."""
        if self.running and self.remaining(now) <= 0:
            self.stop()
            return True
        return False


def clock_text(seconds):
    """mm:ss, rounded up so that 00:00 only shows at the very end."""
    seconds = int(seconds + 0.999)
    return "{:02d}:{:02d}".format(seconds // 60, seconds % 60)
