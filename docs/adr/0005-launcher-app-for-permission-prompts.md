# ADR 0005: Launcher app so that permission prompts say "Irrlicht Macropad"

**Date:** 2026-10-22
**Status:** Accepted (extends ADR 0004)

---

## Context

Since ADR 0004 the LaunchAgent starts `/usr/bin/python3` directly. macOS
attributes permissions (Accessibility for keys 2/5, Automation for Spotify and
Ghostty) to the responsible process, here the xcode-select shim
`/usr/bin/python3`. The prompts therefore said "python3", and for the Ghostty
automation even "DeRez" (a resource tool from the Command Line Tools). Nobody
recognises the macropad in that, and "DeRez wants to control Ghostty" looks like
foreign software.

Constraints:

- The solution has to work on other Macs too, installed from the board without
  the repo, a compiler or internet (ADR 0004).
- There is no Apple Developer certificate, only ad-hoc signing.
- macOS ties permissions to the code signature. For ad-hoc signing that is the
  CDHash: every changed build loses the permissions.
- A program started with `exec` is replaced by the program it starts; the
  responsible process would be Python again.

---

## Decision

- **Launcher app** `Irrlicht Macropad.app` (bundle ID `io.github.dernerl.irrlicht-macropad`,
  `LSUIElement`, `NSAppleEventsUsageDescription`). Its executable is a small C
  launcher (`mac-host-daemon/launcher/launcher.c`): it starts its arguments as a
  child with `posix_spawn`, stays running, forwards SIGTERM/SIGINT/SIGHUP and
  returns the child's exit code to launchd.
- The LaunchAgent starts
  `Irrlicht Macropad.app/Contents/MacOS/irrlicht-macropad /usr/bin/python3 -u irrlicht_daemon.py`
  and sets `AssociatedBundleIdentifiers`.
- **Prebuilt in the repo:** universal (arm64 + x86_64), ad-hoc signed
  (`launcher/build.sh`). Since the icon was added (ADR 0006) the build is not
  reproducible, because `actool` produces a different `Assets.car` on every
  run; the app in the repo is the reference. `sync-to-board.sh` puts the app
  into `CIRCUITPY/Mac-Installer/`, `Install.command` copies it, removes
  quarantine attributes, checks the signature and registers it with
  LaunchServices.
- `--uninstall` resets the app's permissions (`tccutil reset All`).

---

## Consequences

**Positive:**
- All permission prompts and entries in System Settings say "Irrlicht Macropad";
  the Automation prompt also explains what it is for.
- Every Mac gets the same file; permissions survive reinstalls.
- The launcher is generic: paths live in the LaunchAgent, daemon changes need no
  new build.

**Negative / Trade-offs:**
- A binary in the repo. A new build (change to `launcher.c`, `Info.plist` or the
  icon) asks for the permissions again on every Mac.
- When moving from ADR 0004, grant the permissions once more; the old entries
  (python3, DeRez) stay until removed in System Settings.
- One more process (the launcher, a few hundred KB of memory).

**Neutral:**
- When started by hand (development), Terminal or Ghostty remains the
  responsible process; the launcher app only matters under launchd.

---

## Considered Alternatives

| Option | Assessment |
|--------|------------|
| Shell script as the app's executable (`exec python3 …`) | Rejected: `exec` replaces the process, Python would be responsible again |
| Python app with py2app or similar | Rejected: large bundle with Python inside, hard to fit on the board; a bundled Python changes signature on updates |
| Compile the launcher on every Mac during install | Rejected: needs a compiler on the target Mac, every build potentially has its own signature |
| Sign with a Developer ID | Not possible: no Apple Developer account; would only matter for Gatekeeper on downloads |
| Leave it and explain it in the docs | Rejected: "DeRez wants to control Ghostty" looks like malware on someone else's Mac |
