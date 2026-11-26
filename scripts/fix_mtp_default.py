#!/usr/bin/env python3
"""PD2314: never auto-start MTP at boot.

twrp.cpp auto-calls Enable_MTP() when tw_mtp_enabled=1, which switches
sys.usb.config to "mtp,adb". This device's init rc has no configfs handler
for mtp, so the gadget never re-binds and the whole USB (including adb)
goes dead. Disable only the AUTO start; the manual toggle in the mount
menu still works.
"""
import sys

path = sys.argv[1]
src = open(path).read()

if 'PD2314 no auto MTP' in src:
    print('no-auto-mtp patch already applied')
    sys.exit(0)

old = """	if (DataManager::GetIntValue("tw_mtp_enabled")
			&& !strcmp(mtp_crash_check, "0") && !crash_counter"""

new = """	if (false && DataManager::GetIntValue("tw_mtp_enabled") // PD2314 no auto MTP: boot-time switch breaks USB
			&& !strcmp(mtp_crash_check, "0") && !crash_counter"""

if old not in src:
    print('::error::auto MTP anchor not found')
    sys.exit(1)

open(path, 'w').write(src.replace(old, new, 1))
print('no-auto-mtp patch applied')
