"""Regression tests without a board attached: python3 -m unittest discover -s tests -v"""

import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "firmware"))
import display_protocol
from display_protocol import (SerialParser, attention_footer, attention_lines,
                              reset_text, sessions_text, valid_payload)

spec = importlib.util.spec_from_file_location("daemon", ROOT / "mac-host-daemon/irrlicht_daemon.py")
daemon = importlib.util.module_from_spec(spec)
spec.loader.exec_module(daemon)


def session(state="waiting", session_id="test-12345678", **kwargs):
    return {"session_id": session_id, "state": state, "project_name": "irrlicht-macropad",
            "updated_at": 100, "metrics": {"question_headline": "May I continue?"}, **kwargs}


class AttentionTests(unittest.TestCase):
    def test_question_without_rate_limits(self):
        payload = daemon.build_payload([session()])
        self.assertEqual(payload["attention"]["lines"][0], "May I continue?")
        self.assertIsNone(payload["windows"][0]["pct"])
        self.assertTrue(valid_payload(payload))

    def test_old_question_does_not_trigger(self):
        for state in ("ready", "working", "error", "unknown"):
            self.assertIsNone(daemon.build_payload([session(state)])["attention"])

    def test_waiting_without_headline(self):
        # The daemon sends empty strings; the board shows a localized fallback.
        payload = daemon.build_payload([session(metrics={})])
        self.assertEqual(payload["attention"]["lines"], ["", ""])
        self.assertTrue(valid_payload(payload))
        self.assertEqual(attention_lines(payload["attention"], "en")[1], "Check the Mac")
        self.assertEqual(attention_lines(payload["attention"], "de")[1], "Bitte am Mac ansehen")

    def test_empty_project_and_question_fall_back_on_board(self):
        attention = {"session_id": "abc12345", "project": "", "lines": ["", ""], "count": 1,
                     "index": 0, "age": "4m", "latest": 100}
        payload = daemon.build_payload([])
        payload["attention"] = attention
        self.assertTrue(valid_payload(payload))
        self.assertEqual(attention_lines(attention, "en"),
                         ["Unknown project", "Check the Mac", "", "waiting 4m"])
        self.assertEqual(attention_lines(attention, "de")[:2],
                         ["Unbekanntes Projekt", "Bitte am Mac ansehen"])
        attention = dict(attention, project="demo", lines=["Proceed?", ""])
        self.assertEqual(attention_lines(attention, "en")[:3], ["demo", "Proceed?", ""])

    def test_multiple_sessions_oldest_first_and_deduplicated(self):
        older = session(session_id="older", waiting_start_time=1)
        newer = session(session_id="newer", waiting_start_time=2)
        attention = daemon.build_attention([newer, older, older])
        self.assertEqual(attention["session_id"], "older")
        self.assertEqual(attention["count"], 2)
        self.assertEqual(daemon.build_attention([newer])["session_id"], "newer")

    def test_wait_does_not_expire_just_because_user_takes_time(self):
        self.assertIsNotNone(daemon.build_attention([session(waiting_start_time=1)]))

    def test_rate_limit_selection_independent_from_question(self):
        working = session("working", session_id="other", metrics={"rate_limit": {
            "sampled_at": 200, "windows": [{"window_minutes": 10080, "used_percent": 30, "resets_at": 200},
                                           {"window_minutes": 300, "used_percent": 20, "resets_at": 200}]}})
        payload = daemon.build_payload([working, session()], now=150)  # before the reset at 200
        self.assertEqual([w["pct"] for w in payload["windows"]], [20, 30])
        self.assertEqual(payload["attention"]["session_id"], "test-12345678")
        self.assertTrue(valid_payload(payload))

    def test_missing_5h_is_not_mislabeled_7d(self):
        data = session(metrics={"rate_limit": {"windows": [
            {"window_minutes": 10080, "used_percent": 12, "resets_at": 200}]}})
        payload = daemon.build_payload([data], now=150)
        self.assertEqual([w["pct"] for w in payload["windows"]], [None, 12])

    def test_text_is_bounded_ascii(self):
        payload = daemon.build_payload([session(project_name="Übermäßig langes Projekt 🚀", metrics={
            "question_headline": "Möchtest du prüfen, ob wir diese Änderung wirklich jetzt ausrollen sollen?\nJa?"})])
        self.assertTrue(valid_payload(payload))
        self.assertTrue(payload["attention"]["lines"][1].endswith("..."))
        for lang in ("en", "de"):
            self.assertLessEqual(len(attention_footer(payload["attention"], lang)), 20)
        many = dict(payload["attention"], count=150, index=149, age="99d")
        self.assertEqual(attention_footer(many, "de"), "wartet 99d   150/150")
        huge = dict(many, count=10**6, index=10**6 - 1)
        self.assertEqual(len(attention_footer(huge, "en")), 20)

    def test_empty_sessions_explicitly_clear_attention(self):
        payload = daemon.build_payload([])
        self.assertIn("attention", payload)
        self.assertIsNone(payload["attention"])
        self.assertTrue(valid_payload(payload))

    def test_api_snapshot(self):
        response = io.BytesIO(json.dumps({"groups": [{"agents": [session()]}]}).encode())
        with patch.object(daemon, "urlopen", return_value=response):
            self.assertEqual(len(daemon.load_instances()), 1)

    def test_api_failure_is_not_an_empty_snapshot(self):
        with patch.object(daemon, "urlopen", side_effect=OSError("offline")):
            with self.assertRaises(OSError):
                daemon.load_instances()
        with patch.object(daemon, "urlopen", return_value=io.BytesIO(b'{}')):
            with self.assertRaises(ValueError):
                daemon.load_instances()


class QuestionQueueTests(unittest.TestCase):
    NOW = 10_000

    def queue(self, index=0):
        instances = [session(session_id="new", waiting_start_time=self.NOW - 60),
                     session(session_id="old", waiting_start_time=self.NOW - 7200),
                     session("working", session_id="busy"),
                     session(session_id="mid", waiting_start_time=self.NOW - 600)]
        return daemon.build_attention(instances, index, self.NOW)

    def test_oldest_first_with_age_and_position(self):
        shown = [(a["session_id"], a["age"], a["index"]) for a in map(self.queue, range(3))]
        self.assertEqual(shown, [("old", "2h", 0), ("mid", "10m", 1), ("new", "1m", 2)])
        self.assertEqual(self.queue()["count"], 3)

    def test_index_is_clamped(self):
        self.assertEqual(self.queue(9)["session_id"], "new")
        self.assertEqual(self.queue(9)["index"], 2)

    def test_latest_is_the_newest_wait_whatever_is_shown(self):
        self.assertEqual({self.queue(i)["latest"] for i in range(3)}, {self.NOW - 60})
        self.assertEqual(daemon.build_attention([session(metrics={})], 0, self.NOW)["latest"], 100)
        self.assertEqual(daemon.build_attention([{"session_id": "x", "state": "waiting"}],
                                                0, self.NOW)["age"], "--")

    def test_board_accepts_and_rejects(self):
        payload = daemon.build_payload([session(waiting_start_time=5)], question=4)
        self.assertTrue(valid_payload(payload))
        for change in ({"index": 1}, {"index": -1}, {"age": "12345"}, {"latest": -1},
                       {"latest": 1.5}, {"index": None}):
            broken = copy.deepcopy(payload)
            broken["attention"].update(change)
            self.assertFalse(valid_payload(broken), change)

    def test_footer(self):
        one = {"age": "4m", "count": 1, "index": 0}
        self.assertEqual(attention_footer(one, "en"), "waiting 4m")
        self.assertEqual(attention_footer(dict(one, count=3, index=1), "en"), "waiting 4m       2/3")
        self.assertEqual(attention_footer(dict(one, count=3, index=1), "de"), "wartet 4m        2/3")

    def test_news(self):
        old = {"latest": 100}
        self.assertTrue(display_protocol.attention_is_news(None, old))
        self.assertTrue(display_protocol.attention_is_news(old, {"latest": 101}))
        self.assertFalse(display_protocol.attention_is_news(old, {"latest": 100}))  # browsing, age
        self.assertFalse(display_protocol.attention_is_news(old, {"latest": 50}))  # newest answered
        self.assertFalse(display_protocol.attention_is_news(old, None))

    def test_question_events(self):
        daemon.current_question = 0
        events, _ = daemon.parse_events(b'{"question": 2}\n{"question": -1}\n{"question": "1"}\n')
        self.assertEqual(events, [{"question": 2}])
        self.assertTrue(daemon.handle_events(events))
        self.assertFalse(daemon.handle_events(events))
        self.assertEqual(daemon.current_question, 2)
        daemon.current_question = 0


class SessionSummaryTests(unittest.TestCase):
    def test_counts_all_states_without_rate_limits(self):
        instances = [session(state, session_id=str(index)) for index, state in enumerate(
            ("working", "working", "working", "ready", "ready", "waiting", "error", "unexpected"))]
        payload = daemon.build_payload(instances)
        self.assertEqual(payload["sessions"], {
            "working": 3, "ready": 2, "waiting": 1, "error": 1, "unknown": 1})
        self.assertNotIn("context", payload)
        self.assertTrue(valid_payload(payload))
        self.assertEqual(payload["attention"]["count"], 1)

    def test_duplicate_ids_count_once(self):
        data = session("working")
        counts = daemon.build_session_counts([data, data])
        self.assertEqual(counts["working"], 1)

    def test_ready_means_ready_not_task_completed(self):
        counts = daemon.build_session_counts([
            session("working", session_id="a"), session("ready", session_id="b")])
        self.assertEqual(sessions_text(counts, "en"), "1 working, 1 ready")
        self.assertEqual(sessions_text(counts, "de"), "1 arbeitet, 1 bereit")

    def test_zero_sessions_and_missing_counts_are_distinct(self):
        self.assertEqual(sessions_text(daemon.build_session_counts([]), "en"), "No sessions")
        self.assertEqual(sessions_text(daemon.build_session_counts([]), "de"), "Keine Sessions")
        self.assertEqual(sessions_text(None, "en"), "Sessions: --")

    def test_errors_and_unknown_states_visible(self):
        counts = daemon.build_session_counts([session("working", session_id="a"), session("error")])
        self.assertEqual(sessions_text(counts, "en"), "1 error, 1 busy")
        self.assertEqual(sessions_text(counts, "de"), "1 Fehler, 1 aktiv")
        counts = daemon.build_session_counts([session("unexpected")])
        self.assertEqual(sessions_text(counts, "en"), "1 unknown, 0 busy")
        self.assertEqual(sessions_text(counts, "de"), "1 unklar, 0 aktiv")

    def test_summary_always_fits_twenty_characters(self):
        for lang in ("en", "de"):
            for number in (0, 1, 9, 10, 99, 100, 10000):
                for state in ("ready", "waiting", "error", "unknown"):
                    counts = daemon.build_session_counts([])
                    counts["working"] = number
                    counts[state] = number
                    text = sessions_text(counts, lang)
                    self.assertLessEqual(len(text), 20, text)
                    self.assertTrue(text.isascii())

    def test_every_oled_string_fits_and_exists_in_both_languages(self):
        en, de = display_protocol.STRINGS["en"], display_protocol.STRINGS["de"]
        self.assertEqual(set(en), set(de))
        for strings in (en, de):
            for value in strings.values():
                self.assertLessEqual(len(value), 20, value)
                self.assertTrue(value.isascii(), value)

    def test_reset_weekday_translated_on_board(self):
        self.assertEqual(reset_text("Th 19:00", "de"), "Do 19:00")
        self.assertEqual(reset_text("Su 08:15", "de"), "So 08:15")
        self.assertEqual(reset_text("Tu", "de"), "Di")
        self.assertEqual(reset_text("Th 19:00", "en"), "Th 19:00")
        for value in ("16:50", "--", "Thu 19:00", ""):
            self.assertEqual(reset_text(value, "de"), value)

    def test_language_from_settings_defaults_to_english(self):
        with patch.dict(os.environ, {"MACROPAD_LANG": "de"}):
            self.assertEqual(display_protocol.detect_language(), "de")
        for value in ("fr", ""):
            with patch.dict(os.environ, {"MACROPAD_LANG": value}):
                self.assertEqual(display_protocol.detect_language(), "en")
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(display_protocol.detect_language(), "en")

    def test_invalid_counts_rejected(self):
        for value in (None, [], {}, {"working": 1}):
            payload = daemon.build_payload([])
            payload["sessions"] = value
            self.assertFalse(valid_payload(payload))
        for state in ("working", "ready", "waiting", "error", "unknown"):
            for value in (-1, True, "3", 1.5):
                payload = daemon.build_payload([])
                payload["sessions"][state] = value
                self.assertFalse(valid_payload(payload))

    def test_legacy_context_host_keeps_usage_but_not_context_display(self):
        payload = daemon.build_payload([])
        del payload["sessions"]
        payload["context"] = {"pct": 50, "state": "safe"}
        self.assertTrue(valid_payload(payload))
        self.assertEqual(sessions_text(payload.get("sessions"), "en"), "Sessions: --")


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.payload = daemon.build_payload([session()])
        self.line = json.dumps(self.payload).encode() + b"\n"
        self.parser = SerialParser()

    def test_fragmented_line(self):
        self.assertIsNone(self.parser.feed(self.line[:25]))
        self.assertEqual(self.parser.feed(self.line[25:]), self.payload)

    def test_last_valid_snapshot_wins(self):
        clear = daemon.build_payload([])
        line = json.dumps(clear).encode() + b"\n"
        self.assertEqual(self.parser.feed(self.line + line), clear)

    def test_invalid_json_utf8_and_shapes_ignored(self):
        for line in (b'[]\n', b'null\n', b'{}\n', b'broken\n', b'\xff\n'):
            self.assertIsNone(self.parser.feed(line))
        self.assertEqual(self.parser.feed(self.line), self.payload)

    def test_invalid_fields(self):
        for field, value in (("count", 0), ("count", True), ("lines", ["only one"]),
                             ("project", "x" * 21), ("session_id", "")):
            payload = copy.deepcopy(self.payload)
            payload["attention"][field] = value
            self.assertFalse(valid_payload(payload))
        self.payload["windows"][0]["pct"] = 500
        self.assertFalse(valid_payload(self.payload))

    def test_old_daemon_compatible(self):
        del self.payload["attention"]
        self.assertTrue(valid_payload(self.payload))

    def test_oversized_line_drops_until_newline_then_recovers(self):
        self.assertIsNone(self.parser.feed(b"x" * 2049))
        self.assertEqual(self.parser.buffer, b"")
        self.assertIsNone(self.parser.feed(self.line))  # suffix of oversized line
        self.assertEqual(self.parser.feed(self.line), self.payload)

    def test_valid_line_not_lost_to_following_invalid_line(self):
        self.assertEqual(self.parser.feed(self.line + b'{}\n'), self.payload)


if __name__ == "__main__":
    unittest.main()
