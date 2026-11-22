DEVICE_PATH := device/vivo/PD2314

PRODUCT_SHIPPING_API_LEVEL := 31
PRODUCT_TARGET_VNDK_VERSION := 31

# Dynamic partitions
PRODUCT_USE_DYNAMIC_PARTITIONS := true

# Virtual A/B (keeps lptools / super handling happy)
ENABLE_VIRTUAL_AB := true

# Extra props
TARGET_SYSTEM_PROP += $(DEVICE_PATH)/system.prop
