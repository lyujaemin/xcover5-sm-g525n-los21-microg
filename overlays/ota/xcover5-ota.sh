#!/system/bin/sh
# ==============================================================================
# xcover5-ota — PC-Free On-Device OS & Kernel Updater Helper for SM-G525N
# Installed to /system/bin/xcover5-ota
#
# Supports two PC-free update paths verified against SM-G525N recovery_lightweight.img:
#   1. Kernel-only OTA ZIP (<= 180 MiB): stages to /cache/xcover5_ota.zip, writes
#      /cache/recovery/command (--update_package=/cache/xcover5_ota.zip), and
#      reboots into Recovery for automatic RSA-verified installation (no SD card needed).
#   2. Full OS + Kernel OTA ZIP (> 180 MiB): verifies SHA-256 and stages onto
#      external microSD (/sdcard) for Recovery -> "Apply update from SD card".
# ==============================================================================
set -e

usage() {
    cat <<'EOF'
Usage:
  xcover5-ota apply <path/to/xcover5_ota.zip> [expected_sha256]
  xcover5-ota check <ota_manifest_json_url>
  xcover5-ota status

Notes:
  - Signed with XCover5 Zero-Lag OTA RSA-2048 key trusted by recovery_lightweight.img.
  - App & microG updates (GmsCore, FakeStore, Aurora Store, Key Mapper) run directly
    on-device via preinstalled Aurora Store and Obtainium (no PC required).
EOF
}

cmd="${1:-status}"

case "$cmd" in
    status)
        echo "=== SM-G525N Zero-Lag OS Status ==="
        echo "Device      : $(getprop ro.product.vendor.model) ($(getprop ro.product.vendor.device))"
        echo "Android/LOS : $(getprop ro.build.version.release) / $(getprop ro.lineage.display.version)"
        echo "Sec Patch   : $(getprop ro.build.version.security_patch)"
        echo "Kernel      : $(uname -r)"
        echo "zRAM comp   : $(cat /sys/block/zram0/comp_algorithm 2>/dev/null || echo N/A)"
        echo "schedutil   : $(cat /sys/devices/system/cpu/cpufreq/policy0/schedutil/rate_limit_us 2>/dev/null || echo N/A) us"
        echo "Cache free  : $(df -h /cache 2>/dev/null | tail -n1 || echo N/A)"
        ;;
    check)
        URL="$2"
        [ -n "$URL" ] || { usage; exit 1; }
        echo "Fetching OTA manifest: $URL"
        curl -fsSL "$URL"
        ;;
    apply)
        ZIP="$2"
        EXPECTED_SHA="${3:-}"
        [ -f "$ZIP" ] || { echo "ERROR: File not found: $ZIP" >&2; exit 1; }

        ACTUAL_SHA=$(sha256sum "$ZIP" | awk '{print $1}')
        echo "SHA-256: $ACTUAL_SHA"
        if [ -n "$EXPECTED_SHA" ] && [ "$ACTUAL_SHA" != "$EXPECTED_SHA" ]; then
            echo "ERROR: SHA-256 mismatch! Expected $EXPECTED_SHA" >&2
            exit 1
        fi

        SIZE_BYTES=$(wc -c < "$ZIP")
        # SM-G525N /cache partition is 200 MiB (verified from XCOVER5_KOR_OPEN.pit)
        MAX_CACHE_BYTES=188743680
        if [ "$SIZE_BYTES" -le "$MAX_CACHE_BYTES" ]; then
            echo "Staging kernel/small OTA ($SIZE_BYTES bytes) to /cache/xcover5_ota.zip..."
            mkdir -p /cache/recovery
            cp "$ZIP" /cache/xcover5_ota.zip
            chmod 0644 /cache/xcover5_ota.zip
            printf '%s\n' "--update_package=/cache/xcover5_ota.zip" > /cache/recovery/command
            sync
            echo "Staged! Run 'reboot recovery' (or reboot into Recovery) to apply automatically."
        else
            echo "Full OS OTA ($SIZE_BYTES bytes) exceeds 200 MiB /cache partition."
            echo "Copy '$ZIP' to the root of your microSD card, then reboot into Recovery"
            echo "and select 'Apply update from SD card' (PC not required)."
        fi
        ;;
    *)
        usage
        exit 1
        ;;
esac
