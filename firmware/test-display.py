# irrlicht-macropad — bring-up test 1: the OLED only
#
# Deliberately touches NOTHING but the display. Buttons and encoder may still
# be completely unwired. Only once text shows up here is it worth wiring the
# buttons; otherwise you hunt one fault in three places at once.
#
# To test, copy it to CIRCUITPY as code.py:
#   cp test-display.py /Volumes/CIRCUITPY/code.py
# (/Volumes/MACROPAD/code.py on a board that already ran our boot.py)
#
# Wiring (see ../docs/wiring.md):
#   OLED VCC -> + rail -> KB2040 3V
#   OLED GND -> - rail -> KB2040 GND
#   OLED SCL -> KB2040 A1 (GPIO27)
#   OLED SDA -> KB2040 A0 (GPIO26)
#
# Needs CircuitPython 9 or newer (for i2cdisplaybus) and in CIRCUITPY/lib/:
#   adafruit_displayio_sh1106, adafruit_display_text

import time

import board
import busio
import displayio
import i2cdisplaybus
import terminalio
from adafruit_display_text import label
from adafruit_displayio_sh1106 import SH1106

WIDTH = 128
HEIGHT = 64

# SH1106 modules almost always answer on one of these two addresses.
KNOWN_ADDRESSES = (0x3C, 0x3D)

print("\n=== irrlicht-macropad: display test ===")

displayio.release_displays()

# SCL first, then SDA: the most common mistake when typing this.
i2c = busio.I2C(board.A1, board.A0)

# --- Step 1: what is on the bus at all? ---
while not i2c.try_lock():
    pass
try:
    found = i2c.scan()
finally:
    i2c.unlock()

if not found:
    print("ERROR: no I2C device found.")
    print("  This is a wiring fault, not a software fault. Check:")
    print("  - Is SCL really on A1 and SDA on A0?")
    print("  - Do VCC and GND make contact? Are the power rails split in the")
    print("    middle without a bridge?")
    print("  - Are all four wires in the same column as their target pin?")
    raise SystemExit

print("I2C devices found:", ", ".join(hex(a) for a in found))

# No next(iterator, default): CircuitPython's next() takes one argument only.
address = found[0]
for candidate in found:
    if candidate in KNOWN_ADDRESSES:
        address = candidate
        break
if address not in KNOWN_ADDRESSES:
    print("WARNING: {} is not a typical SH1106 address.".format(hex(address)))
print("Using address:", hex(address))

# --- Step 2: initialise the display ---
display_bus = i2cdisplaybus.I2CDisplayBus(i2c, device_address=address)
# colstart=2: the SH1106 has 132 columns internally, 128 are visible. Without
# the offset two columns overflow and leave a garbage stripe at the edge.
display = SH1106(display_bus, width=WIDTH, height=HEIGHT, colstart=2)

splash = displayio.Group()
display.root_group = splash

splash.append(label.Label(terminalio.FONT, text="Irrlicht", x=4, y=10, scale=2))
splash.append(label.Label(terminalio.FONT, text="Display OK", x=4, y=34))
splash.append(label.Label(terminalio.FONT, text="I2C " + hex(address), x=4, y=50))

print("Display initialised. Is there text on it now?")
print("  Yes -> wire the buttons next.")
print("  No, but an address was found -> contrast/offset, see README.")

# --- Step 3: heartbeat, so a crash is noticeable ---
seconds = 0
while True:
    time.sleep(1)
    seconds += 1
    if seconds % 10 == 0:
        print("running for {}s".format(seconds))
