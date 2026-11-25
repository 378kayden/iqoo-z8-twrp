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
# PD2314: MTP 自动启动已停用（启动期切 mtp,adb 会让 adb 失联）。改为手动：
# wrapper 已预挂 functionfs，TWRP 挂载菜单里手动开 MTP 即可。
if False and 'PD2314 auto MTP: start' not in src:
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
        '\t// PD2314 auto MTP: functionfs 必须"先就绪、后绑定"，否则 gadget 绑定失败会让整条 USB 失联',
        '\tstd::thread([](){',
        '\t\tsleep(6);',
        '\t\tLOGINFO("PD2314 auto MTP: start\\n");',
        '\t\tsystem("mkdir -p /config/usb_gadget/g1/functions/ffs.mtp");',
        '\t\tsystem("mkdir -p /dev/usb-ffs/mtp");',
        '\t\tsystem("mount | grep -q \' /dev/usb-ffs/mtp \' || mount -t functionfs mtp /dev/usb-ffs/mtp");',
        '\t\tPartitionManager.Disable_MTP();   // PD2314: TWRP auto-enabled instance died on missing ep0, force restart',
        '\t\tif (!PartitionManager.Enable_MTP()) {',
        '\t\t\tLOGINFO("PD2314 auto MTP: enable failed\\n");',
        '\t\t\treturn;',
        '\t\t}',
        '\t\tchar rdy[PROP_VALUE_MAX] = {0};',
        '\t\tfor (int i = 0; i < 50; ++i) {',
        '\t\t\tproperty_get("sys.usb.ffs.mtp.ready", rdy, "0");',
        '\t\t\tif (rdy[0] == \'1\') break;',
        '\t\t\tusleep(100000);',
        '\t\t}',
        '\t\tif (rdy[0] != \'1\') {',
        '\t\t\tLOGINFO("PD2314 auto MTP: not ready, keep adb only\\n");',
        '\t\t\treturn;',
        '\t\t}',
        '\t\tLOGINFO("PD2314 auto MTP: bind\\n");',
        '\t\tsystem("sh -c \'CFG=$(ls -d /config/usb_gadget/g1/configs/*/ | head -1); for n in 1 2 3 4 5 6; do '
        'if [ ! -e $CFG/f$n ]; then ln -s /config/usb_gadget/g1/functions/ffs.mtp $CFG/f$n; break; fi; done; '
        'echo none > /config/usb_gadget/g1/UDC; sleep 1; echo 11201000.usb0 > /config/usb_gadget/g1/UDC\'");',
        '\t}).detach();',
        '#endif',
    ]
    lines[idx + 1:idx + 1] = ins
    src = '\n'.join(lines)
    changed = True
    print('auto MTP patch applied (deferred bind)')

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
