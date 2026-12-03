# Bill of materials

Parts for the breadboard prototype as it actually runs. Prices are approximate,
paid in July 2026 at a German electronics shop: about 25 EUR for parts plus
shipping. Wiring: [wiring.md](wiring.md).

| # | Part | Qty | Approx. price | Notes |
|---|------|-----|---------------|-------|
| 1 | Adafruit KB2040, RP2040, Pro Micro footprint: [BerryBase](https://www.berrybase.de/en/adafruit-kb2040-rp2040-kee-boar-treiber), [Adafruit](https://www.adafruit.com/product/5302) | 1 | 8.90 EUR | Ships without headers; solder two 13-pin strips |
| 2 | Waveshare 1.3" OLED, 128×64, SH1106, I2C, blue: [BerryBase](https://www.berrybase.de/en/1.3-128x64-oled-display-sh1106-iic-i2c-interface-single-colour-blue) | 1 | 6.70 EUR | 4-pin header, no STEMMA QT connector. Any SH1106 128×64 I2C module should work |
| 3 | Tactile push button, 6×6 mm, 5 mm high, through-hole, 4 pins: [BerryBase](https://www.berrybase.de/kurzhubtaster-vertikale-printmontage-6x6mm-h-5-0mm) (sold out in December 2026; any 6×6 mm button of this type should do) | 6 | 0.09 EUR each | **Does not sit across the breadboard's centre gap**, see below |
| 4 | KY-040 rotary encoder on a breakout board (EC11 type, with push switch): [BerryBase](https://www.berrybase.de/drehregler-rotary-encoder-mit-breakoutboard) | 1 | 1.60 EUR | The `SW` pin is the push button |
| 5 | Jumper wires, female-to-male | ~10 | — | OLED (4) and encoder (5) pins into the breadboard |
| 6 | Jumper wires, male-to-male | ~15 | — | Two per button (12, soldered on, see below) plus rail links |
| 7 | Breadboard (full size) | 1 | — | Any standard 830-point board |
| 8 | USB-C cable **with data lines** | 1 | — | A charge-only cable powers the board but the Mac cannot see it |

Pin headers for the KB2040 (2× 13 pins, 2.54 mm) are usually in the parts box;
otherwise add them to the order. Female-to-female jumpers alone do not fit a
breadboard.

## Buttons: wires instead of the centre gap

The usual way to put a 4-pin tactile button on a breadboard is across the
centre gap. With the 6×6 mm buttons used here that does not work: on one side
the legs are closer together than the gap is wide, so both internally
connected leg pairs end up on the same side and the key reads as permanently
pressed.

What the prototype does instead: each button lies in front of the board, with
a male-to-male jumper soldered to two diagonally opposite legs (one goes to the
GPIO, the other to the GND rail). Check with a multimeter in continuity mode
which legs are connected inside the button before soldering; use two legs that
are *not* connected.

## Tools

- Soldering iron and solder: KB2040 headers and the jumpers on the buttons.
- Multimeter with continuity mode (to find the button legs).

## Not needed

- Resistors: the buttons use the RP2040's internal pull-ups, and the OLED module
  has its own I2C pull-ups.
- A separate power supply: everything runs from USB.

## Later

The final build goes into a tin case on a custom PCB (see the roadmap). Key
switches and hot-swap sockets for that are not chosen yet.
