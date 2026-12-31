#!/usr/bin/env python3
"""
Exact Android Boot Image Header v2 unpacker and repacker for Samsung SM-G525N.

Preserves all verified stock header parameters (kernel/ramdisk/tags/dtb load addresses,
page_size=2048, board='SRPUG21A020', os_version, cmdline, recovery_dtbo, dtb) while
replacing the kernel payload (and optionally ramdisk, dtb, cmdline) and updating the
SHA-1 boot header ID + Samsung SEANDROIDENFORCE marker.
"""

from __future__ import annotations

import argparse
import hashlib
import struct
import sys
from pathlib import Path

BOOT_MAGIC = b"ANDROID!"
HDR_V2_SIZE = 1660


def align_up(value: int, page_size: int) -> int:
    return ((value + page_size - 1) // page_size) * page_size


def unpack_v2(img_path: Path) -> dict:
    data = img_path.read_bytes()
    if len(data) < HDR_V2_SIZE or data[:8] != BOOT_MAGIC:
        raise ValueError(f"{img_path}: invalid ANDROID! magic")

    (
        kernel_size,
        kernel_addr,
        ramdisk_size,
        ramdisk_addr,
        second_size,
        second_addr,
        tags_addr,
        page_size,
        header_version,
        os_version,
    ) = struct.unpack_from("<10I", data, 8)
    if header_version != 2:
        raise ValueError(f"Expected boot header v2, got v{header_version}")

    board = data[48:64]
    cmdline = data[64:576]
    extra_cmdline = data[608:1632]
    rec_dtbo_size, rec_dtbo_off, header_size, dtb_size, dtb_addr = struct.unpack_from("<IQIIQ", data, 1632)

    off = page_size
    kernel = data[off : off + kernel_size]
    off += align_up(kernel_size, page_size)

    ramdisk = data[off : off + ramdisk_size]
    off += align_up(ramdisk_size, page_size)

    second = data[off : off + second_size]
    off += align_up(second_size, page_size)

    rec_dtbo = data[off : off + rec_dtbo_size]
    off += align_up(rec_dtbo_size, page_size)

    dtb = data[off : off + dtb_size]

    signer_ver = b""
    sv_idx = data.find(b"SignerVer", off + dtb_size)
    if sv_idx != -1 and sv_idx + 784 <= len(data):
        signer_ver = data[sv_idx : sv_idx + 784]

    return {
        "kernel_addr": kernel_addr,
        "ramdisk_addr": ramdisk_addr,
        "second_addr": second_addr,
        "tags_addr": tags_addr,
        "page_size": page_size,
        "header_version": header_version,
        "os_version": os_version,
        "board": board,
        "cmdline": cmdline.split(b"\x00", 1)[0].decode("ascii", errors="replace"),
        "extra_cmdline": extra_cmdline.split(b"\x00", 1)[0].decode("ascii", errors="replace"),
        "dtb_addr": dtb_addr,
        "kernel": kernel,
        "ramdisk": ramdisk,
        "second": second,
        "rec_dtbo": rec_dtbo,
        "dtb": dtb,
        "signer_ver": signer_ver,
    }


def pack_v2(meta: dict, append_seandroid: bool = True, max_size_bytes: int | None = None) -> bytes:
    page_size = meta["page_size"]
    kernel = meta["kernel"]
    ramdisk = meta["ramdisk"]
    second = meta["second"]
    rec_dtbo = meta["rec_dtbo"]
    dtb = meta["dtb"]

    # Compute AOSP v2 SHA-1 id digest
    sha = hashlib.sha1()
    for blob in (kernel, ramdisk, second, rec_dtbo, dtb):
        if blob or blob in (kernel, ramdisk, second):
            sha.update(blob)
            sha.update(struct.pack("<I", len(blob)))
    id_bytes = sha.digest().ljust(32, b"\x00")

    cmdline_bytes = meta["cmdline"].encode("ascii")
    if len(cmdline_bytes) >= 512:
        raise ValueError("cmdline exceeds 511 bytes")
    cmdline_padded = cmdline_bytes.ljust(512, b"\x00")

    extra_bytes = meta["extra_cmdline"].encode("ascii")
    if len(extra_bytes) >= 1024:
        raise ValueError("extra_cmdline exceeds 1023 bytes")
    extra_padded = extra_bytes.ljust(1024, b"\x00")

    rec_dtbo_off = 0
    if len(rec_dtbo) > 0:
        rec_dtbo_off = (
            page_size
            + align_up(len(kernel), page_size)
            + align_up(len(ramdisk), page_size)
            + align_up(len(second), page_size)
        )

    hdr = bytearray(page_size)
    hdr[0:8] = BOOT_MAGIC
    struct.pack_into(
        "<10I",
        hdr,
        8,
        len(kernel),
        meta["kernel_addr"],
        len(ramdisk),
        meta["ramdisk_addr"],
        len(second),
        meta["second_addr"],
        meta["tags_addr"],
        page_size,
        2,
        meta["os_version"],
    )
    hdr[48:64] = meta["board"][:16].ljust(16, b"\x00")
    hdr[64:576] = cmdline_padded
    hdr[576:608] = id_bytes
    hdr[608:1632] = extra_padded
    struct.pack_into(
        "<IQIIQ",
        hdr,
        1632,
        len(rec_dtbo),
        rec_dtbo_off,
        HDR_V2_SIZE,
        len(dtb),
        meta["dtb_addr"],
    )

    out = bytearray(hdr)
    for blob in (kernel, ramdisk, second, rec_dtbo, dtb):
        if len(blob) > 0:
            out.extend(blob)
            pad = align_up(len(blob), page_size) - len(blob)
            if pad:
                out.extend(b"\x00" * pad)

    if append_seandroid:
        out.extend(b"SEANDROIDENFORCE")
    if meta.get("signer_ver"):
        out.extend(meta["signer_ver"])

    if max_size_bytes is not None and len(out) > max_size_bytes:
        raise ValueError(f"Repacked image ({len(out)} bytes) exceeds partition limit ({max_size_bytes} bytes)")
    return bytes(out)


def main() -> int:
    parser = argparse.ArgumentParser(description="Repack SM-G525N boot.img / recovery.img (Header v2)")
    parser.add_argument("--stock", type=Path, required=True, help="Stock boot.img or recovery.img")
    parser.add_argument("--kernel", type=Path, help="Replacement kernel (Image.gz)")
    parser.add_argument("--ramdisk", type=Path, help="Optional replacement ramdisk")
    parser.add_argument("--dtb", type=Path, help="Optional replacement dtb")
    parser.add_argument("--cmdline", type=str, help="Optional override cmdline")
    parser.add_argument("--max-mib", type=int, default=44, help="Partition max size in MiB (44 for boot, 53 for recovery)")
    parser.add_argument("--out", type=Path, required=True, help="Output image path")
    parser.add_argument("--unpack-dir", type=Path, help="Optional directory to dump unpacked components")
    args = parser.parse_args()

    meta = unpack_v2(args.stock)
    if args.unpack_dir:
        args.unpack_dir.mkdir(parents=True, exist_ok=True)
        for key in ("kernel", "ramdisk", "rec_dtbo", "dtb"):
            if meta[key]:
                (args.unpack_dir / f"{key}.bin").write_bytes(meta[key])

    if args.kernel:
        meta["kernel"] = args.kernel.read_bytes()
    if args.ramdisk:
        meta["ramdisk"] = args.ramdisk.read_bytes()
    if args.dtb:
        meta["dtb"] = args.dtb.read_bytes()
    if args.cmdline is not None:
        meta["cmdline"] = args.cmdline

    repacked = pack_v2(meta, append_seandroid=True, max_size_bytes=args.max_mib * 1024 * 1024)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(repacked)
    print(f"[OK] Wrote {args.out} ({len(repacked)} bytes / {len(repacked)/(1024*1024):.2f} MiB, limit {args.max_mib} MiB)")
    print(f"     kernel={len(meta['kernel'])}B ramdisk={len(meta['ramdisk'])}B dtb={len(meta['dtb'])}B rec_dtbo={len(meta['rec_dtbo'])}B")
    print(f"     cmdline={meta['cmdline']!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
