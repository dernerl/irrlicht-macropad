#!/bin/zsh
# Copy the firmware and the Mac installer onto the board.
#
#   firmware/sync-to-board.sh [/Volumes/MACROPAD]
#
# Without an argument it uses /Volumes/MACROPAD, or /Volumes/CIRCUITPY on a
# freshly flashed board (boot.py renames the drive after the next hard reset).
#
# Copies only what changed: every write to the drive triggers an auto-reload
# of code.py. Mac-Installer/ on the drive holds the daemon, pyserial,
# Irrlicht Macropad.app and Install.command, so another Mac can be set up
# from the board without the repo (see mac-host-daemon/README.md).
# settings.toml, lib/ and sd/ are never touched: they hold the board owner's
# settings (e.g. MACROPAD_LANG) and libraries. Anything else this script does
# not ship is removed: stray *.py next to code.py (CircuitPython would happily
# import them) and every file in Mac-Installer/ that is not part of the
# installer, so the drive never mixes in files from older versions.

set -eu

REPO=${0:A:h:h}
if (( $# )); then
    BOARD=$1
elif [[ -d /Volumes/MACROPAD ]]; then
    BOARD=/Volumes/MACROPAD
else
    BOARD=/Volumes/CIRCUITPY
fi
[[ -d $BOARD ]] || { print -r -- "Board drive not found: $BOARD (MACROPAD or CIRCUITPY)" >&2; exit 1 }

copy() {
    if ! cmp -s "$1" "$2"; then
        cp -X "$1" "$2"
        print -r -- "  ${2#$BOARD/}"
    fi
}

serial_src=("$REPO"/mac-host-daemon/.venv/lib/python3*/site-packages/serial(N/))
(( ${#serial_src} )) || { print -r -- "pyserial missing: create the venv first (mac-host-daemon/README.md)" >&2; exit 1 }

# code.py last: it must not start before the modules it imports are there.
FIRMWARE=(boot.py display_protocol.py boot_screen.py icons.py chart.py focus_timer.py
          hardware.py screens.py app.py code.py)
INSTALLER=(Install.command irrlicht_daemon.py README.txt)  # names on the board
INSTALLER_DIRS=(serial "Irrlicht Macropad.app")

print -r -- "Copying to $BOARD:"
boot_before=$(cat "$BOARD/boot.py" 2>/dev/null || true)
for f in $FIRMWARE; do
    copy "$REPO/firmware/$f" "$BOARD/$f"
done
for f in "$BOARD"/*.py(N); do
    if (( ! ${FIRMWARE[(Ie)${f:t}]} )); then
        rm -f "$f"
        print -r -- "  removed ${f:t}"
    fi
done

mkdir -p "$BOARD/Mac-Installer"
for f in "$BOARD"/Mac-Installer/*(DN); do
    name=${f:t}
    if (( ! ${INSTALLER[(Ie)$name]} && ! ${INSTALLER_DIRS[(Ie)$name]} )); then
        rm -rf "$f"
        [[ $name == ._* ]] || print -r -- "  removed Mac-Installer/$name"
    fi
done
copy "$REPO/mac-host-daemon/Install.command" "$BOARD/Mac-Installer/Install.command"
copy "$REPO/mac-host-daemon/irrlicht_daemon.py" "$BOARD/Mac-Installer/irrlicht_daemon.py"
# Short plain-text guide for someone who only has the board (README.md is the full doc).
copy "$REPO/mac-host-daemon/board-readme.txt" "$BOARD/Mac-Installer/README.txt"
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

# Finder litters the FAT drive with ._* AppleDouble files; they mean nothing to the board.
dot_clean -m "$BOARD" 2>/dev/null || true
sync
if [[ $boot_before != "$(cat "$REPO/firmware/boot.py")" ]]; then
    print -r -- "boot.py changed: hard-reset the board once (unplug and replug)."
    [[ $BOARD == */CIRCUITPY ]] && print -r -- "After the reset the drive is called MACROPAD."
fi
print -r -- "Done."
