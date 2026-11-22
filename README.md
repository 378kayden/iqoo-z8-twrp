# TWRP device tree — vivo iQOO Z8 (V2314A / PD2314)

隔离项目：只处理这台机器的 TWRP，与其它项目无关。

## 机器实测信息

| 项 | 值 |
|---|---|
| 型号 / 代号 | vivo V2314A / PD2314（iQOO Z8） |
| 平台 | MT6895 / 天玑 8200 |
| 系统 | Android 13 / Funtouch 13.5（`PD2314_A_13.0.7.16.W10`） |
| 屏幕 | 1080×2388，LCD 120Hz，density 480 |
| 分区 | A/B + 动态分区（super 9.5G，virtual A/B），**无 recovery 分区** |
| 逻辑分区 | system / vendor / product / odm_dlkm / vendor_dlkm / cust / vgc（erofs） |
| data | f2fs + FBE(inlinecrypt) |
| boot_a | 96MB，内核 20.8MB(gz) + ramdisk 1.9MB（**ramdisk 内是 KernelSU**） |
| vendor_boot_a | 128MB，80MB vendor ramdisk：`lib/modules` 93MB、`vendor/firmware`、`recovery_resources/`（vivo 自己的恢复界面） |
| vbmeta | 未开 VERIFICATION_DISABLED 标志，但 LK 已被改成免解锁，实测可启动改过的 boot |

结论：**vivo 的恢复环境在 vendor_boot，KernelSU 在 boot_a**。所以 TWRP 走“刷进 boot_a、vendor_boot 保持原样”，
既能保住 vendor ramdisk（触控/显示固件、内核模块），又只丢 KernelSU（原 boot_a 已备份，TWRP 里随时刷回）。

## 构建

推送到 GitHub → Actions → `Build TWRP (PD2314)` → Run workflow。
产出：`twrp-PD2314-<日期>.img`（这是一个 **boot 镜像**，不是传统 recovery.img）。

## 刷入（mtkclient / 9008 深刷）

```
# 关机，按住音量上下插 USB 进 BROM/9008
python mtk w boot_a twrp-PD2314-YYYYMMDD.img
```

进 TWRP：`adb reboot recovery`（或关机后 电源+音量上）。

## 回滚 / 恢复原状

- 原厂 boot（含 KernelSU）：`dump/boot_a.img`（本地保存，建议同时拷一份到手机 /sdcard）
- 用 TWRP 刷回：Install Image → 选 `boot_a.img` → 目标 `Boot`
- 或用 9008：`python mtk w boot_a boot_a.img`

vendor_boot/vbmeta/dtbo/init_boot 全程没动，不需要恢复。

## fastbootd

TWRP 内置 fastbootd，且 `system/core/fastboot/device/variables.cpp` 已被补丁成固定回报 `unlocked: yes`。
TWRP 里 Reboot → Fastboot 后，电脑上 `fastboot devices` 直接可刷：

```
fastboot flash boot  xxx.img
fastboot flash super xxx.img
fastboot reboot
```

注意：宿主侧 fastboot 若仍报 "Device is locked"，说明刷的是官方 fastboot，需要用它自带的
`fastboot -u` 或换成打过补丁的 fastboot。

## 第一阶段范围

- [x] 能启动、显示、触控、adb
- [x] 能刷 boot / vendor_boot / dtbo / super / 各种 firmware 分区
- [x] fastbootd 免解锁
- [ ] FBE 解密（vivo keymaster 在 TEE，需要额外拉 vendor blob，二期）
- [ ] vivo 相机/指纹等原厂功能在 TWRP 内可用（不需要）
