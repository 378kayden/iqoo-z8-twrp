# Design notes: running recovery inside `vendor_boot`

This document explains **why** the device tree looks the way it does, and which findings are
reusable on other devices. It is written for maintainers porting a custom recovery to a GKI device
that has no standalone `recovery` partition — not only for the iQOO Z8 (PD2314 / MediaTek MT6895).

## 1. The constraint

PD2314 ships with no `recovery` / `recovery_a` block device at all. Recovery resources live in the
**vendor ramdisk inside `vendor_boot`**, alongside roughly 93 MB of vendor kernel modules and a
`first_stage_ramdisk` that the stock `init` depends on. The partition layout is A/B with dynamic
partitions (`super`, virtual A/B), `data` is f2fs with FBE (inlinecrypt) and encrypted metadata.

Two naive options both fail:

| Option | Why it fails |
|---|---|
| Flash TWRP into `boot` (recovery-as-boot) | `boot` can no longer hold the clean GKI image, so Magisk and system OTA both conflict with recovery. Every root-manager update becomes a recovery reflash. |
| Replace the whole vendor ramdisk with the TWRP ramdisk | The 435 vendor modules and `first_stage_ramdisk` disappear; touch, display and first-stage mounts break, usually as an unexplained boot loop. |

## 2. The approach

Keep both sides intact and only add what is missing:

- **`boot`** = stock GKI kernel + minimal stock ramdisk + a patched `init` (3 small patches). No TWRP.
- **`vendor_boot`** = original vendor ramdisk, minus the stock recovery resources, plus the TWRP
  ramdisk — merged by entry, skipping `init`, `init.stock`, `lib/modules` and `first_stage_ramdisk`
  from the TWRP side — then recompressed (`zstd -19`), rebuilt with a v4 header (one platform
  ramdisk entry) and re-signed with an AVB hash footer.

Result: `adb reboot recovery` enters TWRP, normal boot is untouched, and patching `boot` with Magisk
does not cost you recovery. Flashing always targets the active A/B slot; nothing is hardcoded.

Hard limits that constrain this design: the partition is 128 MiB; the bootloader accepts at most
82,837,504 B for the combined `vendor` + `boot` ramdisks (79 MiB). That is why the TWRP ramdisk is
customised and stripped before merging instead of being shipped whole.

## 3. Five findings that are not device-specific

### 3.1 Do not stop CPIO merging at `TRAILER!!!`

`build_ramdisk.py` appends entries (boot wrapper, touch firmware, helper scripts) **after** the
archive trailer. A merger that breaks on `TRAILER!!!` silently drops them. The symptom is not an
error message — it is a device that reboots forever, because the touch IC never receives its
firmware and the vendor ramdisk's wrapper is missing.

### 3.2 FBE needs three things, not one

Decryption failed with "wrong pattern" for a correct pattern until all three conditions held:

1. the **real** `/vendor` partition must be mounted (the stock ramdisk ships only a cut-down copy
   containing boot/health/keymint, while `android.hardware.gatekeeper@1.0-service` lives on
   `/vendor`);
2. `ro.hardware.gatekeeper=trustonic` must be set — recovery does not read the vendor `build.prop`,
   and with the property empty, gatekeeper degrades to a **software** implementation that rejects
   every credential;
3. `/mnt/vendor/persist` must be mounted, because the Trustonic TEE writes `mcRegistry` there.
   Without it the HAL logs `Cannot open file` and verification fails before the user's input is
   even considered.

### 3.3 Format Data: remove the userdata dm mapping unconditionally

`mkfs` fails with `In use by the system` even when `data` is still encrypted, because the metadata
`dm` device holds the raw partition. The reliable sequence is: stop the `/sdcard` bind daemon, retry
unmounting `/data`, then remove the userdata `dm` mapping **regardless of decryption state**.

### 3.4 USB: ordering matters more than the config itself

- `setprop sys.usb.config none` immediately stops `adbd`, so two `setprop` calls in one `adb shell`
  line never run the second one. The hot-switch to fastbootd therefore lives in a wrapper process,
  not in the `adb` command.
- On `mtp,adb`, `f1` must be `ffs.mtp` and `f2` must be `ffs.adb`. Reversed, Windows' `wpdmtp`/`gusb`
  INF files bind the MTP interface as ADB and the portable device never appears.
- TWRP's `Enable_MTP()` can flip the config back to `mtp,adb` within a second or two of entering
  fastbootd, leaving the UDC unbound and USB gone. A short hold window plus a watchdog that rebinds
  or falls back to `adb` keeps the device reachable on every failure path.

### 3.5 vivo ships root-detection probes in the vendor ramdisk

`vr.ko` and `vklp.ko` are loaded at boot; when they detect root traces they trip a hardware watchdog
(`vivoboot.bootreason=Watchdog`) and the device reboots. A recovery port that ignores them appears
to "crash when a root manager opens". This is a vendor-specific trap worth checking first on any
vivo/iQOO device.

## 4. Known limits

- Erasing or flashing `/vendor` inside TWRP fails: the boot wrapper mounts the real `/vendor` and
  gatekeeper holds it. GSI installs go through `fastboot flash system` and are unaffected.
- Disabling MTP and re-enabling it in the same session does not recover; restart recovery.
- The decryption page and console log stay English because TWRP builds its first frame from
  `en.xml` before the language pack loads. The main UI is Chinese.

## 5. Rebuilding this

- `build_ramdisk.py` — customises the CI-produced TWRP ramdisk (language pack, boot wrapper that
  mounts vendor/persist and starts gatekeeper, format hook, battery/temperature correction, USB
  watchdog).
- `tools/build_twrp_in_vendor_boot.py` — merges into the vendor ramdisk, checks the 79 MiB limit,
  rebuilds the v4 header and re-signs the AVB footer.
- Vendor binaries (kernel image, touch/vibration firmware) are **not** in this repository. See
  "依赖与本地素材" in the README for the exact list and where each file comes from.

Everything above was validated on retail hardware under stock Android 12 and a LineageOS 23 / A16
GSI. Where a statement is a limitation rather than a feature, it is listed in section 4.
