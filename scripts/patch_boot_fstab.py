#!/usr/bin/env python3
"""
Lossless non-root newc CPIO patcher for SM-G525N boot.img ramdisk fstab.s5e3830.

Fixes a critical Track A GSI boot blocker:
  - In LineageOS 21 GSI, /product is a symlink to /system/product.
  - Stock boot.img ramdisk fstab.s5e3830 mounts logical partition 'product' over /product,
    which shadows LineageOS /system/product (hiding WebView, LatinIME, Overlays, KeyMapper,
    Aurora Store, Obtainium) or panics first_stage_mount if product is empty.
  - Comments out the 'product /product' line in boot ramdisk fstab.s5e3830 while preserving
    100% of every other CPIO entry's original root uid, gid, mode, and payload.
"""

from __future__ import annotations

import argparse
import gzip
from pathlib import Path

from patch_recovery_otacerts import build_newc_cpio, parse_newc_cpio


def strip_avb_flags(fs_mgr_flags: str) -> str:
    kept = []
    for tok in fs_mgr_flags.split(","):
        if tok == "avb" or tok.startswith("avb=") or tok.startswith("avb_keys="):
            continue
        kept.append(tok)
    return ",".join(kept)


def patch_fstab_text(text: str, strip_avb: bool = False) -> str:
    out_lines = []
    patched_product = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("product") and "/product" in stripped and "first_stage_mount" in stripped:
            out_lines.append("# Disabled for Track A LineageOS 21 GSI (/product -> /system/product symlink):")
            out_lines.append("# " + line)
            patched_product = True
        elif strip_avb and stripped and not stripped.startswith("#") and "avb" in stripped:
            parts = line.split()
            if len(parts) >= 5:
                parts[4] = strip_avb_flags(parts[4])
                out_lines.append("\t".join(parts))
            else:
                out_lines.append(line)
        else:
            out_lines.append(line)
    if not patched_product:
        raise RuntimeError("Did not find 'product /product ... first_stage_mount' entry in fstab.s5e3830")
    return "\n".join(out_lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Patch boot.img ramdisk fstab.s5e3830 losslessly for GSI /product symlink")
    parser.add_argument("--ramdisk-in", type=Path, required=True)
    parser.add_argument("--ramdisk-out", type=Path, required=True)
    parser.add_argument("--strip-avb", action="store_true", help="Also strip avb/avb=vbmeta/avb_keys flags from fstab")
    args = parser.parse_args()

    raw_cpio = gzip.decompress(args.ramdisk_in.read_bytes())
    entries = parse_newc_cpio(raw_cpio)

    target = b"fstab.s5e3830"
    replaced = False
    new_entries = []
    for hdr, name, body in entries:
        if name == target:
            new_body = patch_fstab_text(body.decode("utf-8"), strip_avb=args.strip_avb).encode("utf-8")
            new_entries.append((hdr, name, new_body))
            replaced = True
            print(f"[OK] Patched {name.decode()} ({len(body)}B -> {len(new_body)}B, strip_avb={args.strip_avb})")
        else:
            new_entries.append((hdr, name, body))

    if not replaced:
        raise RuntimeError("fstab.s5e3830 not found in boot ramdisk CPIO")

    rebuilt = build_newc_cpio(new_entries)
    args.ramdisk_out.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(args.ramdisk_out, "wb", compresslevel=6) as gz:
        gz.write(rebuilt)
    print(f"[OK] Wrote patched boot ramdisk: {args.ramdisk_out} ({args.ramdisk_out.stat().st_size} bytes, {len(new_entries)} CPIO entries preserved)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
