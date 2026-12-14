# iQOO Z8 TWRP（PD2314 / MT6895）

[![build](https://github.com/378kayden/iqoo-z8-twrp/actions/workflows/build.yml/badge.svg?branch=main)](https://github.com/378kayden/iqoo-z8-twrp/actions/workflows/build.yml)

## English

**Custom recovery for a device that has no recovery partition.** iQOO Z8 (vivo V2314A / PD2314,
MediaTek MT6895) ships without a standalone `recovery` partition. Instead of replacing `boot`,
this project merges TWRP into the **vendor ramdisk inside `vendor_boot`** and leaves `boot` a clean
GKI image — so `adb reboot recovery` boots TWRP, normal boot is untouched, and Magisk can still
patch `boot` without losing recovery. Active A/B slot is detected at flash time; nothing is hardcoded.

**Validated on retail hardware** (stock Android 12 and a LineageOS 23 / A16 GSI): touch, display,
keys, adb, MTP, USB-OTG (UTF-8 filenames, auto-unmount on removal), fastbootd hot-switch, FBE
decryption via Trustonic gatekeeper, Format Data (including the still-encrypted case),
backup/restore, zip flashing, image flashing, screenshots, battery/temperature correction,
Chinese UI.

**Why it matters beyond one device.** `vendor_boot`-based MediaTek/vivo GKI devices have almost no
public documentation for running a custom recovery without sacrificing `boot`. The repo records
five findings that are not device-specific:

1. Put recovery in `vendor_boot`, keep `boot` clean — removes the Magisk-vs-TWRP trade-off.
2. Never stop CPIO merging at `TRAILER!!!`: later entries carry touch firmware and wrappers, and
   dropping them produces a boot loop with no error message.
3. FBE: mount the real `/vendor`, set `ro.hardware.gatekeeper=trustonic`, and mount
   `/mnt/vendor/persist` — otherwise gatekeeper silently degrades to a software implementation and
   every pattern is reported as "wrong".
4. Format Data: remove the userdata dm mapping unconditionally, or mkfs fails with
   `In use by the system` while `data` is still encrypted.
5. vivo ships `vr.ko` / `vklp.ko` probes in the vendor ramdisk that trip a hardware watchdog on
   root traces — a recovery that ignores them reboots as soon as a root manager opens.

The reasoning behind each of these, the partition constraints that force the design, and the
current limitations are written up in [docs/DESIGN.md](docs/DESIGN.md).

**Install.** Grab the tagged image from [Releases](https://github.com/378kayden/iqoo-z8-twrp/releases)
(128 MiB, AVB-signed, SHA-256 published in the release notes), then:

```bash
fastboot getvar current-slot
fastboot flash vendor_boot vendor_boot-twrp-PD2314-<tag>.img
```

**Build.** GitHub Actions (`workflow_dispatch`) produces the TWRP ramdisk carrier; `build_ramdisk.py`
customises it (language pack, boot wrapper, format hook) and `tools/build_twrp_in_vendor_boot.py`
merges it into the vendor ramdisk and re-signs the AVB footer. Both tools live in this repo; vendor
binaries are not redistributed — see 依赖与本地素材 below.

---

## 中文说明

iQOO Z8（vivo V2314A / PD2314，天玑 8200 / MT6895）的 TWRP 设备树与 CI 构建。

本机**没有独立 recovery 分区**。TWRP 以「合并进 `vendor_boot` 的 vendor ramdisk」方式部署，
`boot` 保持 GKI clean（不含 TWRP），因此 **`adb reboot recovery` 能进 TWRP，正常开机进系统**，
Magisk 后续对 `boot` 打补丁也不会覆盖掉 recovery。
设备为 A/B 双槽（`boot_a`/`boot_b`、`vendor_boot_a`/`vendor_boot_b`），一律写**当前活动槽**。

## 当前状态

以下功能均在 iQOO Z8（PD2314，原厂 Android 12 与 GSI）真机上逐项验证。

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
| 部署方式：TWRP 在 `vendor_boot`，`boot` 保持 clean | ✅ |

已知限制：

- `/vendor` 由启动脚本挂载并被 gatekeeper 占用，TWRP 内**擦除/刷写 vendor 会失败**（GSI 走 fastboot 刷 system，不受影响）
- 同一会话内「停用 MTP → 再启用」不恢复，需重启 recovery
- 控制台日志与解密页为英文（TWRP 机制）；主界面中文

## 下载与刷入

### 从 Release 获取

可刷镜像发布在 [Releases](https://github.com/378kayden/iqoo-z8-twrp/releases) 页，
文件名形如 `vendor_boot-twrp-PD2314-<tag>.img`，每个版本附 `sha256`。

> ⚠️ Actions 构建产物（约 49MB 的 `twrp-PD2314-<date>.img`）**不是**可刷镜像，
> 只是 TWRP ramdisk 的载体，必须再走下方「构建 → 两步本地处理」才会得到可刷的 `vendor_boot`。

```bash
fastboot getvar current-slot                    # a 或 b
fastboot flash vendor_boot  vendor_boot-twrp-PD2314-<tag>.img
fastboot reboot
adb reboot recovery                             # 进 TWRP
```

- 省略槽名由 fastboot 按 `current-slot` 自动选择，避免刷错槽
- 仅当 `boot` 还是 TWRP 版、或刚线刷过官方固件时，才需要再刷一次 clean boot
- `vendor_boot` 必须同时满足：全模块（435 个驱动）、去 `mkp.ko`、压缩 ramdisk + boot ramdisk ≤ 79 MB

### 回滚

```bash
fastboot flash vendor_boot <官方固件里解出的 vendor_boot.img>
```

官方固件可由 vivo 官方渠道获取后解包；刷回后 recovery 恢复为原厂行为，不影响已解锁的 bootloader。

### 进 fastbootd

```bash
adb shell setprop pd2314.fastboot 1      # 或
adb shell setprop sys.usb.config fastboot
```

两种都是原地热切换（约 5 s），无需重启；TWRP 界面「重启 → Fastboot」等效。

## 硬件 / 分区要点

| 项 | 值 |
|---|---|
| 平台 | MT6895（天玑 8200） |
| 屏幕 | 1080×2388 LCD 120Hz，density 480 |
| 分区 | A/B + 动态分区（super 约 9.5G，virtual A/B），**无 recovery 分区** |
| data | f2fs + FBE（inlinecrypt），metadata 加密 |
| boot_a / boot_b | 96MB / 槽，**clean boot**：GKI `5.10.269` 内核 + 极简 ramdisk（不含 TWRP）；TWRP 不在 boot 里 |
| vendor_boot_a / vendor_boot_b | 128MB / 槽，含约 93MB 内核模块（触控、fscrypto 等）；**TWRP 就合并在这里**，必须保留全模块 |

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

产物 `twrp-PD2314-<date>.img`（约 49MB）只是 TWRP ramdisk 的载体，还要两步本地处理：

```bash
# 1) 定制 ramdisk：语言包、启动脚本（挂 vendor/persist、拉起 gatekeeper、MTP/OTG/adb 守护）、
#    格式化钩子、prop.default 修正、fstab 调整
python build_ramdisk.py twrp-PD2314-<date>.img boot-twrp.img

# 2) 合并进 vendor_boot（保留 435 个原厂驱动 + first_stage_ramdisk + DTB），重打 AVB footer
python tools/build_twrp_in_vendor_boot.py \
    --twrp boot-twrp.img \
    --vendor-boot vendor_boot-no-mkp.img \
    --clean-boot PD2314-boot-clean.img --tag vNNN
```

`boot` 不在本项目的产出范围：它是 GSI 项目的 clean boot（GKI 内核 + 极简 ramdisk + 打过 3 处补丁的
`init`），只在首次部署或线刷官方固件后刷一次。

### 依赖与本地素材

```bash
pip install zstandard        # tools/build_twrp_in_vendor_boot.py 需要
```

两个脚本都要用 AOSP 的 `avbtool.py`，默认读 `tools/avbtool.py`（可取自 AOSP `external/avb`，
或用 `--avbtool` 指定别处的副本）。

以下素材来自**你自己的原厂固件 / 底包**，仓库不收录（厂商二进制，仅本地使用）：

| 路径（相对仓库根） | 来源 |
|---|---|
| `originals/boot_a-original.img` | 原厂固件里的 `boot_a`；也可用环境变量 `PD2314_BOOT_BASE` 指定 |
| `vtsbin/vts_app` | `/vendor/bin/vts_app`（触摸固件刷新工具） |
| `vendorlibs/libvts.so`、`libvts_vdtf.so` | `/vendor/lib64/` |
| `tpfw/TP-FW-*.bin`、`vivo_ram_*.bin`、`aw8697_haptic.bin` | `/vendor/firmware/` |

`--vendor-boot` 需要**已去掉 `mkp.ko`** 的原厂 `vendor_boot`（去 `mkp.ko` 的小工具尚未收录，
用任意 cpio 编辑器删掉该条目重打包即可）。

## 关键实现（踩坑结论）

0. **TWRP 结构**：`vendor_boot` = 原厂驱动 + TWRP ramdisk（跳过 `init`/`init.stock`/`lib/modules`/
   `first_stage_ramdisk`）；`boot` = GKI 内核 + 极简 ramdisk + 打过 3 处补丁的 `init`。
   合并 CPIO 时**不能遇到 `TRAILER!!!` 就停**，否则丢 wrapper/触摸固件（会无限重启）
1. **解密三件套**：挂载真实 `/vendor`（gatekeeper HAL 在里面）→ 设 `ro.hardware.gatekeeper=trustonic`
   （否则退化成软实现，密码永远错）→ 挂载 `/mnt/vendor/persist`（TEE 要写 `mcRegistry`）
2. **Format Data**：先停 `/sdcard` bind 守护再卸载（否则 `/data` 永远 busy）；并**无条件**删除 userdata
   的 dm 映射（未解密时 metadata 的 dm 仍占着原始分区，mkfs 会报 `In use by the system`）
3. **切 fastboot**：`setprop sys.usb.config none` 会立刻停掉 adbd，命令行连写两条 setprop 时第二条执行不到；
   因此 `adb` 触发走 `sys.powerctl reboot,fastboot`，界面里的 Fastboot 才是热切换
4. **语言**：`TW_DEFAULT_LANGUAGE := zh_CN`；TWRP 首帧用 `en.xml` 构建主题，所以解密页为英文

## 对其它机型的复用价值

方案本身不绑定 PD2314，以下几条对**同期 MTK / vivo 系 GKI 机型**（无独立 recovery 分区、
`vendor_boot` 里塞满厂商模块）可直接复用：

- **vendor_boot 部署模式**：TWRP 只改 `vendor_boot`、`boot` 保持 clean GKI，避免「TWRP 占 boot
  导致 Magisk 二选一」，也让 OTA / 系统更新后 recovery 不丢。
- **CPIO 合并陷阱**：`vendor_boot` 的 vendor ramdisk 里有 435 个厂商模块与 `first_stage_ramdisk`，
  合并时早停会丢 wrapper 与触摸固件，现象是无限重启——这点与机型无关。
- **FBE 解密**：`/vendor` 必须挂真实分区 + `ro.hardware.gatekeeper=trustonic` + `/mnt/vendor/persist`，
  否则 TEE 走软实现，表现为「密码永远错」，而不是报错。
- **Format Data**：无条件清 userdata 的 dm 映射，绕开 `In use by the system`。
- **vivo 特有坑**：`vendor_boot` 里的 `vr.ko` / `vklp.ko` 探针会在检测到 root 痕迹时触发看门狗复位；
  同类机型在移植时需要在 ramdisk 侧处理，否则表现为「开管理器就重启」。

## 维护

- 问题反馈请用 Issue 模板，附上**固件版本、当前 slot、刷入的 tag、`dmesg` 或 recovery 日志**。
- 版本变化记录在 [CHANGELOG.md](CHANGELOG.md)。
- 欢迎其它 PD2314 用户提交固件差异反馈与 PR（尤其不同系统版本下的 FBE / MTP 表现）。

## 目录

```
build_ramdisk.py       ramdisk 定制（语言包、启动脚本、格式化钩子、电量/温度修正）
tools/                 build_twrp_in_vendor_boot.py：合并进 vendor_boot、重打 AVB footer
docs/DESIGN.md         设计说明：为什么把 recovery 放进 vendor_boot、五条可复用结论、已知限制
device/vivo/PD2314/    设备树（BoardConfig / device.mk / recovery 资源）
.github/workflows/     CI 构建
scripts/               构建期源码补丁（格式化、截图、super 名称、OTG 等）
```

仓库只包含**代码**：原厂内核、触摸/振动固件等厂商二进制不在库内，需自行从固件提取（见上方「依赖与本地素材」）。

## 许可

代码以 [MIT](LICENSE) 授权。仓库内 `device/vivo/PD2314/prebuilt/` 下的预编译内核镜像来自设备原厂固件，
其授权归原厂，本项目仅为构建兼容性而保留。

## 鸣谢

- [TeamWin Recovery Project](https://twrp.me)

## 免责声明

刷机有风险，请先备份 `boot_a` / `vendor_boot_a`（可从官方固件提取），操作失误可能导致无法开机。
