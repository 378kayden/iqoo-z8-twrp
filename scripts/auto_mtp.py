#!/usr/bin/env python3
"""Insert auto-enable-MTP call into TWRP's twrp.cpp (idempotent)."""
import sys

path = sys.argv[1]
src = open(path).read()

if 'PD2314 auto MTP: start' in src:
    print('auto MTP patch already applied')
    sys.exit(0)

lines = src.split('\n')
idx = None
for i, l in enumerate(lines):
    if 'GUIConsole::Translate_Now();' in l:
        idx = i
        break

if idx is None:
    print('::error::anchor GUIConsole::Translate_Now() not found')
    sys.exit(1)

ins = [
    '',
    '#ifdef TW_HAS_MTP',
    '\t// PD2314 auto MTP: start MTP server right after language load',
    '\t// (persist values are not loaded yet at this point, so do it unconditionally)',
    '\tLOGINFO("PD2314 auto MTP: start\\n");',
    '\tif (!PartitionManager.Enable_MTP())',
    '\t\tLOGINFO("PD2314 auto MTP: enable failed\\n");',
    '#endif',
]
lines[idx + 1:idx + 1] = ins
open(path, 'w').write('\n'.join(lines))
print('auto MTP patch applied at line', idx + 1)
