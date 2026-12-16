---
name: oled-display
description: Set up, debug and lay out the Waveshare 1.3" SH1106 OLED (128x64, I2C) of the irrlicht-macropad. Use when the display stays black, I2C finds nothing, text is cut off or overlaps, pixels at the edge are garbage, or a new screen is designed.
---

# OLED display (1.3" SH1106, 128×64)

Measure, do not guess: a small test screen on the real display settles a
question in minutes.

## Facts measured on the prototype

| Fact | Value |
|---|---|
| Wiring | VCC `3V`, GND `GND`, SCL `A1`, SDA `A0` |
| I2C bus in code | `busio.I2C(board.A1, board.A0)`, SCL first; not `board.I2C()` |
| I2C address | `0x3C` |
| Column offset | `colstart=2` (the chip has 132 columns, 128 are visible) |
| Visible area | edge to edge, no dead border |
| Text position | always `anchor_point=(0.0, 0.0)` with `anchored_position=(x, y)` |

## Symptom → first check

| Symptom | Check |
|---|---|
| Black, I2C finds nothing | SCL and SDA swapped? `VCC`/`GND` by the label on the module? |
| Black, found at `0x3D` | change `I2C_ADDRESS` in `firmware/hardware.py` |
| Garbage strip at the edge | `colstart=2` missing |
| Text cut off at the top, lines overlap | label placed with plain `x=`/`y=`; use the anchor above |
| Drawing vanishes at once | script ended; keep a `while True` loop at the end |
| No board drive on the Mac | charge-only USB cable |

## Test on the board

1. Close other programs that write to the board drive.
2. Copy a test script to the board (it replaces `code.py` there):

   ```sh
   .claude/skills/oled-display/scripts/flash.sh firmware/test-display.py
   ```

3. Look at the display or ask the user what they see. `test-display.py` also
   prints an I2C scan on the serial console.
4. **Always restore the real firmware afterwards:**

   ```sh
   firmware/sync-to-board.sh
   ```

   This needs the venv from the README's install steps. It also deletes other
   `.py` files next to `code.py` on the board.

For your own test script, start from `firmware/test-display.py`. Check text
positions against lines drawn as bitmaps, not against other text.

## New screens

Layout rules and the string table are in `firmware/display_protocol.py`. Every
string needs `en` and `de` and must fit 20 characters / 120 px. x125–127 is
reserved for the page dots and the timer bar.
