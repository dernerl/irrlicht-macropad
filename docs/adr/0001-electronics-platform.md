# ADR 0001: Electronics platform for the macropad

**Date:** 2026-07-22
**Status:** Accepted

> Written for a separate KiCad project that is not published yet. The custom PCB
> it describes is still planned (see the roadmap); the current build is the
> breadboard prototype from ADR 0002.

---

## Context

The macropad should show the session progress of a local menu-bar tool
(Irrlicht) on a physical OLED and offer a freely chosen number of keys. The
enclosure is a found tin pencil case with an inner size of 125 mm × 279 mm.

The off-the-shelf options compared beforehand (0xCB 1337 and DumbPad, both QMK +
OLED + ATmega32u4 / Pro Micro footprint; Paintbrush, ZMK) are all built for a
small, fixed form factor (under 50×50 mm, or 8–16 keys in a fixed layout). None
of them fits the area of the tin or allows a free key and display layout that
matches the enclosure. For a status display without keys, an Adafruit Trinkey
QT2040 + STEMMA QT OLED (128×32) was also evaluated, but it does not cover the
goal of having keys.

The author already had some experience with KiCad board design and access to a
KiCad MCP server for schematic capture, placement, DRC and manufacturing export.

---

## Decision

We design our own PCB, cut to the size of the tin, with an **Adafruit KB2040**
(RP2040, Pro Micro footprint, STEMMA QT port) as a socketed MCU module instead
of a bare RP2040 chip soldered directly. The 128×32 STEMMA QT OLED chosen at the
time connects through the KB2040's built-in STEMMA QT port, without I2C routing
on the PCB. Firmware stays QMK (RP2040 is supported), host-to-display data goes
over QMK Raw HID.

We prefer the socketed module over a self-routed RP2040 QFN because fine-pitch
soldering of the RP2040 would be the biggest source of errors in hand assembly.
The actual custom part (key layout, board outline, display placement to fit the
tin) is not affected by this.

Later changes: the display became a Waveshare 1.3" 128×64 SH1106 OLED on a
4-pin header (the STEMMA QT OLED was not available), and the prototype firmware
became CircuitPython (ADR 0002).

---

## Consequences

**Positive:**
- Free key layout and board outline that fit the tin, no form-factor compromise
  as with the off-the-shelf boards.
- The STEMMA QT connector on the KB2040 saves I2C routing and a header for the OLED.
- No fine-pitch SMD soldering of the MCU: the KB2040 is socketed or mounted on
  coarse through-hole pads.
- Existing KiCad conventions (project layout, DRC before export) can be reused.

**Negative / Trade-offs:**
- More expensive and more work than an off-the-shelf board: schematic,
  placement, routing and manufacturing (Gerber to PCB service) before the first
  key can be pressed.
- The KB2040 (about 9 EUR) costs more than a bare RP2040 on the board.
- Sourcing from Adafruit (US) brings back the shipping-cost question; check
  European resellers.
- No existing QMK keymap for this board: matrix, pin map and OLED task have to
  be written from scratch.

---

## Considered Alternatives

| Option | Assessment |
|--------|------------|
| 0xCB 1337 (QMK, OLED, DFU) | Rejected: far too small for the tin, fixed key count and layout |
| DumbPad (board/kit, QMK, OLED, Pro Micro) | Rejected: same form-factor limit, plus soldering and expensive international shipping |
| Paintbrush (ZMK, OLED) | Rejected: wrong firmware base for live host data, designed for accessibility/ARTSEY |
| Adafruit Trinkey QT2040 + STEMMA QT OLED (no keys) | Rejected as the final solution: no keys; still a reference for the OLED connection |
| Custom PCB with a bare RP2040 (QFN, self-routed) | Rejected: fine-pitch SMD soldering is needlessly risky for hand assembly, with no benefit over the socketed module |
