Irrlicht Macropad — set up this Mac
===================================

1. Double-click "Install.command".
   (If macOS blocks it: right-click > Open.)

2. The installer
   - offers to install Irrlicht if it is missing (official installer from irrlicht.io),
   - checks for Python 3 and otherwise offers the Command Line Tools,
   - copies the daemon and "Irrlicht Macropad.app" to
     ~/Library/Application Support/irrlicht-macropad/,
   - sets up autostart. From then on the board connects by itself every time
     you plug it in.

3. Allow once when macOS asks:
   - Accessibility for "Irrlicht Macropad" (key 2 dictation, key 5 lock screen)
   - Automation for Spotify, Ghostty and System Events (on the first key press)

Settings (optional, e.g. the folder key 4 opens claude in):
   MACROPAD_CLAUDE_DIR=~/code ./Install.command      (in Terminal)

Display language: settings.toml on the CIRCUITPY drive (see the project's
firmware README).

Remove:  Install.command --uninstall  (in Terminal)
Log:     ~/Library/Logs/irrlicht-daemon.log
Project: https://github.com/dernerl/irrlicht-macropad


Deutsch
-------
Doppelklick auf "Install.command". Der Installer bietet Irrlicht an, falls es
fehlt, prüft Python 3, kopiert den Daemon nach
~/Library/Application Support/irrlicht-macropad/ und richtet den Autostart
ein. Einmalig freigeben: Bedienungshilfen für "Irrlicht Macropad" sowie
Automation für Spotify, Ghostty und System Events. Entfernen: Install.command --uninstall.
Ist macOS auf Deutsch eingestellt, spricht auch der Installer Deutsch.
Die Display-Sprache steht in settings.toml auf dem Laufwerk CIRCUITPY.
