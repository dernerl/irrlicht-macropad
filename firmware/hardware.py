"""The board's hardware: display, keys, encoder and the serial data port.

The only module that knows pins. Must sit next to code.py on MACROPAD.
"""

import json

import board
import busio
import digitalio
import displayio
import i2cdisplaybus
import rotaryio
import usb_cdc
from adafruit_displayio_sh1106 import SH1106

from display_protocol import SerialParser

WIDTH = 128
HEIGHT = 64
I2C_ADDRESS = 0x3C  # confirmed by I2C scan on this hardware

# --- Display bring-up ---
displayio.release_displays()

# Not board.I2C(): that is GPIO12/13 and only on the STEMMA QT connector.
# The OLED hangs off A0/A1 (I2C1). Argument order: (scl, sda).
i2c = busio.I2C(board.A1, board.A0)
display_bus = i2cdisplaybus.I2CDisplayBus(i2c, device_address=I2C_ADDRESS)
# colstart=2: the SH1106 has 132 columns internally, 128 visible. Without the
# offset a garbage stripe appears at the edge (confirmed on hardware).
display = SH1106(display_bus, width=WIDTH, height=HEIGHT, colstart=2)

# --- Buttons/encoder ---
BUTTON_PINS = {
    1: board.D2,
    2: board.D3,
    3: board.D4,
    4: board.D5,
    5: board.D6,
    6: board.D7,
}

buttons = {}
for name, pin in BUTTON_PINS.items():
    io = digitalio.DigitalInOut(pin)
    io.direction = digitalio.Direction.INPUT
    io.pull = digitalio.Pull.UP
    buttons[name] = io

# Encoder moved up by one so button 6 sits on D7 next to the others.
# rotaryio on the RP2040 needs two GPIOs with consecutive numbers:
# D8/D9 = GPIO8/9. The push switch can go anywhere, D10 = back row.
encoder = rotaryio.IncrementalEncoder(board.D8, board.D9)
encoder_sw = digitalio.DigitalInOut(board.D10)
encoder_sw.direction = digitalio.Direction.INPUT
encoder_sw.pull = digitalio.Pull.UP

last_position = encoder.position
last_sw_state = True
last_button_state = {name: True for name in buttons}


def poll_controls():
    """Read buttons/encoder, log changes to the console and return the buttons
    pressed and released since the last call, plus the encoder detents since
    the last call (clockwise = positive). The encoder push counts as button 7
    and never leaves the board as such.
    """
    global last_position, last_sw_state

    pressed = []
    released = []

    position = encoder.position
    steps = position - last_position
    if steps:
        print("Encoder:", position)
        last_position = position

    sw_state = encoder_sw.value
    if sw_state != last_sw_state:
        if not sw_state:
            print("Encoder push pressed")
            pressed.append(7)
        last_sw_state = sw_state

    for name, io in buttons.items():
        state = io.value
        if state != last_button_state[name]:
            if not state:
                print("Button {} pressed".format(name))
                pressed.append(name)
            else:
                released.append(name)
            last_button_state[name] = state

    return pressed, released, steps


# --- Serial: live values from the Mac host daemon (see boot.py) ---
serial_data = usb_cdc.data
if serial_data is not None:
    serial_data.timeout = 0  # non-blocking
    serial_data.write_timeout = 0.1  # never stall the main loop

serial_parser = SerialParser()


def poll_serial():
    """Only validated snapshots; bounded memory even with broken lines."""
    if serial_data is None or not serial_data.in_waiting:
        return None
    return serial_parser.feed(serial_data.read(min(serial_data.in_waiting, 256)))


def send_event(event):
    """One JSON line to the daemon; dropped while no daemon listens."""
    if serial_data is None or not serial_data.connected:
        print("Daemon not connected:", event)
        return
    serial_data.write((json.dumps(event) + "\n").encode("utf-8"))
