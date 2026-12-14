#!/usr/bin/env python3
"""TWRP PD2314 ramdisk 打包脚本：输入 CI 产物 img，输出可刷入 boot img

用法：
  python build_ramdisk.py <ci-twrp-PD2314-日期.img> <boot-twrp.img>

运行前需要准备（不随仓库分发，从本机原厂固件/底包提取，路径相对于当前目录）：
  vtsbin/vts_app                  /vendor/bin/vts_app（触摸固件刷新工具）
  vendorlibs/libvts.so            /vendor/lib64/libvts.so
  vendorlibs/libvts_vdtf.so       /vendor/lib64/libvts_vdtf.so
  tpfw/TP-FW-*.bin 等              /vendor/firmware 下的触摸/振动固件
  originals/boot_a-original.img    原厂 boot 骨架（或用环境变量 PD2314_BOOT_BASE 指定）

环境变量：
  PD2314_BOOT_BASE=<path>   原厂 boot_a.img 路径，优先于 originals/
  PD2314_LANG_ZH_FIRST=1    解密页也用中文（默认 0：解密页英文、主界面中文）
"""
import gzip, struct, hashlib, re, sys, os

VER_NAME = 'IQOO Z8 by十二爱喝粥'
# 解密页（首帧）语言：TWRP 写死用 en.xml 构建主题。
#   0（默认）= 保持 en.xml 原样英文 → 解密页英文、进主界面中文（= v102 行为）
#   1        = 把 en.xml 内容换成中文 → 解密页也是中文，但语言列表两项都显示中文（= v103 行为）
LANG_ZH_FIRST = os.environ.get('PD2314_LANG_ZH_FIRST', '0') == '1'
LANG_OVR = {'rb_system_btn':'系统','rb_poweroff_btn':'关机','rb_recovery_btn':'Recovery',
            'rb_bootloader_btn':'Bootloader','fastboot_button':'Fastbootd','enable_fastboot':'启用 Fastboot',
            'rb_download_btn':'Download','rb_edl_btn':'EDL','reboot_btn':'重启'}
LANG_EXTRA = {'fastboot_console_msg':'Fastbootd 模式已启动…','screenshot_btn':'保存截图','data':'Data','data_backup':'Data','data_media_fbe_msg':'FBE 设备不会重建 /data/media，请重启进入系统自动创建'}

# PD2314 configfs USB：替换镜像自带的老式 android_usb rc（写 /sys/class/android_usb 全部无效）
# 顺序：init 挂 ffs.mtp → mtp,adb 时解绑并清链接 → 守护进程置 mtp.ready=1 后再链接+绑 UDC
USB_RC = '''# PD2314 configfs MTP：init.rc 已处理 adb/fastboot/none 的 configfs 绑定（ffs.ready 门控）
# 这里补 MTP。注意 init 的 action 一条失败会中止后续，所以顺序：先解绑 UDC 再清理再链接

# adb 一键切 fastboot：adbd 在 sys.usb.config=none 时会被停掉，所以命令行里连写两条
# setprop 时第二条根本执行不到。改成让 init 自己跑两步，触发者只用设一个属性。
on property:pd2314.fastboot=1
    setprop sys.usb.config none
    setprop sys.usb.config fastboot
    setprop pd2314.fastboot 0

# fastboot 锁定：TWRP 切 Fastboot 后，它的 MTP 流程会在 1~2s 内把配置改回 mtp,adb，
# 导致 init 的 fastboot 分支白绑、UDC 空着 → USB 彻底消失。这里立刻改回去。
on property:sys.usb.config=mtp,adb && property:sys.pd2314.fb=1
    setprop sys.usb.config fastboot

on property:sys.usb.config=mtp,adb && property:sys.usb.configfs=1
    setprop sys.usb.dbg mtp-a
    write /config/usb_gadget/g1/UDC none
    rm /config/usb_gadget/g1/configs/b.1/f1
    rm /config/usb_gadget/g1/configs/b.1/f2
    write /config/usb_gadget/g1/configs/b.1/strings/0x409/configuration "mtp_adb"

on property:sys.usb.ffs.mtp.ready=1 && property:sys.usb.config=mtp,adb && property:sys.usb.configfs=1
    setprop sys.usb.dbg mtp-b
    symlink /config/usb_gadget/g1/functions/ffs.adb /config/usb_gadget/g1/configs/b.1/f1
    symlink /config/usb_gadget/g1/functions/ffs.mtp /config/usb_gadget/g1/configs/b.1/f2
    write /config/usb_gadget/g1/UDC ${sys.usb.controller}
    setprop sys.usb.state mtp,adb

on property:sys.usb.config=none && property:sys.usb.configfs=1
    setprop sys.usb.dbg none
    write /config/usb_gadget/g1/UDC none
    rm /config/usb_gadget/g1/configs/b.1/f2
'''

def parse(raw):
    ents=[]; p=0
    while p+110<=len(raw):
        if raw[p:p+6]!=b'070701':
            nxt=raw.find(b'070701',p)
            if nxt==-1: break
            p=nxt; continue
        f=[int(raw[p+6+i*8:p+6+(i+1)*8],16) for i in range(13)]
        ino,mode,uid,gid,nlink,mtime,fsize,dmaj,dmin,rmaj,rmin,nsz,chk=f
        name=raw[p+110:p+110+nsz-1].decode(errors='replace')
        hdr=(p+110+nsz+3)&~3; data=raw[hdr:hdr+fsize]; p=(hdr+fsize+3)&~3
        ents.append(dict(name=name,mode=mode,uid=uid,gid=gid,nlink=nlink,mtime=mtime,
                         dmaj=dmaj,dmin=dmin,rmaj=rmaj,rmin=rmin,ino=ino,data=data))
    return ents

def newc(entries):
    out=bytearray()
    for i,e in enumerate(entries):
        name=e['name'].encode()+b'\x00'
        fields=(e['ino'] or (i+1), e['mode'], e['uid'], e['gid'], e['nlink'] or 1,
                e['mtime'], len(e['data']), e['dmaj'], e['dmin'], e['rmaj'], e['rmin'], len(name), 0)
        out+=("070701"+"".join("%08X"%x for x in fields)).encode()+name
        out+=b'\x00'*((-len(out))%4); out+=e['data']; out+=b'\x00'*((-len(out))%4)
    return bytes(out)

WRAPPER = r'''#!/system/bin/sh
export PATH=/system/bin:/sbin:/vendor/bin
UDC=11201000.usb0
LOG=/tmp/pre-twrp.log
: > $LOG
mkdir -p /mnt/meta
if mount -t ext4 -o rw /dev/block/by-name/metadata /mnt/meta 2>/dev/null; then
    echo "===== boot $(date +%H:%M:%S 2>/dev/null) =====" >> /mnt/meta/twrp-boot.log
    BL=/mnt/meta/twrp-boot.log
else
    BL=/dev/null
fi
blog() { mount | grep -q " /mnt/meta " || BL=/tmp/boot-late.log; echo "$(cut -d' ' -f1 /proc/uptime) $*" >> $BL 2>/dev/null; }
blog "wrapper-start"

# --- 真实电量（内核在 recovery 里算错，用 bat_rm/bat_fcc）---
BATT=/sys/class/power_supply/battery
calc_batt() {
    fcc=$(cat $BATT/bat_fcc 2>/dev/null); rem=$(cat $BATT/bat_rm 2>/dev/null)
    if [ -n "$fcc" ] && [ "$fcc" -gt 0 ] 2>/dev/null && [ -n "$rem" ]; then
        echo $(( rem * 100 / fcc ))
    else
        cat $BATT/capacity 2>/dev/null
    fi
}
# --- 温度：CPU 传感器不可用，用电池温度代 ---
BT=/sys/class/thermal/thermal_zone51/temp
if [ -e $BT ] && [ -e /sys/class/thermal/thermal_zone0/temp ]; then
    cat $BT > /tmp/fake_cputemp 2>/dev/null
    mount --bind /tmp/fake_cputemp /sys/class/thermal/thermal_zone0/temp 2>/dev/null && blog "cputemp-bind=$(cat /sys/class/thermal/thermal_zone0/temp)"
fi
if [ -d $BATT ]; then
    calc_batt > /tmp/fake_cap 2>/dev/null
    mount --bind /tmp/fake_cap $BATT/capacity 2>/dev/null && blog "batt-bind=$(cat $BATT/capacity)"
fi

for e in /dev/input/event*; do
    [ -e "$e" ] || continue
    n=$(cat /sys/class/input/$(basename $e)/device/name 2>/dev/null)
    case "$n" in vivo_ts_fp|goodix_fp|*_fp) mv -f "$e" "/dev/input/hidden_$(basename $e)" 2>/dev/null;; esac
done
i=0
while [ $i -lt 40 ]; do
    [ -e /dev/input/event3 ] && grep -q vivo_ts /proc/interrupts 2>/dev/null && break
    sleep 1; i=$((i+1))
done
for t in 1 2 3; do
    /vendor/bin/vts_app --update >> $LOG 2>&1
    [ "$(cat /sys/class/vts/vivo_ts/touch_ic_mode 2>/dev/null)" = "1" ] && break
    sleep 1
done
blog "touch-ok ic_mode=$(cat /sys/class/vts/vivo_ts/touch_ic_mode 2>/dev/null)"

# TEE gatekeeper 初始化要写 /mnt/vendor/persist/mcRegistry/failure_records.dat，
# persist 不挂载 → TlcTeeGatekeeper 报 "Cannot open file" → verify 直接失败 →
# TWRP 只显示「图案错误」（实测：挂上 persist 后同一图案立刻解密成功）。
mkdir -p /mnt/vendor/persist
mount | grep -q " /mnt/vendor/persist " || mount -t ext4 -o rw /dev/block/by-name/persist /mnt/vendor/persist 2>/dev/null
blog "persist-mount=$(mount | grep -c " /mnt/vendor/persist ")"
[ -x /vendor/bin/mcDriverDaemon ] && ! pidof mcDriverDaemon >/dev/null 2>&1 && { setsid /vendor/bin/mcDriverDaemon >/dev/null 2>&1 & sleep 2; }
pidof servicemanager >/dev/null 2>&1 || { setsid /system/bin/servicemanager >/dev/null 2>&1 & sleep 1; }
[ -x /vendor/bin/hw/android.hardware.security.keymint-service.trustonic ] && ! pidof android.hardware.security.keymint-service.trustonic >/dev/null 2>&1 && { setsid /vendor/bin/hw/android.hardware.security.keymint-service.trustonic >/dev/null 2>&1 & sleep 1; }
[ -x /vendor/bin/hw/android.hardware.boot@1.2-service ] && ! pidof android.hardware.boot@1.2-service >/dev/null 2>&1 && { setsid /vendor/bin/hw/android.hardware.boot@1.2-service >/dev/null 2>&1 & }
[ -x /vendor/bin/hw/android.hardware.health@2.1-service ] && ! pidof android.hardware.health@2.1-service >/dev/null 2>&1 && { setsid /vendor/bin/hw/android.hardware.health@2.1-service >/dev/null 2>&1 & }
blog "services-ok"

setprop ro.boot.super_partition /dev/block/by-name/super

# --- 挂真实 vendor + 启 gatekeeper（FBE 解密的前提）------------------------------
# TWRP 启动时 /vendor 还是 ramdisk 里的精简拷贝（只有 boot/health/keymint），
# 而 vendor 分区里的 android.hardware.gatekeeper@1.0-service 才是解密要的 HAL。
# 不挂 vendor 的话，TWRP 会死等这个服务（logcat 里每秒一条 "Waited one second for
# android.hardware.gatekeeper@1.0::IGatekeeper/default"），界面永远卡在解密。
( n=0
  while [ $n -lt 120 ]; do
      [ "$(getprop sys.usb.config 2>/dev/null)" = "fastboot" ] && break
      if mount | grep -q " /vendor "; then break; fi
      if [ -e /dev/block/mapper/vendor_a ]; then
          [ "$(getprop sys.usb.config 2>/dev/null)" = "fastboot" ] && break
          mkdir -p /vendor
          mount -t erofs -o ro /dev/block/mapper/vendor_a /vendor 2>/dev/null || \
          mount -o ro /dev/block/mapper/vendor_a /vendor 2>/dev/null
          blog "vendor-mount=$(mount | grep -c " /vendor ")"
          break
      fi
      n=$((n+1)); sleep 1
  done ) &
( n=0
  while [ $n -lt 150 ]; do
      [ "$(getprop sys.usb.config 2>/dev/null)" = "fastboot" ] && break
      if [ -x /vendor/bin/hw/android.hardware.gatekeeper@1.0-service ] && \
         ! pidof android.hardware.gatekeeper@1.0-service >/dev/null 2>&1; then
          setsid /vendor/bin/hw/android.hardware.gatekeeper@1.0-service >/dev/null 2>&1 &
          blog "gatekeeper-started"
          break
      fi
      n=$((n+1)); sleep 1
  done ) &

# 电量/温度定时刷新
( while true; do
      v=$(calc_batt 2>/dev/null); [ -n "$v" ] && echo $v > /tmp/fake_cap 2>/dev/null
      [ -e $BT ] && cat $BT > /tmp/fake_cputemp 2>/dev/null
      sleep 20
  done ) &

# OTG 模块延迟加载（vendor_dlkm 映射完成前设备不存在；fastbootd 模式下不抢挂动态分区）
( n=0
  while [ $n -lt 90 ]; do
      [ "$(getprop sys.usb.config 2>/dev/null)" = "fastboot" ] && break
      if [ -e /dev/block/mapper/vendor_dlkm_a ]; then
          [ "$(getprop sys.usb.config 2>/dev/null)" = "fastboot" ] && break
          mkdir -p /mnt/vd2
          mount -t erofs -o ro /dev/block/mapper/vendor_dlkm_a /mnt/vd2 2>/dev/null
          if [ -d /mnt/vd2/lib/modules ]; then
              k=0
              for m in max20328-i2c mt6368-accdet typec_switch; do
                  insmod /mnt/vd2/lib/modules/$m.ko 2>/dev/null && k=$((k+1))
              done
              blog "otg-modules=$k"
              break
          fi
      fi
      n=$((n+1)); sleep 1
  done ) &

# /sdcard 修复：userdata 被 TWRP 裸挂两次时第二个挂载(/sdcard)不可写（ENOENT）。
# 判据用 inode 比较：bind 之后 /sdcard 与 /data/media/0 inode 相同 → 不再反复 umount
# （旧判据只看 "设备 /sdcard f2fs"，bind 也命中，导致每 3s 空转 umount 被 EBUSY）
( while true; do
    if [ -e /tmp/pd2314.no_sdcard ]; then sleep 1; continue; fi
    if ! mount | grep -q ' /sdcard '; then
        [ -d /data/media/0 ] && mount --bind /data/media/0 /sdcard 2>/dev/null && blog "sdcard-bind"
    else
        i1=$(stat -c %i /sdcard 2>/dev/null); i2=$(stat -c %i /data/media/0 2>/dev/null)
        if [ -n "$i1" ] && [ -n "$i2" ] && [ "$i1" != "$i2" ]; then
            mkdir -p /data/media/0/Pictures/Screenshots /data/media/0/TWRP 2>/dev/null
            chown -R 1023:1023 /data/media 2>/dev/null
            chmod 2775 /data/media /data/media/0 2>/dev/null
            umount /sdcard 2>/dev/null
            mount --bind /data/media/0 /sdcard 2>/dev/null && blog "sdcard-bind-fix"
        fi
    fi
    sleep 3
done ) &

# 释放 /mnt/meta 挂载：长期占用会让 TWRP 清除/格式化 metadata 时 busy 失败
# 触发：内置存储挂载后（或 44s 兜底）卸载，日志转存 /tmp 继续
( n=0
  while true; do
      mount | grep -q " /sdcard " && break
      [ $n -ge 22 ] && break
      n=$((n+1)); sleep 2
  done
  sleep 5
  if mount | grep -q " /mnt/meta "; then
      cp -f /mnt/meta/twrp-boot.log /tmp/boot-persist.log 2>/dev/null
      umount /mnt/meta 2>/dev/null && blog "meta-unmounted-for-wipe-safety"
  fi ) &

# OTG：建软链后让 TWRP 自己挂载（保证其容量统计正确），失败才兜底
OTGMNT=/usb_otg
( while true; do
      CUR=$(mount | awk '$3=="/usb_otg"{print $1}' | head -1)
      RAW=$(ls -d /dev/block/sd[d-z] 2>/dev/null | head -1)
      if [ -z "$RAW" ]; then
          if [ -n "$CUR" ]; then
              /system/bin/twrp unmount /usb_otg >/dev/null 2>&1
              sleep 1
              mount | grep -q " /usb_otg " && umount /usb_otg 2>/dev/null
              blog "otg-unmounted(removed)"
          fi
          for l in /dev/block/sd[d-z]1 /dev/block/sd[d-z]; do
              [ -L "$l" ] && { rm -f "$l"; blog "otg-clean-stale=$l"; }
          done
      else
          if [ ! -e "${RAW}1" ]; then
              ln -sf "$RAW" "${RAW}1" 2>/dev/null && blog "otg-symlink=${RAW}1"
          fi
          if ! mount | grep -q " /usb_otg "; then
              /system/bin/twrp mount /usb_otg >/dev/null 2>&1
              sleep 2
              if mount | grep -q " /usb_otg "; then
                  blog "otg-mount-by-twrp=$(df -h /usb_otg 2>/dev/null | tail -1 | awk '{print $2"/"$4}')"
              else
                  mkdir -p $OTGMNT
                  if mount -t vfat -o ro,iocharset=utf8,codepage=437 "${RAW}1" $OTGMNT 2>/dev/null; then
                      blog "otg-mount-fallback=$(df -h /usb_otg 2>/dev/null | tail -1 | awk '{print $2"/"$4}')"
                  fi
              fi
          fi
      fi
      sleep 1
  done ) &

( n=0
  while [ $n -lt 3000 ]; do
      if [ -e /dev/block/mapper/userdata ]; then
          D=$(readlink -f /dev/block/mapper/userdata)
          setprop ro.crypto.fs_crypto_blkdev "$D"
          break
      fi
      n=$((n+1)); sleep 0.1
  done ) &
setprop sys.usb.controller $UDC
setprop sys.usb.configfs 1

# --- USB 看门狗（持续值守 + adb 一键切 fastbootd + UDC 失联兜底）----------------
# 职责：
#   1) 监听 pd2314.fastboot=1：在 wrapper 进程（非 adbd 子进程）内执行 none → 清 f1/f2 → fastboot，
#      避免 adb shell 被 stop adbd 一起杀掉导致卡死在 none；
#   2) fastboot 30s 保护窗：防止 TWRP 的 Enable_MTP() 把配置改回 mtp,adb 顶掉 fastbootd；
#   3) MTP 绑定与布局维护（硬约束 MI_00=f1=ffs.mtp，MI_01=f2=ffs.adb）；
#   4) 兜底保底：无 OTG 盘时若 UDC 连续 ~12s 为空、fastboot 超时未绑上、或 adb 模式下 adbd 死掉，
#      一律走 none → adb 强制拉回，保证任何失败路径都不会「adb/fastboot 两头失联」。
( N=0; MG=0; RB=0; FBW=0; RA=0
  recover_adb() {
      blog "recover-adb reason=$1 cfg=$CFG udc=$CUR"
      rm -f /tmp/pd2314.fbts
      setprop sys.pd2314.fb 0 >/dev/null 2>&1
      echo none > /config/usb_gadget/g1/UDC 2>/dev/null
      setprop sys.usb.config none >/dev/null 2>&1
      sleep 1
      rm -f /config/usb_gadget/g1/configs/b.1/f1 /config/usb_gadget/g1/configs/b.1/f2 2>/dev/null
      setprop sys.usb.config adb >/dev/null 2>&1
      sleep 2
      if [ "$(cat /config/usb_gadget/g1/UDC 2>/dev/null)" != "$UDC" ]; then
          rm -f /config/usb_gadget/g1/configs/b.1/f1 /config/usb_gadget/g1/configs/b.1/f2 2>/dev/null
          ln -s /config/usb_gadget/g1/functions/ffs.adb /config/usb_gadget/g1/configs/b.1/f1 2>/dev/null
          echo 0xD001 > /config/usb_gadget/g1/idProduct 2>/dev/null
          echo adb > /config/usb_gadget/g1/configs/b.1/strings/0x409/configuration 2>/dev/null
          echo $UDC > /config/usb_gadget/g1/UDC 2>/dev/null
      fi
      RA=0; FBW=0; MG=0; RB=0
  }
  switch_to_fastboot() {
      blog "switch-fastboot reason=$1 from=$CFG"
      NOW=$(cut -d. -f1 /proc/uptime 2>/dev/null); [ -z "$NOW" ] && NOW=0
      echo "$NOW" > /tmp/pd2314.fbts
      setprop sys.pd2314.fb 1 >/dev/null 2>&1
      echo none > /config/usb_gadget/g1/UDC 2>/dev/null
      setprop sys.usb.config none >/dev/null 2>&1
      sleep 1
      rm -f /config/usb_gadget/g1/configs/b.1/f1 /config/usb_gadget/g1/configs/b.1/f2 2>/dev/null
      setprop sys.usb.config fastboot >/dev/null 2>&1
      if [ "$1" = "prop" ] && [ -p /system/bin/orsin ]; then
          ( /system/bin/twrp set tw_enable_fastboot 1 >/dev/null 2>&1
            /system/bin/twrp set tw_enable_adb 0 >/dev/null 2>&1
            /system/bin/twrp changepage=fastboot >/dev/null 2>&1 ) &
      fi
      RA=0; FBW=0; MG=0; RB=0
  }
  while true; do
      CUR=$(cat /config/usb_gadget/g1/UDC 2>/dev/null)
      CFG=$(getprop sys.usb.config 2>/dev/null)
      RDY=$(getprop sys.usb.ffs.ready 2>/dev/null)
      MRD=$(getprop sys.usb.ffs.mtp.ready 2>/dev/null)
      SD=0; ls /dev/block/sd[d-z] >/dev/null 2>&1 && SD=1
      # --- adb 一键切 fastbootd：adb shell setprop pd2314.fastboot 1 ---
      # TWRP 迁入 vendor_boot 后，clean boot 的 init 是 TWRP 补丁版，不按 fastboot
      # bootconfig 分流 → reboot,fastboot 会回到 recovery。这里改为原地热切换
      # （unbind → f1=ffs.fastboot → rebind），实测 5s 内出 fastboot 设备。
      if [ "$(getprop pd2314.fastboot 2>/dev/null)" = "1" ]; then
          setprop pd2314.fastboot 0 >/dev/null 2>&1
          blog "pd2314.fastboot->hot-switch"
          switch_to_fastboot "prop"
          sleep 2; continue
      fi
      case "$CFG" in *mtp*) MG=$((MG+1));; *) MG=0;; esac
      [ "$CFG" = "fastboot" ] || FBW=0
      # --- USB 看门狗保底：无 OTG 盘时 UDC 连续 ~12 秒为空就强制回 adb ---
      if [ $SD -eq 0 ] && { [ -z "$CUR" ] || [ "$CUR" = "none" ]; }; then
          RA=$((RA+1))
      else
          RA=0
      fi
      if [ $RA -ge 6 ]; then
          recover_adb "usb-dead"
          sleep 2; continue
      fi
      # --- fastboot 锁定：进入 fastboot 后 30s 内阻止 Enable_MTP() 切回 mtp,adb ---
      NOW=$(cut -d. -f1 /proc/uptime 2>/dev/null); [ -z "$NOW" ] && NOW=0
      FBTS=$(cat /tmp/pd2314.fbts 2>/dev/null); [ -z "$FBTS" ] && FBTS=0
      if [ "$CFG" = "fastboot" ]; then
          if [ "$FBTS" -eq 0 ] || [ $((NOW-FBTS)) -gt 25 ]; then
              echo "$NOW" > /tmp/pd2314.fbts; FBTS=$NOW
          fi
          setprop sys.pd2314.fb 1 >/dev/null 2>&1
      elif [ "$NOW" -gt 0 ] && [ "$FBTS" -gt 0 ] && [ $((NOW-FBTS)) -lt 30 ] && [ "$CFG" = "mtp,adb" ]; then
          switch_to_fastboot "fb-hold"
          sleep 2; continue
      elif [ "$FBTS" -gt 0 ] && [ "$NOW" -gt 0 ] && [ $((NOW-FBTS)) -ge 30 ]; then
          setprop sys.pd2314.fb 0 >/dev/null 2>&1; rm -f /tmp/pd2314.fbts; FBTS=0
      fi
      if [ $SD -eq 0 ]; then
          if [ $MG -gt 0 ]; then
              # --- MTP 模式 ---
              # 拔插 USB / 切 OTG 都会让 mtu3 掉 UDC，这不算失败：只要 MTP 守护进程还活着
              # （mtp.ready=1）就自动重建链接并重新绑定，最多 3 次。
              if [ "$MRD" = "1" ] && [ "$RDY" = "1" ]; then
                  F1=$(readlink /config/usb_gadget/g1/configs/b.1/f1 2>/dev/null)
                  case "$F1" in
                      *ffs.mtp) OKL=1;;
                      *) OKL=0;;
                  esac
                  if [ $OKL -eq 0 ] || [ "$CUR" != "$UDC" ]; then
                      if [ $RB -lt 3 ]; then
                          RB=$((RB+1))
                          echo none > /config/usb_gadget/g1/UDC 2>/dev/null
                          rm -f /config/usb_gadget/g1/configs/b.1/f1 /config/usb_gadget/g1/configs/b.1/f2 2>/dev/null
                          # 顺序关键：MI_00 必须是 MTP、MI_01 才是 ADB（Windows 的 wpdmtp/gusb INF 按此写死，
                          # 反了会让 MTP 接口被当成 ADB 绑定，设备管理器里看不到便携设备）
                          ln -s /config/usb_gadget/g1/functions/ffs.mtp /config/usb_gadget/g1/configs/b.1/f1 2>/dev/null
                          ln -s /config/usb_gadget/g1/functions/ffs.adb /config/usb_gadget/g1/configs/b.1/f2 2>/dev/null
                          sleep 1
                          echo $UDC > /config/usb_gadget/g1/UDC 2>/dev/null
                          setprop sys.usb.state mtp,adb >/dev/null 2>&1
                          blog "mtp-bind#$RB udc=$(cat /config/usb_gadget/g1/UDC 2>/dev/null)"
                      fi
                  else
                      RB=0
                  fi
              elif [ $MG -gt 15 ]; then
                  # 30s 内 MTP 守护进程始终没就绪 → 判定失败，整条回 adb（不留半截链接）
                  recover_adb "mtp-fail-mrdy=$MRD"
              fi
          elif [ "$CFG" = "fastboot" ]; then
              # fastbootd：底包 init.rc 自带 configfs 分支（symlink f1=ffs.fastboot + 绑 UDC），
              # 先给 init 6 秒（3 个循环）；仍未绑上再兜底重绑，超时 ~16s 则退回 adb 保底。
              FBW=$((FBW+1))
              if [ $FBW -ge 3 ]; then
                  F1=$(readlink /config/usb_gadget/g1/configs/b.1/f1 2>/dev/null)
                  case "$F1" in
                      *ffs.fastboot) FOK=1;;
                      *) FOK=0;;
                  esac
                  if [ $FOK -eq 0 ] || [ "$(cat /config/usb_gadget/g1/UDC 2>/dev/null)" != "$UDC" ]; then
                      if pidof fastbootd >/dev/null 2>&1; then
                          echo none > /config/usb_gadget/g1/UDC 2>/dev/null
                          rm -f /config/usb_gadget/g1/configs/b.1/f1 /config/usb_gadget/g1/configs/b.1/f2 2>/dev/null
                          ln -s /config/usb_gadget/g1/functions/ffs.fastboot /config/usb_gadget/g1/configs/b.1/f1 2>/dev/null
                          echo 0x4EE0 > /config/usb_gadget/g1/idProduct 2>/dev/null
                          echo fastboot > /config/usb_gadget/g1/configs/b.1/strings/0x409/configuration 2>/dev/null
                          sleep 1
                          echo $UDC > /config/usb_gadget/g1/UDC 2>/dev/null
                          [ "$(cat /config/usb_gadget/g1/UDC 2>/dev/null)" = "$UDC" ] && setprop sys.usb.state fastboot >/dev/null 2>&1
                          N=$((N+1)); [ $N -le 5 ] && blog "fb-bind#fallback udc=$(cat /config/usb_gadget/g1/UDC 2>/dev/null)"
                      fi
                  fi
                  if [ $FBW -ge 8 ] && [ "$(cat /config/usb_gadget/g1/UDC 2>/dev/null)" != "$UDC" ]; then
                      recover_adb "fb-abort"
                  fi
              fi
              MG=0; RB=0
          elif [ "$CFG" = "adb" ]; then
              if ! pidof adbd >/dev/null 2>&1; then
                  recover_adb "adbd-dead"
              else
                  # adb 布局归一化：MTP 退出后常残留 f2=ffs.adb / f1 悬空，
                  # 会让接口编号错位（Windows 侧 MTP/ADB 都认不出来）。这里恢复 f1=adb、删掉 f2。
                  F1=$(readlink /config/usb_gadget/g1/configs/b.1/f1 2>/dev/null)
                  case "$F1" in
                      *ffs.adb)
                          if [ -L /config/usb_gadget/g1/configs/b.1/f2 ]; then
                              echo none > /config/usb_gadget/g1/UDC 2>/dev/null
                              rm -f /config/usb_gadget/g1/configs/b.1/f2 2>/dev/null
                              sleep 1
                              echo $UDC > /config/usb_gadget/g1/UDC 2>/dev/null
                              blog "adb-clean-f2"
                          elif [ "$CUR" != "$UDC" ]; then
                              echo $UDC > /config/usb_gadget/g1/UDC 2>/dev/null
                              blog "adb-rebind"
                          fi ;;
                      *)
                          echo none > /config/usb_gadget/g1/UDC 2>/dev/null
                          rm -f /config/usb_gadget/g1/configs/b.1/f1 /config/usb_gadget/g1/configs/b.1/f2 2>/dev/null
                          ln -s /config/usb_gadget/g1/functions/ffs.adb /config/usb_gadget/g1/configs/b.1/f1 2>/dev/null
                          echo 0xD001 > /config/usb_gadget/g1/idProduct 2>/dev/null
                          sleep 1
                          echo $UDC > /config/usb_gadget/g1/UDC 2>/dev/null
                          blog "adb-normalize" ;;
                  esac
              fi
          fi
      fi
      sleep 2
  done ) &

# 截图持久化：/tmp → 内置存储；data 未挂载时按需短暂挂 metadata 拷贝（用完即卸，
# 每张截图整个会话只挂一次，避免周期挂载与 TWRP 格式化 metadata 撞车 busy）
( mkdir -p /tmp/.shots-done
  while true; do
      for f in /tmp/Screenshot*.png; do
          [ -e "$f" ] || continue
          b=$(basename "$f")
          if mount | grep -q " /sdcard "; then
              mkdir -p /sdcard/Pictures/Screenshots 2>/dev/null
              [ -e /sdcard/Pictures/Screenshots/$b ] || cp -f "$f" /sdcard/Pictures/Screenshots/$b 2>/dev/null
              [ -e /tmp/.shots-done/$b ] || touch /tmp/.shots-done/$b
          elif [ -e /tmp/.shots-done/$b ]; then
              continue
          elif ! mount | grep -q " /mnt/meta "; then
              mount -t ext4 -o rw /dev/block/by-name/metadata /mnt/meta 2>/dev/null && \
              { mkdir -p /mnt/meta/shots 2>/dev/null
                [ -e /mnt/meta/shots/$b ] || cp -f "$f" /mnt/meta/shots/$b 2>/dev/null
                touch /tmp/.shots-done/$b 2>/dev/null
                umount /mnt/meta 2>/dev/null; }
          fi
      done
      sleep 5
  done ) &

# MTP 保持手动：不做任何 ffs 预挂载/自动开启（实测该设备 MTP 不可靠，
# 且启动期动 USB 配置会让 adb 失联）。TWRP 挂载菜单里的 MTP 开关保持原生行为。

blog "usb-state cfg=$(getprop sys.usb.config) rdy=$(getprop sys.usb.ffs.ready) udc=$(cat /config/usb_gadget/g1/UDC 2>/dev/null)"
blog "exec-twrp"
exec /system/bin/recovery.real "$@"
'''

def build(src, dst):
    d=open(src,'rb').read()
    ks,rs=struct.unpack('<II', d[8:16]); rd=((0x1000+ks+4095)//4096)*4096
    raw=gzip.decompress(d[rd:rd+rs]); ents=parse(raw)
    OLD=b'3.7.1_12-PD2314-iQOOZ8-v1'; NEW=VER_NAME.encode()

    # 语言包
    zh={}
    for e in ents:
        if e['name']=='twres/languages/zh_CN.xml':
            zh=dict(re.findall(r'<string name="([a-zA-Z0-9_]+)">(.*?)</string>', e['data'].decode(errors='replace'), re.S))
    zh.update(LANG_OVR); zh.update(LANG_EXTRA)
    zt=None
    for e in ents:
        if e['name']=='twres/languages/zh_CN.xml': zt=e['data'].decode(errors='replace')
    for k,v in list(LANG_OVR.items())+list(LANG_EXTRA.items()):
        if ('name="%s"' % k) in zt:
            zt=re.sub(r'(<string name="%s">).*?(</string>)' % k, r'\g<1>%s\g<2>' % v, zt)
        else:
            # 原包里没有的键（如 screenshot_btn / data_backup）re.sub 不会新增，这里补插
            if '</language>' in zt:
                zt=zt.replace('</language>', '<string name="%s">%s</string>\n</language>' % (k, v), 1)
    zh_bytes=zt.encode()
    # 首帧（解密页）是 TWRP 用 en.xml 构建的，早于 LoadLanguage(zh_CN)：
    # 把 en.xml 的内容换成中文，只保留 <display>English</display>，
    # 这样解密页也中文，语言列表里两项不会都显示中文。
    en_as_zh=re.sub(r'<display>.*?</display>', '<display>English</display>', zt, count=1, flags=re.S)
    en_bytes=en_as_zh.encode()

    KEYS=list(set(list(LANG_OVR.keys())+list(LANG_EXTRA.keys())+
        ['sys_ro_hdr','sys_ro_keep','sys_rop1','sys_rop2','sys_rop3','sys_rop4','sys_rop5','sys_rop6',
         'sys_ro_never_show_chk','sys_ro_keep_ro_btn','sel_lang_btn','swipe_allow_mod',
         'reboot_hdr','reboot_system_btn','enable_adb','swipe_reboot','swipe_power_off','rebooting','turning_off']))

    new=[]
    for e in ents:
        n=e['name']
        if n=='system/bin/recovery':
            r=dict(e); r['name']='system/bin/recovery.real'; dd=r['data']
            if OLD in dd: dd=dd.replace(OLD,NEW)
            for old,new_s in [(b'Entered Fastboot mode...', 'Fastbootd 已启动'.encode()),
                              (b'CST6CDT,M3.2.0,M11.1.0', b'CST-8'),
                              (b'CST6;CDT,M3.2.0,M11.1.0', b'CST-8')]:
                if old in dd and len(new_s)<=len(old):
                    dd=dd.replace(old, new_s+b'\x00'*(len(old)-len(new_s)))
            r['data']=dd; new.append(r); continue
        if n=='system/bin/twrp':
            dd=e['data']
            if OLD in dd: dd=dd.replace(OLD,NEW)
            e=dict(e); e['data']=dd
        elif n=='twres/languages/zh_CN.xml': e=dict(e); e['data']=zh_bytes
        elif n=='twres/languages/en.xml':
            if LANG_ZH_FIRST:
                e=dict(e); e['data']=en_bytes   # 首帧中文（见文件头说明）
        elif n.startswith('twres/languages/') and n.endswith('.xml'):
            continue  # PD2314: 语言只保留中文和英文
        elif n=='twres/portrait.xml':
            t=e['data'].decode(errors='replace')
            if 'screenshot_btn' not in t:
                _a = '<listbox style="advanced_listbox">\n\t\t\t\t<placement x="%indent%" y="%row13a_y%"'
                _ins = ('<listbox style="advanced_listbox">\n\t\t\t\t<placement x="%indent%" y="%row13a_y%"')
                _marker = 'y="%row13a_y%" w="%content_width%" h="%listbox_advanced_height%"/>'
                if _marker in t:
                    t = t.replace(_marker, _marker + '\n\t\t\t\t<listitem name="{@screenshot_btn=保存截图}">\n\t\t\t\t\t<action function="screenshot"/>\n\t\t\t\t</listitem>', 1)
            for k in KEYS:
                zv=zh.get(k)
                if zv:
                    t=re.sub(r'\{@%s=[^}]*\}' % k, '{@%s=%s}' % (k, zv.strip()), t)
            e=dict(e); e['data']=t.encode()
        elif n=='init.recovery.mt6895.rc':
            # PD2314 关键修复 1：init 绑定 gadget 时 ${sys.usb.controller} 为空 →
            # 内核落到 dummy_udc.0（假控制器），真实 UDC 永远不枚举（必须靠看门狗事后救）。
            # 在 on init（最早于 on fs）把它定死，让 init 自己绑到 11201000.usb0。
            # 修复 2：post-fs 里补 ffs.mtp 功能实例 + functionfs 挂载（MTP 才可能工作）
            t=e['data'].decode(errors='replace')
            if 'sys.usb.controller' not in t:
                _ins = 'on init\n    setprop sys.usb.controller 11201000.usb0\n'
                if 'on init\n' in t:
                    t = t.replace('on init\n', _ins, 1)
                else:
                    t = _ins + t
            if 'ffs.mtp' not in t:
                _mtp = ('    mkdir /config/usb_gadget/g1/functions/ffs.mtp 0770 shell shell\n'
                        '    mkdir /dev/usb-ffs/mtp 0770 shell shell\n'
                        '    mount functionfs mtp /dev/usb-ffs/mtp\n')
                if 'on post-fs\n' in t:
                    t = t.replace('on post-fs\n', 'on post-fs\n' + _mtp, 1)
                else:
                    t += '\non post-fs\n' + _mtp
            e=dict(e); e['data']=t.encode()
        elif n=='init.recovery.usb.rc':
            # PD2314 MTP（configfs）：本机 init.rc 只处理 adb/sideload/fastboot/none，
            # 老 usb.rc 写的是 android_usb 路径（全无效）。这里补 mtp,adb 的 configfs 分支。
            # 顺序：先解绑 UDC + 拉起 adbd（置 ffs.ready=1），等 MTP 守护进程置 mtp.ready=1，
            # 再由第二个 trigger 一次性 link f1/f2 并绑 UDC —— 顺序错会让整条 USB 失联（v83 教训）。
            t=e['data'].decode(errors='replace')
            if 'PD2314 MTP configfs' not in t:
                t += '''
# ---- PD2314 MTP configfs ----
on property:sys.usb.config=mtp,adb && property:sys.usb.configfs=1
    write /config/usb_gadget/g1/UDC none
    setprop sys.usb.ffs.ready 0
    start adbd

on property:sys.usb.ffs.mtp.ready=1 && property:sys.usb.ffs.ready=1 && property:sys.usb.config=mtp,adb && property:sys.usb.configfs=1
    write /config/usb_gadget/g1/idProduct 0x4EE2
    write /config/usb_gadget/g1/configs/b.1/strings/0x409/configuration "mtp_adb"

# 切回 none 时清理 MTP 残留的 f2（init.rc 只删 f1；单独放末尾避免 ENOENT 影响其他命令）
on property:sys.usb.config=none && property:sys.usb.configfs=1
    rm /config/usb_gadget/g1/configs/b.1/f2
'''
# 注：f1/f2 的链接由 wrapper 的 su 域进程补（init 无法 exec rootfs 标签的脚本，SELinux 拒绝），
# 这里只负责把 UDC 绑起来让 adb 立即可用；MTP 功能由 wrapper 在 3s 内补链接后重绑。
            e=dict(e); e['data']=t.encode()
        elif n=='prop.default':
            # PD2314：recovery 不读 vendor 的 build.prop，导致 ro.hardware.gatekeeper 为空 →
            # gatekeeper HAL 退化成 gatekeeper.default.so（纯软件实现），
            # 验证 FBE 密码时永远 "图案错误"。这里补上，强制用 trustonic TEE 实现。
            t=e['data'].decode(errors='replace')
            if 'ro.hardware.gatekeeper' not in t:
                if not t.endswith('\n'):
                    t += '\n'
                t += 'ro.hardware.gatekeeper=trustonic\n'
            e=dict(e); e['data']=t.encode()
        elif n=='twres/ui.xml':
            t=e['data'].decode(errors='replace')
            for fname in ('font_l','font_m','font_s','fixed','keylabel','keylabel-small','keylabel-longpress'):
                t=re.sub(r'(<font name="%s" filename=")[^"]*(")' % fname, r'\1DroidSansFallback.ttf\2', t)
            t=t.replace('<text>{@cpu_temp=CPU: %tw_cpu_temp% °C}</text>','<text>{@cpu_temp=电池: %tw_cpu_temp% °C}</text>')
            e=dict(e); e['data']=t.encode()
        elif n=='system/etc/twrp.flags':
            t=e['data'].decode(errors='replace')
            t=t.replace('display="USB-OTG"','display="外置存储"').replace('display="USB OTG"','display="外置存储"').replace('display="USB 存储"','display="外置存储"')
            # 隐藏"设备唯一"分区，并把其余分区的显示名统一改为小写分区名
            _HIDE = {'/nvram','/nvdata','/nvdata_image','/persist','/persist_image','/proinfo','/seccfg'}
            _out = []
            for _line in t.split('\n'):
                _st = _line.strip()
                if not _st.startswith('/'):
                    _out.append(_line); continue
                _part = _st.split()[0]
                if _part in _HIDE:
                    continue
                if _part == '/usb_otg':
                    _out.append(_line); continue
                _name = _part.lstrip('/')
                _name = _name[:1].upper() + _name[1:]
                if 'display="' in _line:
                    _line2 = re.sub(r'display="[^"]*"', 'display="%s"' % _name, _line, count=1)
                elif 'flags=' in _line:
                    _line2 = _line.replace('flags=', 'flags=display="%s";' % _name, 1)
                else:
                    _line2 = _line + ' flags=display="%s"' % _name
                _out.append(_line2)
            t = '\n'.join(_out)
            # 让除"设备唯一数据"外的分区都可备份（super / 基带 / data）
            import re as _re
            def _ensure_backup(text, part, label=None):
                label = label or part
                pat = _re.compile(r'^/' + _re.escape(part) + r'\s.*$', _re.M)
                m = pat.search(text)
                if m:
                    line = m.group(0)
                    if 'backup=1' not in line:
                        if 'flags=' in line:
                            line2 = line.replace('flags=', 'flags=backup=1;', 1)
                        else:
                            line2 = line + ' flags=backup=1'
                        text = text.replace(line, line2, 1)
                    return text
                # 不存在则追加条目
                return text + '/%s\temmc\t/dev/block/by-name/%s\t\tflags=display="%s";backup=1\n' % (part, part, label)
            for _p in ('md1img','md1dsp','mcupm','sspm','spmfw','scp','ccu',
                       'connsys_bt','connsys_wifi','gpueb','vcp','apusys','audio_dsp'):
                t = _ensure_backup(t, _p)
            t = _ensure_backup(t, 'data')
            # 设备唯一分区：从备份列表移除（backup=1 去掉），仅保留原始显示名
            for _u, _label in (('nvram','Nvram'), ('nvdata_image','Nvdata'),
                               ('persist_image','Persist'), ('proinfo','Proinfo'),
                               ('seccfg','Seccfg')):
                t = _re.sub(r'(^/' + _re.escape(_u) + r'\s.*)$',
                            lambda m: m.group(1).replace('backup=1;', '').replace(';backup=1', '').replace('backup=1', ''),
                            t, flags=_re.M)
            # Data 显示名改为小写 data
            t = _re.sub(r'(^/data\s+f2fs\s+/dev/block/by-name/userdata\s+)(flags=)',
                        r'\1\2display="Data";', t, flags=_re.M)
            e=dict(e); e['data']=t.encode()
        elif n=='system/etc/recovery.fstab':
            txt=e['data'].decode().replace(',first_stage_mount','')
            txt=re.sub(r'(/dev/block/by-name/userdata\s+/data\s+f2fs\s+)[^ ]+', r'\1noatime,nosuid,nodev,discard', txt)
            # persist 由 wrapper 提前挂在 /mnt/vendor/persist（TEE 必需），
            # fstab 里再挂 /persist 会 EBUSY 并刷红字 → 直接移除该行
            txt=re.sub(r'^/dev/block/by-name/persist\s+/persist\s+.*\n?', '', txt, flags=re.M)
            e=dict(e); e['data']=txt.encode()
        elif n=='twres/splash.xml':
            t=e['data'].decode(errors='replace')
            t=t.replace('<font name="font_l" filename="RobotoCondensed-Regular.ttf" size="52"/>',
                        '<font name="font_l" filename="RobotoCondensed-Regular.ttf" size="52"/>\n\t\t<font name="font_cjk" filename="DroidSansFallback.ttf" size="44"/>')
            t=t.replace('<font resource="font_l"/>','<font resource="font_cjk"/>')
            t=t.replace('<text>Recovery Project %tw_version%</text>','<text>%s</text>' % VER_NAME)
            e=dict(e); e['data']=t.encode()
        new.append(e)

    ino=20000
    for nm,path,mode in [('vendor/bin/vts_app','vtsbin/vts_app',0o100755),
                         ('vendor/lib64/libvts.so','vendorlibs/libvts.so',0o100644),
                         ('vendor/lib64/libvts_vdtf.so','vendorlibs/libvts_vdtf.so',0o100644),
                         ('vendor/firmware/TP-FW--MODID0x0F01-VER0x62.bin','tpfw/TP-FW-PD2314-MODID0x0F01-VER0x62.bin',0o100644),
                         ('vendor/firmware/TP-MP-FW--MODID0x0F01-VER0x62.bin','tpfw/TP-MP-FW-PD2314-MODID0x0F01-VER0x62.bin',0o100644),
                         ('vendor/firmware/vivo_ram_0809_v2.bin','tpfw/vivo_ram_0809_v2.bin',0o100644),
                         ('vendor/firmware/aw8697_haptic.bin','tpfw/aw8697_haptic.bin',0o100644)]:
        new.append(dict(name=nm,mode=mode,uid=0,gid=0,nlink=1,mtime=0,dmaj=0,dmin=0,rmaj=0,rmin=0,ino=ino,data=open(path,'rb').read())); ino+=1
    # wrapper 放最后（需在 recovery.real 之后解析，但文件名独立，顺序无关）
    new.append(dict(name='system/bin/recovery',mode=0o100755,uid=0,gid=0,nlink=1,mtime=0,dmaj=0,dmin=0,rmaj=0,rmin=0,ino=ino,data=WRAPPER.encode())); ino+=1

    # MTP configfs 绑定脚本：由 init 的 mtp trigger exec 调用。
    # 用脚本而不用多个 init builtin，是因为 rm 不存在的链接会让 init action 中止（v83 教训）。
    _mtpbind = ('#!/system/bin/sh\n'
                'B=/config/usb_gadget/g1\n'
                'rm -f $B/configs/b.1/f1 $B/configs/b.1/f2 2>/dev/null\n'
                'ln -s $B/functions/ffs.adb $B/configs/b.1/f1 2>/dev/null\n'
                'ln -s $B/functions/ffs.mtp $B/configs/b.1/f2 2>/dev/null\n')
    new.append(dict(name='system/bin/pd2314-mtp-bind',mode=0o100755,uid=0,gid=0,nlink=1,mtime=0,dmaj=0,dmin=0,rmaj=0,rmin=0,ino=ino,data=_mtpbind.encode())); ino+=1

    # 格式化前钩子：CI 的 fix_format_data.py 注入的那份只杀 mcDriverDaemon，
    # 但 Format Data 失败的真因是 wrapper 的 /sdcard bind 守护在 TWRP 卸 /sdcard 与卸 /data
    # 之间的空窗里又把 /data/media/0 bind 回去 → /data 永远 busy。
    # 这里在本地覆盖成加强版：先停守护、卸 /sdcard 与 /mnt/meta，再释放 Trustonic。
    _HOOK = r'''#!/system/bin/sh
set -u

# 1) 停掉 /sdcard bind 守护，并卸掉所有占用 /data 的绑定挂载
touch /tmp/pd2314.no_sdcard
umount /sdcard 2>/dev/null
umount /mnt/meta 2>/dev/null
i=0
while mount | grep -q ' /sdcard ' && [ "$i" -lt 20 ]; do
    i=$((i+1)); sleep 0.1
done
# 45s 后恢复守护（格式化后 data 多为未解密状态，重新 bind 会自然失败，无副作用）
( sleep 45; rm -f /tmp/pd2314.no_sdcard ) >/dev/null 2>&1 &

# 2) 释放 Trustonic：mcDriverDaemon 持有 /dev/mobicore，会拖住后续 wipe
daemon=/vendor/bin/mcDriverDaemon
is_mobicore() {
    [ "$(readlink "/proc/$1/exe" 2>/dev/null)" = "$daemon" ]
}
for pid in $(pidof mcDriverDaemon 2>/dev/null); do
    if is_mobicore "$pid"; then
        kill -TERM "$pid" 2>/dev/null || {
            if is_mobicore "$pid"; then exit 1; fi
        }
    fi
done
attempt=0
while [ "$attempt" -lt 30 ]; do
    active=0
    for pid in $(pidof mcDriverDaemon 2>/dev/null); do
        if is_mobicore "$pid"; then active=1; break; fi
    done
    [ "$active" -eq 0 ] && exit 0
    attempt=$((attempt+1)); sleep 0.1
done
exit 1
'''
    _hit = False
    for e in new:
        if e['name'] == 'system/bin/pd2314-pre-format-data.sh':
            e['data'] = _HOOK.encode(); e['mode'] = 0o100755; _hit = True
    if not _hit:
        new.append(dict(name='system/bin/pd2314-pre-format-data.sh',mode=0o100755,uid=0,gid=0,nlink=1,mtime=0,dmaj=0,dmin=0,rmaj=0,rmin=0,ino=ino,data=_HOOK.encode())); ino+=1

    new_raw=newc(new)
    assert b'pre-twrp.log' in new_raw and b'vts_app' in new_raw
    # 原厂 boot 骨架（96MB，提供 kernel + AVB vbmeta）。查找顺序：环境变量 → 项目内 originals/。
    # 都不存在时退化成用输入镜像作基座（产物会明显偏小，不能发布，仅用于排障）。
    _cands = [os.environ.get('PD2314_BOOT_BASE', ''),
              'originals/boot_a-original.img']
    _cands = [p for p in _cands if p]
    _bp = next((p for p in _cands if os.path.exists(p)), None)
    base = open(_bp, 'rb').read() if _bp else d
    if _bp is None:
        print('::warning:: 找不到原厂 boot 骨架（originals/boot_a-original.img 或 PD2314_BOOT_BASE），'
              '退化用输入镜像作基座（产物会明显偏小，勿发布）')
    bks,_=struct.unpack('<II', base[8:16])
    ft=base[-64:]; _,voff,vsize=struct.unpack('>QQQ', ft[12:36]); vbmeta=base[voff:voff+vsize]
    try:
        z=gzip.compress(new_raw,6,mtime=0)   # mtime=0 → 同样输入必得同样镜像（便于校验/分发）
    except TypeError:
        z=gzip.compress(new_raw,6)
    out=bytearray(base); rdst=((0x1000+bks+4095)//4096)*4096
    out[rdst:]=b'\x00'*(len(out)-rdst); out[rdst:rdst+len(z)]=z
    vm=((rdst+len(z)+4095)//4096)*4096; out[vm:vm+vsize]=vbmeta
    out[len(out)-64:]=b'AVBf'+struct.pack('>II',1,0)+struct.pack('>QQQ',vm,vm,vsize)+b'\x00'*28
    struct.pack_into('<I', out, 0x0c, len(z))
    out[0x2c:0x2c+1536]=b'\x00'*1536
    open(dst,'wb').write(out)
    print("%s -> %s (%.1f MB ramdisk, sha256=%s)" % (src, dst, len(new_raw)/1048576, hashlib.sha256(out).hexdigest()))

if __name__=='__main__':
    if len(sys.argv) != 3:
        print('usage: python build_ramdisk.py <ci-twrp-xxx.img> <boot-twrp.img>\n'
              '  PD2314_BOOT_BASE=<path>  原厂 boot_a.img（无 originals/boot_a-original.img 时使用）\n'
              '  PD2314_LANG_ZH_FIRST=1   解密页也用中文（默认 0）')
        raise SystemExit(2)
    build(sys.argv[1], sys.argv[2])
