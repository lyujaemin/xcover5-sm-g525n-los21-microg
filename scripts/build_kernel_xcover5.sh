#!/usr/bin/env bash
# Reproducible Linux 5.10.246 kernel build script for Samsung SM-G525N (Exynos 850 / s5e3830)
# Usage:
#   ./build_kernel_xcover5.sh [baseline|lightweight]
set -euo pipefail

MODE="${1:-lightweight}"
WORKSPACE="/home/antigravity/xcover5-os-workspace"
KSRC_STOCK="/home/antigravity/.external-build/phase1/kernel-src"
TC_BIN="/home/antigravity/.external-build/toolchain/clang-r450784e/bin"
PHASE2_DIR="/home/antigravity/.external-build/phase2"
STOCK_BOOT="/home/antigravity/.external-build/phase1/ap-extracted/boot.img"

export PATH="${TC_BIN}:${PATH}"
export ARCH=arm64
export LLVM=1
export LLVM_IAS=1
export PLATFORM_VERSION=14
export ANDROID_MAJOR_VERSION=u
export TARGET_SOC=s5e3830
export DTC_FLAGS="-@"

if [ "$MODE" = "baseline" ]; then
  KSRC="$KSRC_STOCK"
  OUT="$PHASE2_DIR/out-baseline"
  mkdir -p "$OUT"
  if [ ! -f "$OUT/.config" ]; then
    make -C "$KSRC" O="$OUT" exynos850-xcover5kx_defconfig
  fi
  make -C "$KSRC" O="$OUT" -j"$(nproc)" Image.gz dtbs
  python3 "$WORKSPACE/scripts/repack_bootimg.py" \
    --stock "$STOCK_BOOT" \
    --kernel "$OUT/arch/arm64/boot/Image.gz" \
    --max-mib 44 \
    --out "$PHASE2_DIR/artifacts/boot_baseline.img"
elif [ "$MODE" = "lightweight" ]; then
  KSRC="$PHASE2_DIR/kernel-src-lw"
  OUT="$PHASE2_DIR/out-lightweight"
  if [ ! -d "$KSRC" ]; then
    cp -al "$KSRC_STOCK" "$KSRC"
    for f in drivers/block/zram/zram_drv.c drivers/cpufreq/exynos-acme.c drivers/usb/notify/usb_notify.c; do
      cp --remove-destination "$KSRC_STOCK/$f" "$KSRC/$f"
      chmod u+w "$KSRC/$f"
    done
    for p in "$WORKSPACE"/patches/kernel/*.patch; do
      [ -f "$p" ] && patch -p1 -d "$KSRC" < "$p"
    done
  fi
  mkdir -p "$OUT"
  if [ ! -f "$OUT/.config" ]; then
    make -C "$KSRC" O="$OUT" exynos850-xcover5kx_defconfig
    KCONFIG_CONFIG="$OUT/.config" "$KSRC/scripts/kconfig/merge_config.sh" \
      -m -O "$OUT" "$OUT/.config" "$WORKSPACE/kernel-config/xcover5_lightweight.fragment"
    make -C "$KSRC" O="$OUT" olddefconfig
  fi
  make -C "$KSRC" O="$OUT" -j"$(nproc)" Image.gz
  python3 "$WORKSPACE/scripts/repack_bootimg.py" \
    --stock "$STOCK_BOOT" \
    --kernel "$OUT/arch/arm64/boot/Image.gz" \
    --max-mib 44 \
    --out "$PHASE2_DIR/artifacts/boot_lightweight.img"
else
  echo "Usage: $0 [baseline|lightweight]" >&2
  exit 1
fi
