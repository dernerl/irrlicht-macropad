"""The daemon's main loop, with a fake serial port and no Mac actions."""

import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("daemon", ROOT / "mac-host-daemon/irrlicht_daemon.py")
daemon = importlib.util.module_from_spec(spec)
spec.loader.exec_module(daemon)


class LoopTests(unittest.TestCase):
    def run_main(self, reads, load):
        """Run main() over the given reads; the end of the list acts as Ctrl-C."""
        port = Mock()
        port.read.side_effect = list(reads) + [KeyboardInterrupt]
        serial = types.ModuleType("serial")
        serial.Serial = Mock(return_value=port)
        serial.SerialException = type("SerialException", (OSError,), {})
        # time is replaced by name, not patched globally.
        clock = types.SimpleNamespace(now=0.0, time=lambda: 1_000_000)
        clock.monotonic = lambda: clock.now

        def sleep(seconds):
            clock.now += seconds
            self.assertLess(clock.now, 100, "the loop never reads the port")

        clock.sleep = sleep
        action = Mock(__name__="action")
        with patch.dict(sys.modules, {"serial": serial}), \
                patch.object(sys, "argv", ["daemon", "--port", "/dev/fake"]), \
                patch.object(daemon, "time", clock), \
                patch.object(daemon.signal, "signal"), \
                patch.object(daemon.subprocess, "run"), \
                patch.object(daemon.threading, "Thread"), \
                patch.object(daemon, "load_instances", side_effect=load), \
                patch.dict(daemon.BUTTON_ACTIONS, {3: action}), \
                patch("builtins.print") as printed:
            daemon.main()
        return types.SimpleNamespace(port=port, opened=serial.Serial.call_count, action=action,
                                     log=[" ".join(map(str, c.args)) for c in printed.call_args_list])

    def test_keys_work_without_irrlicht(self):
        for error in (OSError("Connection refused"), ValueError("Unexpected Irrlicht API format")):
            result = self.run_main([b'{"button": 3}\n'] + [b""] * 200, lambda: (_ for _ in ()).throw(error))
            result.action.assert_called_once()
            self.assertEqual(result.opened, 1)  # the port stays open
            result.port.write.assert_not_called()  # no heartbeat with stale data
            self.assertEqual(sum(str(error) in line for line in result.log), 1)  # logged once

    def test_snapshots_resume_when_irrlicht_is_back(self):
        answers = iter([OSError("down"), OSError("down")])

        def load():
            error = next(answers, None)
            if error:
                raise error
            return []

        result = self.run_main([b""] * 200, load)
        result.port.write.assert_called()
        self.assertEqual(result.opened, 1)

    def test_lost_port_is_opened_again(self):
        result = self.run_main([OSError("gone"), b'{"button": 3}\n'], lambda: [])
        self.assertEqual(result.opened, 2)
        result.action.assert_called_once()


if __name__ == "__main__":
    unittest.main()
