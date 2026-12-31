# ==============================================================================
# lightweight.mk — Mode B-2 Full Source Build & Future Track B Product Makefile
# Target: Samsung Galaxy XCover 5 (SM-G525N, Exynos 850 / s5e3830, 4GB RAM)
# OS: Ultra-Lightweight LineageOS 21 (Android 14) + microG (Zero-Lag Profile)
# ==============================================================================

# 1. Eliminate Cortex-A55 runtime JIT overhead via full DEXPREOPT + speed-profile
WITH_DEXPREOPT := true
WITH_DEXPREOPT_BOOT_IMG_AND_SYSTEM_SERVER_ONLY := false
DONT_DEXPREOPT_PREBUILTS := false
PRODUCT_DEX_PREOPT_DEFAULT_COMPILER_FILTER := speed-profile
PRODUCT_SYSTEM_SERVER_COMPILER_FILTER := speed-profile
USE_DEX2OAT_DEBUG := false

# Force SystemUI & Launcher (Trebuchet) AOT compilation for instant cold start & 0-lag Recents
PRODUCT_DEXPREOPT_SPEED_APPS += \
    SystemUI \
    TrebuchetQuickStep \
    Settings \
    GmsCore

# 2. Integrate microG (restricted Signature Spoofing) + Aurora Store + Key Mapper + Obtainium + SM-G525N Overlays
PRODUCT_PACKAGES += \
    GmsCore \
    FakeStore \
    AuroraStore \
    KeyMapper \
    Obtainium \
    treble-overlay-samsung-xcover5

# 3. Copy microG permission whitelists, minimal Doze sysconfig, keylayout, OTA helper, and Zero-Lag boot rc
PRODUCT_COPY_FILES += \
    vendor/xcover5-zerolag/microg/privapp-permissions-microg.xml:$(TARGET_COPY_OUT_SYSTEM)/etc/permissions/privapp-permissions-microg.xml \
    vendor/xcover5-zerolag/microg/default-permissions-microg.xml:$(TARGET_COPY_OUT_SYSTEM)/etc/default-permissions/default-permissions-microg.xml \
    vendor/xcover5-zerolag/microg/sysconfig-microg.xml:$(TARGET_COPY_OUT_SYSTEM)/etc/sysconfig/sysconfig-microg.xml \
    vendor/xcover5-zerolag/overlays/keylayout/gpio_keys.kl:$(TARGET_COPY_OUT_SYSTEM)/usr/keylayout/gpio_keys.kl \
    vendor/xcover5-zerolag/overlays/init.xcover5.zerolag.rc:$(TARGET_COPY_OUT_SYSTEM)/etc/init/init.xcover5.zerolag.rc \
    vendor/xcover5-zerolag/overlays/xcover5_firstboot_tune.sh:$(TARGET_COPY_OUT_SYSTEM)/bin/xcover5_firstboot_tune.sh \
    vendor/xcover5-zerolag/overlays/ota/xcover5-ota.sh:$(TARGET_COPY_OUT_SYSTEM)/bin/xcover5-ota \
    vendor/xcover5-zerolag/overlays/ota/obtainium_xcover5_apps.json:$(TARGET_COPY_OUT_SYSTEM)/etc/obtainium_xcover5_apps.json

# 4. Zero-Lag & 4GB RAM PSI LMKD / Blur-Off System Properties
PRODUCT_SYSTEM_PROPERTIES += \
    ro.surface_flinger.supports_background_blur=0 \
    persist.sys.sf.disable_blurs=1 \
    debug.renderengine.graphite=false \
    persist.sys.ui.hw=1 \
    ro.lmk.use_psi=true \
    ro.lmk.use_minfree_levels=false \
    ro.lmk.psi_partial_stall_ms=70 \
    ro.lmk.psi_complete_stall_ms=700 \
    ro.lmk.thrashing_limit=100 \
    ro.lmk.thrashing_limit_decay=10 \
    ro.lmk.swap_free_low_percentage=10 \
    ro.lmk.kill_heaviest_task=true \
    ro.lmk.kill_timeout_ms=100 \
    ro.lmk.debug=false \
    ro.sys.fw.bg_apps_limit=24 \
    persist.device_config.activity_manager.max_cached_processes=24 \
    persist.traced.enable=0 \
    ro.statsd.enable=false \
    debug.atrace.tags.enableflags=0 \
    profiler.force_disable_err_rpt=1 \
    profiler.force_disable_ulog=1 \
    ro.sf.lcd_density=340

# 5. Disable LineageOS/AOSP telemetry, stats, and Wi-Fi sub-phone unused services
TARGET_DISABLE_EPPE := true
LINEAGE_BUILDTYPE := UNOFFICIAL
PRODUCT_ARTIFACT_PATH_REQUIREMENT_ALLOWED_LIST += \
    system/priv-app/GmsCore/GmsCore.apk \
    system/priv-app/FakeStore/FakeStore.apk \
    system/product/app/AuroraStore/AuroraStore.apk \
    system/product/app/KeyMapper/KeyMapper.apk \
    system/product/app/Obtainium/Obtainium.apk \
    system/product/overlay/treble-overlay-samsung-xcover5.apk
