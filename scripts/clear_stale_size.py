#!/usr/bin/env python3
"""PD2314: zero partition stats when a removable device disappears.

TWPartition::Update_Size() returns early when Actual_Block_Device is empty,
leaving the previous Size/Free values cached, so an unplugged USB drive keeps
showing its old capacity in the UI.
"""
import sys

path = sys.argv[1]
src = open(path).read()

if 'PD2314 clear stale size' in src:
    print('stale-size patch already applied')
    sys.exit(0)

old = """	Find_Actual_Block_Device();

	if (Actual_Block_Device.empty())
		return false;
"""

new = """	Find_Actual_Block_Device();

	if (Actual_Block_Device.empty()) {
		// PD2314 clear stale size: device gone (e.g. unplugged USB) -> reset stats
		Size = 0;
		Used = 0;
		Free = 0;
		Backup_Size = 0;
		return false;
	}
"""

if old not in src:
    print('::error::Update_Size anchor not found')
    sys.exit(1)

open(path, 'w').write(src.replace(old, new, 1))
print('stale-size patch applied')
