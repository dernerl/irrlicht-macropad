# Bill of materials

Parts for the breadboard prototype. Prices are approximate, paid in July 2026
at a German electronics shop; one order, roughly 19 EUR for parts plus about
5 EUR shipping. Wiring: [wiring.md](wiring.md).

| # | Part | Qty | Approx. price | Notes |
|---|------|-----|---------------|-------|
| 1 | [Adafruit KB2040](https://www.adafruit.com/product/5302) (RP2040, Pro Micro footprint) | 1 | 8.90 EUR | Ships without headers; solder two 12-pin strips |
| 2 | Waveshare 1.3" OLED, 128×64, SH1106, I2C, single colour | 1 | 6.70 EUR | 4-pin header, no STEMMA QT connector. Any SH1106 128×64 I2C module should work |
| 3 | Tactile push button, 6×6 mm, through-hole | 6 | 0.09 EUR each | Breadboard friendly, 4 pins |
| 4 | KY-040 rotary encoder on a breakout board (EC11 type, with push switch) | 1 | 1.60 EUR | The `SW` pin is the push button |
| 5 | Jumper wires | ~20 | 1.60 EUR | Get **male-to-male** for breadboard links and **female-to-male** for the OLED header; female-to-female alone does not fit a breadboard |
| 6 | Breadboard (full size) | 1 | — | Any standard 830-point board |
| 7 | USB-C cable **with data lines** | 1 | — | A charge-only cable powers the board but the Mac cannot see it |

Pin headers for the KB2040 (2× 12 pins, 2.54 mm) are usually in the parts box;
otherwise add them to the order.

## Tools

- Soldering iron and solder, only for the KB2040 headers.

## Not needed

- Resistors: the buttons use the RP2040's internal pull-ups, and the OLED module
  has its own I2C pull-ups.
- A separate power supply: everything runs from USB.

## Later

The final build goes into a tin case on a custom PCB (see the roadmap). Key
switches and hot-swap sockets for that are not chosen yet.
