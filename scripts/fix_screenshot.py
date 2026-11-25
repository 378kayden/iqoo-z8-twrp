#!/usr/bin/env python3
"""PD2314: pin screenshot save location to internal storage.

GUIAction::screenshot() saves to GetCurrentStoragePath(), so after selecting
USB-OTG as storage the screenshots land on the removable drive (and vanish
with it). Pin to /sdcard always; fall back to /tmp only when data is not
mounted.
"""
import sys

path = sys.argv[1]
src = open(path).read()

if 'PD2314 fixed screenshot location' in src:
    print('screenshot patch already applied')
    sys.exit(0)

old = """	const std::string storage = DataManager::GetCurrentStoragePath();
	if (PartitionManager.Is_Mounted_By_Path(storage)) {
		snprintf(path, sizeof(path), "%s/Pictures/Screenshots/", storage.c_str());
	} else {
		strcpy(path, "/tmp/");
	}
"""

new = """	// PD2314 fixed screenshot location: always internal storage, /tmp fallback
	strcpy(path, "/sdcard/Pictures/Screenshots/");
	if (!PartitionManager.Is_Mounted_By_Path("/sdcard")) {
		strcpy(path, "/tmp/");
	}
"""

if old not in src:
    print('::error::screenshot anchor not found')
    sys.exit(1)

open(path, 'w').write(src.replace(old, new, 1))
print('screenshot patch applied')
