# irrlicht-macropad — boot configuration.
#
# Enables a second USB serial channel (usb_cdc "data") next to the usual REPL
# console. The Mac host daemon (see ../mac-host-daemon/) writes live values
# ONLY to the data port, so the console stays free for `screen`/debugging
# without a person and the daemon fighting over the same port.
#
# IMPORTANT: boot.py is only read at boot, not on auto-reload like code.py.
# After copying it, a HARD reset is required (unplug/replug or the RST
# button), otherwise the board keeps its single-port behavior.
#
# It also names the drive MACROPAD instead of CIRCUITPY. The label lives in
# the filesystem, so it is written only when it differs (first boot after
# flashing). FAT labels: at most 11 characters, upper case.

import storage
import usb_cdc

usb_cdc.enable(console=True, data=True)

DRIVE_LABEL = "MACROPAD"
if storage.getmount("/").label != DRIVE_LABEL:
    storage.remount("/", readonly=False)
    storage.getmount("/").label = DRIVE_LABEL
    storage.remount("/", readonly=True)
