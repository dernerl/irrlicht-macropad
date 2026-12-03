# CLAUDE.md — irrlicht-macropad

Hardware companion for Irrlicht: KB2040 + OLED + keys (CircuitPython) and a
Python daemon on the Mac. Start with `README.md` and `docs/architecture.md`.

- Board code (`firmware/`) must stay free of Mac logic; new actions go into
  `mac-host-daemon/irrlicht_daemon.py`.
- `firmware/display_protocol.py` runs on CircuitPython and CPython; keep it
  hardware-free so `tests/` can import it.
- On-device strings live in one dict with `en` and `de`; every new string
  needs both and must fit 20 characters / 120 px.
- Do not rebuild `mac-host-daemon/Irrlicht Macropad.app` casually: a new build
  has a new signature and every user must grant permissions again.
- Graphics come from `tools/make_assets.py`; edit the script, not the SVGs. The
  sprite itself lives in `firmware/boot_screen.py` (shared with the boot screen).
- The README diagram `assets/how-it-works.svg` comes from
  `docs/diagrams/how-it-works.json` via `tools/make_diagram.sh` (archify 3.3+);
  edit the JSON, not the SVG.
- `assets/breadboard.svg` comes from `docs/breadboard.html` via
  `node tools/make_breadboard.mjs`; edit the HTML, not the SVG.
- `assets/pages.svg` and `assets/pages-demo.svg` come from `tools/make_screens.py`,
  which runs the real firmware. Run it again after changing a page.
- Visible effects (windows, locks, dictation) need a manual check on hardware;
  mocked tests only prove dispatch.
- `boot.py` labels the board drive `MACROPAD`; a freshly flashed board shows
  `CIRCUITPY` until that `boot.py` has run once.

Tests: `python3 -m unittest discover -s tests -v`
