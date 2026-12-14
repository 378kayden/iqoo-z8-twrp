#!/usr/bin/env python3
"""把 TWRP ramdisk 合并进 vendor_boot（PD2314 / MT6895），并配套产出 clean boot。

依据《PD2314-TWRP-in-vendor_boot-技术文档》：
  · vendor_boot: 原厂底包（保留全部 lib/modules 与 first_stage_ramdisk、DTB）
                删除原厂 recovery 资源 → 叠入 TWRP ramdisk（跳过 init/init.stock/
                lib/modules/first_stage_ramdisk）→ zstd -19 → v4 头 → AVB hash footer
  · boot:       GKI 内核 + 极简 stock ramdisk（无 TWRP、无 prop.default）→ AVB footer
                直接沿用已验证的 clean boot（这里校验后原样输出）

用法：
  python tools/build_twrp_in_vendor_boot.py \
      --twrp release/boot-dual-v118.img \
      --vendor-boot release/vendor_boot-no-mkp.img \
      --clean-boot <已验证 clean boot.img> \
      --out-dir release --tag v118
"""
from __future__ import annotations

import argparse
import gzip
import io
import shutil
import struct
import subprocess
import sys
from pathlib import Path

try:
    import zstandard as zstd
except ImportError:
    raise SystemExit("缺少依赖：pip install zstandard")

BOOT_PART = 100663296
VB_PART = 134217728
SALT = "aee087a5be3b982978c923f566a94613496b417f2af592639bc80d141e34dfe7"
VB_PROP = ("com.android.build.vendor_boot.fingerprint:"
           "vivo/PD2314/PD2314:12/SP1A.210812.003/compiler08161232:user/release-keys")
BOOT_PROP = "com.android.build.boot.os_version:12"

VB_DROP_PREFIX = ("recovery_resources", "system/bin/recovery", "system/bin/update_engine",
                  "res/", "etc/recovery", "system/etc/recovery.fstab")
TWRP_SKIP_PREFIX = ("lib/modules", "first_stage_ramdisk")
TWRP_SKIP_EXACT = ("init", "init.stock")


def align4k(n: int) -> int:
    return ((n + 4095) // 4096) * 4096


def pad4k(b: bytes) -> bytes:
    r = len(b) % 4096
    return b if r == 0 else b + b"\x00" * (4096 - r)


def parse_cpio(raw: bytes) -> dict[str, bytes]:
    entries: dict[str, bytes] = {}
    pos = 0
    while pos + 110 <= len(raw):
        if raw[pos:pos + 6] != b"070701":
            raise SystemExit(f"bad cpio magic at {pos:#x}")
        ns = int(raw[pos + 94:pos + 102], 16)
        fs = int(raw[pos + 54:pos + 62], 16)
        nm = raw[pos + 110:pos + 110 + ns - 1].decode("utf-8", "replace")
        body = ((pos + 110 + ns) + 3) & ~3
        nxt = ((body + fs) + 3) & ~3
        # 注意：build_ramdisk.py 会把 wrapper / 触摸固件等追加在 TRAILER!!! 之后，
        # 所以不能遇到 TRAILER 就 break，否则会丢掉这些条目（会导致 recovery 无法启动）
        entries[nm] = raw[pos:nxt]
        pos = nxt
    return entries


def boot_ramdisk(path: Path) -> bytes:
    data = path.read_bytes()
    if data[:8] != b"ANDROID!":
        raise SystemExit(f"not boot image: {path}")
    ks, rs = struct.unpack_from("<II", data, 8)
    off = 4096 + align4k(ks)
    rd = data[off: off + rs]
    return gzip.decompress(rd) if rd[:2] == b"\x1f\x8b" else rd


def avb(avbtool: Path, image: Path, part: str, size: int, prop: str) -> None:
    subprocess.run([sys.executable, str(avbtool), "add_hash_footer",
                    "--image", str(image), "--partition_size", str(size),
                    "--partition_name", part, "--hash_algorithm", "sha256",
                    "--salt", SALT, "--prop", prop], check=True)
    subprocess.run([sys.executable, str(avbtool), "verify_image", "--image", str(image)], check=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--twrp", type=Path, required=True, help="含 TWRP ramdisk 的 boot 镜像（dual 版最佳，含 init.stock）")
    ap.add_argument("--vendor-boot", type=Path, required=True, help="原厂 vendor_boot 底包（建议已去 mkp.ko）")
    ap.add_argument("--clean-boot", type=Path, required=True, help="已验证可开机的 clean boot（提供 GKI 内核）")
    ap.add_argument("--avbtool", type=Path, default=Path("tools/avbtool.py"))
    ap.add_argument("--out-dir", type=Path, default=Path("release"))
    ap.add_argument("--tag", default="v1")
    a = ap.parse_args()
    a.out_dir.mkdir(parents=True, exist_ok=True)

    vb = a.vendor_boot.read_bytes()
    if vb[:8] != b"VNDRBOOT" or struct.unpack_from("<I", vb, 8)[0] != 4:
        raise SystemExit("vendor_boot v4 required")
    hdr = bytearray(vb[:4096])
    old_rsz = struct.unpack_from("<I", hdr, 24)[0]
    dtb_sz = struct.unpack_from("<I", hdr, 2100)[0]
    dtb = vb[4096 + align4k(old_rsz): 4096 + align4k(old_rsz) + dtb_sz]

    vb_entries = parse_cpio(zstd.ZstdDecompressor().decompress(
        vb[4096:4096 + old_rsz], max_output_size=512 * 1024 * 1024))
    twrp_entries = parse_cpio(boot_ramdisk(a.twrp))
    print(f"[底包] vb 条目 {len(vb_entries)}   [TWRP] 条目 {len(twrp_entries)}")

    merged: dict[str, bytes] = {}
    for k, v in vb_entries.items():
        if k.startswith(VB_DROP_PREFIX):
            continue
        merged[k] = v
    dropped_vb = len(vb_entries) - len(merged)
    added = 0
    for k, v in twrp_entries.items():
        if k in TWRP_SKIP_EXACT or k.startswith(TWRP_SKIP_PREFIX):
            continue
        if k not in merged:
            added += 1
        merged[k] = v
    print(f"[合并] 删原厂 recovery {dropped_vb} 项，叠入 TWRP {added} 项 → 共 {len(merged)} 项")

    trailer = merged.pop("TRAILER!!!", None)
    raw = b"".join(merged.values())
    if trailer:
        raw += trailer
    if not trailer:
        raw += b"070701" + b"0" * 88 + b"0000000b" + b"0" * 8 + b"TRAILER!!!\x00\x00\x00\x00"
    comp = zstd.ZstdCompressor(level=19, threads=4).compress(raw)
    print(f"[压缩] 未压缩 {len(raw)/1048576:.2f} MB → zstd-19 {len(comp)/1048576:.2f} MB")

    boot_rd = boot_ramdisk(a.clean_boot)
    print(f"[体积] vendor {len(comp)/1048576:.2f} + boot {len(boot_rd)/1048576:.2f} "
          f"= {(len(comp)+len(boot_rd))/1048576:.2f} MB（LK 上限 79.00 MB）")
    if len(comp) + len(boot_rd) > 82837504:
        raise SystemExit("超出 LK 双 ramdisk 上限 82,837,504 B")

    struct.pack_into("<I", hdr, 24, len(comp))
    struct.pack_into("<I", hdr, 2112, 108)
    struct.pack_into("<I", hdr, 2116, 1)
    struct.pack_into("<I", hdr, 2120, 108)
    struct.pack_into("<I", hdr, 2124, 0)
    entry = bytearray(108)
    struct.pack_into("<III", entry, 0, len(comp), 0, 1)   # size, offset, type=PLATFORM

    vb_out = a.out_dir / f"PD2314-vendor_boot-twrp-{a.tag}.img"
    # avbtool 的 verify_image 会按文件名回查，必须叫 vendor_boot.img
    tmp = a.out_dir / "vendor_boot.img"
    tmp.write_bytes(pad4k(bytes(hdr)) + pad4k(comp) + pad4k(dtb) + pad4k(bytes(entry)))
    avb(a.avbtool, tmp, "vendor_boot", VB_PART, VB_PROP)
    shutil.move(str(tmp), str(vb_out))

    boot_out = a.out_dir / f"PD2314-boot-clean-{a.tag}.img"
    shutil.copy2(a.clean_boot, boot_out)

    for p in (vb_out, boot_out):
        import hashlib
        print(f"[完成] {p}  {p.stat().st_size} B  sha256={hashlib.sha256(p.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
