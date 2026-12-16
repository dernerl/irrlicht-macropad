# Architecture

This page describes the current MVP: a breadboard prototype that is used daily.
Where the project is heading is in [ROADMAP.md](../ROADMAP.md).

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
        Code["code.py + app.py<br/>main loop, what happens when"]
        Screens["screens.py<br/>draws every screen"]
        Hardware["hardware.py<br/>pins, display, serial"]
        Proto["display_protocol.py<br/>parser + validation<br/>(hardware-free, unit-tested)"]
        OLED["SH1106 OLED 128×64<br/>I2C on A0/A1"]
        Inputs["6 keys D2–D7<br/>encoder D8/D9, switch D10"]
        Boot --> Code
        Proto --> Code
        Code --> Screens
        Screens --> OLED
        Inputs --> Hardware
        Hardware --> Code
    end

    Daemon <-->|"USB CDC data port<br/>JSON lines"| Hardware
```

Three pieces, each small enough to read in one sitting:

| Piece | Runs on | Job |
|---|---|---|
| [Irrlicht](https://github.com/ingo-eichhorst/Irrlicht) | Mac (menu bar app) | Watches coding-agent sessions and serves them on a local HTTP API |
| [mac-host-daemon](../mac-host-daemon/) | Mac (launchd) | Polls Irrlicht, condenses the snapshot into one display line, executes key actions |
| [firmware](../firmware/) | KB2040 | Draws the screens, reads keys and encoder, reports them back |

The board knows nothing about Claude, Irrlicht or the Mac. It renders what the
daemon sends and reports what was pressed. All logic that depends on the Mac
lives in the daemon, so actions can change without reflashing the board.

## Data flow: Mac → board

Every 3 seconds the daemon reads `GET /api/v1/sessions` from Irrlicht and sends
one complete snapshot as a single JSON line:

```json
{"windows":[{"label":"5h","pct":22,"reset":"16:50"},{"label":"7d","pct":6,"reset":"Thu 19:00"}],
 "sessions":{"working":3,"ready":2,"waiting":1,"error":0,"unknown":0},
 "attention":{"session_id":"example-12345678","project":"irrlicht-macropad",
              "lines":["May I continue?",""],"count":2,"index":0,"age":"4m",
              "latest":1795990549}}
```

- **windows**: the account-wide 5-hour and 7-day usage with reset time. `pct` is
  `null` when Irrlicht has no value, or when its sample belongs to a window
  that has already been reset. A sample older than an hour carries `age`
  (`"3d"`), and the board shows it next to the reset time
  (`Th 18:00, 3d old`). Irrlicht learns these values from Claude Code's
  status line, so sessions without one (e.g. in an editor extension) add
  nothing and the last value can be days old.
- **sessions**: how many sessions are in each state. `ready` means ready for
  input, not necessarily finished.
- **clock**: the Mac's time, `"HH:MM"`, for the home screen; the board has no
  clock of its own.
- **attention**: a session in state `waiting`, or `null`. Waiting sessions
  are ordered oldest first; `index` is the one the board asked for with
  `{"question": N}` (clamped), `count` how many wait, `age` how long this one
  has waited. `latest` is the start of the newest wait (Unix seconds): the
  board brings the question screen back only when it rises, so browsing, an
  answered question or the ticking age never count as news. A stored question
  text alone does not count, because Irrlicht keeps it after the session is
  answered. Empty `project` or `lines` make the board show a localized
  fallback.
- **page**: the data of the page the board shows (see *Pages* below), e.g.

  ```json
  {"name":"sessions","total":5,"rows":[{"id":"…","state":"waiting",
   "name":"my-project","age":"4m"}]}
  ```

  `sessions` carries up to 8 rows, most urgent first (waiting, error,
  working, unknown, ready; oldest first within a state). `age` counts from the
  start of the current state. Names arrive uncut; the board shortens them to
  its row width. If a line would exceed 2048 bytes, the daemon drops rows from
  the end rather than the whole line.

  `detail` carries one session in the same order, picked by the `index` the
  board asked for (clamped to the sessions there are):

  ```json
  {"name":"detail","index":1,"total":5,"id":"…","state":"working","age":"23m",
   "project":"my-project","meta":"main opus-5.5 auto",
   "lines":["fix the flaky test","in the parser ..."],"error":"","ctx":71,"warn":true}
  ```

  `meta` is branch, model and permission mode in 20 characters (the branch
  gives way), `lines` the task summary, `error` Irrlicht's error class,
  `ctx` the context fill in percent and `warn` true when Irrlicht's
  `pressure_level` is anything but `safe`. Without sessions only `name`,
  `index` 0 and `total` 0 arrive.
  `forecast` carries the current 5-hour window as 60 points of 5 minutes
  (`-1` where the daemon has no sample), the point of the present (`now`), the
  projected percentage at the reset (`end`, `-1` = no projection) and either
  `eta` (when the limit will be reached, `"15:40"` or `"Th 01:10"`) or
  `safe: true` (it lasts until the reset):

  ```json
  {"name":"forecast","points":[5,7,9,-1,…],"now":33,"end":100,"eta":"15:40","safe":false}
  ```

  The daemon keeps one sample per minute of the current window in memory,
  stamped with Irrlicht's `sampled_at` rather than the time it asked (an
  unchanged old value never becomes a fresh point), and projects with a least-squares line over the last hour, once it covers at
  least 10 minutes. After a daemon restart the curve starts empty. Irrlicht's
  own `rate_limit_forecast_eta` is not used: it was missing for most sessions
  and stale where present.
  Other pages carry no data.

The board accepts a line only if it is complete and within limits (2048 bytes,
printable ASCII, 20 characters per text field). Invalid lines change neither the
display nor the timeout. Without a valid line for 12 seconds the board shows
*waiting for daemon* instead of stale data, so an old question never stays
on screen.

## Data flow: board → Mac

Keys 2–6 send `{"button": N}` on the same data port. For key 6 the daemon
picks the next session itself. Key 2 is a hold key and also sends
`{"button": 2, "released": true}`. Key 1 never leaves the board.

The encoder belongs to the page on screen, so the board decides what a turn
or a press means and sends only the result:

| Event | When |
|---|---|
| `{"page": "sessions"}` | The board switched pages, (re)connected, or got a line without data for its page. The daemon remembers the page and answers at once instead of waiting for the next cycle. The detail page adds `"index": N` (0–99) and sends a new one for every turn while it is entered |
| `{"question": N}` | Turning on the question screen (0 = oldest), on reconnect, and back to 0 when a new question arrives |
| `{"focus": "<session id>"}` | Press on a selected session row, or on the question screen. The daemon calls Irrlicht's focus endpoint; key 6 continues its round from there |
| `{"encoder": N}` | Turning on the entered audio page: detents, clockwise positive |

The board sends a session id rather than a row index, so a list that reorders
between seeing and pressing never focuses the wrong session.

The daemon reads the port every 50 ms without blocking, so key presses do not
wait for the 3-second snapshot cycle. Volume changes run in their own thread,
because a sleeping USB audio device can stall `set volume` for seconds.

## Screens

| Screen | When | Shows |
|---|---|---|
| Boot | First 5 s | The pixel will-o'-the-wisp next to the project name |
| Home | Key 1 from the pages, or 5 min without input | The wisp in the mood of all sessions (calm: nothing works or waits; busy: flickering flame; alarmed: something waits or failed, quick hops), the Mac's clock (`clock` in the snapshot) and the counts of working, waiting, ready and failed sessions |
| Usage page | Default | 5h and 7d bars with reset times, session summary line |
| Sessions page | Turn the knob | Count in the title, then four rows: state icon, project, age |
| Forecast page | Turn the knob | `5h 62%` and the reset time; the curve of the 5-hour window (dotted top = 100 %, dotted vertical = now, dashed = projection); `full ~15:40`, `lasts until reset`, `limit reached` or `collecting data...` |
| Detail page | Turn the knob | State icon, project and position (`2/5`); branch, model, mode; two lines of the task (the second replaced by `! <error class>`); context bar (`ctx!` on pressure) and age |
| Audio page | Turn the knob | How to change the volume |
| Focus page | Turn the knob | A focus timer that runs on the board alone: big `mm:ss`, a shrinking bar, the next step. While it runs, a thin bar at the bottom of the dot column shows the time left on every page and the home screen; at the end the board jumps to this page and blinks it for a minute or until the next input |
| Question | A session is `waiting` | Inverted *WAITING FOR YOU* header, project, two lines of the question, how long it has waited and its position (`waiting 4m  2/3`) |
| Disconnected | No valid line for 12 s | *waiting for daemon* |

## Pages

The knob turns through the pages (`PAGES` in `display_protocol.py`, wrapping
around); a column of dots at the right edge shows which one is up (a filled
3×3 cell for the current page, a single pixel for the others). Nothing else
uses x 125–127, so the column can grow; the usage percentages end at x 122. Pressing the knob
*enters* a page: on the session list a white bar marks the selected row,
turning moves it (the list scrolls) and pressing focuses that session; on the
detail page the header turns white, turning flips through the sessions (it
starts at the most urgent one each time the page comes up) and pressing
focuses the session shown; on the
audio page turning sets the volume and pressing again leaves; on the focus
page turning picks the minutes (1–90) and pressing starts the timer and
leaves; pressing on a running timer stops it (there is no pause, so a press
never means two things). Six seconds
without input, key 1, or a new question leave the page too. The encoder push
never reaches the daemon as a key; play/pause is key 3.

Questions take priority over every page. Turning goes through the waiting
questions; turning past the first or last one, or key 1, switches them away to
the pages without acknowledging anything. Key 1 goes round: pages → home →
the waiting question (if any) → pages, so the home screen stays reachable
while a question waits for days. A new question (see `latest`)
appears again, starting with the oldest.

## USB

`boot.py` enables a second USB CDC serial port next to the REPL console, so the
data channel never mixes with debug output. The board therefore shows up as two
`/dev/cu.usbmodem*` ports plus the `MACROPAD` drive (`boot.py` sets the label). The daemon picks the data
port by Adafruit's USB vendor id `0x239A` and reconnects whenever the board is
plugged in again.

The `MACROPAD` drive also carries `Mac-Installer/`: the daemon, pyserial,
the launcher app and `Install.command`. A new Mac needs nothing but the board.

## Mac side: launcher app and permissions

Keys 2 and 5 simulate key presses and need the Accessibility permission; keys 3,
4 and 5 control Spotify, Ghostty and System Events and need Automation permission. macOS grants
these to the process responsible for the daemon. A LaunchAgent that starts
`/usr/bin/python3` directly makes the prompts say *python3* or even *DeRez*.

So launchd starts `Irrlicht Macropad.app`, a 40-line C launcher that spawns
Python as a child and stays alive. macOS attributes the child to the app, and
every prompt reads *Irrlicht Macropad*. The app is
committed prebuilt and ad-hoc signed, because permissions are bound to its
signature: every Mac gets the same file.

## Tests

`tests/` runs on desktop Python without hardware:

- `test_attention.py`: payload validation, line parser limits, session summary
  text in both languages, the question queue.
- `test_buttons.py`: event parsing and dispatch of every key, with all
  `subprocess` calls mocked.
- `test_pages.py`: page protocol, session list and detail page, page events.
- `test_forecast.py`: 5-hour history, projection, stale values, the drawn curve.
- `test_home.py`: the wisp's moods and frames, clock and counts.
- `test_timer.py`: the focus timer.

What the tests cannot show is the visible effect of an action (a window opening,
the screen locking). Those were checked by hand on the prototype.
