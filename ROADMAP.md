# Roadmap

Where the project stands and where it is going. The final device is a found
vintage tin box (inside 125 × 279 mm) with a custom PCB, an OLED window in the
lid and the keys set into it.

## Done: research and platform

- Confirmed Irrlicht as the data source (local API, CLI, session files).
- Compared off-the-shelf macropads (0xCB 1337, DumbPad, Paintbrush). None fits the
  tin, so the project gets its own PCB around an Adafruit KB2040.
- Decided to validate everything on a breadboard before ordering a PCB.

## Done: breadboard prototype (MVP)

- KB2040, 128×64 SH1106 OLED, six keys and an encoder on a breadboard, CircuitPython.
- Usage screen with 5h/7d bars and a session summary.
- Waiting questions take over the screen; stale data times out after 12 s.
- Keys 2–6 and the encoder trigger actions on the Mac through the host daemon.
- Autostart via LaunchAgent and an installer that lives on the board.
- Permission prompts under the project's own name.
- Own visual identity and boot screen.
- The wisp returns after 5 minutes without input; key 6 steps through all open sessions.

## Done: pages on the knob

The knob turns through pages that show more of what Irrlicht knows.

- [x] Page carousel with dots; the board asks the daemon for the visible page's data.
- [x] Session list: every session with state, project and age, most urgent first;
      pick one and its terminal comes to the front. Audio moves to its own page.
- [x] Session detail: task, branch, model, mode, context bar with a warning, age;
      turn through the sessions, press to bring one to the front.
- [x] Question queue: how long each question has waited, turn through all of them.
- [x] Usage forecast: the 5-hour curve and when the limit will probably be reached.
- [x] Home screen: the wisp shows the overall mood (calm, busy, alarmed), with clock and counts.
- [x] Focus timer that runs on the board; the end blinks the display.

## Next: make it usable for others

- [ ] Maybe a piezo buzzer for the end of the focus timer and for new questions.
- [ ] Configurable actions: keys, playlist and project folder from a config file
      instead of constants in the daemon.
- [ ] Observe real waiting questions over a few weeks (so far tested with real
      sessions and synthetic payloads).
- [ ] Test the installer on a second Mac, including the "Irrlicht missing" path.
- [ ] Decide whether CircuitPython stays or QMK/VIAL is worth it for remapping.
      Only after more daily use.

## Later: custom PCB

- [ ] Measure the tin and fix the layout: OLED window, key positions, hinge, cable exit.
- [ ] Final key layout (count, arrangement, MX or Choc switches).
- [ ] Schematic and PCB in KiCad: KB2040 socketed, direct-pin keys, OLED header, encoder.
- [ ] Order PCBs, assemble with hot-swap sockets.

## Later: into the tin

- [ ] Cut the OLED window and key openings into the lid.
- [ ] Mount, route cables, strain relief for the USB cable.

## Ideas, not planned

Irrlicht's own [story](https://irrlicht.io/docs/story.html) talks about sessions
getting a voice and leaving the laptop. Both fit this device: a chime when a
session starts waiting, or one macropad showing sessions from several machines.
