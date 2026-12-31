#!/usr/bin/env python3
"""
Lossless non-root newc CPIO ramdisk patcher for recovery.img.

Replaces ONLY /system/etc/security/otacerts.zip inside a gzip-compressed newc CPIO ramdisk
while preserving 100% of every other entry's original uid, gid, mode, mtime, ino, and rdev
byte-for-byte. Appends our custom XCover5 OTA X.509 public certificate to otacerts.zip so
SM-G525N's native recovery binary verifies and installs our signed PC-free OTA ZIP packages.
"""

from __future__ import annotations

import argparse
import gzip
import io
import struct
import zipfile
from pathlib import Path

NEWC_MAGIC = b"070701"


def align4(n: int) -> int:
    return (n + 3) & ~3


def parse_newc_cpio(raw: bytes) -> list[tuple[bytes, bytes, bytes]]:
    """Return list of (raw_header_110b, name_bytes_without_nul, body_bytes)."""
    entries: list[tuple[bytes, bytes, bytes]] = []
    pos = 0
    total = len(raw)
    while pos + 110 <= total:
        hdr = raw[pos : pos + 110]
        if hdr[:6] != NEWC_MAGIC:
            raise ValueError(f"Unexpected CPIO magic at offset {pos}: {hdr[:6]!r}")
        filesize = int(hdr[54:62], 16)
        namesize = int(hdr[94:102], 16)
        name_start = pos + 110
        name_raw = raw[name_start : name_start + namesize]
        name = name_raw.rstrip(b"\x00")
        body_start = align4(name_start + namesize)
        body = raw[body_start : body_start + filesize]
        entries.append((hdr, name, body))
        pos = align4(body_start + filesize)
        if name == b"TRAILER!!!":
            break
    return entries


def build_newc_cpio(entries: list[tuple[bytes, bytes, bytes]]) -> bytes:
    out = bytearray()
    for hdr, name, body in entries:
        name_with_nul = name + b"\x00"
        # Update filesize field (bytes 54..62) and namesize (94..102) in 110-byte ASCII hex header
        new_hdr = bytearray(hdr)
        new_hdr[54:62] = f"{len(body):08x}".encode("ascii")
        new_hdr[94:102] = f"{len(name_with_nul):08x}".encode("ascii")
        out.extend(new_hdr)
        out.extend(name_with_nul)
        pad1 = align4(len(out)) - len(out)
        if pad1:
            out.extend(b"\x00" * pad1)
        out.extend(body)
        pad2 = align4(len(out)) - len(out)
        if pad2:
            out.extend(b"\x00" * pad2)
    return bytes(out)


def add_cert_to_otacerts_zip(orig_zip_bytes: bytes, cert_pem: bytes, cert_arcname: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(orig_zip_bytes), "r") as zin, zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            if item.filename == cert_arcname:
                continue
            zout.writestr(item, zin.read(item.filename))
        zi = zipfile.ZipInfo(cert_arcname, date_time=(2026, 12, 29, 0, 0, 0))
        zi.compress_type = zipfile.ZIP_DEFLATED
        zout.writestr(zi, cert_pem)
    return buf.getvalue()


def main() -> int:
    parser = argparse.ArgumentParser(description="Inject custom OTA X.509 cert into recovery ramdisk otacerts.zip losslessly")
    parser.add_argument("--ramdisk-in", type=Path, required=True)
    parser.add_argument("--cert", type=Path, required=True)
    parser.add_argument("--ramdisk-out", type=Path, required=True)
    args = parser.parse_args()

    raw_cpio = gzip.decompress(args.ramdisk_in.read_bytes())
    entries = parse_newc_cpio(raw_cpio)
    cert_pem = args.cert.read_bytes()

    target = b"system/etc/security/otacerts.zip"
    replaced = False
    new_entries = []
    for hdr, name, body in entries:
        if name == target:
            updated_zip = add_cert_to_otacerts_zip(body, cert_pem, "build/target/product/security/xcover5_ota.x509.pem")
            new_entries.append((hdr, name, updated_zip))
            replaced = True
            print(f"[OK] Patched {name.decode()} ({len(body)}B -> {len(updated_zip)}B)")
        else:
            new_entries.append((hdr, name, body))

    if not replaced:
        raise RuntimeError(f"Target {target!r} not found in ramdisk CPIO!")

    rebuilt_cpio = build_newc_cpio(new_entries)
    args.ramdisk_out.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(args.ramdisk_out, "wb", compresslevel=6) as gz:
        gz.write(rebuilt_cpio)
    print(f"[OK] Wrote patched recovery ramdisk: {args.ramdisk_out} ({args.ramdisk_out.stat().st_size} bytes, {len(new_entries)} CPIO entries preserved)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
