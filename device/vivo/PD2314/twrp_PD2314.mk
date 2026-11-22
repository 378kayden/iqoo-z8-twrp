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
# ARTIFACT_PATH_REQUIREMENT_ALLOWED_LIST is not enough here (unused entries are
# also fatal), so the whole check is disabled for this product.
# NOTE: must be empty, not "false" - the build only tests for non-emptiness.
PRODUCT_ENFORCE_ARTIFACT_PATH_REQUIREMENTS :=
