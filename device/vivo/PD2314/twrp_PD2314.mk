# Inherit base
$(call inherit-product, $(SRC_TARGET_DIR)/product/base.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/core_64_bit.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/emulated_storage.mk)

# TWRP common
$(call inherit-product, vendor/twrp/config/common.mk)

# Device
$(call inherit-product, device/vivo/PD2314/device.mk)

PRODUCT_DEVICE := PD2314
PRODUCT_NAME := twrp_PD2314
PRODUCT_BRAND := vivo
PRODUCT_MODEL := PD2314
PRODUCT_MANUFACTURER := vivo

PRODUCT_PROPERTY_OVERRIDES += \
    ro.twrp.target.devices=PD2314,V2314A

# ---------------------------------------------------------------------------
# A recovery-only product installs its binaries into system/ and root/, which
# AOSP's mainline/generic products declare as their artifact path requirement.
# Whitelist exactly those two prefixes (every entry must actually match a file,
# otherwise the build complains about redundant allowed-list entries).
PRODUCT_ARTIFACT_PATH_REQUIREMENT_ALLOWED_LIST += \
    system/% \
    root/%
