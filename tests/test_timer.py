"""Focus timer on the board: presets, running, the end, the clock text."""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "firmware"))
import display_protocol
import focus_timer
from focus_timer import FocusTimer, clock_text


class TimerTests(unittest.TestCase):
    def test_starts_at_25_minutes(self):
        timer = FocusTimer()
        self.assertEqual(timer.minutes, 25)
        self.assertFalse(timer.running)
        self.assertEqual(timer.remaining(0), 25 * 60)
        self.assertEqual(timer.fraction(0), 1.0)

    def test_presets_stop_at_both_ends(self):
        timer = FocusTimer()
        timer.select(-99)
        self.assertEqual(timer.minutes, 1)
        timer.select(2)
        self.assertEqual(timer.minutes, 3)
        timer.select(99)
        self.assertEqual(timer.minutes, 90)

    def test_runs_down_and_finishes_once(self):
        timer = FocusTimer()
        timer.select(-99)  # 1 minute
        timer.start(100.0)
        self.assertEqual(timer.remaining(130.0), 30)
        self.assertAlmostEqual(timer.fraction(145.0), 0.25)
        self.assertFalse(timer.finished(159.9))
        self.assertTrue(timer.finished(160.0))
        self.assertFalse(timer.running)
        self.assertFalse(timer.finished(161.0))

    def test_choosing_while_running_does_not_change_the_run(self):
        timer = FocusTimer()
        timer.start(0)
        timer.select(5)
        self.assertEqual(timer.remaining(60), 24 * 60)

    def test_stop(self):
        timer = FocusTimer()
        timer.start(0)
        timer.stop()
        self.assertFalse(timer.running)
        self.assertFalse(timer.finished(10_000))
        self.assertEqual(timer.remaining(10_000), 25 * 60)

    def test_clock_text(self):
        for seconds, expected in ((0, "00:00"), (0.2, "00:01"), (59.5, "01:00"), (61, "01:01"),
                                  (25 * 60, "25:00"), (90 * 60, "90:00")):
            self.assertEqual(clock_text(seconds), expected)

    def test_texts_fit(self):
        for lang in ("en", "de"):
            for key in ("timer_title", "timer_enter", "timer_turn", "timer_start", "timer_stop",
                        "timer_done"):
                self.assertLessEqual(len(display_protocol.text(key, lang)), 20, key)
        self.assertGreater(focus_timer.BLINK_S, 0)


if __name__ == "__main__":
    unittest.main()
