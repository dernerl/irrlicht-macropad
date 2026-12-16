"""Key events board -> daemon, without a board and without real Mac actions."""

import importlib.util
import os
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("daemon", ROOT / "mac-host-daemon/irrlicht_daemon.py")
daemon = importlib.util.module_from_spec(spec)
spec.loader.exec_module(daemon)


def load_daemon(env):
    """Fresh module instance; settings are read from the environment at import."""
    module = importlib.util.module_from_spec(spec)
    with patch.dict(os.environ, env, clear=False):
        for key in ("MACROPAD_CLAUDE_DIR", "MACROPAD_SPOTIFY_PLAYLIST"):
            if key not in env:
                os.environ.pop(key, None)
        spec.loader.exec_module(module)
    return module


class ParseEventsTests(unittest.TestCase):
    def test_complete_lines_only(self):
        events, rest = daemon.parse_events(b'{"button": 2}\n{"button": 3}\n{"butt')
        self.assertEqual([e["button"] for e in events], [2, 3])
        self.assertEqual(rest, b'{"butt')

    def test_split_line_is_completed_later(self):
        _, rest = daemon.parse_events(b'{"button": ')
        events, rest = daemon.parse_events(rest + b'6, "session_id": "abc"}\n')
        self.assertEqual(events, [{"button": 6, "session_id": "abc"}])
        self.assertEqual(rest, b"")

    def test_garbage_is_ignored(self):
        for line in (b"broken\n", b"[1]\n", b'{"button": "2"}\n', b'{"button": true}\n', b"\xff\n"):
            self.assertEqual(daemon.parse_events(line)[0], [])

    def test_buffer_stays_bounded_without_newline(self):
        _, rest = daemon.parse_events(b"x" * 10000)
        self.assertLessEqual(len(rest), daemon.MAX_EVENT_BUFFER)


class HandleEventTests(unittest.TestCase):
    def test_each_button_has_its_action(self):
        for button, action in daemon.BUTTON_ACTIONS.items():
            with patch.dict(daemon.BUTTON_ACTIONS, {button: unittest.mock.Mock(__name__=action.__name__)}):
                daemon.handle_event({"button": button})
                daemon.BUTTON_ACTIONS[button].assert_called_once()

    def test_button_1_and_unknown_do_nothing(self):
        with patch.object(daemon.subprocess, "Popen") as popen, patch.object(daemon.subprocess, "run") as run:
            daemon.handle_event({"button": 1})
            daemon.handle_event({"button": 99})
        popen.assert_not_called()
        run.assert_not_called()

    def test_failing_action_does_not_crash(self):
        with patch.object(daemon.subprocess, "Popen", side_effect=OSError("gone")):
            daemon.handle_event({"button": 5})

    def test_dictation_holds_keys_until_release(self):
        with patch.object(daemon, "dictation_keys") as keys, patch.object(daemon.subprocess, "run") as run:
            run.return_value.returncode = 0  # Handy already running
            daemon.handle_event({"button": 2})
            self.assertTrue(daemon.dictation_held)
            daemon.handle_event({"button": 2, "released": True})
        self.assertEqual([c.args[0] for c in keys.call_args_list], ["down", "up"])
        self.assertFalse(daemon.dictation_held)
        # Never "open" a running Handy -- that brings its window to the front.
        self.assertEqual([c.args[0][0] for c in run.call_args_list], ["pgrep"])

    def test_dictation_starts_handy_in_background_if_not_running(self):
        with patch.object(daemon, "dictation_keys"), patch.object(daemon.subprocess, "run") as run:
            run.return_value.returncode = 1
            daemon.handle_event({"button": 2})
            daemon.handle_event({"button": 2, "released": True})
        self.assertEqual(run.call_args_list[1].args[0], ["open", "-g", "-a", "Handy"])

    def test_release_of_tap_buttons_is_ignored(self):
        with patch.object(daemon.subprocess, "Popen") as popen, patch.object(daemon.subprocess, "run") as run:
            for button in (1, 3, 4, 5, 6, 99):
                daemon.handle_event({"button": button, "released": True})
        popen.assert_not_called()
        run.assert_not_called()

    def press_spotify(self, running):
        not_running = unittest.mock.Mock(returncode=0 if running else 1)
        with patch.object(daemon.subprocess, "Popen") as popen, \
                patch.object(daemon.subprocess, "run", return_value=not_running) as run:
            daemon.handle_event({"button": 3})
        self.assertEqual(run.call_args[0][0], ["pgrep", "-xq", "Spotify"])
        return popen.call_args[0][0][-1]

    def test_spotify_not_running_starts_the_configured_playlist(self):
        script = self.press_spotify(running=False)
        self.assertIn(daemon.SPOTIFY_PLAYLIST, script)
        self.assertIn("play track", script)

    def test_spotify_running_plays_and_pauses(self):
        self.assertIn("playpause", self.press_spotify(running=True))

    def test_spotify_comes_to_the_front(self):
        for running in (True, False):
            self.assertIn("activate", self.press_spotify(running=running))

    def test_claude_opens_in_fixed_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = os.path.join(tmp, "with spaces")
            os.mkdir(folder)
            with patch.object(daemon, "CLAUDE_DIR", folder), \
                    patch.object(daemon.subprocess, "Popen") as popen:
                daemon.handle_event({"button": 4})
        args = popen.call_args[0][0]
        # Path as its own argv element, never built into the AppleScript text.
        self.assertEqual(args[-1], folder)
        self.assertNotIn("with spaces", args[-2])
        self.assertIn('initial input of cfg to "claude"', args[-2])

    def test_claude_falls_back_to_home_without_dir(self):
        with patch.object(daemon, "CLAUDE_DIR", "/does/not/exist"), \
                patch.object(daemon.subprocess, "Popen") as popen:
            daemon.handle_event({"button": 4})
        self.assertEqual(popen.call_args[0][0][-1], os.path.expanduser("~"))


class EncoderTests(unittest.TestCase):
    def setUp(self):
        daemon.volume_pending = 0
        daemon.volume_wake.clear()

    def test_encoder_events_are_parsed(self):
        events, _ = daemon.parse_events(b'{"encoder": -3}\n{"encoder": "1"}\n{"encoder": 1.5}\n')
        self.assertEqual(events, [{"encoder": -3}])

    def test_steps_are_collected_for_the_worker(self):
        with patch.object(daemon.subprocess, "run") as run:
            daemon.handle_events([{"encoder": 1}, {"encoder": 2}, {"encoder": -1}])
        run.assert_not_called()  # the main loop never runs osascript itself
        self.assertEqual(daemon.volume_pending, 2)
        self.assertTrue(daemon.volume_wake.is_set())

    def test_volume_script_scales_steps(self):
        for steps in (2, -2):
            with patch.object(daemon.subprocess, "run") as run:
                daemon.change_volume(steps)
            self.assertIn("+ {})".format(steps * daemon.VOLUME_STEP), run.call_args[0][0][-1])

    def test_buttons_in_same_read_still_fire(self):
        with patch.object(daemon.subprocess, "Popen") as popen:
            daemon.handle_events([{"encoder": 1}, {"button": 5}])
        self.assertIn("System Events", popen.call_args[0][0][-1])

    def test_collected_steps_are_applied_once(self):
        daemon.queue_volume(1)
        daemon.queue_volume(2)
        with patch.object(daemon, "change_volume") as change:
            daemon.apply_pending_volume()
            daemon.apply_pending_volume()  # nothing left
        change.assert_called_once_with(3)

    def test_steps_cancelling_out_do_nothing(self):
        daemon.queue_volume(2)
        daemon.queue_volume(-2)
        with patch.object(daemon, "change_volume") as change:
            daemon.apply_pending_volume()
        change.assert_not_called()

    def test_failing_volume_does_not_crash(self):
        daemon.queue_volume(1)
        with patch.object(daemon.subprocess, "run", side_effect=OSError("gone")):
            daemon.apply_pending_volume()
        self.assertEqual(daemon.volume_pending, 0)


def agent(session_id, first_seen):
    return {"session_id": session_id, "first_seen": first_seen}


class FocusSessionTests(unittest.TestCase):
    def setUp(self):
        daemon.last_focused = None

    def press(self, instances):
        with patch.object(daemon, "load_instances", return_value=instances), \
                patch.object(daemon, "urlopen") as urlopen:
            daemon.handle_event({"button": 6})
        return urlopen

    def focused(self, urlopen):
        request = urlopen.call_args[0][0]
        self.assertEqual(request.get_method(), "POST")
        return request.full_url.rsplit("/sessions/", 1)[1]

    def test_presses_cycle_through_all_sessions_by_age(self):
        instances = [agent("new", 30), agent("old", 10), agent("middle", 20)]
        seen = [self.focused(self.press(instances)) for _ in range(4)]
        self.assertEqual(seen, ["old/focus", "middle/focus", "new/focus", "old/focus"])

    def test_session_id_is_quoted(self):
        self.assertEqual(self.focused(self.press([agent("a/b?c", 1)])), "a%2Fb%3Fc/focus")

    def test_ended_session_restarts_round(self):
        daemon.last_focused = "gone"
        self.assertEqual(self.focused(self.press([agent("b", 2), agent("a", 1)])), "a/focus")

    def test_new_session_joins_round(self):
        self.press([agent("a", 1), agent("b", 2)])
        self.assertEqual(self.focused(self.press([agent("a", 1), agent("b", 2), agent("c", 3)])), "b/focus")

    def test_without_sessions_nothing_is_posted(self):
        self.press([]).assert_not_called()

    def test_unfocusable_session_is_skipped_next_time(self):
        instances = [agent("a", 1), agent("b", 2)]
        with patch.object(daemon, "load_instances", return_value=instances), \
                patch.object(daemon, "urlopen", side_effect=OSError("HTTP 404")):
            daemon.handle_event({"button": 6})
        self.assertEqual(self.focused(self.press(instances)), "b/focus")

    def test_api_down_is_logged_not_raised(self):
        with patch.object(daemon, "load_instances", side_effect=ValueError("broken")):
            daemon.handle_event({"button": 6})


class SettingsTests(unittest.TestCase):
    def test_defaults_for_strangers(self):
        module = load_daemon({})
        self.assertEqual(module.CLAUDE_DIR, os.path.expanduser("~"))
        self.assertTrue(module.SPOTIFY_PLAYLIST.startswith("spotify:playlist:"))

    def test_environment_overrides(self):
        module = load_daemon({"MACROPAD_CLAUDE_DIR": "~/code",
                              "MACROPAD_SPOTIFY_PLAYLIST": "spotify:playlist:x"})
        self.assertEqual(module.CLAUDE_DIR, os.path.expanduser("~/code"))
        self.assertEqual(module.SPOTIFY_PLAYLIST, "spotify:playlist:x")

    def test_weekday_is_english_whatever_the_language(self):
        # The board translates it (single language switch in settings.toml).
        module = load_daemon({"MACROPAD_LANG": "de"})
        now = daemon.datetime(2026, 10, 19, 12, 0)  # a Monday
        later = daemon.datetime(2026, 10, 22, 19, 0).timestamp()
        self.assertEqual(module.format_reset(later, now), "Th 19:00")


class FindDataPortTests(unittest.TestCase):
    """Port values as pyserial 3.5 reports them for a KB2040 on macOS."""

    @staticmethod
    def port(device, serial, vid=daemon.ADAFRUIT_VID):
        return SimpleNamespace(device=device, vid=vid, serial_number=serial,
                               location="1-1.2.2", interface=None)

    def test_one_board_takes_its_data_port(self):
        ports = [self.port("/dev/cu.usbmodem112203", "DF65"),
                 self.port("/dev/cu.usbmodem112201", "DF65")]
        self.assertEqual(daemon.find_data_port(ports=ports), "/dev/cu.usbmodem112203")

    def test_second_adafruit_device_with_one_port_is_ignored(self):
        # Regression: the old heuristic took the last Adafruit port overall,
        # here the console-only board that sorts after the macropad.
        ports = [self.port("/dev/cu.usbmodem112201", "DF65"),
                 self.port("/dev/cu.usbmodem112203", "DF65"),
                 self.port("/dev/cu.usbmodem14101", "OTHER")]
        self.assertEqual(daemon.find_data_port(ports=ports), "/dev/cu.usbmodem112203")

    def test_two_macropads_need_port_option(self):
        ports = [self.port("/dev/cu.usbmodem112201", "A"), self.port("/dev/cu.usbmodem112203", "A"),
                 self.port("/dev/cu.usbmodem14101", "B"), self.port("/dev/cu.usbmodem14103", "B")]
        self.assertIsNone(daemon.find_data_port(ports=ports))
        self.assertEqual(daemon.find_data_port("/dev/x", ports=ports), "/dev/x")

    def test_numeric_order_on_linux(self):
        ports = [self.port("/dev/ttyACM10", "A"), self.port("/dev/ttyACM9", "A")]
        self.assertEqual(daemon.find_data_port(ports=ports), "/dev/ttyACM10")

    def test_other_vendors_and_lone_console_give_none(self):
        ports = [self.port("/dev/cu.usbmodem1", "X", vid=0x1234),
                 self.port("/dev/cu.usbmodem2", "X", vid=0x1234),
                 self.port("/dev/cu.usbmodem112201", "DF65")]
        self.assertIsNone(daemon.find_data_port(ports=ports))


if __name__ == "__main__":
    unittest.main()
