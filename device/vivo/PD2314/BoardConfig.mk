#
# TWRP device tree - vivo iQOO Z8 (V2314A / PD2314), MT6895 (Dimensity 8200)
# Android 13 / Funtouch 13.5 / virtual A-B, dynamic partitions
#

DEVICE_PATH := device/vivo/PD2314

# ---------------------------------------------------------------- Architecture
# 64-bit only: the device is arm64 and a dual-arch build needs far more RAM/disk
# than a GitHub runner reliably has (it got OOM-killed at ~38 min once already).
TARGET_ARCH := arm64
TARGET_ARCH_VARIANT := armv8-2a
TARGET_CPU_ABI := arm64-v8a
TARGET_CPU_VARIANT := cortex-a55
TARGET_CPU_ABI2 :=

TARGET_USES_64_BIT_BINDER := true
TARGET_SUPPORTS_64_BIT_APPS := true
TARGET_SUPPORTS_32_BIT_APPS := false
TARGET_IS_64_BIT := true
TARGET_BOARD_SUFFIX := _64

ENABLE_CPUSETS := true
ENABLE_SCHEDBOOST := true

# -------------------------------------------------------------------- Platform
TARGET_BOARD_PLATFORM := mt6895
TARGET_BOOTLOADER_BOARD_NAME := mt6895
TARGET_NO_BOOTLOADER := true
TARGET_USES_UEFI := true

TARGET_OTA_ASSERT_DEVICE := PD2314,V2314A

# A/B + dynamic partitions: TWRP needs this to resolve _a slot and logical partitions
AB_OTA_UPDATER := true
AB_OTA_PARTITIONS := boot dtbo init_boot odm_dlkm product system vbmeta vbmeta_system vendor vendor_dlkm vendor_boot

# Minimal-manifest build hacks
ALLOW_MISSING_DEPENDENCIES := true
BUILD_BROKEN_DUP_RULES := true
BUILD_BROKEN_ELF_PREBUILT_PRODUCT_COPY_FILES := true
BUILD_BROKEN_MISSING_REQUIRED_MODULES := true

PLATFORM_SECURITY_PATCH := 2099-12-31
VENDOR_SECURITY_PATCH := $(PLATFORM_SECURITY_PATCH)
BOOT_SECURITY_PATCH := $(PLATFORM_SECURITY_PATCH)
PLATFORM_VERSION := 99.87.36
PLATFORM_VERSION_LAST_STABLE := $(PLATFORM_VERSION)

# ------------------------------------------------------- Kernel (stock, prebuilt)
# Pulled straight out of the stock boot_a image (gzip'd arm64 Image).
TARGET_KERNEL_ARCH := arm64
TARGET_KERNEL_HEADER_ARCH := arm64
TARGET_PREBUILT_KERNEL := $(DEVICE_PATH)/prebuilt/Image.gz
BOARD_KERNEL_IMAGE_NAME := Image.gz
BOARD_KERNEL_PAGESIZE := 4096
BOARD_KERNEL_BASE := 0x40078000
BOARD_KERNEL_OFFSET := 0x00008000
BOARD_RAMDISK_OFFSET := 0x11b88000
BOARD_KERNEL_TAGS_OFFSET := 0x07808000
BOARD_BOOT_HEADER_VERSION := 4
BOARD_MKBOOTIMG_ARGS += --header_version $(BOARD_BOOT_HEADER_VERSION)
BOARD_KERNEL_CMDLINE := bootopt=64S3,32N2,64N2 cgroup.memory=nokmem

# -------------------------------------------------------------- Recovery as boot
# No recovery partition on this device: TWRP lives in boot_a, vendor_boot stays
# stock so vivo's vendor ramdisk (kernel modules, firmware, panel data) survives.
TARGET_NO_RECOVERY := true
TARGET_NO_KERNEL := false
BOARD_USES_RECOVERY_AS_BOOT := true
BOARD_MOVE_RECOVERY_RESOURCES_TO_VENDOR_BOOT := false
BOARD_INCLUDE_RECOVERY_RAMDISK_IN_VENDOR_BOOT := false

BOARD_BOOTIMAGE_PARTITION_SIZE := 100663296
BOARD_RECOVERYIMAGE_PARTITION_SIZE := 100663296
BOARD_FLASH_BLOCK_SIZE := 131072
TARGET_RECOVERY_PIXEL_FORMAT := RGBX_8888
BOARD_HAS_LARGE_FILESYSTEM := true
BOARD_HAS_NO_SELECT_BUTTON := true
BOARD_SUPPRESS_SECURE_ERASE := true
TARGET_USES_MKE2FS := true
TARGET_USERIMAGES_USE_EXT4 := true
TARGET_USERIMAGES_USE_F2FS := true
BOARD_ROOT_EXTRA_FOLDERS := cust

# ------------------------------------------------------------------ Dynamic A/B
BOARD_SUPER_PARTITION_SIZE := 10200547328
BOARD_SUPER_PARTITION_GROUPS := main
BOARD_MAIN_SIZE := 10196353024
# AOSP only accepts the standard names here; vivo's cust/vgc live in super too but
# are handled by TWRP's own lptools mapping, not by the build system.
BOARD_MAIN_PARTITION_LIST := system vendor product odm_dlkm vendor_dlkm
BOARD_VENDOR_BOOTIMAGE_PARTITION_SIZE := 134217728
BOARD_DTBOIMG_PARTITION_SIZE := 8388608
BOARD_SYSTEMIMAGE_FILE_SYSTEM_TYPE := erofs
BOARD_VENDORIMAGE_FILE_SYSTEM_TYPE := erofs
BOARD_PRODUCTIMAGE_FILE_SYSTEM_TYPE := erofs
BOARD_USERDATAIMAGE_FILE_SYSTEM_TYPE := f2fs

TARGET_COPY_OUT_SYSTEM := system
TARGET_COPY_OUT_VENDOR := vendor
TARGET_COPY_OUT_PRODUCT := product
BOARD_VNDK_VERSION := current

# ------------------------------------------------------------------------- AVB
# LK on this unit is patched (免解锁), so images do not need valid AVB signatures.
BOARD_AVB_ENABLE := false

# ----------------------------------------------------------------------- Screen
TARGET_SCREEN_HEIGHT := 2388
TARGET_SCREEN_WIDTH := 1080
TARGET_SCREEN_DENSITY := 480
TW_THEME := portrait_hdpi
TW_FRAMERATE := 120
TW_MAX_BRIGHTNESS := 2047
TW_DEFAULT_BRIGHTNESS := 1024
TW_NO_SCREEN_BLANK := true
TW_SCREEN_BLANK_ON_BOOT := true

# ------------------------------------------------------------------------ TWRP
TW_DEVICE_VERSION := PD2314-iQOOZ8-v116
TW_EXTRA_LANGUAGES := true
TW_DEFAULT_LANGUAGE := zh_CN
TW_HAS_MTP := true
# 接口顺序必须是 MI_00=MTP / MI_01=ADB（Windows 的 wpdmtp/gusb INF 写死）
TW_INCLUDE_FASTBOOTD := true
TW_INCLUDE_REPACKTOOLS := true
TW_INCLUDE_RESETPROP := true
TW_INCLUDE_LIBRESETPROP := true
TW_INCLUDE_LPDUMP := true
TW_INCLUDE_LPFLASH := true
TW_EXCLUDE_APEX := true
TW_EXCLUDE_TWRPAPP := true
TW_HAS_NO_RECOVERY_PARTITION := true
TW_CUSTOM_CPU_TEMP_PATH := "/sys/class/thermal/thermal_zone0/temp"
RECOVERY_SDCARD_ON_DATA := true

# Phase 2: enable FBE + metadata decryption (AOSP12 vold already speaks AIDL KeyMint)
TW_INCLUDE_CRYPTO := true
TW_INCLUDE_CRYPTO_FBE := true
TW_INCLUDE_FBE_METADATA_DECRYPT := true
BOARD_USES_METADATA_PARTITION := true

# Debug
TARGET_USES_LOGD := true
TWRP_INCLUDE_LOGCAT := true
