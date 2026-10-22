# ADR 0004: Autostart with a LaunchAgent, installer on the board

**Date:** 2026-10-21
**Status:** Accepted (extended by ADR 0005)

---

## Context

Until now the `mac-host-daemon` was started by hand (`nohup` from a terminal).
Without a running daemon, keys 2–7 do nothing and after 12 s the display shows
a "waiting for daemon" message (ADR 0003). Two wishes:

1. Plug in the board and the daemon is running, without having to think about it.
2. Plug it into another Mac and get offered the required installs.

Constraints:

- The daemon already waits for the board by itself and reconnects on every plug-in.
- macOS never runs anything automatically from a USB device.
- Besides its two CDC ports, the KB2040 shows up as a drive `CIRCUITPY`
  (7 MB, a little over 100 KB used).
- Keys 2 and 5 need the Accessibility permission. It is granted per program
  file; Homebrew Python changes its path with every upgrade.
- The daemon runs unchanged with `/usr/bin/python3` (3.9, Command Line Tools);
  its only dependency is pyserial, pure Python.

---

## Decision

- **Autostart:** LaunchAgent `io.github.dernerl.irrlicht-macropad` with `RunAtLoad` and
  `KeepAlive`. It runs from login onward, not only when the board is plugged in.
- **Python:** `/usr/bin/python3`, pyserial as a folder next to the daemon, no
  venv. Installed to `~/Library/Application Support/irrlicht-macropad/`.
- **Installer on the board:** `firmware/sync-to-board.sh` puts
  `Mac-Installer/` with `Install.command`, the daemon and pyserial on
  `CIRCUITPY`. A double-click installs the daemon and autostart, and offers
  Irrlicht through its official `install.sh` if it is missing.
- On startup the daemon calls `AXIsProcessTrustedWithOptions` with a prompt so
  that it shows up in the Accessibility list. Under launchd, macOS otherwise
  never asks when a key is pressed.

---

## Consequences

**Positive:**
- Plugging in is enough; after a restart or crash launchd brings the daemon back.
- Another Mac is set up without the repo and without internet (except for
  Irrlicht): plug in the board, double-click.
- Permissions survive `brew upgrade` because the Python path stays the same.

**Negative / Trade-offs:**
- The daemon also runs without a board and polls the USB ports every 3 s
  (negligible). It logs repeated identical errors only once.
- The running copy lives outside the repo. After code changes, run
  `Install.command` again; it stops daemons started by hand.
- Two copies of the daemon (repo, board) can drift apart; `sync-to-board.sh`
  keeps them together if you use it.
- It is not fully automatic: the double-click and one-time permissions
  (Accessibility, Automation) remain per Mac.

**Neutral:**
- The board now carries Mac software. On FAT, macOS creates `._*` files;
  CircuitPython ignores them.

---

## Considered Alternatives

| Option | Assessment |
|--------|------------|
| LaunchAgent with `LaunchEvents` (IOKit matching on VID `0x239A`), starts only on plug-in | Rejected: the daemon would have to quit itself on unplug; more machinery for the same experience |
| Homebrew Python or a venv in the repo as the LaunchAgent's program | Rejected: the path changes on upgrades and the Accessibility permission is lost |
| Board types an install command into Terminal as a HID keyboard | Rejected: BadUSB pattern, security software flags it; contradicts ADR 0003 |
| Extra hardware (e.g. a separate USB stick) | Unnecessary: `CIRCUITPY` is already a drive with enough space |
