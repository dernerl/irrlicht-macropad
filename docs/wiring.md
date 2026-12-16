# Wiring

Breadboard wiring of the prototype: Adafruit KB2040, a 1.3" 128×64 SH1106 OLED,
six push buttons and a KY-040 rotary encoder. `firmware/hardware.py` expects exactly
this pin map. Parts: [bom.md](bom.md).

Pin names are the CircuitPython `board` names, which are also printed on the
KB2040 (source: [Adafruit KB2040 pinouts](https://learn.adafruit.com/adafruit-kb2040/pinouts)).
Check them against the silkscreen of your own board before wiring.

## Header pin order

Column 1 is the USB-C end. Source: [Adafruit's pinout](https://learn.adafruit.com/adafruit-kb2040/pinouts),
checked against the board used here.

| Column | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **back** | `D-` | `RAW` | `GND` | `RST` | `3V` | `A3` | `A2` | `A1` | `A0` | `SCK` | `MISO` | `MOSI` | `D10` |
| **front** | `D+` | `D0`/`TX` | `D1`/`RX` | `GND` | `GND` | `D2` | `D3` | `D4` | `D5` | `D6` | `D7` | `D8` | `D9` |

The front row has **two** `GND` pins in a row, so `D2` sits in column 6.

## Breadboard map

![Breadboard map: every wire of the OLED, six keys and encoder](../assets/breadboard.svg)

[breadboard.html](breadboard.html) is the same map with a list of every wire;
download it and open it in a browser. The photo shows the real thing:

<img src="../images/macropad-wiring.jpg" width="420" alt="Back of the prototype: KB2040 on the breadboard with all jumper wires">

## 0. Solder the headers

The KB2040 ships without headers. Use the empty breadboard as a soldering jig so
the pins sit straight:

1. Snap two header strips to the length of each side of the board.
2. Push both strips, long pins down, into the breadboard, one board width apart.
3. Lay the KB2040 on the short pins, pads down, label up.
4. Solder every pin from the top with little solder (to avoid bridges).
5. Pull the board out and inspect the joints.

## OLED (1.3" 128×64, SH1106, I2C)

The pins labelled `SDA`/`SCL` on the KB2040 (GPIO12/13) are **only** on the
STEMMA QT connector, not on the header
([CircuitPython `pins.c`](https://github.com/adafruit/circuitpython/blob/main/ports/raspberrypi/boards/adafruit_kb2040/pins.c)).
The OLED therefore runs on `A0`/`A1`, which are valid I2C1 pins of the RP2040.

The module's header is labelled `VCC GND SCL SDA` from left to right (SCL
**before** SDA). Wire by the labels on your module, not by the order of this table.

| OLED pin | KB2040 pin | RP2040 GPIO | Function |
|---|---|---|---|
| VCC | `3V` (via the `+` rail) | — | 3.3 V |
| GND | `GND` (via the `−` rail) | — | Ground |
| SCL | `A1` | GPIO27 | I2C1 SCL |
| SDA | `A0` | GPIO26 | I2C1 SDA |

The firmware uses `busio.I2C(board.A1, board.A0)` instead of `board.I2C()`.
Most SH1106 modules have pull-up resistors on board. If yours does not, add
2.2–10 kΩ from SCL and SDA to 3.3 V. The I2C address is `0x3C`; if the display
is not found, try `0x3D`.

## Six buttons (direct pin, no matrix)

Each button: one leg to its GPIO, the other leg to a shared GND rail. The
firmware uses the internal pull-up, so a pressed key reads LOW. No external
resistors needed. The buttons do not fit across the breadboard's centre gap;
they lie in front of the board on soldered jumpers, see
[bom.md](bom.md#buttons-wires-instead-of-the-centre-gap).

| Key | KB2040 pin | Function (see the README keymap) |
|---|---|---|
| 1 | `D2` | Status screen (handled on the board) |
| 2 | `D3` | Dictation, hold to talk |
| 3 | `D4` | Spotify (start with playlist, then play/pause) |
| 4 | `D5` | New `claude` session in Ghostty |
| 5 | `D6` | Lock screen |
| 6 | `D7` | Next open session |

## Rotary encoder (KY-040 / EC11 breakout)

The breakout has five pins: `CLK`, `DT`, `SW`, `+`, `GND`.

| Encoder pin | KB2040 pin |
|---|---|
| `+` | `3V` |
| `GND` | `GND` |
| `CLK` | `D8` |
| `DT` | `D9` |
| `SW` | `D10` |

Connect `+` only to `3V`, never to `RAW`: the module's pull-ups hang on `+`,
and 5 V would reach the GPIOs. `CLK`/`DT` must sit on two GPIOs with
consecutive numbers (`rotaryio` on the RP2040); `D8`/`D9` are GPIO8/9. The push
button and the rotation act on the page on screen (pages, session list,
volume); see `architecture.md`.

## Free pins

`D0`/`TX`, `D1`/`RX`, `MOSI`, `MISO`, `SCK`, `A2`/`A3` are unused and free for
later (for example a status LED).

## Power

Everything runs from the KB2040's own `3V`/`GND`. USB-C supplies enough current
for the OLED, the buttons and the encoder.

## USB cable

Use a USB-C cable with data lines. A charge-only cable powers the board (LEDs
light up) but the Mac sees neither the board's drive nor the serial ports.
