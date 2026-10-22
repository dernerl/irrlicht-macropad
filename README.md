<div align="center">

<img src="assets/logo.svg" width="112" alt="irrlicht-macropad logo: a pixel will-o'-the-wisp above three status lights">

# irrlicht-macropad

**Your Claude Code sessions on a desk display, with keys that act on them.**

[![License](https://img.shields.io/badge/license-MIT-orange?color=%23FF9500)](LICENSE)
![CircuitPython](https://img.shields.io/badge/CircuitPython-10.x-8B5CF6)
![macOS](https://img.shields.io/badge/macOS-13%2B-34C759)
![Status](https://img.shields.io/badge/status-breadboard%20prototype-lightgrey)

</div>

> An unofficial hardware companion for [Irrlicht](https://github.com/ingo-eichhorst/Irrlicht).
> Irrlicht puts a light per coding-agent session in your menu bar. This project
> moves those lights off the screen and onto a small OLED macropad next to your
> keyboard. Not affiliated with the Irrlicht project.

## What it does

- **Usage at a glance.** The 5-hour and 7-day Claude limits as bars with their
  reset times, plus a one-line session summary such as `3 working, 2 ready`.
- **Questions jump the queue.** When a session waits for you, the screen switches
  to *WAITING FOR YOU* with the project and the question. The oldest open
  question wins; the count of others is shown below.
- **Keys that do something.** Six keys and a rotary encoder trigger actions on the
  Mac: bring the waiting session to the front, open a new `claude` session,
  push-to-talk dictation, lock the screen, a playlist, volume.
- **Plug in and go.** The board carries its own Mac installer. Plug it in, double-click
  `Install.command` on the `CIRCUITPY` drive, done.

<p align="center">
  <img src="images/breadboard-prototype.jpg" width="49%" alt="Breadboard prototype with KB2040, six keys and an encoder">
  <img src="images/oled-usage-screen.jpg" width="49%" alt="The OLED showing usage bars next to a terminal running Claude Code">
</p>

## Keys

<p align="center"><img src="assets/keymap.svg" width="100%" alt="Key map: 1 status screen, 2 dictate, 3 playlist, 4 new claude, 5 lock screen, 6 jump to waiting session, knob volume and play/pause"></p>

| Input | Action |
|---|---|
| 1 | Toggle boot screen ↔ usage screen; with an open question, question ↔ usage |
| 2 | Dictation while held (sends Option+Space down/up to a push-to-talk app such as [Handy](https://github.com/cjpais/Handy)) |
| 3 | Play a Spotify playlist |
| 4 | Open a new Ghostty window and start `claude` in your project folder |
| 5 | Lock the screen |
| 6 | Bring the session whose question is on screen to the front (Irrlicht API) |
| Knob | Turn for volume, press for play/pause |

Keys 2–7 are handled by a small daemon on the Mac, so they work without any
keyboard-remapping tool. Actions, playlist and folder are plain Python and easy
to change, see [mac-host-daemon/README.md](mac-host-daemon/README.md).

## Status

A working breadboard prototype, used daily. The final build goes into a found
vintage tin box on a custom PCB; see the [roadmap](ROADMAP.md).

<p align="center"><img src="images/tin-case.jpg" width="320" alt="The blue vintage tin box that will become the case"></p>

## Hardware

About 30 € of parts, no soldering beyond the board's pin headers:

- [Adafruit KB2040](https://www.adafruit.com/product/5302) (RP2040, Pro Micro footprint)
- Waveshare 1.3" OLED, 128×64, SH1106, I2C
- 6 tactile switches (6×6 mm), 1 rotary encoder with push switch (KY-040 / EC11)
- Breadboard, jumper wires, a USB-C **data** cable

Full list in [docs/bom.md](docs/bom.md), pin map in [docs/wiring.md](docs/wiring.md).

## Install

You need three things: Irrlicht on the Mac, the firmware on the board, and the
Mac daemon.

**Requirements:** macOS 13 or newer, Claude Code, and Python 3.9+ from the
Xcode Command Line Tools (`xcode-select --install`; the installer offers it).
The keys use apps you may already have; each key works on its own, so skip the
ones you don't need:

| Key | Needs |
|---|---|
| 2 | [Handy](https://github.com/cjpais/Handy) (or any app with a push-to-talk shortcut on Option+Space) |
| 3, knob press | Spotify desktop app |
| 4 | [Ghostty](https://ghostty.org) 1.3 or newer (uses its AppleScript support) |
| 6 | Irrlicht (already required) |

**1. Irrlicht** (macOS 13+):

```sh
curl -fsSL https://irrlicht.io/install.sh | sh
```

Allow it to add its hooks to `~/.claude/settings.json` when asked. Check that
`curl -s http://127.0.0.1:7837/api/v1/sessions` answers.

**2. Firmware.** Flash CircuitPython onto the KB2040 and add two libraries from
the Adafruit bundle (see [firmware/README.md](firmware/README.md)). Then copy the
firmware and the Mac installer to the board. The installer on the board carries
pyserial, which the sync script takes from a local venv:

```sh
git clone https://github.com/dernerl/irrlicht-macropad.git && cd irrlicht-macropad
python3 -m venv mac-host-daemon/.venv
mac-host-daemon/.venv/bin/pip install -r mac-host-daemon/requirements.txt
firmware/sync-to-board.sh /Volumes/CIRCUITPY
```

Unplug and replug the board once afterwards, so the new `boot.py` enables the
data port.

**3. Mac daemon.** Open the `CIRCUITPY` drive and double-click
`Mac-Installer/Install.command`. It checks Irrlicht and Python, installs the
daemon to `~/Library/Application Support/irrlicht-macropad/` and starts it at
login. macOS will ask once:

- **Accessibility** for *Irrlicht Macropad* (keys 2 and 5),
- **Automation** for Spotify, Ghostty and System Events, on the first press of keys 3, 4 and 5.

The prompts name *Irrlicht Macropad* because the daemon runs inside a tiny
launcher app ([ADR 0005](docs/adr/0005-launcher-app-for-permission-prompts.md)).

Key 4 opens `claude` in your home folder and key 3 plays the author's playlist.
To change either, run the installer from Terminal with your own values; it keeps
them for later updates:

```sh
MACROPAD_CLAUDE_DIR=~/code MACROPAD_SPOTIFY_PLAYLIST=spotify:playlist:<id> \
  /Volumes/CIRCUITPY/Mac-Installer/Install.command
```

### Language

The display speaks English. For German, put this line into `settings.toml` on
the `CIRCUITPY` drive:

```toml
MACROPAD_LANG = "de"
```

The installer follows the macOS system language.

## How it works

```mermaid
flowchart LR
    Irrlicht["Irrlicht<br/>local API :7837"] -->|session snapshot| Daemon["mac-host-daemon<br/>(Python, launchd)"]
    Daemon -->|"JSON line per update<br/>usage · session counts · question"| Board["KB2040<br/>CircuitPython"]
    Board --> OLED["128×64 OLED"]
    Keys["6 keys + encoder"] --> Board
    Board -->|"{&quot;button&quot;: N}"| Daemon
    Daemon -->|osascript · Irrlicht API| Mac["Spotify · Ghostty · lock · volume"]
```

The board shows up as two USB serial ports: the usual console and a data port
that carries one JSON object per line in both directions. More in
[docs/architecture.md](docs/architecture.md).

## Development

```sh
python3 -m unittest discover -s tests -v   # protocol, rendering logic, key dispatch
python3 tools/make_assets.py               # regenerate logo, icons, key map
```

Design decisions are recorded as ADRs in [docs/adr/](docs/adr/).

## Credits

Built on [Irrlicht](https://github.com/ingo-eichhorst/Irrlicht) by Ingo Eichhorst,
[CircuitPython](https://circuitpython.org) and the Adafruit CircuitPython
libraries. The status colours follow Irrlicht's convention: purple working,
orange waiting, green ready.

## License

[MIT](LICENSE)
