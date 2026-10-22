# ADR 0006: Visual identity — own pixel wisp with status dots

**Date:** 2026-10-22
**Status:** Accepted

---

## Context

The repo is going public and needs a logo, an app icon (for
`Irrlicht Macropad.app`, ADR 0005), a README banner and a GitHub social preview.

- The firmware boot screen showed a mascot derived from the irrlicht.io
  illustration. Irrlicht's code is MIT licensed; that does not release the
  character as a brand.
- The OLED is monochrome (SH1106, 128×64). Colour exists only off the device.
- Four directions were compared (tin case, the author's personal brand,
  Irrlicht's colour language, a 1-bit wisp) plus three mixes of the last two,
  at real sizes from 16 to 200 px.

---

## Decision

- **Motif:** an own 16×16 pixel figure, a will-o'-the-wisp ("Irrlicht" in
  German), not derived from irrlicht.io artwork. Its source is an ASCII grid in
  `firmware/boot_screen.py`; the boot screen draws it, and `tools/make_assets.py`
  generates all graphics from the same grid.
- **Icon (draft E3):** white figure on a dark background, below it three status
  dots in Irrlicht's state colours (purple working `#8b5cf6`, orange waiting
  `#ff9500`, green ready `#34c759`).
- **Keys (from draft E1):** glowing keycaps in the same colours for the keymap in
  the README and the social preview. Colour only where it means something:
  key 1 (status screen) green, key 4 (new claude session) purple, key 6 (jump to
  the waiting session) orange, the other keys dark.
- **App icon in Icon Composer format** (`assets/AppIcon.icon`, compiled by
  `actool` into `Assets.car` + `CFBundleIconName`). macOS 26+ puts a plain
  `.icns` into a grey tile; with `Assets.car` the system applies the mask and
  glass look itself. `actool` needs Xcode, but only for building.
- On the device the figure appears without colour; it replaces the derived
  mascot on the boot screen. On-device text is English by default.

---

## Consequences

**Positive:**
- One motif for device, icon and docs; no third-party character in the repo.
- Irrlicht users read the state colours immediately.
- All assets are reproducible from one script.

**Negative / Trade-offs:**
- The colour language leans on Irrlicht: ask the Irrlicht author before going public.
- The icon in `Irrlicht Macropad.app` changes the signature: grant the
  permissions (Accessibility, Automation) once more.
- The figure is a first draft; it still needs checking on the real OLED.

---

## Considered Alternatives

| Option | Assessment |
|--------|------------|
| A: Tin case with an OLED window | Rejected: at 16 px only a blue square, says nothing about sessions |
| B: The author's personal riso-style brand | Rejected: the repo would become self-promotion; halftones get lost below 32 px |
| C: Glowing keys alone | Partly adopted: keys for the keymap and social preview |
| D: Pixel wisp alone | Adopted as the motif, extended with the status dots |
| E2: Figure in a colour gradient | Rejected in favour of E3: figure and states kept apart, as on the display |
