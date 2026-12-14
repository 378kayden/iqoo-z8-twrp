# Changelog

记录可刷镜像（`vendor_boot`）与设备树的功能变化。日期为提交日期。

## v116 — 2026-12-04

- TWRP 改为部署在 `vendor_boot` 内，`boot` 保持 clean GKI 镜像；`adb reboot recovery` 可进 TWRP，正常开机不受影响
- 改用按当前活动 A/B 槽刷写，去掉硬编码 `boot_a`
- 仓库清理分支后，徽章与 dispatch 示例统一指向 `main`

## 2026-12-01

- Format Data 前无条件移除 userdata 的 dm 映射（未解密时 metadata 的 dm 仍占原始分区，导致 mkfs 报 `In use by the system`）
- 格式化前重试卸载 busy 的 `/data`

## 2026-11-28

- Format Data 前释放 Trustonic，避免 gatekeeper 占用导致格式化失败

## 2026-11-26

- MTP 回归 TWRP 原生开机自启：ramdisk 侧补齐 `sys.usb.controller`、`ffs.mtp` 实例与 functionfs 后，自启不再打死整条 USB（冷启动 22s 自动出 MTP）
- 修复 functionfs 挂载后 MTP 实例僵死的问题；super 备份名改为 `Super`

## 2026-11-25

- 开启 `AB_OTA_UPDATER`，使 TWRP 正确解析 `_a` 槽与逻辑分区
- 自动 MTP + OTG 热插拔监听（刷新分区容量、拔盘回退到内部存储）
- 截图固定到 `/sdcard`，super 备份名去掉内部代号

## 2026-11-24

- 在 twrp-12.1 基线上启用 FBE / metadata 解密（AOSP12 vold 走 AIDL KeyMint）

## 2026-11-23

- CI：构建 `bootimage`（recovery-as-boot 产出 `boot.img`），并校验 ramdisk 内含 TWRP 资源
- CI：修复 `lunch` 被管道吞掉 `TARGET_PRODUCT` 导致构建落到 `aosp_arm` 的问题
- CI：8G swap、`-j3`、更多磁盘回收（规避 runner 38 分钟处 OOM / 磁盘打满）

## 2026-11-22

- 首个设备树：vivo iQOO Z8（PD2314 / MT6895），基于 twrp-12.1
- `PRODUCT_SHIPPING_API_LEVEL` 修正为 31；构建失败时上传构建日志
