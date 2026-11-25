#!/usr/bin/env python3
"""PD2314: plain "super" name for the Super backup entry.

Setup_Super_Partition() hardcodes Backup_Display_Name to "Super (system
vendor product ...)", which shows a noisy parenthesis description in the
backup list. Show plain "super" instead.
"""
import sys

path = sys.argv[1]
src = open(path).read()

if 'PD2314 plain super name' in src:
    print('super-name patch already applied')
    sys.exit(0)

old = """	superPartition->Backup_Display_Name = "Super (";
	// Add first 4 items to fstab as logical that you would like to display in Backup_Display_Name
	// for the Super partition
	int list_size = Super_Partition_List.size();
	int orig_list_size = list_size;
	int max_display_size = 3; // total of 4 items since we start at 0

	for (auto partition: Super_Partition_List) {
		superPartition->Backup_Display_Name = superPartition->Backup_Display_Name + partition;
		if ((orig_list_size - list_size) == max_display_size) {
			break;
		}
		if (list_size != 1)
			superPartition->Backup_Display_Name = superPartition->Backup_Display_Name + " ";
		list_size--;
	}
	superPartition->Backup_Display_Name += ")";
"""

new = """	superPartition->Backup_Display_Name = "Super"; // PD2314 plain super name, no child list
"""

if old not in src:
    print('::error::super-name anchor not found')
    sys.exit(1)

open(path, 'w').write(src.replace(old, new, 1))
print('super-name patch applied')
