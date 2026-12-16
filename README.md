<div align="center">

<img src="assets/logo.svg" width="112" alt="irrlicht-macropad logo: a pixel will-o'-the-wisp above three status lights">

# irrlicht-macropad

**Turn a knob to see what Claude Code is doing. Press it to jump right in.**

[![License](https://img.shields.io/badge/license-MIT-orange?color=%23FF9500)](LICENSE)
![CircuitPython](https://img.shields.io/badge/CircuitPython-10.x-8B5CF6)
![macOS](https://img.shields.io/badge/macOS-13%2B-34C759)
![Status](https://img.shields.io/badge/status-breadboard%20prototype-lightgrey)

</div>

<p align="center"><img src="assets/pages-demo.svg" width="460" alt="The display going through its screens: usage, sessions, detail, forecast, audio, focus timer, home and a waiting question"></p>

> An unofficial hardware companion for [Irrlicht](https://github.com/ingo-eichhorst/Irrlicht).
> Irrlicht puts a light per coding-agent session in your menu bar. This project
> moves those lights off the screen and onto a small OLED macropad next to your
> keyboard. Not affiliated with the Irrlicht project.

## What it does

- **Usage at a glance.** The 5-hour and 7-day Claude limits as bars with their
  reset times, plus a one-line session summary such as `3 working, 2 ready`.
- **Questions jump the queue.** When a session waits for you, the screen switches
  to *WAITING FOR YOU* with the project, the question and how long it has
  waited. The oldest open question comes first; with several, turn the knob
  to go through them (`2/3`).
- **Keys that do something.** Six keys and a rotary encoder trigger actions on the
  Mac: step through your open sessions, open a new `claude` session,
  push-to-talk dictation, lock the screen, Spotify, volume.
- **A wisp with a mood.** The home screen shows the clock, how many sessions
  work, wait, are ready or failed, and the pixel wisp next to it: sleepy when
  nothing runs, flickering while Claude works, hopping when someone waits.
- **Six pages on one knob.** Usage, sessions, detail, forecast, audio and a focus
  timer. See [Pages](#pages).
- **Installer on board.** Once the board is built and flashed, it carries its
  own Mac installer: plug it in and double-click `Install.command` on the
  `MACROPAD` drive.

<p align="center">
  <img src="images/macropad-front.jpg" width="49%" alt="The prototype: OLED with the wisp, knob and six keys with hand-drawn labels">
  <img src="images/macropad-wiring.jpg" width="49%" alt="Back of the prototype: KB2040 on the breadboard with all jumper wires">
  <img src="images/breadboard-prototype.jpg" width="49%" alt="Early breadboard prototype with KB2040 and six keys">
  <img src="images/oled-usage-screen.jpg" width="49%" alt="An early version of the usage page next to a terminal running Claude Code">
</p>

## Pages

**Turn** the knob to change pages. **Press** it to use the page you are on.

<p align="center"><img src="images/macropad-knob.webp" width="360" alt="Short clip of the real device: home screen, forecast, audio, focus timer and usage"><br><sub>The real thing, set to German. Pages with private session names are cut out.</sub></p>

<p align="center"><img src="assets/pages.svg" width="600" alt="All eight screens of the macropad with one line on what each is for"></p>

| Page | Answers the question | Press the knob to |
|---|---|---|
| **Usage** | How much of my Claude limits is gone, and when do they reset? | – |
| **Sessions** | Which sessions are open, and which one needs me? | pick a session and open its terminal |
| **Detail** | What is this session working on? Shows task, branch, model and how full its context is | flip through sessions and open one |
| **Forecast** | Will my 5-hour limit last, or when will I hit it? | – |
| **Audio** | – | set the volume by turning |
| **Focus** | How long until my break? | set a timer from 1 to 90 minutes |

Two more screens come without turning. The **home screen** shows the clock, how
many sessions work or wait, and a wisp that gets restless when Claude needs you.
A **question** takes over the display as soon as a session waits for you.

The dots on the right show which page you are on. A running timer keeps its bar
there on every page. The pictures come from the real firmware, with made-up
sessions.

## Keys

<p align="center"><img src="assets/keymap.svg" width="100%" alt="Key map: 1 status screen, 2 dictate, 3 Spotify, 4 new claude, 5 lock screen, 6 next session, knob turns pages, press opens a page"></p>

| Input | Action |
|---|---|
| 1 | Goes round: pages → home screen → waiting question (if any) → pages; leaves an entered page. After 5 min idle the home screen returns; any input wakes it |
| 2 | Dictation while held (sends Option+Space down/up to a push-to-talk app such as [Handy](https://github.com/cjpais/Handy)) |
| 3 | Spotify: if it is not running, start it with a playlist; after that play/pause. Brings Spotify to the front |
| 4 | Open a new Ghostty window and start `claude` in your project folder |
| 5 | Lock the screen |
| 6 | Bring the next open session to the front, one per press, oldest first (Irrlicht API) |
| Knob | Turn to change pages. Press to open a page: on *Sessions* turn to pick, press to bring that session to the front; on *Detail* turn to flip through the sessions, press to bring the one shown to the front; on *Audio* turn for volume, press again to leave; on *Focus* press, turn to pick 1–90 minutes, press to start (press again on the running timer stops it). A few seconds without input close the page too |
| Knob on a question | Turn to go through all waiting questions, past the first or last one to the pages; press brings the shown session to the front |

Keys 2–6 and the knob's page actions are handled by a small daemon on the Mac, so they work without any
keyboard-remapping tool. Actions, playlist and folder are plain Python and easy
to change, see [mac-host-daemon/README.md](mac-host-daemon/README.md).

## Status

A working breadboard prototype, used daily. The final build goes into a found
vintage tin box on a custom PCB; see the [roadmap](ROADMAP.md).
So far it has only been tested on one Mac; a fresh install elsewhere may need
a nudge, and reports are welcome.

<p align="center"><img src="images/tin-case.jpg" width="320" alt="The blue vintage tin box that will become the case"></p>

## Hardware

About 25 € of parts. A little soldering: the board's pin headers and two wires on each button:

- [Adafruit KB2040](https://www.adafruit.com/product/5302) (RP2040, Pro Micro footprint)
- Waveshare 1.3" OLED, 128×64, SH1106, I2C
- 6 tactile switches (6×6 mm), 1 rotary encoder with push switch (KY-040 / EC11)
- Breadboard, jumper wires, a USB-C **data** cable

Full list in [docs/bom.md](docs/bom.md), pin map in [docs/wiring.md](docs/wiring.md),
which hole each wire goes into in the
[breadboard map](docs/wiring.md#breadboard-map).

Building it with Claude Code? This repo ships two skills that Claude loads by
itself: `kb2040-pinout` (which pin is where) and `oled-display` (display setup
and fault finding).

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
| 3 | Spotify desktop app |
| 4 | [Ghostty](https://ghostty.org) 1.3 or newer (uses its AppleScript support) |
| 6, *Sessions* page | Irrlicht (already required) |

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
firmware/sync-to-board.sh
```

The script makes the drive match the repo: it **deletes any other `.py` file
next to `code.py`** and anything foreign in `Mac-Installer/`, so save your own
scripts first. `settings.toml`, `lib/` and `sd/` are left alone.

Unplug and replug the board once afterwards, so the new `boot.py` enables the
data port and renames the drive from `CIRCUITPY` to `MACROPAD`.

**3. Mac daemon.** Open the `MACROPAD` drive and double-click
`Mac-Installer/Install.command`. It checks Irrlicht and Python, installs the
daemon to `~/Library/Application Support/irrlicht-macropad/` and starts it at
login. macOS will ask once:

- **Accessibility** for *Irrlicht Macropad* (keys 2 and 5),
- **Automation** for Spotify, Ghostty and System Events, on the first press of keys 3, 4 and 5.

The prompts name *Irrlicht Macropad* because the daemon runs inside a tiny
launcher app.

Key 4 opens `claude` in your home folder and key 3 starts the author's playlist.
To change either, run the installer from Terminal with your own values; it keeps
them for later updates:

```sh
MACROPAD_CLAUDE_DIR=~/code MACROPAD_SPOTIFY_PLAYLIST=spotify:playlist:<id> \
  /Volumes/MACROPAD/Mac-Installer/Install.command
```

### Language

The display speaks English. For German, put this line into `settings.toml` on
the `MACROPAD` drive:

```toml
MACROPAD_LANG = "de"
```

The installer follows the macOS system language.

## How it works

<p align="center"><img src="assets/how-it-works.svg" width="100%" alt="Irrlicht's local API feeds the mac-host-daemon every 3 seconds; the daemon sends usage and page data over USB to the KB2040, which draws the OLED and reads six keys and a knob; key presses, page switches and focus requests go back to the daemon, which runs osascript actions on the Mac and asks Irrlicht to focus a session"></p>

The board shows up as two USB serial ports: the usual console and a data port
that carries one JSON object per line in both directions. More in
[docs/architecture.md](docs/architecture.md).

## Development

```sh
python3 -m unittest discover -s tests -v   # protocol, rendering logic, key dispatch
python3 tools/make_assets.py               # regenerate logo, icons, key map
python3 tools/make_screens.py <font.bdf>   # regenerate the page pictures (font link in the script)
node tools/make_breadboard.mjs             # regenerate the breadboard map
tools/make_diagram.sh                      # regenerate the "How it works" diagram (needs archify)
```

## Credits

Built on [Irrlicht](https://github.com/ingo-eichhorst/Irrlicht) by Ingo Eichhorst,
[CircuitPython](https://circuitpython.org) and the Adafruit CircuitPython
libraries. The status colours follow Irrlicht's convention: purple working,
orange waiting, green ready.

## License

[MIT](LICENSE)
