"""Pages turned with the encoder: protocol, session list, page events."""

import copy
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "firmware"))
import display_protocol
import icons
from display_protocol import (detail_header, detail_last_line, page_data, scroll_start,
                              session_row_text, sessions_header, valid_page, valid_payload)

spec = importlib.util.spec_from_file_location("daemon", ROOT / "mac-host-daemon/irrlicht_daemon.py")
daemon = importlib.util.module_from_spec(spec)
spec.loader.exec_module(daemon)

NOW = 1_000_000


def agent(session_id, state, project="proj", **times):
    return {"session_id": session_id, "state": state, "project_name": project,
            "first_seen": NOW - 9000, "updated_at": NOW - 60, **times}


def row(**kwargs):
    return {"id": "abc", "state": "working", "name": "proj", "age": "3m", **kwargs}


class SharedConstantsTests(unittest.TestCase):
    def test_daemon_and_board_agree(self):
        self.assertEqual(daemon.PAGES, display_protocol.PAGES)
        self.assertEqual(daemon.MAX_SESSION_ROWS, display_protocol.MAX_SESSION_ROWS)
        self.assertEqual(daemon.MAX_LINE_BYTES, display_protocol.MAX_LINE_BYTES)
        self.assertEqual(set(daemon.STATE_RANK), set(display_protocol.SESSION_STATES))

    def test_every_state_has_an_8x8_icon(self):
        self.assertEqual(set(icons.ICON_ORDER), set(display_protocol.SESSION_STATES))
        for state, lines in icons.STATE_ICONS.items():
            self.assertEqual(len(lines), icons.SIZE, state)
            self.assertTrue(all(len(line) == icons.SIZE for line in lines), state)

    def test_page_dots_fit_the_right_edge(self):
        positions = icons.dot_positions(len(display_protocol.PAGES))
        for x, y in positions:
            self.assertLessEqual(x + icons.DOT, 128)
            self.assertGreaterEqual(y, 0)
            # Above the timer bar that shares the column.
            self.assertLessEqual(y + icons.DOT, icons.TIMER_Y - 1)
        self.assertLessEqual(icons.TIMER_Y + icons.TIMER_HEIGHT, 64)

    def test_right_edge_is_free_on_every_page(self):
        # The widest texts end before the dot column at x 125.
        code = (ROOT / "firmware/screens.py").read_text(encoding="utf-8")
        self.assertIn("PCT_X = 98", code)
        self.assertLessEqual(98 + len("100%") * 6, icons.DOTS_X - 2)  # usage percentage
        self.assertLessEqual(1 + 20 * 6, icons.DOTS_X - 2)  # 20-character rows from x 1

    def test_icon_sheet_renders(self):
        sheet = {}
        icons.render_icons(sheet)
        self.assertEqual(len(sheet), icons.SIZE * icons.SIZE * len(icons.ICON_ORDER))


class PageProtocolTests(unittest.TestCase):
    def test_pages_without_data(self):
        for name in ("usage", "audio"):
            self.assertTrue(valid_page({"name": name}))

    def test_session_page(self):
        self.assertTrue(valid_page({"name": "sessions", "total": 1, "rows": [row()]}))
        self.assertTrue(valid_page({"name": "sessions", "total": 0, "rows": []}))
        self.assertTrue(valid_page({"name": "sessions", "total": 20, "rows": [row()] * 8}))

    def test_broken_pages(self):
        good = {"name": "sessions", "total": 1, "rows": [row()]}
        for change in ({"name": "weather"}, {"total": 0}, {"total": "1"}, {"rows": None},
                       {"rows": [row()] * 9}, {"rows": [row(state="busy")]},
                       {"rows": [row(id="")]}, {"rows": [row(name="x" * 21)]},
                       {"rows": [row(age="12345")]}, {"rows": [row(name="Grüße")]},
                       {"rows": ["abc"]}):
            page = dict(good, **change)
            self.assertFalse(valid_page(page), change)
        self.assertFalse(valid_page(None))

    def test_broken_page_drops_the_whole_line(self):
        payload = daemon.build_payload([], "sessions")
        self.assertTrue(valid_payload(payload))
        payload["page"] = {"name": "weather"}
        self.assertFalse(valid_payload(payload))

    def test_line_without_page_still_valid(self):
        payload = daemon.build_payload([])
        del payload["page"]
        self.assertTrue(valid_payload(payload))

    def test_page_data_only_for_the_asked_page(self):
        payload = {"page": {"name": "sessions", "total": 0, "rows": []}}
        self.assertIsNotNone(page_data(payload, "sessions"))
        self.assertIsNone(page_data(payload, "audio"))
        self.assertIsNone(page_data({}, "sessions"))


class RowTextTests(unittest.TestCase):
    def test_name_and_age_fill_18_characters(self):
        self.assertEqual(session_row_text(row(name="irrlicht-macropad", age="23m")),
                         "irrlicht-macr  23m")
        self.assertEqual(session_row_text(row(name="a", age="2h")), "a" + " " * 15 + "2h")
        for name in ("", "a", "x" * 20):
            self.assertEqual(len(session_row_text(row(name=name, age="99d"), "de")), 18)

    def test_missing_name_gets_fallback(self):
        self.assertTrue(session_row_text(row(name=""), "en").startswith("Unknown proje"))

    def test_header(self):
        self.assertEqual(sessions_header(None, "en"), "SESSIONS")
        self.assertEqual(sessions_header(5, "de"), "SESSIONS 5")

    def test_scroll_keeps_selection_visible(self):
        self.assertEqual([scroll_start(i, 4) for i in range(8)], [0, 0, 0, 0, 1, 2, 3, 4])


class SessionRowsTests(unittest.TestCase):
    def rows(self, instances):
        return daemon.build_session_rows(instances, NOW)

    def test_age_text(self):
        for seconds, expected in ((0, "0m"), (59, "0m"), (60, "1m"), (3599, "59m"), (3600, "1h"),
                                  (86399, "23h"), (86400, "1d"), (10**9, "99d"), (-5, "0m")):
            self.assertEqual(daemon.age_text(seconds), expected)

    def test_urgent_first_then_oldest(self):
        page = self.rows([
            agent("ready", "ready"),
            agent("work-new", "working", autonomy_span_start=NOW - 60),
            agent("wait", "waiting", waiting_start_time=NOW - 240),
            agent("work-old", "working", autonomy_span_start=NOW - 600),
            agent("err", "error"),
            agent("odd", "compacting"),
        ])
        self.assertEqual([r["id"] for r in page["rows"]],
                         ["wait", "err", "work-old", "work-new", "odd", "ready"])
        self.assertEqual([r["age"] for r in page["rows"][:4]], ["4m", "1m", "10m", "1m"])
        self.assertEqual(page["rows"][4]["state"], "unknown")

    def test_age_counts_from_the_current_state(self):
        page = self.rows([agent("w", "waiting", waiting_start_time=NOW - 7200)])
        self.assertEqual(page["rows"][0]["age"], "2h")
        page = self.rows([{"session_id": "x", "state": "ready"}])
        self.assertEqual(page["rows"][0]["age"], "--")

    def test_at_most_8_rows_but_full_total(self):
        page = self.rows([agent(str(i), "ready") for i in range(11)])
        self.assertEqual(len(page["rows"]), 8)
        self.assertEqual(page["total"], 11)

    def test_duplicate_ids_count_once(self):
        self.assertEqual(self.rows([agent("a", "ready"), agent("a", "ready")])["total"], 1)

    def test_names_are_ascii_and_uncut(self):
        page = self.rows([agent("a", "ready", project="Büro-Steuer…"), agent("b", "ready", project=None)])
        self.assertEqual([r["name"] for r in page["rows"]], ["Buero-Steuer...", ""])
        self.assertTrue(valid_page(page))

    def test_board_accepts_the_daemon_line(self):
        instances = [agent(str(i) * 36, "working", project="p" * 40) for i in range(10)]
        payload = daemon.build_payload(instances, "sessions")
        self.assertTrue(valid_payload(payload))

    def test_oversized_line_loses_rows_not_the_line(self):
        # 160-character ids are allowed but would push 8 rows past 2048 bytes.
        instances = [agent("x" * 159 + str(i), "ready", project="p" * 20) for i in range(8)]
        payload = daemon.build_payload(instances, "sessions")
        payload["attention"] = {"session_id": "y" * 160, "project": "p", "lines": ["a", "b"], "count": 1,
                                "index": 0, "age": "4m", "latest": 100}
        line = daemon.encode_line(copy.deepcopy(payload))
        self.assertLessEqual(len(line.encode()), display_protocol.MAX_LINE_BYTES)
        parser = display_protocol.SerialParser()
        parsed = parser.feed(line.encode())
        self.assertIsNotNone(parsed)
        self.assertLess(len(parsed["page"]["rows"]), 8)


def detail(**kwargs):
    page = {"name": "detail", "index": 0, "total": 2, "id": "abc", "state": "working",
            "age": "3m", "project": "proj", "meta": "main opus-5.5 auto",
            "lines": ["fix the bug", ""], "error": "", "ctx": 31, "warn": False}
    page.update(kwargs)
    return page


class DetailPageTests(unittest.TestCase):
    def build(self, instances, index=0):
        return daemon.build_detail(instances, index, NOW)

    def test_board_accepts_detail(self):
        self.assertTrue(valid_page(detail()))
        self.assertTrue(valid_page({"name": "detail", "index": 0, "total": 0}))

    def test_broken_detail(self):
        for change in ({"index": 2}, {"index": -1}, {"total": "2"}, {"ctx": 101}, {"warn": 1},
                       {"meta": "x" * 21}, {"lines": ["a"]}, {"error": "x" * 19}, {"state": "busy"},
                       {"project": None}):
            self.assertFalse(valid_page(detail(**change)), change)
        self.assertFalse(valid_page({"name": "detail", "index": 1, "total": 0}))
        page = detail()
        del page["ctx"]
        self.assertFalse(valid_page(page))

    def test_header_and_last_line(self):
        self.assertEqual(detail_header(detail(index=2, total=5, project="irrlicht-macropad")),
                         "irrlicht-macro 3/5")
        self.assertEqual(len(detail_header(detail(index=9, total=10, project="x" * 20))), 18)
        self.assertTrue(detail_header(detail(project=""), "en").startswith("Unknown"))
        self.assertEqual(detail_last_line(detail(lines=["a", "b"])), "b")
        self.assertEqual(detail_last_line(detail(error="server_error")), "! server_error")

    def test_same_order_as_the_list(self):
        instances = [agent("r", "ready"), agent("w", "waiting", waiting_start_time=NOW - 60),
                     agent("x", "working", autonomy_span_start=NOW - 60)]
        ids = [r["id"] for r in daemon.build_session_rows(instances, NOW)["rows"]]
        self.assertEqual([self.build(instances, i)["id"] for i in range(3)], ids)

    def test_index_is_clamped(self):
        page = self.build([agent("a", "ready"), agent("b", "ready")], 7)
        self.assertEqual((page["index"], page["total"]), (1, 2))
        self.assertEqual(self.build([], 3), {"name": "detail", "index": 0, "total": 0})

    def test_fields_from_irrlicht(self):
        data = agent("a", "working", project="Büro", git_branch="feature/pages",
                     autonomy_span_start=NOW - 120,
                     metrics={"model_name": "claude-opus-5-5", "permission_mode": "acceptEdits",
                              "task_summary": "Bitte die Detailseite für das Board bauen, danke",
                              "context_utilization_percentage": 81.6, "pressure_level": "warning"})
        page = self.build([data])
        self.assertEqual(page["project"], "Buero")
        self.assertEqual(page["meta"], "featu opus-5.5 edits")
        self.assertEqual(page["lines"], ["Bitte die", "Detailseite fuer ..."])
        self.assertEqual((page["ctx"], page["warn"], page["age"], page["error"]), (82, True, "2m", ""))
        self.assertTrue(valid_page(page))

    def test_error_class_and_plain_error(self):
        broken = agent("a", "error", metrics={"session_error": {"class": "server_error"}})
        self.assertEqual(self.build([broken])["error"], "server_error")
        self.assertEqual(self.build([agent("b", "error")])["error"], "error")
        self.assertEqual(self.build([agent("c", "ready")])["error"], "")

    def test_missing_metrics_still_valid(self):
        page = self.build([{"session_id": "x", "state": "odd"}])
        self.assertEqual((page["meta"], page["lines"], page["ctx"], page["warn"], page["state"]),
                         ("", ["", ""], None, False, "unknown"))
        self.assertTrue(valid_page(page))

    def test_meta_gives_way_to_model_and_mode(self):
        data = {"git_branch": "a-very-long-branch-name", "metrics": {
            "model_name": "claude-sonnet-5-5", "permission_mode": "bypassPermissions"}}
        self.assertEqual(daemon.meta_text(data), "sonnet-5.5 bypass")  # 2 chars left: no branch
        self.assertEqual(daemon.meta_text({"git_branch": "main", "metrics": {}}), "main")
        self.assertEqual(daemon.meta_text({"git_branch": "main", "metrics": {
            "model_name": "claude-opus-5-5", "permission_mode": "auto"}}), "main opus-5.5 auto")
        self.assertEqual(daemon.meta_text({"metrics": {"model_name": "gpt-x"}}), "gpt-x")
        for model, short in (("claude-opus-5-5", "opus-5.5"), ("claude-haiku-5", "haiku-5"),
                             ("claude-fable-5-2", "fable-5.2"), (None, "")):
            self.assertEqual(daemon.model_text(model), short)


class PageEventTests(unittest.TestCase):
    def setUp(self):
        daemon.current_page = "usage"
        daemon.current_index = 0
        daemon.last_focused = None

    def test_page_and_focus_events_are_parsed(self):
        events, _ = daemon.parse_events(b'{"page": "sessions"}\n{"focus": "abc"}\n')
        self.assertEqual(events, [{"page": "sessions"}, {"focus": "abc"}])

    def test_bad_page_and_focus_are_ignored(self):
        for line in (b'{"page": "weather"}\n', b'{"page": 1}\n', b'{"focus": ""}\n',
                     b'{"page": "detail", "index": -1}\n', b'{"page": "detail", "index": "1"}\n',
                     b'{"page": "detail", "index": 100}\n',
                     b'{"focus": 5}\n', b'{"focus": "' + b"x" * 161 + b'"}\n'):
            self.assertEqual(daemon.parse_events(line)[0], [], line)

    def test_page_switch_is_remembered_and_answered(self):
        self.assertTrue(daemon.handle_events([{"page": "sessions"}]))
        self.assertEqual(daemon.current_page, "sessions")
        self.assertFalse(daemon.handle_events([{"page": "sessions"}]))
        self.assertEqual(daemon.build_payload([], daemon.current_page)["page"]["name"], "sessions")

    def test_detail_index_is_a_page_switch(self):
        self.assertTrue(daemon.handle_events([{"page": "detail", "index": 0}]))
        self.assertTrue(daemon.handle_events([{"page": "detail", "index": 1}]))
        self.assertFalse(daemon.handle_events([{"page": "detail", "index": 1}]))
        instances = [agent("a", "ready"), agent("b", "ready")]
        page = daemon.build_payload(instances, daemon.current_page, daemon.current_index)["page"]
        self.assertEqual(page["index"], 1)

    def test_focus_posts_and_continues_the_round(self):
        with patch.object(daemon, "urlopen") as urlopen:
            self.assertFalse(daemon.handle_events([{"focus": "a/b"}]))
        request = urlopen.call_args[0][0]
        self.assertEqual(request.get_method(), "POST")
        self.assertTrue(request.full_url.endswith("/sessions/a%2Fb/focus"))
        self.assertEqual(daemon.last_focused, "a/b")

    def test_failing_focus_does_not_crash(self):
        with patch.object(daemon, "urlopen", side_effect=OSError("HTTP 404")):
            daemon.handle_events([{"focus": "gone"}])


if __name__ == "__main__":
    unittest.main()
