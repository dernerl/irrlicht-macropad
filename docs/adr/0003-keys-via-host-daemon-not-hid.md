# ADR 0003: Key actions through the host daemon instead of a HID keyboard

**Date:** 2026-10-21
**Status:** Accepted

---

## Context

The breadboard prototype (ADR 0002) has six keys on `D2`–`D7`. Key 1 switches
the screen locally on the board. Keys 2–6 should trigger actions on the Mac:
dictation with the Handy app, a Spotify playlist, Ghostty with `claude` in a
working folder (at the time of the decision: the frontmost Finder folder), lock
the screen, and bring forward the session whose question the OLED is showing.

A macropad usually does this as a USB HID keyboard: the board sends shortcuts,
and a hotkey tool on the Mac (Hammerspoon, BetterTouchTool, Keyboard Maestro)
maps them to actions. ADR 0001 names QMK as the firmware candidate, which works
exactly that way.

Constraints at the time of the decision:

- The firmware is CircuitPython and already has a second `usb_cdc` port
  (`boot.py`) over which the `mac-host-daemon` sends usage and questions to the
  board every 3 s.
- The daemon runs on the Mac the whole time the pad is in use.
- No hotkey tool is installed on the Mac.
- Key 6 needs context that only the board has: which session is on screen. A
  keyboard shortcut cannot carry that information.
- Irrlicht offers `POST /api/v1/sessions/{id}/focus` to bring a session's
  terminal to the front.

---

## Decision

Keys 2–6 go over the existing data port: for each key press the board writes a
JSON line `{"button": N}` (key 6 adds `session_id`). The `mac-host-daemon` reads
the port non-blocking every 50 ms and calls one Python function per key
(`subprocess`/`osascript`, the Irrlicht API for key 6). The board does not
register as a HID keyboard.

---

## Consequences

**Positive:**
- No new software on the Mac: daemon and data port already exist, only the
  reverse direction was added.
- Actions can use context from the board (key 6: session ID of the question on screen).
- Actions are plain Python with unit tests (`tests/test_buttons.py`) and can be
  triggered without a board (`irrlicht_daemon.py --button N`).
- No collision with existing keyboard shortcuts on the Mac.

**Negative / Trade-offs:**
- Without a running daemon, keys 2–6 do nothing (key 1 still works).
- On another computer the pad is not a keyboard; the actions are tied to a Mac
  running the daemon.
- Remapping means changing Python code and restarting the daemon. There is no UI for it.
- Keys 2 and 5 simulate key presses and need the macOS Accessibility permission
  for the process that starts the daemon. Keys 3 and 4 need an Automation
  permission once.

**Neutral:**
- The data port is now bidirectional. Protocol changes affect firmware and
  daemon together; both have to be updated together (already true for the
  Mac-to-board direction).
- The open roadmap question "CircuitPython or QMK/VIAL" gains weight: switching
  to QMK would replace this path and need a hotkey tool on the Mac plus another
  solution for key 6.

---

## Considered Alternatives

| Option | Assessment |
|--------|------------|
| HID keyboard (`adafruit_hid`) + hotkey tool on the Mac | Rejected: needs extra Mac software that is not installed; key 6 cannot send a session ID |
| HID keyboard sending shortcuts for macOS/app functions directly (e.g. Ctrl+Cmd+Q) | Rejected: covers only part (locking would work), not the playlist, Ghostty in a folder or session focus |
| A second program next to the daemon, only for keys | Rejected: it would need the same serial port the daemon already holds open |
| QMK/VIAL instead of CircuitPython | Not now: per the roadmap, decide after real usage experience |

## Addendum 2026-10-21: encoder

The encoder follows the same decision: its push button is key 7 (Spotify
play/pause), rotations go to the daemon as `{"encoder": N}` (Mac volume). A HID
consumer control (media keys) would have been a real alternative here that works
without the daemon. The daemon path was chosen anyway so that all actions live
in one place and stay testable. Volume runs in its own thread there, because
`set volume` can hang for several seconds while a USB audio device is asleep.

## Addendum 2026-10-21: key 4

Key 4 now opens `claude` in a fixed folder (`CLAUDE_DIR`) instead of the
frontmost Finder folder.
