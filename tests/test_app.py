"""What the macropad does (app.py), without a board: fake screens, made-up clock."""

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "firmware"))
import app
from display_protocol import PAGES

PUSH = 7


def attention(**kwargs):
    return {"session_id": "s1", "project": "web", "lines": ["a", "b"], "count": 1, "index": 0,
            "age": "4m", "latest": 1, **kwargs}


def payload(question=None, page=None):
    return {"windows": [{"label": "5h", "pct": 1, "reset": "--"}, {"label": "7d", "pct": 1, "reset": "--"}],
            "sessions": {"working": 1, "ready": 0, "waiting": 0, "error": 0, "unknown": 0},
            "attention": question, "page": page or {"name": "usage"}}


class AppTests(unittest.TestCase):
    def setUp(self):
        silent = patch("builtins.print")
        silent.start()
        self.addCleanup(silent.stop)
        self.screens, self.sent, self.inbox, self.now = Mock(), [], [], 0.0
        self.app = app.App(self.screens, self.sent.append,
                           lambda: self.inbox.pop(0) if self.inbox else None, 0.0)
        self.step(after=app.MASCOT_DURATION)  # boot screen over

    def step(self, *pressed, steps=0, released=(), after=0.05, data=None):
        self.now += after
        if data is not None:
            self.inbox.append(data)
        self.app.step(self.now, list(pressed), list(released), steps)

    def go_to(self, page):
        self.step(steps=PAGES.index(page) - self.app.page)
        self.sent.clear()

    def test_boot_screen_ends_on_the_first_page(self):
        self.screens.show.assert_called_once_with("usage")
        self.screens.boot_over.assert_called_once_with()

    def test_turning_asks_for_the_page(self):
        self.step(steps=1)
        self.assertEqual(self.sent, [{"page": "sessions"}])
        self.screens.show.assert_called_with("sessions")

    def test_keys_go_to_the_daemon_key_1_and_the_push_do_not(self):
        self.step(1, 3, PUSH)
        self.step(2, released=[3])
        self.step(released=[2])
        self.assertEqual(self.sent, [{"button": 3}, {"button": 2}, {"button": 2, "released": True}])

    def test_button_1_goes_round(self):
        self.step(data=payload(attention()))
        seen = []
        for _ in range(3):
            seen.append("question" if self.app.question_up else self.app.current_screen)
            self.step(1)
        self.assertEqual(seen, ["question", "page", "mascot"])
        self.assertTrue(self.app.question_up)

    def test_hidden_question_returns_only_when_new(self):
        self.step(data=payload(attention()))
        self.step(1)
        self.step(data=payload(attention(age="5m")))
        self.assertFalse(self.app.question_up)
        self.step(data=payload(attention(latest=2)))
        self.assertTrue(self.app.question_up)

    def test_turning_past_the_last_question_shows_the_pages(self):
        self.step(data=payload(attention(count=2)))
        self.sent.clear()
        self.step(steps=1)
        self.assertEqual(self.sent, [{"question": 1}])
        self.step(steps=1)
        self.assertFalse(self.app.question_up)

    def test_session_list_keeps_the_selection_while_it_reorders(self):
        def rows(*ids):
            return payload(page={"name": "sessions", "total": len(ids), "rows": [{"id": i} for i in ids]})

        self.go_to("sessions")
        self.step(data=rows("a", "b"))
        self.step(PUSH)
        self.step(steps=1)
        self.step(data=rows("b", "c", "a"))
        self.assertEqual(self.app.selected, 0)
        self.sent.clear()
        self.step(PUSH)
        self.assertEqual(self.sent, [{"focus": "b"}])
        self.assertIsNone(self.app.entered)

    def test_entered_page_is_left_after_a_while(self):
        self.go_to("audio")
        self.step(PUSH)
        self.step(steps=-2)
        self.assertEqual(self.sent, [{"encoder": -2}])
        self.step(after=app.MODE_TIMEOUT_S)
        self.assertIsNone(self.app.entered)

    def test_idle_wisp_uses_up_the_waking_input(self):
        self.step(after=app.IDLE_TIMEOUT_S)
        self.assertEqual(self.app.current_screen, "mascot")
        self.step(steps=1)
        self.assertEqual((self.app.current_screen, self.app.page), ("page", 0))

    def test_silence_from_the_daemon_shows_disconnected(self):
        self.step(data=payload(attention()))
        self.step(after=app.SERIAL_TIMEOUT_S)
        self.screens.disconnected.assert_called_once_with()
        self.assertFalse(self.app.question_up)
        self.assertIsNone(self.app.attention)

    def test_end_of_the_timer_blinks_until_the_next_input(self):
        self.go_to("timer")
        self.step(PUSH)
        self.step(PUSH)
        self.go_to("usage")
        self.step(after=self.app.timer.duration)
        self.assertEqual(PAGES[self.app.page], "timer")
        self.assertTrue(self.app.blink_until)
        self.step(steps=1)
        self.assertEqual(PAGES[self.app.page], "timer")  # the turn only stopped the blinking
        self.screens.hide_timer.assert_called_with(False)


if __name__ == "__main__":
    unittest.main()
