from pathlib import Path
import sys


source = Path(sys.argv[1])
text = source.read_text(encoding="utf-8")
hook = """bool TWPartition::Wipe_Encryption() {
	if (Mount_Point == "/data" &&
	    TWFunc::Exec_Cmd("/system/bin/sh /system/bin/pd2314-pre-format-data.sh") != 0) {
		gui_err("PD2314: Could not stop mcDriverDaemon before formatting Data.");
		return false;
	}
"""
anchor = "bool TWPartition::Wipe_Encryption() {\n"
if hook not in text:
    if text.count(anchor) != 1:
        raise SystemExit(f"Expected one Wipe_Encryption implementation in {source}")
    source.write_text(text.replace(anchor, hook), encoding="utf-8")
