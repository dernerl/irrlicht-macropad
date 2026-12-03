#!/bin/zsh
# Copy a test script to the board as code.py.
#
#   flash.sh firmware/test-display.py
#
# Restore the real firmware afterwards with firmware/sync-to-board.sh.

set -eu

SCRIPT=${1:?usage: flash.sh <script.py>}
[[ -f $SCRIPT ]] || { print -r -- "Not found: $SCRIPT" >&2; exit 1 }
if [[ -d /Volumes/MACROPAD ]]; then
    BOARD=/Volumes/MACROPAD
elif [[ -d /Volumes/CIRCUITPY ]]; then
    BOARD=/Volumes/CIRCUITPY
else
    print -r -- "No board drive (MACROPAD or CIRCUITPY). Plugged in? USB cable with data lines?" >&2
    exit 1
fi
cp -X "$SCRIPT" "$BOARD/code.py"
print -r -- "Copied $SCRIPT to $BOARD/code.py. The board restarts by itself."
