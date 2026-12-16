"""The whole firmware, code.py included, on the fake hardware of tools/make_screens.py."""

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# In its own process: the fakes replace modules such as time.
RUN = """
import sys, types
sys.path.insert(0, "tools")
import make_screens
glyphs = {chr(code): {(code % 6, code // 12)} for code in range(32, 127)}
shots = make_screens.run_firmware(glyphs)
names = [name for name, _, _ in make_screens.SCREENS]
assert sorted(shots) == sorted(names), sorted(shots)
assert len({frozenset(lit) for lit in shots.values()}) == len(names), "two screens look the same"
"""
# Leaving a question for the page it covers once raised "Layer already in a group".
SHOW = """
import sys, types
sys.path[:0] = ["tools", "firmware"]
import make_screens as fake
for name, attrs in {
        "terminalio": {"FONT": None},
        "displayio": {"Bitmap": fake.Bitmap, "Palette": lambda n: [0] * n, "TileGrid": fake.TileGrid,
                      "Group": fake.Group},
        "adafruit_display_text": {"label": types.SimpleNamespace(Label=fake.Label)}}.items():
    module = types.ModuleType(name)
    module.__dict__.update(attrs)
    sys.modules[name] = module
import screens
ui = screens.Screens(types.SimpleNamespace(root_group=None))
for name in ("mascot", "usage", "usage", "timer", "timer", "mascot"):
    ui.show(name)
    expected = ui.mascot_group if name == "mascot" else ui.page_groups[name]
    assert ui.splash[0] is expected, name
"""


class FirmwareTests(unittest.TestCase):
    def check(self, script):
        result = subprocess.run([sys.executable, "-c", script], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_all_screens_are_reached_and_differ(self):
        self.check(RUN)

    def test_showing_the_same_screen_again(self):
        self.check(SHOW)

    def test_sync_script_copies_every_module(self):
        script = (ROOT / "firmware/sync-to-board.sh").read_text(encoding="utf-8")
        listed = script.split("FIRMWARE=(")[1].split(")")[0].split()
        modules = {path.name for path in (ROOT / "firmware").glob("*.py")}
        self.assertEqual(set(listed), modules - {"test-display.py"})


if __name__ == "__main__":
    unittest.main()
