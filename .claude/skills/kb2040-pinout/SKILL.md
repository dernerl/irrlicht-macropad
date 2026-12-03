---
name: kb2040-pinout
description: Verified pin order of the Adafruit KB2040, both header rows, column by column. Use whenever a pin or breadboard column of the KB2040 is needed (wiring, adding a part, PCB layout) instead of guessing.
---

# KB2040 pin order

Do not guess pin positions. Use this table, and check it against the labels on
the board in front of you. Source: Adafruit's pinout picture at
<https://learn.adafruit.com/adafruit-kb2040/pinouts> (look at the picture; the
page text does not give the order), checked on the prototype.

Both rows have **13** pins. Column 1 is next to the USB-C port.

| Column | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **back** | `D-` | `RAW` | `GND` | `RST` | `3V` | `A3` | `A2` | `A1` | `A0` | `SCK` | `MISO` | `MOSI` | `D10` |
| **front** | `D+` | `D0`/`TX` | `D1`/`RX` | `GND` | `GND` | `D2` | `D3` | `D4` | `D5` | `D6` | `D7` | `D8` | `D9` |

## Common mistakes

- The front row has two `GND` pins in a row (columns 4 and 5), so `D2` is column 6.
- `SDA`/`SCL` (GPIO12/13) are only on the STEMMA QT plug, not on the header.
  This project uses `A0`/`A1` for I2C instead.
- `RAW` is 5 V. The GPIO pins only tolerate 3.3 V.

## What this project uses

| Part | Pins |
|---|---|
| OLED | SCL `A1`, SDA `A0` |
| Keys 1–6 | `D2`–`D7` |
| Encoder | CLK `D8`, DT `D9`, press `D10` |

Every wire: `docs/wiring.md` and `docs/breadboard.html`. If a pin changes, update
this file, both documents and `firmware/code.py` together.
