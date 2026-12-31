#!/usr/bin/env python3
"""
Create AVB 2.0 verification-disabled vbmeta.img / vbmeta_system.img (flags=3)
compatible with Samsung SM-G525N Download Mode (S-Boot) anti-rollback checks.

When --stock is provided (RECOMMENDED for Samsung devices), patches the stock
vbmeta image IN-PLACE:
  - Flips ONLY the 4-byte AVB flags field at offset 120 (big-endian) to flags=3
    (AVB_VBMETA_IMAGE_FLAGS_HASHTREE_DISABLED | VERIFICATION_DISABLED).
  - Preserves the stock 784-byte Samsung SignerVer03 footer (including the
    SRPUG21A020 / RP SWREV 0x14 revision marker) so S-Boot does NOT reject it
    with "SW REV. CHECK FAIL(VBMETA) DEVICE: 0x14, BINARY: 0x0".
"""

from __future__ import annotations

import argparse
import struct
from pathlib import Path


def patch_stock_vbmeta(stock_bytes: bytes, flags: int = 3) -> bytes:
    if len(stock_bytes) < 256 or stock_bytes[:4] != b"AVB0":
        raise ValueError("Stock vbmeta does not start with AVB0 magic")
    buf = bytearray(stock_bytes)
    old_flags = struct.unpack_from(">I", buf, 120)[0]
    struct.pack_into(">I", buf, 120, flags)
    sv_idx = buf.find(b"SignerVer")
    print(
        f"  Patched stock vbmeta: size={len(buf)}B, flags {old_flags} -> {flags}, "
        f"SignerVer preserved at offset {sv_idx}"
    )
    return bytes(buf)


def build_disabled_vbmeta(flags: int = 3, rollback_index: int = 0) -> bytes:
    hdr = bytearray(256)
    hdr[0:4] = b"AVB0"
    struct.pack_into(">II", hdr, 4, 1, 0)
    struct.pack_into(">QQ", hdr, 12, 0, 0)
    struct.pack_into(">I", hdr, 28, 0)
    struct.pack_into(">Q", hdr, 112, rollback_index)
    struct.pack_into(">I", hdr, 120, flags)
    struct.pack_into(">I", hdr, 124, 0)
    hdr[128:176] = b"avbtool 1.2.0 (xcover5-zerolag)".ljust(48, b"\x00")[:48]
    return bytes(hdr).ljust(4096, b"\x00")


def main() -> int:
    parser = argparse.ArgumentParser(description="Create Samsung-compatible disabled vbmeta.img (flags=3)")
    parser.add_argument("--stock", type=Path, help="Stock vbmeta.img / vbmeta_system.img to patch in-place")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--flags", type=int, default=3)
    args = parser.parse_args()

    if args.stock:
        blob = patch_stock_vbmeta(args.stock.read_bytes(), flags=args.flags)
    else:
        blob = build_disabled_vbmeta(flags=args.flags)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(blob)
    print(f"[OK] Wrote {args.out} ({len(blob)} bytes, flags={args.flags})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
