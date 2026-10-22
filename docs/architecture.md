# Architecture

This page describes the current MVP: a breadboard prototype that is used daily.
Where the project is heading is in [ROADMAP.md](../ROADMAP.md); why things are
the way they are is in the [ADRs](adr/).

## Overview

```mermaid
flowchart TB
    subgraph Mac["Mac"]
        Irrlicht["Irrlicht<br/>local API 127.0.0.1:7837"]
        subgraph Launchd["launchd · LaunchAgent"]
            Launcher["Irrlicht Macropad.app<br/>launcher (C, posix_spawn)"]
            Daemon["irrlicht_daemon.py<br/>/usr/bin/python3 + pyserial"]
            Launcher --> Daemon
        end
        Actions["Actions<br/>osascript · CGEvent · Irrlicht API"]
        Irrlicht -->|"GET /api/v1/sessions<br/>every 3 s"| Daemon
        Daemon --> Actions
        Actions -->|"POST /sessions/{id}/focus"| Irrlicht
    end

    subgraph Board["Adafruit KB2040 · CircuitPython"]
        Boot["boot.py<br/>enables 2nd USB CDC port"]
        Code["code.py<br/>screens, keys, encoder"]
        Proto["display_protocol.py<br/>parser + validation<br/>(hardware-free, unit-tested)"]
        OLED["SH1106 OLED 128×64<br/>I2C on A0/A1"]
        Inputs["6 keys D2–D7<br/>encoder D8/D9, switch D10"]
        Boot --> Code
        Proto --> Code
        Code --> OLED
        Inputs --> Code
    end

    Daemon <-->|"USB CDC data port<br/>JSON lines"| Code
```

Three pieces, each small enough to read in one sitting:

| Piece | Runs on | Job |
|---|---|---|
| [Irrlicht](https://github.com/ingo-eichhorst/Irrlicht) | Mac (menu bar app) | Watches coding-agent sessions and serves them on a local HTTP API |
| [mac-host-daemon](../mac-host-daemon/) | Mac (launchd) | Polls Irrlicht, condenses the snapshot into one display line, executes key actions |
| [firmware](../firmware/) | KB2040 | Draws the screens, reads keys and encoder, reports them back |

The board knows nothing about Claude, Irrlicht or the Mac. It renders what the
daemon sends and reports what was pressed. All logic that depends on the Mac
lives in the daemon, so actions can change without reflashing the board
([ADR 0003](adr/0003-keys-via-host-daemon-not-hid.md)).

## Data flow: Mac → board

Every 3 seconds the daemon reads `GET /api/v1/sessions` from Irrlicht and sends
one complete snapshot as a single JSON line:

```json
{"windows":[{"label":"5h","pct":22,"reset":"16:50"},{"label":"7d","pct":6,"reset":"Thu 19:00"}],
 "sessions":{"working":3,"ready":2,"waiting":1,"error":0,"unknown":0},
 "attention":{"session_id":"example-12345678","project":"irrlicht-macropad",
              "lines":["May I continue?",""],"count":1}}
```

- **windows**: the account-wide 5-hour and 7-day usage with reset time. `pct` is
  `null` when Irrlicht has no value.
- **sessions**: how many sessions are in each state. `ready` means ready for
  input, not necessarily finished.
- **attention**: the oldest session in state `waiting`, or `null`. A stored
  question text alone does not count, because Irrlicht keeps it after the
  session is answered. Empty `project` or `lines` make the board show a
  localized fallback.

The board accepts a line only if it is complete and within limits (2048 bytes,
printable ASCII, 20 characters per text field). Invalid lines change neither the
display nor the timeout. Without a valid line for 12 seconds the board shows
*waiting for daemon* instead of stale data, so an old question never stays
on screen.

## Data flow: board → Mac

Keys 2–7 (7 is the encoder switch) send `{"button": N}` on the same data port;
turning the encoder sends `{"encoder": N}` with the number of detents (clockwise
positive). Key 6 adds the `session_id` of the question on screen. Key 2 is a hold
key and also sends `{"button": 2, "released": true}`. Key 1 never leaves the
board; it only switches screens.

The daemon reads the port every 50 ms without blocking, so key presses do not
wait for the 3-second snapshot cycle. Volume changes run in their own thread,
because a sleeping USB audio device can stall `set volume` for seconds.

## Screens

| Screen | When | Shows |
|---|---|---|
| Boot | First 5 s, or toggled with key 1 | The pixel will-o'-the-wisp |
| Usage | Default | 5h and 7d bars with reset times, session summary line |
| Question | A session is `waiting` | Inverted *WAITING FOR YOU* header, project, two lines of the question, session id suffix, count of other waiting sessions |
| Disconnected | No valid line for 12 s | *waiting for daemon* |

Questions take priority over usage. Key 1 switches a question away to the usage
screen without acknowledging it; a new or changed question appears again.

## USB

`boot.py` enables a second USB CDC serial port next to the REPL console, so the
data channel never mixes with debug output. The board therefore shows up as two
`/dev/cu.usbmodem*` ports plus the `CIRCUITPY` drive. The daemon picks the data
port by Adafruit's USB vendor id `0x239A` and reconnects whenever the board is
plugged in again.

The `CIRCUITPY` drive also carries `Mac-Installer/`: the daemon, pyserial,
the launcher app and `Install.command`. A new Mac needs nothing but the board
([ADR 0004](adr/0004-autostart-launchagent-installer-on-circuitpy.md)).

## Mac side: launcher app and permissions

Keys 2 and 5 simulate key presses and need the Accessibility permission; keys 3,
4 and 5 control Spotify, Ghostty and System Events and need Automation permission. macOS grants
these to the process responsible for the daemon. A LaunchAgent that starts
`/usr/bin/python3` directly makes the prompts say *python3* or even *DeRez*.

So launchd starts `Irrlicht Macropad.app`, a 40-line C launcher that spawns
Python as a child and stays alive. macOS attributes the child to the app, and
every prompt reads *Irrlicht Macropad*
([ADR 0005](adr/0005-launcher-app-for-permission-prompts.md)). The app is
committed prebuilt and ad-hoc signed, because permissions are bound to its
signature: every Mac gets the same file.

## Tests

`tests/` runs on desktop Python without hardware:

- `test_attention.py`: payload validation, line parser limits, session summary
  text in both languages, attention selection.
- `test_buttons.py`: event parsing and dispatch of every key, with all
  `subprocess` calls mocked.

What the tests cannot show is the visible effect of an action (a window opening,
the screen locking). Those were checked by hand on the prototype.
