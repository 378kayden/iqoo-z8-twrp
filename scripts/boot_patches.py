#!/usr/bin/env python3
"""TWRP boot-time patches for PD2314:
 1) auto-enable MTP at boot
 2) OTG hotplug watcher (refresh partition sizes, fall back to internal storage)
"""
import sys

path = sys.argv[1]
src = open(path).read()
changed = False

# ---- patch 1: auto MTP ----
if 'PD2314 auto MTP: start' not in src:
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
        '\tLOGINFO("PD2314 auto MTP: start\\n");',
        '\tif (!PartitionManager.Enable_MTP())',
        '\t\tLOGINFO("PD2314 auto MTP: enable failed\\n");',
        '#endif',
    ]
    lines[idx + 1:idx + 1] = ins
    src = '\n'.join(lines)
    changed = True
    print('auto MTP patch applied')

# ---- patch 2: OTG hotplug watcher ----
if 'PD2314 OTG hotplug' not in src:
    helper = '''
// PD2314 OTG hotplug watcher: TWRP caches partition sizes at boot, so hot-plugged
// USB drives show 0MB and remain selected after removal. Re-scan on every change.
#include <sys/stat.h>
static bool pd2314_otg_present(void) {
	for (char c = 'd'; c <= 'z'; ++c) {
		char p[32];
		snprintf(p, sizeof(p), "/dev/block/sd%c", c);
		struct stat st;
		if (stat(p, &st) == 0)
			return true;
	}
	return false;
}

static void pd2314_otg_watch(void) {
	// 等 GUI 完全起来（Update_System_Details 内部会调用 gui_msg）
	sleep(8);
	bool last_present = pd2314_otg_present(); // 初始状态不算变化
	while (true) {
		bool present = pd2314_otg_present();
		if (present != last_present) {
			LOGINFO("PD2314 OTG hotplug: present=%d\\n", present ? 1 : 0);
			PartitionManager.Update_System_Details();
			if (!present) {
				std::string cur = DataManager::GetStrValue("tw_storage_path");
				if (cur.compare(0, 8, "/usb_otg") == 0 || cur.compare(0, 8, "/usb-otg") == 0) {
					DataManager::SetValue("tw_storage_path", "/sdcard");
					LOGINFO("PD2314 OTG hotplug: storage -> /sdcard\\n");
				}
			}
			last_present = present;
		}
		sleep(2);
	}
}

'''
    # 插入 helper 到 gui_start 之前（函数体外，全局作用域）
    anchor_fn = 'int main(int argc, char **argv) {'
    if anchor_fn not in src:
        print('::error::main() anchor not found')
        sys.exit(1)
    src = src.replace(anchor_fn, helper + anchor_fn, 1)

    # 在 gui_start() 前起线程
    anchor2 = '\tgui_start();'
    if anchor2 not in src:
        print('::error::gui_start anchor not found')
        sys.exit(1)
    src = src.replace(anchor2, '\tstd::thread pd2314_otg_thread(pd2314_otg_watch);\n\tpd2314_otg_thread.detach();\n' + anchor2, 1)
    changed = True
    print('OTG hotplug watcher patch applied')

open(path, 'w').write(src)
print('done, changed =', changed)
