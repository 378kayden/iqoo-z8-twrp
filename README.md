# iQOO Z8 TWRP（PD2314 / MT6895）

[![build](https://github.com/378kayden/iqoo-z8-twrp/actions/workflows/build.yml/badge.svg?branch=main)](https://github.com/378kayden/iqoo-z8-twrp/actions/workflows/build.yml)

iQOO Z8（vivo V2314A / PD2314，天玑 8200 / MT6895）的 TWRP 设备树与 CI 构建。

本机**没有独立 recovery 分区**，recovery ramdisk 承载在 `boot` 分区内；且为 A/B 双槽
（`boot_a` / `boot_b`、`vendor_boot_a` / `vendor_boot_b`）。因此 TWRP 要写入**当前活动槽的
`boot` 分区**，而不是固定写 `boot_a`。

## 开发与验证

本项目由 **DeepSeek** 完成（设备树、CI 补丁、ramdisk 启动脚本与全部排障），
所列功能均已在本机 **iQOO Z8（PD2314）真机逐项验证**，不是未测试的推测配置。

## 当前状态

| 功能 | 状态 |
|---|---|
| 触控 / 显示 / 按键 | ✅ |
| adb（开机约 7s 枚举） | ✅ |
| MTP（开机自动，`MI_00=MTP / MI_01=ADB`） | ✅ |
| OTG U 盘（含 UTF-8 文件名、拔盘自动卸载） | ✅ |
| fastbootd（界面热切换 / `adb` 触发重启进入） | ✅ |
| FBE 解密：原厂 Android 12 与 GSI（LineageOS 23 / A16） | ✅ |
| Format Data（含未解密状态、首次即成功） | ✅ |
| 备份/恢复、zip 卡刷、img 刷写、截图、电量/温度修正、中文界面 | ✅ |
| 双启动（正常开机进 GSI，组合键/fastboot 进 TWRP） | ✅ |

已知限制：

- `/vendor` 由启动脚本挂载并被 gatekeeper 占用，TWRP 内**擦除/刷写 vendor 会失败**（GSI 走 fastboot 刷 system，不受影响）
- 同一会话内「停用 MTP → 再启用」不恢复，需重启 recovery
- 控制台日志与解密页为英文（TWRP 机制）；主界面中文

## 硬件 / 分区要点

| 项 | 值 |
|---|---|
| 平台 | MT6895（天玑 8200） |
| 屏幕 | 1080×2388 LCD 120Hz，density 480 |
| 分区 | A/B + 动态分区（super 约 9.5G，virtual A/B），**无 recovery 分区** |
| data | f2fs + FBE（inlinecrypt），metadata 加密 |
| boot_a / boot_b | 96MB / 槽，本项目的 TWRP 就装在**活动槽**的 boot 里（无独立 recovery 分区） |
| vendor_boot_a / vendor_boot_b | 128MB / 槽，含约 93MB 内核模块（触控、fscrypto 等），**必须用全模块版**，否则触控/解密失效 |

## 刷入

先确认当前活动槽，再按槽写入（本机 `slot a` 为常用槽，升级/回滚后可能是 `b`）：

```bash
fastboot getvar current-slot          # 输出 current-slot: a 或 b
```

显式写槽名（以活动槽为 a 为例）：

```bash
fastboot flash boot_a         boot-twrp.img
fastboot flash vendor_boot_a  vendor_boot-zstd.img    # 仅当 vendor_boot 被原厂/OTA 覆盖过
fastboot reboot recovery
```

活动槽为 b 时对应换成 `boot_b` / `vendor_boot_b`。也可以省略槽名，由 fastboot 按
`current-slot` 自动选择（**推荐**，避免刷错槽）：

```bash
fastboot flash boot         boot-twrp.img
fastboot flash vendor_boot  vendor_boot-zstd.img
fastboot reboot recovery
```

注意事项：

- **不要刷到非活动槽**（例如当前是 a 却写 `boot_b`）：当场不生效，之后切槽会启动到未定制的镜像
- 双启动版只刷 `boot`；`vendor_boot` 必须用全模块版（缺模块会触控失灵、解密失败）
- 刷前备份原厂 `boot` / `vendor_boot`（`fastboot fetch` 或从官方固件提取），失败时可回退
- 若刚线刷过官方固件或 OTA，`vendor_boot` 会被还原成缺模块的原版，需重新刷一次全模块版

## 构建

### CI（推荐）

手动触发工作流（约 65 分钟）：

```bash
curl -X POST \
  -H "Authorization: token <PAT>" \
  -H "Accept: application/vnd.github+json" \
  https://api.github.com/repos/378kayden/iqoo-z8-twrp/actions/workflows/build.yml/dispatches \
  -d '{"ref":"main"}'
```

产物 `twrp-PD2314-<date>.img`（约 49MB，纯 recovery 镜像），需再用本地脚本把 ramdisk 定制
（语言包、启动脚本、钩子等）后刷入。

### 本地定制

`build_ramdisk.py` 把 CI 产物重打包为可刷入的 96MB boot 镜像：叠加中文语言包、启动脚本
（挂 vendor/persist、拉起 gatekeeper、MTP/OTG/adb 守护）、格式化钩子、`prop.default` 修正、fstab 调整。

双启动镜像由「GSI 基线 + TWRP 镜像」合成：保留基线内核与 AVB，只替换 ramdisk，
并沿用基线的 `init`（dual_init）与 `init.stock`。

## 关键实现（踩坑结论）

1. **解密三件套**：挂载真实 `/vendor`（gatekeeper HAL 在里面）→ 设 `ro.hardware.gatekeeper=trustonic`
   （否则退化成软实现，密码永远错）→ 挂载 `/mnt/vendor/persist`（TEE 要写 `mcRegistry`）
2. **Format Data**：先停 `/sdcard` bind 守护再卸载（否则 `/data` 永远 busy）；并**无条件**删除 userdata
   的 dm 映射（未解密时 metadata 的 dm 仍占着原始分区，mkfs 会报 `In use by the system`）
3. **切 fastboot**：`setprop sys.usb.config none` 会立刻停掉 adbd，命令行连写两条 setprop 时第二条执行不到；
   因此 `adb` 触发走 `sys.powerctl reboot,fastboot`，界面里的 Fastboot 才是热切换
4. **语言**：`TW_DEFAULT_LANGUAGE := zh_CN`；TWRP 首帧用 `en.xml` 构建主题，所以解密页为英文

## 目录

```
device/vivo/PD2314/    设备树（BoardConfig / device.mk / recovery 资源）
.github/workflows/     CI 构建
scripts/               构建期源码补丁（格式化、截图、super 名称、OTG 等）
```

## 鸣谢

- [TeamWin Recovery Project](https://twrp.me)

## 免责声明

刷机有风险，请先备份 `boot_a` / `vendor_boot_a`（可从官方固件提取），操作失误可能导致无法开机。
