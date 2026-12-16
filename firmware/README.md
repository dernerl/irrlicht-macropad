# Firmware

CircuitPython firmware for the Adafruit KB2040 (RP2040). It draws the OLED,
reads six buttons and a rotary encoder, and talks to the Mac host daemon over
a second USB serial port. All Mac-side actions live in the daemon; the board
only reports key presses.

| File | Purpose |
|---|---|
| `boot.py` | Enables the second USB serial port (`usb_cdc` data channel) for the daemon protocol |
| `code.py` | Entry point: connects the three modules below and runs the main loop |
| `app.py` | Hardware-free: what happens on input, data and time (pages, questions, timer, idle wisp) |
| `screens.py` | Draws every screen |
| `hardware.py` | Pins, display, keys, encoder, serial data port |
| `display_protocol.py` | Hardware-free JSON-lines parser, payload validation and all on-device texts (English/German); also imported by `../tests/` |
| `boot_screen.py` | Hardware-free wisp sprite (the project's own pixel wisp), its frames and moods, boot/home layout |
| `icons.py` | Hardware-free 8×8 session state icons and the page dots |
| `chart.py` | Hardware-free drawing of the 5-hour curve on the forecast page |
| `focus_timer.py` | Hardware-free focus timer: presets, countdown, end |
| `test-display.py` | Bring-up test: OLED only, with an I2C scan |
| `sync-to-board.sh` | Copies the firmware and the Mac installer onto the board drive |

Tested on CircuitPython **10.2.1** with the matching 10.x library bundle.

## What the screens show

- **Boot screen** (5 s): the pixel wisp, blinking and floating, next to the
  project name.
- **Home screen:** the same wisp, now with the Mac's clock and the number of
  working, waiting, ready and failed sessions beside it. The wisp shows their
  mood: sleepy and slow when nothing runs, a flickering flame while sessions
  work, wide eyes and quick hops when one waits or failed. Button 1 goes
  round: pages → home screen → waiting question (if any) → pages.
- **Pages:** the encoder turns through them, dots at the right edge show
  which one is up. Pressing enters a page, six seconds without input leave it.
- **Usage page:** 5-hour and 7-day usage bars with reset times, and a session
  summary in the bottom row, e.g. `3 working, 2 ready` or `1 error, 3 busy`.
  `ready` means ready for input, not necessarily done. A value older than an
  hour shows its age next to the reset time (`Th 18:00, 3d old`); a value from
  a window that has already been reset shows `--`. Errors and unknown
  states are shown first. Without data it shows `--` and `waiting for daemon`,
  never made-up numbers.
- **Sessions page:** the number of sessions in the title and four rows with a
  state icon (filled = working, ? = waiting, tick = ready, ! = error), project
  and how long the session has been in that state. What waits for you comes
  first. Press, turn to select, press again: Irrlicht brings it to the front.
- **Detail page:** one session: state icon, project and position (`2/5`);
  branch, model and permission mode; two lines of the task, or the error
  class; a context bar (`ctx!` when Irrlicht reports pressure) and the age.
  Press, turn to flip through the sessions, press again to bring the shown
  one to the front.
- **Forecast page:** `5h 62%` and the reset time, the usage curve of the
  current 5-hour window with a dotted line for now and a dashed projection,
  and below when the limit will probably be reached (`full ~15:40`) or
  `lasts until reset`. Right after the daemon starts it says
  `collecting data...` until it has seen 10 minutes.
- **Focus page:** a timer that runs on the board alone. Press, turn to pick
  1–90 minutes, press to start. While it runs, a thin bar at the right edge
  shows the time left on every page; pressing on the focus page stops it. When
  time is up the board jumps to this page and blinks it until the next input
  (at most a minute).
- **Audio page:** press, then turn for the Mac volume; press again to leave
  and turn on to the next page. Play/pause is key 3.
- **Question screen:** as soon as Irrlicht reports a session as `waiting`, an
  inverted `WAITING FOR YOU` banner with project, two lines of the question,
  how long it has waited and, with several, its position (`waiting 4m  2/3`,
  oldest first). It takes priority over the other screens. Turning goes
  through the waiting questions; pressing brings the shown session to the
  front. Turning past the first or last question, or button 1, flips to the
  pages; a new question shows up again by itself. After 12 s without a
  valid snapshot the question is removed.
- **Idle:** after 5 minutes without a key or the encoder the home screen comes back,
  also over an open question, so the display does not show the same thing for
  hours. The next input wakes it up (button 1 is used up for that); a new
  question shows up right away.

Every line is at most 20 characters (120 px with the built-in 6×12 font).

## Language

On-device texts are English by default. For German, create
`MACROPAD/settings.toml` with:

```toml
MACROPAD_LANG = "de"
```

and reset the board. `sync-to-board.sh` never overwrites `settings.toml`
(nor `lib/` or `sd/`), but it deletes every other `.py` file on the drive. All
texts live in one dict in `display_protocol.py`; a new string needs an `en`
and a `de` entry, both within 20 characters (a test checks this).

## Setup (once per board)

You need a USB-C cable **with data lines**. See troubleshooting below; this was
the real blocker while building the prototype.

1. **Start the bootloader.** Connect the KB2040, hold `BOOT`, tap `RST`, release
   `BOOT`. A drive called `RPI-RP2` appears.
2. **Flash CircuitPython.** Download the `.uf2` from the
   [KB2040 page](https://circuitpython.org/board/adafruit_kb2040/) (10.2.1 was
   used; at least 9 is required for `i2cdisplaybus`) and drag it onto
   `RPI-RP2`. The board restarts as `CIRCUITPY` (step 5
   renames it to `MACROPAD`). A board fresh from the factory
   may run other firmware (ours showed up as `PicoArduino` without a drive);
   flashing replaces it.
3. **Copy libraries.** From the
   [Adafruit CircuitPython bundle](https://circuitpython.org/libraries) into
   `CIRCUITPY/lib/`. The bundle's major version must match CircuitPython's (10.x
   bundle for CircuitPython 10.x), otherwise you get an `ImportError` although
   the folder is there:
   - `adafruit_displayio_sh1106` (folder)
   - `adafruit_display_text` (folder)

   Everything else (`displayio`, `i2cdisplaybus`, `rotaryio`, `usb_cdc`,
   `terminalio`, `busio`, `digitalio`) is built into CircuitPython.
4. **Test the display alone** before anything else, so a fault is not hunted in
   three places at once:

   ```bash
   cp firmware/test-display.py /Volumes/CIRCUITPY/code.py
   screen /dev/tty.usbmodem* 115200      # quit: Ctrl-A K y
   ```

   Expected: `I2C devices found: 0x3c` in the console and "Irrlicht / Display OK"
   on the OLED. If `screen` cannot connect, try `cu.` instead of `tty.`. macOS
   may print "could not copy extended attributes" when copying to `CIRCUITPY`;
   that is harmless. On a board that already ran our `boot.py` the drive is
   called `MACROPAD`; use `/Volumes/MACROPAD/code.py` there.
5. **Copy the firmware:**

   ```bash
   firmware/sync-to-board.sh            # finds /Volumes/MACROPAD or /Volumes/CIRCUITPY
   ```

   It copies `boot.py`, `code.py`, all modules from the table above and
   the `Mac-Installer/` folder (daemon, pyserial, `Irrlicht Macropad.app`,
   `Install.command`), and only files that changed, because every write
   triggers an auto-reload. It needs pyserial in `mac-host-daemon/.venv`.
   **After `boot.py` changed, hard-reset the board** (unplug/replug or `RST`):
   `boot.py` is only read at boot. Then a second `/dev/tty.usbmodem*` device
   appears for the daemon, and the drive comes back as `MACROPAD`.

Then install the daemon on the Mac: double-click `Mac-Installer/Install.command`
on the `MACROPAD` drive (details in `../mac-host-daemon/README.md`).

## Buttons and encoder

Buttons on `D2`–`D7` (to GND, internal pull-ups), encoder CLK/DT on `D8`/`D9`
(consecutive GPIOs are required by `rotaryio`), encoder switch on `D10`, OLED on
`A1` (SCL) / `A0` (SDA). Full wiring: `../docs/wiring.md`.

- Button 1 stays on the board: it leaves an entered page, otherwise it goes
  round pages → home screen → waiting question (if any).
- Buttons 2–6 send `{"button": N}` on the data port; the daemon performs the
  action. Button 2 is a hold key and also sends `{"button": 2, "released": true}`.
  For button 6 the daemon picks the next session itself.
- The encoder acts on the page on screen (see `../docs/architecture.md`):
  page switches send `{"page": name}`, a chosen session `{"focus": id}`, and
  only the entered audio page sends `{"encoder": N}`. The push itself never
  leaves the board.

Without a connected daemon nothing happens except a console line.

## Troubleshooting

These are real failures from building the prototype.

| Symptom | Cause | Fix |
|---|---|---|
| No board drive (`MACROPAD` / `CIRCUITPY`), but the board LEDs are on | **Charge-only USB cable** without data lines (the actual cause here) | Use a cable proven to carry data |
| Still nothing with a good cable, USB log empty | `D-`/`D+` shorted: the KB2040 brings them out on the header right next to the USB-C socket; a solder bridge or a wire there kills USB while power keeps working | Test the bare board off the breadboard, check those solder joints |
| Board shows up as `PicoArduino` instead of `CIRCUITPY` | Factory firmware | Normal: `BOOT` + `RST`, then flash CircuitPython |
| `ERROR: no I2C device found` | Wiring, not software | SCL on `A1`, SDA on `A0`; VCC and GND contact; bridge split power rails |
| Address found, display stays black | Power or contrast | Check VCC/GND wiring first |
| Garbage stripe at the edge, image shifted by 2 columns | The SH1106 has 132 columns internally, 128 visible | `colstart=2`, already set in `hardware.py` and `test-display.py` |
| First text row cut off at the top | `label.Label` with plain `x`/`y` | Use `anchor_point=(0, 0)` (`top_label()` in `screens.py`) |
| `ImportError: no module named 'adafruit_displayio_sh1106'` | Library missing or bundle version mismatch | Get the bundle matching your CircuitPython version |
| `ValueError: SCL/SDA pin invalid` | Wrong pin pair | `A0`/`A1` are I2C1; argument order is `busio.I2C(scl, sda)` |
| Daemon log says "No Adafruit data port found" while the display shows `waiting for daemon` | `boot.py` missing or no hard reset since copying it | Copy `boot.py`, unplug and replug |
| Screen freezes and shows console text | `code.py` ended and dropped into the REPL | The main loop must never exit; check the console for the traceback |

How to tell a charge-only cable from the Mac side:

```bash
ls /Volumes/; ls /dev | grep tty.usbmodem
ioreg -p IOUSB -l -w 0 | grep -E '"idVendor" = (11914|9114)'
```

`11914` = `0x2E8A` (Raspberry Pi bootloader), `9114` = `0x239A` (Adafruit,
CircuitPython). No match although the LEDs are on: swap the cable. An empty USB
log means the Mac never saw an attach attempt, which is electrical, before any
driver is involved.

An I2C scan that finds **nothing** is practically always wiring or contact,
not the address. The address only matters once the scan finds something and
the display stays black.

## Known gaps

- No debouncing yet; fine for the prototype, `adafruit_debouncer` is an option.
- `hardware.py` uses the fixed I2C address `0x3C` (confirmed by scan on our
  hardware); `test-display.py` scans, so adjust the constant if yours differs.
- The new boot screen and the English texts have only been checked in the
  desktop simulation and unit tests, not yet on a real OLED.
