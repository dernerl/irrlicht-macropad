"""Forecast page: 5-hour history, projection, protocol and the drawn curve."""

import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "firmware"))
import chart
import display_protocol
from display_protocol import forecast_header, forecast_line, valid_page, valid_payload

spec = importlib.util.spec_from_file_location("daemon", ROOT / "mac-host-daemon/irrlicht_daemon.py")
daemon = importlib.util.module_from_spec(spec)
spec.loader.exec_module(daemon)

RESET = 1_800_000_000  # end of the 5-hour window
START = RESET - daemon.WINDOW_S


def limited(pct, resets_at=RESET, sampled_at=START + 120):
    return {"session_id": "a", "state": "working", "metrics": {"rate_limit": {
        "sampled_at": sampled_at, "windows": [
            {"window_minutes": 300, "used_percent": pct, "resets_at": resets_at},
            {"window_minutes": 10080, "used_percent": 5, "resets_at": resets_at + 86400}]}}}


class FakeBitmap:
    def __init__(self):
        self.pixels = {}

    def fill(self, value):
        self.pixels = {}

    def __setitem__(self, xy, value):
        x, y = xy
        assert 0 <= x < chart.WIDTH and 0 <= y < chart.HEIGHT, xy
        if value:
            self.pixels[xy] = 1
        else:
            self.pixels.pop(xy, None)

    def column(self, x):
        return sorted(y for (px, y) in self.pixels if px == x)


class HistoryTests(unittest.TestCase):
    def setUp(self):
        daemon.usage_history.clear()

    def test_one_sample_per_minute(self):
        for second in (0, 20, 59):
            daemon.record_usage(10 + second // 20, RESET, START + 600 + second)
        daemon.record_usage(15, RESET, START + 660)
        self.assertEqual([p for _, p in daemon.usage_history], [12, 15])

    def test_new_window_drops_the_old_one(self):
        daemon.record_usage(80, RESET, RESET - 60)
        daemon.record_usage(3, RESET + daemon.WINDOW_S, RESET + 60)
        self.assertEqual([p for _, p in daemon.usage_history], [3])

    def test_without_values_nothing_is_recorded(self):
        daemon.record_usage(None, RESET, START + 60)
        daemon.record_usage(10, None, START + 60)
        self.assertEqual(daemon.usage_history, [])

    def test_payload_records_the_5h_value(self):
        daemon.build_payload([limited(42)], now=START + 120)
        self.assertEqual(daemon.usage_history, [(START + 120, 42)])


class ProjectionTests(unittest.TestCase):
    def setUp(self):
        daemon.usage_history.clear()

    def feed(self, values, step=60, first=START + 3600):
        for i, pct in enumerate(values):
            daemon.record_usage(pct, RESET, first + i * step)
        return first + (len(values) - 1) * step

    def test_too_little_data_gives_no_projection(self):
        now = self.feed([10, 11, 12])  # 2 minutes
        page = daemon.build_forecast(12, RESET, now)
        self.assertEqual((page["end"], page["eta"], page["safe"]), (-1, "", False))
        self.assertEqual(forecast_line(page, 12, "de"), "sammle Daten...")

    def test_rising_fast_gives_an_eta(self):
        now = self.feed(list(range(10, 41, 2)))  # +2 % per minute for 15 minutes
        page = daemon.build_forecast(40, RESET, now)
        self.assertEqual(page["end"], 100)
        self.assertFalse(page["safe"])
        eta = daemon.datetime.fromtimestamp(now + 30 * 60).strftime("%H:%M")
        self.assertEqual(page["eta"][-5:], eta)
        self.assertEqual(forecast_line(page, 40, "de")[:9], "voll ca. ")

    def test_flat_or_falling_lasts(self):
        for values in ([20] * 15, list(range(30, 15, -1))):
            daemon.usage_history.clear()
            now = self.feed(values)
            page = daemon.build_forecast(values[-1], RESET, now)
            self.assertTrue(page["safe"], values)
            self.assertEqual(page["end"], values[-1])
            self.assertEqual(forecast_line(page, values[-1], "en"), "lasts until reset")

    def test_slow_rise_stays_below_the_limit(self):
        now = self.feed([10 + i // 10 for i in range(30)])  # ~0.1 % per minute
        page = daemon.build_forecast(12, RESET, now)
        self.assertTrue(page["safe"])
        self.assertLess(page["end"], 100)

    def test_only_the_last_hour_counts(self):
        self.feed([50] * 10, first=START + 600)  # old, flat
        now = self.feed(list(range(50, 80, 2)), first=START + 3 * 3600)  # recent, steep
        self.assertTrue(daemon.build_forecast(78, RESET, now)["eta"])

    def test_points_and_now(self):
        self.feed([10, 20], step=daemon.BUCKET_S, first=START)
        page = daemon.build_forecast(20, RESET, START + daemon.BUCKET_S * 7 + 5)
        self.assertEqual(page["points"][:3], [10, 20, -1])
        self.assertEqual(page["now"], 7)
        self.assertEqual(daemon.build_forecast(20, RESET, RESET + 99)["now"], 59)

    def test_limit_reached(self):
        now = self.feed(list(range(70, 101, 2)))
        page = daemon.build_forecast(100, RESET, now)
        self.assertEqual(page["eta"], "")
        self.assertEqual(forecast_line(page, 100, "de"), "Limit erreicht")

    def test_unknown_values(self):
        page = daemon.build_forecast(None, None, START)
        self.assertEqual(page["points"], [-1] * 60)
        self.assertEqual(forecast_line(page, None, "de"), "noch kein 5h-Wert")
        self.assertTrue(valid_page(page))


class StaleTests(unittest.TestCase):
    def setUp(self):
        daemon.usage_history.clear()

    def windows(self, now, **kwargs):
        return daemon.build_payload([limited(42, **kwargs)], now=now)["windows"]

    def test_fresh_sample_has_no_age(self):
        five, seven = self.windows(START + 120 + 3600)
        self.assertEqual((five["pct"], seven["pct"]), (42, 5))
        self.assertNotIn("age", five)

    def test_old_sample_carries_its_age(self):
        five, seven = self.windows(START + 120 + 2 * 3600)
        self.assertEqual((five["age"], seven["age"]), ("2h", "2h"))
        self.assertTrue(valid_payload(daemon.build_payload([limited(42)], now=START + 9000)))

    def test_reset_window_is_not_shown(self):
        five, seven = self.windows(RESET + 60)
        self.assertEqual((five["pct"], five["reset"]), (None, "--"))
        self.assertNotIn("age", five)
        self.assertEqual(seven["pct"], 5)  # the 7-day window is still running

    def test_curve_uses_the_sample_time(self):
        for now in (START + 600, START + 1200, START + 1800):  # Irrlicht never re-measured
            daemon.build_payload([limited(42)], "forecast", now=now)
        self.assertEqual(daemon.usage_history, [(START + 120, 42)])
        page = daemon.build_forecast(42, RESET, START + 1800)
        self.assertEqual(page["points"][0], 42)
        self.assertEqual(sum(1 for value in page["points"] if value >= 0), 1)
        self.assertEqual((page["eta"], page["safe"]), ("", False))  # no trend from one sample

    def test_older_sample_does_not_go_back_in_time(self):
        daemon.record_usage(50, RESET, START + 600)
        daemon.record_usage(40, RESET, START + 300)
        self.assertEqual(daemon.usage_history, [(START + 600, 50)])

    def test_board_texts(self):
        window = {"label": "7d", "pct": 5, "reset": "Th 18:00", "age": "3d"}
        self.assertEqual(display_protocol.window_reset_text(window, "de"), "Do 18:00, vor 3d")
        self.assertEqual(display_protocol.window_reset_text(window, "en"), "Th 18:00, 3d old")
        self.assertEqual(display_protocol.window_reset_text(dict(window, age=None), "de"), "Do 18:00")
        del window["age"]
        self.assertEqual(display_protocol.window_reset_text(window, "en"), "Th 18:00")
        self.assertEqual(forecast_header({"label": "5h", "pct": 42, "reset": "16:50", "age": "2h"}, "de"),
                         "5h 42%        vor 2h")
        for lang in ("en", "de"):
            self.assertLessEqual(len(display_protocol.window_reset_text(
                {"reset": "Th 18:00", "age": "99d"}, lang)), 20)

    def test_board_rejects_a_bad_age(self):
        payload = daemon.build_payload([limited(42)], now=START + 9000)
        payload["windows"][0]["age"] = "12345"
        self.assertFalse(valid_payload(payload))


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        daemon.usage_history.clear()

    def test_daemon_line_is_valid(self):
        payload = daemon.build_payload([limited(42)], "forecast", now=START + 120)
        self.assertTrue(valid_payload(payload))
        self.assertEqual(payload["page"]["points"][0], 42)

    def test_constants_agree(self):
        self.assertEqual(daemon.FORECAST_POINTS, display_protocol.FORECAST_POINTS)
        self.assertEqual(chart.BUCKETS, display_protocol.FORECAST_POINTS)
        self.assertEqual(chart.WIDTH % chart.BUCKETS, 0)

    def test_broken_forecast(self):
        good = daemon.build_forecast(None, None, START)
        for change in ({"points": [0] * 59}, {"points": [101] + [0] * 59}, {"points": [-2] * 60},
                       {"now": 60}, {"end": 101}, {"end": -2}, {"eta": "x" * 10}, {"safe": None}):
            self.assertFalse(valid_page(dict(good, **change)), change)

    def test_header(self):
        self.assertEqual(forecast_header({"label": "5h", "pct": 62, "reset": "16:50"}),
                         "5h 62%         16:50")
        self.assertEqual(forecast_header({"label": "5h", "pct": None, "reset": "Th 01:10"}, "de"),
                         "5h --       Do 01:10")

    def test_texts_fit(self):
        for lang in ("en", "de"):
            page = {"eta": "Th 01:10", "safe": False}
            self.assertLessEqual(len(forecast_line(page, 50, lang)), 20)


class ChartTests(unittest.TestCase):
    def test_frame_curve_now_and_projection(self):
        bitmap = FakeBitmap()
        points = [-1] * 60
        points[10:21] = [0, 10, 20, 30, 40, 50, 50, 50, 50, 50, 50]
        chart.plot(bitmap, points, now=20, end=100, pct=50)
        self.assertIn(chart.HEIGHT - 1, bitmap.column(0))  # baseline
        self.assertIn(0, bitmap.column(0))  # dotted 100 % line
        self.assertEqual(bitmap.column(4), [0, chart.HEIGHT - 1])  # before the data (dot every 4 px)
        # Rising curve: one column joins 10 % and 20 % without gaps.
        joined = [y for y in bitmap.column(24) if 0 < y < chart.HEIGHT - 1]  # without the frame
        self.assertEqual(joined, list(range(chart.y_of(20), chart.y_of(10) + 1)))
        self.assertIn(chart.y_of(50), bitmap.column(41))  # last point before now
        now_x = 20 * chart.BUCKET_PX + chart.BUCKET_PX - 1
        self.assertGreater(len(bitmap.column(now_x)), 10)  # dotted vertical
        self.assertIn(chart.y_of(100), bitmap.column(chart.WIDTH - 2) + bitmap.column(chart.WIDTH - 1))

    def test_redraw_clears(self):
        bitmap = FakeBitmap()
        chart.plot(bitmap, [100] * 60, now=59, end=-1, pct=100)
        chart.plot(bitmap, [-1] * 60, now=0, end=-1, pct=None)
        self.assertEqual(bitmap.column(60), [0, chart.HEIGHT - 1])
        self.assertEqual(bitmap.column(1), [chart.HEIGHT - 1])  # no "now" line without a value

    def test_y_scale(self):
        self.assertEqual((chart.y_of(0), chart.y_of(100), chart.y_of(150), chart.y_of(-5)),
                         (chart.HEIGHT - 1, 0, 0, chart.HEIGHT - 1))


if __name__ == "__main__":
    unittest.main()
