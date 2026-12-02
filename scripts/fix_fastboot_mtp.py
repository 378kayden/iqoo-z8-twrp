#!/usr/bin/env python3
"""PD2314: 让 TWRP 界面里的 Fastboot 入口真正可用的两处补丁。

问题：点 Fastboot 后 TWRP 只是 setprop sys.usb.config fastboot，但它的 MTP 复选框
流程会在 1~2 秒内调用 Enable_MTP()（setprop none -> setprop mtp,adb），把刚绑好的
fastboot 顶掉；此时 UDC 已被解绑，于是 adb 和 fastboot 都消失（USB 变哑）。

用法：fix_fastboot_mtp.py <action.cpp> <partitionmanager.cpp>
"""
from pathlib import Path
import sys


def apply_edit(path, old, new):
    text = path.read_text(encoding="utf-8")
    if new in text:
        return
    if text.count(old) != 1:
        raise SystemExit(f"Expected one patch location in {path}: {old.splitlines()[0]}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


action = Path(sys.argv[1])
partitionmanager = Path(sys.argv[2])

old_fastboot = """int GUIAction::enablefastboot(std::string arg __unused) {
\tandroid::base::SetProperty("sys.usb.config", "none");
\tandroid::base::SetProperty("sys.usb.config", "fastboot");
\treturn 0;
}"""
new_fastboot = """int GUIAction::enablefastboot(std::string arg __unused) {
\t// PD2314: 必须先把 MTP 彻底关掉，否则 TWRP 的 MTP 流程会在 1~2s 内
\t// 把 sys.usb.config 改回 mtp,adb，把刚绑好的 fastboot 顶掉 → USB 变哑。
\tDataManager::SetValue("tw_mtp_enabled", 0);
\tPartitionManager.Disable_MTP();
\tusleep(200000);
\tandroid::base::SetProperty("sys.usb.config", "none");
\tandroid::base::SetProperty("sys.usb.config", "fastboot");
\treturn 0;
}"""
apply_edit(action, old_fastboot, new_fastboot)

old_enable = """bool TWPartitionManager::Enable_MTP(void) {
#ifdef TW_HAS_MTP
\tif (mtppid) {"""
new_enable = """bool TWPartitionManager::Enable_MTP(void) {
\t// PD2314: fastboot 模式下拒绝启用 MTP，避免把 fastboot 顶掉（USB 会变哑）
\t{
\t\tchar _fb_cfg[PROPERTY_VALUE_MAX];
\t\tproperty_get("sys.usb.config", _fb_cfg, "");
\t\tif (strcmp(_fb_cfg, "fastboot") == 0) {
\t\t\tLOGINFO("PD2314: MTP skipped in fastboot mode\\n");
\t\t\treturn false;
\t\t}
\t}
#ifdef TW_HAS_MTP
\tif (mtppid) {"""
apply_edit(partitionmanager, old_enable, new_enable)
