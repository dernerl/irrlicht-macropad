"""Home screen: the wisp's mood, its frames, the clock and the counts."""

import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "firmware"))
import boot_screen
from display_protocol import count_text, valid_payload

spec = importlib.util.spec_from_file_location("daemon", ROOT / "mac-host-daemon/irrlicht_daemon.py")
daemon = importlib.util.module_from_spec(spec)
spec.loader.exec_module(daemon)


def counts(**kwargs):
    base = {"working": 0, "ready": 0, "waiting": 0, "error": 0, "unknown": 0}
    base.update(kwargs)
    return base


class MoodTests(unittest.TestCase):
    def test_mood_follows_the_states(self):
        self.assertEqual(boot_screen.mood(None), "calm")
        self.assertEqual(boot_screen.mood(counts()), "calm")
        self.assertEqual(boot_screen.mood(counts(ready=3, unknown=1)), "calm")
        self.assertEqual(boot_screen.mood(counts(working=2, ready=1)), "busy")
        self.assertEqual(boot_screen.mood(counts(working=2, waiting=1)), "alarmed")
        self.assertEqual(boot_screen.mood(counts(error=1)), "alarmed")

    def test_every_mood_uses_known_frames(self):
        for name, spec_ in boot_screen.MOODS.items():
            self.assertTrue(set(spec_["frames"]) <= set(boot_screen.FRAMES), name)
            self.assertGreater(spec_["every"], 0.05, name)  # slower than the main loop
            self.assertGreater(spec_["bob"], 0.05, name)
            # The wisp floats inside the 64 px screen.
            for offset in spec_["offsets"]:
                self.assertGreaterEqual(boot_screen.Y + offset, 0, name)
                self.assertLessEqual(boot_screen.Y + offset + boot_screen.SIZE, 64, name)


class FrameTests(unittest.TestCase):
    def setUp(self):
        self.sheet = {}
        boot_screen.render_frames(self.sheet)

    def frame(self, name):
        x0 = boot_screen.FRAMES.index(name) * boot_screen.SIZE
        return [[self.sheet[x0 + x, y] for x in range(0, boot_screen.SIZE, boot_screen.SCALE)]
                for y in range(0, boot_screen.SIZE, boot_screen.SCALE)]

    def test_sheet_is_complete(self):
        self.assertEqual(len(self.sheet), boot_screen.SIZE ** 2 * len(boot_screen.FRAMES))

    def test_open_frame_is_the_logo_sprite(self):
        logo = [[1 if c == "#" else 0 for c in row] for row in boot_screen.WISP]
        self.assertEqual(self.frame("open"), logo)

    def test_eyes(self):
        eye_rows = lambda name: (self.frame(name)[8][4], self.frame(name)[9][4])  # noqa: E731
        self.assertEqual(eye_rows("open"), (0, 0))
        self.assertEqual(eye_rows("half"), (1, 0))  # the boot screen's blink
        self.assertEqual(eye_rows("shut"), (1, 1))
        self.assertEqual(eye_rows("flicker"), (0, 0))

    def test_flicker_changes_only_the_flame(self):
        open_, flicker = self.frame("open"), self.frame("flicker")
        changed = [y for y in range(16) if open_[y] != flicker[y]]
        self.assertTrue(changed)
        self.assertLess(max(changed), len(boot_screen.FLICKER_TOP))
        self.assertTrue(all(len(row) == 16 for row in boot_screen.FLICKER_TOP))

    def test_old_call_still_draws_the_boot_frames(self):
        sheet = {}
        boot_screen.render_wisp(sheet, 0, eyes_open=False)
        x0 = boot_screen.FRAMES.index("half") * boot_screen.SIZE
        self.assertEqual(sheet, {(x - x0, y): v for (x, y), v in self.sheet.items()
                                 if x0 <= x < x0 + boot_screen.SIZE})


class ClockAndCountTests(unittest.TestCase):
    def test_daemon_sends_the_clock(self):
        payload = daemon.build_payload([], now=1_800_000_000)
        expected = daemon.datetime.fromtimestamp(1_800_000_000).strftime("%H:%M")
        self.assertEqual(payload["clock"], expected)
        self.assertTrue(valid_payload(payload))

    def test_board_checks_the_clock(self):
        payload = daemon.build_payload([])
        payload["clock"] = "12:345"
        self.assertFalse(valid_payload(payload))
        del payload["clock"]
        self.assertTrue(valid_payload(payload))  # an older daemon without clock

    def test_counts_fit_two_characters(self):
        self.assertEqual([count_text(v) for v in (None, 0, 7, 99, 150)], ["-", "0", "7", "99", "99"])


if __name__ == "__main__":
    unittest.main()
