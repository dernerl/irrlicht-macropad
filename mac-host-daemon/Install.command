#!/bin/zsh
# Irrlicht Macropad — installer for the Mac host daemon.
#
# Lives on the board (CIRCUITPY/Mac-Installer/, see firmware/sync-to-board.sh)
# and in the repo. Double-clicking it in Finder opens it in Terminal.
#
#   Install.command               install or update
#   Install.command --uninstall   remove autostart and the installed copy
#
# Installs to ~/Library/Application Support/irrlicht-macropad/ and sets up a
# LaunchAgent (RunAtLoad + KeepAlive): the daemon runs from login on and
# connects by itself as soon as the board is plugged in.
#
# Python: /usr/bin/python3 (Command Line Tools), not Homebrew. The path stays
# the same across updates. pyserial sits as a folder next to the daemon, no
# venv needed.
#
# The LaunchAgent starts Python through "Irrlicht Macropad.app" (ADR 0005), so
# permission prompts name that app instead of python3 or DeRez.
#
# Settings go into the LaunchAgent's environment. Set them when running the
# installer, e.g.
#   MACROPAD_CLAUDE_DIR=~/code ./Install.command
# Without a value the previous install's value is kept; see irrlicht_daemon.py
# for all settings. The display language is set on the board (settings.toml).
#
# Messages are English, or German when macOS prefers German.

set -eu

SRC=${0:A:h}
DEST="$HOME/Library/Application Support/irrlicht-macropad"
LABEL=io.github.dernerl.irrlicht-macropad
# Pre-release label/bundle id; removed on install (its permissions are gone anyway).
OLD_ID=de.yolo.irrlicht-macropad
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG="$HOME/Library/Logs/irrlicht-daemon.log"
PY=/usr/bin/python3
APP="$DEST/Irrlicht Macropad.app"
BUNDLE_ID=$LABEL
DOMAIN="gui/$(id -u)"
SETTINGS=(MACROPAD_CLAUDE_DIR MACROPAD_SPOTIFY_PLAYLIST)

# First entry of AppleLanguages, e.g. "de-DE".
[[ $(defaults read -g AppleLanguages 2>/dev/null | sed -n 2p) == *\"de* ]] && DE=1 || DE=0

say()  { print -r -- "$*" }
# msg "English" "Deutsch"
msg()  { (( DE )) && say "$2" || say "$1" }
fail() { (( DE )) && print -r -- "FEHLER: $2" >&2 || print -r -- "ERROR: $1" >&2; exit 1 }
xml()  { local s=$1; s=${s//&/&amp;}; s=${s//</&lt;}; s=${s//>/&gt;}; print -r -- "$s" }

stop_daemon() {
    launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
    launchctl bootout "$DOMAIN/$OLD_ID" 2>/dev/null || true
    rm -f "$HOME/Library/LaunchAgents/$OLD_ID.plist"
    # Daemons started by hand would fight the new one for the port.
    pkill -f irrlicht_daemon.py 2>/dev/null || true
}

if [[ ${1:-} == --uninstall ]]; then
    stop_daemon
    rm -f "$PLIST"
    rm -rf "$DEST"
    tccutil reset All "$BUNDLE_ID" >/dev/null 2>&1 || true
    tccutil reset All "$OLD_ID" >/dev/null 2>&1 || true
    msg "Irrlicht Macropad daemon removed (log kept: $LOG)." \
        "Irrlicht-Macropad-Daemon entfernt (Log bleibt: $LOG)."
    exit 0
fi

say ""
msg "  Irrlicht Macropad — installation" "  Irrlicht-Macropad — Installation"
say ""

# 1. Irrlicht: provides the display data and brings the session forward on key 6.
if [[ -d /Applications/Irrlicht.app ]]; then
    msg "✓ Irrlicht is installed" "✓ Irrlicht ist installiert"
else
    msg "Irrlicht is missing. Without it the display only shows that it is waiting" \
        "Irrlicht fehlt. Ohne Irrlicht zeigt das Display nur, dass es auf den Daemon"
    msg "for the daemon; the keys still work." \
        "wartet; die Tasten funktionieren trotzdem."
    if (( DE )); then
        read -r "answer?Jetzt mit dem offiziellen Installer von irrlicht.io installieren? [j/N] "
    else
        read -r "answer?Install it now with the official installer from irrlicht.io? [y/N] "
    fi
    if [[ $answer == [jJyY]* ]]; then
        curl -fsSL https://irrlicht.io/install.sh | sh || fail "Irrlicht installation failed" "Irrlicht-Installation fehlgeschlagen"
    else
        msg "  skipped — later: curl -fsSL https://irrlicht.io/install.sh | sh" \
            "  übersprungen — später: curl -fsSL https://irrlicht.io/install.sh | sh"
    fi
fi
if [[ -d /Applications/Irrlicht.app ]] && ! curl -sf -m 1 -o /dev/null http://127.0.0.1:7837/api/v1/sessions; then
    open -a Irrlicht
fi

# 2. Python 3 from the Command Line Tools.
if ! xcode-select -p >/dev/null 2>&1; then
    xcode-select --install 2>/dev/null || true
    fail "Python 3 is missing. macOS is offering the Command Line Tools now — open Install.command again afterwards." \
         "Python 3 fehlt. Die Command Line Tools werden gerade angeboten — danach Install.command erneut öffnen."
fi
$PY -c 'import sys; sys.exit(sys.version_info < (3, 9))' || fail "$PY is older than 3.9" "$PY ist älter als 3.9"
say "✓ Python: $($PY --version)"

# 3. Copy files. pyserial sits next to the installer on the board, in the venv in the repo.
serial_src=("$SRC/serial"(N/) "$SRC"/.venv/lib/python3*/site-packages/serial(N/))
(( ${#serial_src} )) || fail "pyserial not found (expected: $SRC/serial)" "pyserial nicht gefunden (erwartet: $SRC/serial)"
[[ -f $SRC/irrlicht_daemon.py ]] || fail "irrlicht_daemon.py missing next to the installer" "irrlicht_daemon.py fehlt neben dem Installer"
[[ -d "$SRC/Irrlicht Macropad.app" ]] || fail "Irrlicht Macropad.app missing next to the installer" "Irrlicht Macropad.app fehlt neben dem Installer"

# Settings: environment first, then the previous install's value.
typeset -A setting
for key in $SETTINGS; do
    value=${(P)key:-}
    if [[ -z $value && -f $PLIST ]]; then
        value=$(/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:$key" "$PLIST" 2>/dev/null || true)
    fi
    [[ -n $value ]] && setting[$key]=$value
done

stop_daemon
mkdir -p "$DEST"
cp -X "$SRC/irrlicht_daemon.py" "$DEST/"
rm -rf "$DEST/serial"
ditto --noextattr "${serial_src[1]}" "$DEST/serial"
find "$DEST/serial" -name __pycache__ -prune -exec rm -rf {} +
rm -rf "$APP"
ditto --noextattr "$SRC/Irrlicht Macropad.app" "$APP"
# Without a quarantine flag launchd starts the app without a Gatekeeper prompt.
xattr -cr "$APP"
codesign --verify --strict "$APP" 2>/dev/null || fail "Invalid signature on $APP — copy the app again from the board or the repo" \
    "Signatur von $APP ungültig — App neu vom Board oder aus dem Repo kopieren"
# Register with LaunchServices, otherwise System Settings shows an old or
# generic icon (the app does not live in /Applications).
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP" || true
msg "✓ Daemon copied to $DEST" "✓ Daemon kopiert nach $DEST"

# 4. Autostart.
env_xml=""
if (( ${#setting} )); then
    env_xml="    <key>EnvironmentVariables</key>
    <dict>
"
    for key in ${(ko)setting}; do
        env_xml+="        <key>$key</key>
        <string>$(xml "${setting[$key]}")</string>
"
    done
    env_xml+="    </dict>
"
fi
mkdir -p "${PLIST:h}" "${LOG:h}"
cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>$LABEL</string>
    <key>ProgramArguments</key>
    <array>
        <string>$APP/Contents/MacOS/irrlicht-macropad</string>
        <string>$PY</string>
        <string>-u</string>
        <string>$DEST/irrlicht_daemon.py</string>
    </array>
$env_xml    <key>AssociatedBundleIdentifiers</key>
    <string>$BUNDLE_ID</string>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>ThrottleInterval</key>
    <integer>10</integer>
    <key>ProcessType</key>
    <string>Interactive</string>
    <key>StandardOutPath</key>
    <string>$LOG</string>
    <key>StandardErrorPath</key>
    <string>$LOG</string>
</dict>
</plist>
EOF
plutil -lint -s "$PLIST" || fail "Invalid LaunchAgent: $PLIST" "LaunchAgent ungültig: $PLIST"
launchctl bootstrap "$DOMAIN" "$PLIST" || fail "launchctl bootstrap failed" "launchctl bootstrap fehlgeschlagen"
sleep 2
launchctl print "$DOMAIN/$LABEL" | grep -q "state = running" || fail "Daemon is not running — see $LOG" "Daemon läuft nicht — siehe $LOG"
msg "✓ Autostart set up, daemon running" "✓ Autostart eingerichtet, Daemon läuft"
for key in ${(ko)setting}; do say "  $key=${setting[$key]}"; done

say ""
msg "Done. Plug in the board; the display connects within a few seconds." \
    "Fertig. Board anstecken, das Display verbindet sich innerhalb weniger Sekunden."
say ""
msg "Once: macOS asks for Accessibility for \"Irrlicht Macropad\" (key 2 dictation," \
    "Einmalig: macOS fragt nach „Bedienungshilfen“ für „Irrlicht Macropad“ (Taste 2"
msg "key 5 lock screen). Turn the switch on there. Spotify, Ghostty and System" \
    "Diktat, Taste 5 Sperren). Dort den Schalter einschalten. Spotify, Ghostty und"
msg "Events ask for Automation permission on the first key press." \
    "System Events fragen beim ersten Tastendruck nach der Automationsfreigabe."
say ""
msg "Log:       tail -f $LOG" "Log:            tail -f $LOG"
msg "Uninstall: \"$SRC/Install.command\" --uninstall" "Deinstallieren: \"$SRC/Install.command\" --uninstall"
