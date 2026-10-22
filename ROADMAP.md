# Roadmap

Where the project stands and where it is going. The final device is a found
vintage tin box (inside 125 × 279 mm) with a custom PCB, an OLED window in the
lid and the keys set into it.

## Done: research and platform

- Confirmed Irrlicht as the data source (local API, CLI, session files).
- Compared off-the-shelf macropads (0xCB 1337, DumbPad, Paintbrush). None fits the
  tin, so the project gets its own PCB around an Adafruit KB2040
  ([ADR 0001](docs/adr/0001-electronics-platform.md)).
- Decided to validate everything on a breadboard before ordering a PCB
  ([ADR 0002](docs/adr/0002-breadboard-prototype-before-custom-pcb.md)).

## Done: breadboard prototype (MVP)

- KB2040, 128×64 SH1106 OLED, six keys and an encoder on a breadboard, CircuitPython.
- Usage screen with 5h/7d bars and a session summary.
- Waiting questions take over the screen; stale data times out after 12 s.
- Keys 2–6 and the encoder trigger actions on the Mac through the host daemon
  ([ADR 0003](docs/adr/0003-keys-via-host-daemon-not-hid.md)).
- Autostart via LaunchAgent and an installer that lives on the board
  ([ADR 0004](docs/adr/0004-autostart-launchagent-installer-on-circuitpy.md)).
- Permission prompts under the project's own name
  ([ADR 0005](docs/adr/0005-launcher-app-for-permission-prompts.md)).
- Own visual identity and boot screen
  ([ADR 0006](docs/adr/0006-visual-identity-pixel-wisp.md)).

## Next: make it usable for others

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
