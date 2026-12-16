# irrlicht-macropad — main firmware (breadboard prototype)
#
# Boot sequence: 5 s boot screen (the project's own pixel wisp, blinking and
# floating), then an automatic switch to the first page. The same wisp is the
# home screen (button 1, or 5 minutes without input): there it shows the mood
# of all sessions (calm, busy, alarmed), the Mac's clock and the state counts. The encoder turns
# through the pages (display_protocol.PAGES): usage (5h/7d bars + session
# summary), sessions (one row per Claude session), detail (one session with
# task, branch, model, mode and context), forecast (the 5-hour curve and when
# the limit will be reached), audio and a focus timer. Dots at the right
# edge show which page is up. Pressing the encoder enters a page: on the
# session list turning then moves the selection and pressing brings that
# session to the front; on the detail page turning flips through the sessions
# and pressing brings the one shown to the front; on the audio page turning changes the volume and
# pressing again leaves. A few seconds without input leave the page too.
#
# Values arrive live as soon as the Mac host daemon
# (../mac-host-daemon/irrlicht_daemon.py) sends JSON lines over the usb_cdc
# data port — see boot.py for the second serial port and
# ../mac-host-daemon/README.md for the daemon.
#
# Data format, one JSON object + "\n" per line:
#   {"windows": [{"label": "5h", "pct": 11, "reset": "13:50"},
#                {"label": "7d", "pct": 5,  "reset": "Th 19:00"}],
#    "sessions": {"working": 3, "ready": 2, "waiting": 0,
#                 "error": 0, "unknown": 0}, "attention": null,
#    "page": {"name": "sessions", "total": 1, "rows": [{"id": "...",
#             "state": "working", "name": "my-project", "age": "23m"}]}}
#
# "page" carries the data of the page the board asked for with {"page": name}
# (the detail page adds "index").
# attention != null takes priority over every page (state=waiting in Irrlicht).
# With several waiting questions the encoder turns through them
# ({"question": N}); turning past the first or last one shows the pages.
# hardware.py knows the pins, screens.py draws, app.py decides what happens; this
# file only connects them. All firmware/*.py that sync-to-board.sh copies must sit
# next to code.py on MACROPAD.
# On-device language: MACROPAD_LANG = "de" in MACROPAD/settings.toml, default English.
#
# Required libraries in MACROPAD/lib/ (from the Adafruit CircuitPython bundle):
#   - adafruit_displayio_sh1106
#   - adafruit_display_text

import time

import hardware
from app import App
from screens import Screens

print("=== irrlicht-macropad: boot ===")
print("Serial data port:", "active" if hardware.serial_data is not None
      else "NOT active (boot.py missing or no hard reset yet)")

# All screens are built right away (not after 5 s): button 1 and the encoder must
# be able to switch at any time, even while the boot animation is still running.
app = App(Screens(hardware.display), hardware.send_event, hardware.poll_serial, time.monotonic())

# Without an endless loop CircuitPython drops back to the REPL, which actively
# overwrites the screen.
while True:
    app.step(time.monotonic(), *hardware.poll_controls())
    time.sleep(0.05)
