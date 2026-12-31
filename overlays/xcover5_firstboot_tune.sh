#!/system/bin/sh
# One-time first-boot Zero-Lag defaults for SM-G525N (Exynos 850 / Mali-G52 MP1 / 4GB RAM)
# Runs once after sys.boot_completed=1; respects user overrides afterwards.

FLAG="/data/system/xcover5_zerolag_v1.done"
[ -f "$FLAG" ] && exit 0

# Wait briefly for settings provider to come online on first boot
i=0
while [ $i -lt 30 ]; do
  if settings get global device_provisioned >/dev/null 2>&1; then
    break
  fi
  sleep 1
  i=$((i + 1))
done

# 1. 0.5x window / transition / animator duration scales
settings put global window_animation_scale 0.5
settings put global transition_animation_scale 0.5
settings put global animator_duration_scale 0.5

# 2. Disable window-level blurs (reinforces persist.sys.sf.disable_blurs=1)
settings put global disable_window_blurs 1

# 3. Ensure 4GB RAM max_cached_processes ceiling via device_config
device_config put activity_manager max_cached_processes 24 >/dev/null 2>&1 || true

# 4. Resize zRAM to ~2.25 GiB (2415919104 bytes) with lz4 if vendor initialized smaller
if [ -b /dev/block/zram0 ]; then
  CUR_SIZE=$(cat /sys/block/zram0/disksize 2>/dev/null || echo 0)
  if [ "$CUR_SIZE" -lt 2147483648 ] 2>/dev/null; then
    swapoff /dev/block/zram0 2>/dev/null || true
    echo 1 > /sys/block/zram0/reset 2>/dev/null || true
    echo lz4 > /sys/block/zram0/comp_algorithm 2>/dev/null || true
    echo 2415919104 > /sys/block/zram0/disksize 2>/dev/null || true
    mkswap /dev/block/zram0 2>/dev/null || true
    swapon /dev/block/zram0 -p 32758 2>/dev/null || true
  fi
fi

touch "$FLAG" 2>/dev/null || true
exit 0
