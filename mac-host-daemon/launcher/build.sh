#!/bin/zsh
# Builds mac-host-daemon/Irrlicht Macropad.app from launcher.c and Info.plist.
#
#   mac-host-daemon/launcher/build.sh
#
# Universal (arm64 + x86_64), ad-hoc signed. The built app is checked in so
# every Mac gets the same file: macOS ties permissions to the signature, and a
# new build asks for them again on every Mac. The build is not reproducible
# (actool writes a different Assets.car each run), so every run means a new
# signature. Only rebuild when launcher.c, Info.plist or the icon really change.

set -eu

HERE=${0:A:h}
APP="${HERE:h}/Irrlicht Macropad.app"

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp -X "$HERE/Info.plist" "$APP/Contents/Info.plist"
# German text for the Automation prompt; English is the base in Info.plist.
mkdir -p "$APP/Contents/Resources/de.lproj"
cp -X "$HERE/de.lproj/InfoPlist.strings" "$APP/Contents/Resources/de.lproj/"
# Icon from tools/make_assets.py (ADR 0006). actool (needs Xcode) turns it into
# Assets.car for macOS 26+ and AppIcon.icns for older systems; with only an
# .icns, macOS 26+ puts the icon in a grey tile.
xcrun actool --compile "$APP/Contents/Resources" --platform macosx \
    --minimum-deployment-target 11.0 --app-icon AppIcon \
    --output-partial-info-plist /dev/null --errors --warnings \
    "${HERE:h:h}/assets/AppIcon.icon" >/dev/null
plutil -lint -s "$APP/Contents/Info.plist"
clang -arch arm64 -arch x86_64 -mmacosx-version-min=11.0 -O2 -Wall -Wextra \
    -o "$APP/Contents/MacOS/irrlicht-macropad" "$HERE/launcher.c"
codesign --force --sign - --identifier io.github.dernerl.irrlicht-macropad "$APP"
codesign --verify --strict "$APP"
print -r -- "Built: $APP"
