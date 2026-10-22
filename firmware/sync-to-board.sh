#!/bin/zsh
# Copy the firmware and the Mac installer onto the board.
#
#   firmware/sync-to-board.sh [/Volumes/CIRCUITPY]
#
# Copies only what changed: every write to CIRCUITPY triggers an auto-reload
# of code.py. CIRCUITPY/Mac-Installer/ holds the daemon, pyserial,
# Irrlicht Macropad.app and Install.command, so another Mac can be set up
# from the board without the repo (see mac-host-daemon/README.md).
# settings.toml is never touched: it holds the board owner's settings
# (e.g. MACROPAD_LANG).

set -eu

REPO=${0:A:h:h}
BOARD=${1:-/Volumes/CIRCUITPY}
[[ -d $BOARD ]] || { print -r -- "CIRCUITPY not found: $BOARD" >&2; exit 1 }

copy() {
    if ! cmp -s "$1" "$2"; then
        cp -X "$1" "$2"
        print -r -- "  ${2#$BOARD/}"
    fi
}

serial_src=("$REPO"/mac-host-daemon/.venv/lib/python3*/site-packages/serial(N/))
(( ${#serial_src} )) || { print -r -- "pyserial missing: create the venv first (mac-host-daemon/README.md)" >&2; exit 1 }

print -r -- "Copying to $BOARD:"
boot_before=$(cat "$BOARD/boot.py" 2>/dev/null || true)
for f in boot.py code.py display_protocol.py boot_screen.py; do
    copy "$REPO/firmware/$f" "$BOARD/$f"
done

mkdir -p "$BOARD/Mac-Installer"
for f in Install.command irrlicht_daemon.py README.txt; do
    copy "$REPO/mac-host-daemon/$f" "$BOARD/Mac-Installer/$f"
done
# Files from older versions of the installer folder.
rm -f "$BOARD/Mac-Installer/Installieren.command" "$BOARD/Mac-Installer/LIESMICH.txt"
# Whole folder instead of rsync: openrsync hangs on the FAT drive.
if ! diff -rq -x __pycache__ -x '._*' "${serial_src[1]}" "$BOARD/Mac-Installer/serial" >/dev/null 2>&1; then
    rm -rf "$BOARD/Mac-Installer/serial"
    ditto --noextattr "${serial_src[1]}" "$BOARD/Mac-Installer/serial"
    find "$BOARD/Mac-Installer/serial" -name __pycache__ -prune -exec rm -rf {} +
    print -r -- "  Mac-Installer/serial/"
fi
app="$REPO/mac-host-daemon/Irrlicht Macropad.app"
if ! diff -rq -x '._*' "$app" "$BOARD/Mac-Installer/Irrlicht Macropad.app" >/dev/null 2>&1; then
    rm -rf "$BOARD/Mac-Installer/Irrlicht Macropad.app"
    ditto --noextattr "$app" "$BOARD/Mac-Installer/Irrlicht Macropad.app"
    print -r -- "  Mac-Installer/Irrlicht Macropad.app/"
fi

sync
if [[ $boot_before != "$(cat "$REPO/firmware/boot.py")" ]]; then
    print -r -- "boot.py changed: hard-reset the board once (unplug and replug)."
fi
print -r -- "Done."
