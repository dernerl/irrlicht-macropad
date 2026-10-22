# ADR 0002: Breadboard prototype before a custom PCB

**Date:** 2026-07-22
**Status:** Accepted

> Written for a separate KiCad project that is not published yet.

---

## Context

ADR 0001 sets the electronics platform (Adafruit KB2040 + OLED, QMK as firmware
candidate) for a custom PCB that goes into a tin (125×279 mm). The author was
new to embedded hardware and keyboard firmware. A mistake in the PCB design (pin
map, footprint, matrix wiring) usually shows only after manufacturing and
assembly, the most expensive moment to learn. At the same time, the interaction
of the finished macropad (what do the keys do, what does the encoder do?) was
not settled and could only be decided by trying it.

For a handful of keys, direct-pin wiring without a diode matrix is enough, which
makes a temporary build without a PCB simple.

---

## Decision

We first build a breadboard / perfboard prototype with exactly the electronics
chosen in ADR 0001 (KB2040 + OLED + keys + EC11 encoder, all wired directly
without a matrix). It validates the firmware, the Irrlicht data path (host
daemon → board → display) and the interaction design before the key layout and
PCB layout are fixed and manufactured.

The prototype uses CircuitPython instead of QMK, because changes take effect
without compiling and flashing, which suits learning and experimenting better
than QMK's compile-flash cycle. QMK vs. CircuitPython for the *final* board is
deliberately decided after the prototype phase (see the roadmap), not upfront.

---

## Consequences

**Positive:**
- Firmware and wiring mistakes cost only time on a breadboard; on a
  manufactured PCB they can cost a full production run.
- KB2040, CircuitPython and the OLED are learned hands-on before harder
  decisions (key layout, PCB routing).
- The full Irrlicht data path (host daemon, polling, display) can be tested end
  to end, independent of the final form factor.
- The prototype's KB2040 is not lost: it moves to the final PCB, or a second
  one costs about 9 EUR.

**Negative / Trade-offs:**
- An extra step before the actual PCB project delays the first version in the tin.
- The breadboard does not have the final form factor; ergonomic findings
  transfer only partly to the tin.
- If QMK wins in the end, the firmware for the final board has to be rewritten
  (there is no automatic path from CircuitPython to QMK).

---

## Considered Alternatives

| Option | Assessment |
|--------|------------|
| Start with the custom PCB design (no prototype) | Rejected: design mistakes would show only after manufacturing, too expensive for a first iteration without embedded experience |
| Prototype in QMK instead of CircuitPython | Rejected for the prototype phase: the compile/flash cycle slows learning; QMK stays an option for the final board |
