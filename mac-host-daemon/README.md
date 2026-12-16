# Mac host daemon

`irrlicht_daemon.py` connects [Irrlicht](https://github.com/ingo-eichhorst/Irrlicht)
to the macropad. Every three seconds it reads Irrlicht's live session snapshot
from `http://127.0.0.1:7837/api/v1/sessions` and sends one JSON line to the
board over USB. In the other direction it receives key presses and encoder
turns from the board and runs the matching action on the Mac.

It is a single Python file with one dependency (pyserial) and runs on the
`/usr/bin/python3` that ships with Apple's Command Line Tools.

## Install

Normal users never touch this folder: the board carries its own installer.
Plug the board in with a **data cable**, open the `MACROPAD` drive in Finder
and double-click `Mac-Installer/Install.command`. It

- offers to install Irrlicht if it is missing (official `install.sh`),
- checks for Python 3 and otherwise offers the Command Line Tools,
- copies the daemon, pyserial and `Irrlicht Macropad.app` to
  `~/Library/Application Support/irrlicht-macropad/`,
- sets up a LaunchAgent so the daemon runs from login on.

Next to it on the drive lies `README.txt`, a short plain-text version of these
steps for someone who only has the board. Its source is `board-readme.txt` in
this folder.

From the repo, `mac-host-daemon/Install.command` does the same (it takes
pyserial from `.venv`, see [Development](#development)). Run it again to
update; `--uninstall` removes everything except the log.

The installer talks English, or German when macOS prefers German.

### Settings

Settings are environment variables in the LaunchAgent. Pass them when running
the installer; later runs keep the previous values unless you pass new ones.

| Variable | Default | Effect |
|---|---|---|
| `MACROPAD_CLAUDE_DIR` | home folder | Folder key 4 opens `claude` in |
| `MACROPAD_SPOTIFY_PLAYLIST` | the author's public playlist | Spotify URI for key 3 |

```bash
MACROPAD_CLAUDE_DIR=~/code \
MACROPAD_SPOTIFY_PLAYLIST=spotify:playlist:37i9dQZF1DX5trt9i14X7j \
  ./Install.command
```

The display language is set in one place, `settings.toml` on the board (see
`firmware/README.md`). The daemon always sends English weekday abbreviations in
reset times ("Th 19:00"); the board translates them.

## Keys

| Key | Action | How |
|---|---|---|
| 1 | Switch screen (pages → home → waiting question → pages) | board only, sends nothing |
| 2 | Dictation with [Handy](https://github.com/cjpais/Handy) **while held** (Handy in push-to-talk mode) | starts Handy in the background if needed (`open -g`), then holds Option+Space via CGEvent (JXA) until release |
| 3 | Spotify: not running → start it with the playlist; running → play/pause; always brings Spotify to the front | `pgrep -x Spotify`, then `activate` plus `play track …` or `playpause` |
| 4 | New Ghostty window running `claude` in `MACROPAD_CLAUDE_DIR` | Ghostty AppleScript (1.3+): `initial working directory`, `initial input` |
| 5 | Lock screen | Ctrl+Cmd+Q via System Events |
| 6 | Bring the next open session to the front, one per press, ordered by `first_seen` | Irrlicht API `POST /api/v1/sessions/{id}/focus` |
| Encoder turn on the audio page | Mac volume, 5 % per detent, clockwise louder | own thread, see below |
| Session picked on the board | Bring it to the front | `{"focus": id}` → Irrlicht `POST /api/v1/sessions/{id}/focus` |

The board also reports which page it shows (`{"page": name}`); every snapshot
then carries that page's data: the session list, or one session for the
detail page (`{"page": "detail", "index": N}`), or the 5-hour curve with a
projection for the forecast page. For that curve the daemon remembers one
usage sample per minute of the current 5-hour window, in memory only. `--dry-run` prints a snapshot
with the detail of the most urgent session.

Volume changes run in a separate thread and are batched: a sleeping USB audio
device can block `set volume` for several seconds, which must not hold up
snapshots or keys.

A System Events `keystroke` does not work for key 2: Handy sees press and
release in the same millisecond and stops recording at once. If the board
disconnects or the daemon stops while key 2 is held, the daemon releases the
keys itself.

Trigger an action without the board:

```bash
python3 irrlicht_daemon.py --button 3          # key 2 is held for 3 s
python3 irrlicht_daemon.py --button 6          # next session
```

## Permissions

macOS asks once per Mac:

- **Accessibility** (macOS 27: "Device control and data access") for
  **Irrlicht Macropad**. Keys 2 and 5 simulate key presses and do nothing
  without it. Under launchd macOS would never ask on its own, so the daemon
  calls `AXIsProcessTrustedWithOptions` at start, which adds the entry and
  shows the prompt.
- **Automation** for Spotify (keys 3, 7), Ghostty (key 4) and System Events (key 5, which sends Ctrl+Cmd+Q), on the first press.

### Why there is an app in front of Python

macOS attributes permissions to the process that started the daemon. If the
LaunchAgent started `/usr/bin/python3` directly, the prompts would say
"python3", or even "DeRez" (a tool from the Command Line Tools). So the
LaunchAgent starts

```
Irrlicht Macropad.app/Contents/MacOS/irrlicht-macropad /usr/bin/python3 -u irrlicht_daemon.py
```

The launcher (`launcher/launcher.c`, a few lines of C) spawns Python as a
child with `posix_spawn` and keeps running, so Python and `osascript` count as
started by the app and every prompt names "Irrlicht Macropad". It forwards
SIGTERM to Python and passes the exit code back to launchd.

The app is **checked in as a build** (universal, ad-hoc signed) and goes to
every Mac via the board. macOS ties permissions to the signature: the same
file keeps them across reinstalls, a new build asks again. The build is not
reproducible (`actool` writes a different `Assets.car` each run), so only
rebuild with `launcher/build.sh` (needs Xcode) when `launcher.c`,
`Info.plist` or the icon really change.

LaunchAgent label and bundle id are `io.github.dernerl.irrlicht-macropad`.
Changing them would cost every existing install its permissions.

| What | Where |
|---|---|
| Daemon, pyserial, launcher app | `~/Library/Application Support/irrlicht-macropad/` |
| LaunchAgent | `~/Library/LaunchAgents/io.github.dernerl.irrlicht-macropad.plist` |
| Log | `~/Library/Logs/irrlicht-daemon.log` |

```bash
launchctl print gui/$(id -u)/io.github.dernerl.irrlicht-macropad | grep state   # running?
launchctl kickstart -k gui/$(id -u)/io.github.dernerl.irrlicht-macropad         # restart
tail -f ~/Library/Logs/irrlicht-daemon.log
```

## What the daemon sends

One complete JSON object per line:

```json
{"windows":[{"label":"5h","pct":22,"reset":"16:50"},{"label":"7d","pct":6,"reset":"Th 19:00"}],"sessions":{"working":3,"ready":2,"waiting":1,"error":0,"unknown":0},"attention":{"session_id":"example-12345678","project":"irrlicht-macropad","lines":["May I continue?",""],"count":1}}
```

- **Usage** (`windows`): the newest account-wide rate-limit sample of any
  session, fixed rows 5h and 7d. Missing values are `"pct": null`.
- **Sessions**: counts per state over all sessions in the snapshot, each
  session id once, independent of usage data.
- **Attention**: set when Irrlicht reports a session as `state == "waiting"`
  (questions and permission prompts). With several, the oldest open one comes
  first (waiting start, else `updated_at`, session id as tie-breaker), `count`
  says how many wait. Project and question are converted to ASCII for the
  display font and cut to two lines of 20 characters. Missing question text or
  project name are sent as empty strings; the board shows its own fallback.
  No waiting session: `"attention": null`. A leftover question text on a
  `ready` session does **not** raise an alert.

Irrlicht decides whether a session waits; the daemon does not classify
transcripts. Old `updated_at` values are no reason to drop a question: a real
unanswered question can wait for hours.

On API or serial errors the daemon sends **nothing** rather than stale data.
After 12 s without a valid snapshot the board shows that it is waiting for the
daemon instead of an old question.

### Board → Mac

Keys 2–6 send `{"button": N}`; key 2 also reports its release as
`{"button": 2, "released": true}`. The knob belongs to the page on screen, so
the board sends only the result: `{"page": name}` (the detail page adds
`"index"`), `{"question": N}`, `{"focus": session_id}`, and on the entered
audio page `{"encoder": N}` with N detents (clockwise positive). Full table in
`../docs/architecture.md`. The daemon reads the port every 50 ms without
blocking; a page or question switch is answered right away, other snapshots go
out every `--interval` seconds.

## Development

```bash
cd mac-host-daemon
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt     # pyserial; firmware/sync-to-board.sh copies it from here
.venv/bin/python3 irrlicht_daemon.py --dry-run # one snapshot, no USB
```

Stop the service first, otherwise two daemons fight over the port:

```bash
launchctl bootout gui/$(id -u)/io.github.dernerl.irrlicht-macropad
.venv/bin/python3 irrlicht_daemon.py           # foreground, Ctrl+C to stop
./Install.command                              # back to autostart
```

Port detection: at least two Adafruit CDC ports (VID `0x239A`), the
lexicographically last one is the data port. With several Adafruit boards pass
`--port /dev/cu.usbmodemXXXX`. `--interval` must be between 0 and 10 seconds
(default 3; the board times out after 12).

Tests, from the repo root: `python3 -m unittest discover -s tests -v`

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Log says "No Adafruit data port found" once | Normal without a board; the daemon connects when it is plugged in. Same errors are logged only once. |
| Display has power but waits for the daemon, no `/dev/cu.usbmodem*`, no `MACROPAD` | Charge-only USB cable without data lines. Use another cable. |
| Display waits for the daemon although the board is found | Irrlicht is not running (API on port 7837): `curl -s http://127.0.0.1:7837/api/v1/sessions` |
| Only one `usbmodem` port | `boot.py` missing or not active yet: copy it and hard-reset the board (unplug/replug). |
| "No Adafruit data port found" with two macropads plugged in | The daemon will not guess between them. Pass the data port with `--port /dev/cu.usbmodem…3`. |
| Keys 2 and 5 do nothing | Accessibility for "Irrlicht Macropad" is off. |
| Key 3, 4, 5 or 7 does nothing | Automation for Spotify/Ghostty/System Events was denied: System Settings → Privacy & Security → Automation. |
| Key 2 or 5: log says "osascript is not allowed to send keystrokes" | Accessibility for *Irrlicht Macropad* is off. After a rebuild or reinstall with a new app id an old entry with the same name may still be listed; remove it and enable the current one. |
| Permission prompts name python3 or DeRez | An old install starts Python directly. Run `Install.command` again. |
