#!/usr/bin/env python3
"""
Exact AOSP liblp v10.0 super.img builder and sparse converter for Samsung SM-G525N.

Matches the verified Phase 1 SM-G525N super layout byte-for-byte:
  - Super size:           6,501,171,200 bytes (6200 MiB)
  - group_basic max:      6,496,976,896 bytes (6196 MiB)
  - alignment:            1,048,576 bytes (1 MiB)
  - first_logical_sector: 2048 (offset 1 MiB)
  - metadata_max_size:    65,536 bytes
  - metadata_slot_count:  2 (primary slots 0,1 + backup slots 0,1 = 4 copies)
  - lp_version:           10.0 (128-byte LpMetadataHeader)

Validates all SHA-256 checksums (geometry, header, tables) and converts to Android
sparse super.img via img2simg for direct Windows Odin AP flashing.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import struct
import subprocess
from pathlib import Path

LP_GEOMETRY_MAGIC = 0x616C4467
LP_HEADER_MAGIC = 0x414C5030
LP_MAJOR = 10
LP_MINOR = 0
LP_HEADER_SIZE = 128
LP_GEOMETRY_STRUCT_SIZE = 52
LP_SECTOR_SIZE = 512
LP_PARTITION_ATTR_READONLY = 0x1
LP_TARGET_TYPE_LINEAR = 0


def align_up(val: int, align: int) -> int:
    return ((val + align - 1) // align) * align


def build_geometry(metadata_max_size: int, slot_count: int, logical_block_size: int) -> bytes:
    buf = bytearray(LP_GEOMETRY_STRUCT_SIZE)
    struct.pack_into(
        "<II32sIII",
        buf,
        0,
        LP_GEOMETRY_MAGIC,
        LP_GEOMETRY_STRUCT_SIZE,
        b"\x00" * 32,
        metadata_max_size,
        slot_count,
        logical_block_size,
    )
    digest = hashlib.sha256(buf).digest()
    buf[8:40] = digest
    return bytes(buf).ljust(4096, b"\x00")


def build_metadata_blob(
    super_size: int,
    group_max_size: int,
    alignment: int,
    first_logical_sector: int,
    part_specs: list[tuple[str, int, int]],  # (name, start_sector, num_sectors)
) -> bytes:
    # Tables: partitions (52B), extents (24B), groups (48B), block_devices (64B)
    part_table = bytearray()
    ext_table = bytearray()
    for idx, (name, start_sector, num_sectors) in enumerate(part_specs):
        name_b = name.encode("ascii")[:36].ljust(36, b"\x00")
        part_table.extend(struct.pack("<36sIIII", name_b, LP_PARTITION_ATTR_READONLY, idx, 1, 1))
        ext_table.extend(struct.pack("<QIQI", num_sectors, LP_TARGET_TYPE_LINEAR, start_sector, 0))

    grp_table = bytearray()
    grp_table.extend(struct.pack("<36sIQ", b"default".ljust(36, b"\x00"), 0, 0))
    grp_table.extend(struct.pack("<36sIQ", b"group_basic".ljust(36, b"\x00"), 0, group_max_size))

    blk_table = bytearray()
    blk_table.extend(
        struct.pack(
            "<QIIQ36sI",
            first_logical_sector,
            alignment,
            0,
            super_size,
            b"super".ljust(36, b"\x00"),
            0,
        )
    )

    p_off = 0
    e_off = len(part_table)
    g_off = e_off + len(ext_table)
    b_off = g_off + len(grp_table)
    tables = bytes(part_table + ext_table + grp_table + blk_table)
    tables_sha = hashlib.sha256(tables).digest()

    hdr = bytearray(LP_HEADER_SIZE)
    struct.pack_into("<IHHI", hdr, 0, LP_HEADER_MAGIC, LP_MAJOR, LP_MINOR, LP_HEADER_SIZE)
    # bytes 12..44 = header_checksum (zeroed for hashing)
    struct.pack_into("<I", hdr, 44, len(tables))
    hdr[48:80] = tables_sha
    struct.pack_into("<3I", hdr, 80, p_off, len(part_specs), 52)
    struct.pack_into("<3I", hdr, 92, e_off, len(part_specs), 24)
    struct.pack_into("<3I", hdr, 104, g_off, 2, 48)
    struct.pack_into("<3I", hdr, 116, b_off, 1, 64)

    hdr_sha = hashlib.sha256(hdr).digest()
    hdr[12:44] = hdr_sha
    return bytes(hdr) + tables


def verify_super_checksums(raw_path: Path, slot_count: int = 2, meta_max: int = 65536) -> None:
    with raw_path.open("rb") as f:
        head = f.read(1024 * 1024)

    for label, off in (("primary_geom", 4096), ("backup_geom", 8192)):
        g = bytearray(head[off : off + LP_GEOMETRY_STRUCT_SIZE])
        stored = bytes(g[8:40])
        g[8:40] = b"\x00" * 32
        assert hashlib.sha256(g).digest() == stored, f"{label} SHA-256 mismatch!"

    for copy_idx in range(slot_count * 2):
        off = 12288 + copy_idx * meta_max
        hdr = bytearray(head[off : off + LP_HEADER_SIZE])
        stored_hdr = bytes(hdr[12:44])
        hdr[12:44] = b"\x00" * 32
        assert hashlib.sha256(hdr).digest() == stored_hdr, f"metadata copy {copy_idx} header SHA-256 mismatch!"
        tables_sz = struct.unpack_from("<I", head, off + 44)[0]
        stored_tbl = bytes(head[off + 48 : off + 80])
        tables = head[off + LP_HEADER_SIZE : off + LP_HEADER_SIZE + tables_sz]
        assert hashlib.sha256(tables).digest() == stored_tbl, f"metadata copy {copy_idx} tables SHA-256 mismatch!"
    print("[VERIFIED] All LP v10.0 geometry, header, and table SHA-256 checksums PASSED!")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build SM-G525N LP v10.0 sparse super.img for Odin")
    parser.add_argument("--system", type=Path, required=True)
    parser.add_argument("--vendor", type=Path, required=True)
    parser.add_argument("--product", type=Path, required=True)
    parser.add_argument("--odm", type=Path, required=True)
    parser.add_argument("--raw-out", type=Path, required=True)
    parser.add_argument("--sparse-out", type=Path, required=True)
    args = parser.parse_args()

    super_size = 6501171200
    group_max_size = 6496976896
    alignment = 1048576
    align_sectors = alignment // LP_SECTOR_SIZE  # 2048 sectors = 1 MiB
    first_logical_sector = 2048
    meta_max = 65536
    slot_count = 2

    parts_in = [
        ("system", args.system),
        ("vendor", args.vendor),
        ("product", args.product),
        ("odm", args.odm),
    ]

    cur_sector = first_logical_sector
    part_specs: list[tuple[str, int, int]] = []
    total_part_bytes = 0
    for name, path in parts_in:
        sz = path.stat().st_size
        if sz % 4096 != 0:
            raise ValueError(f"{name} ({path}) size {sz} not 4096-byte aligned")
        num_sectors = sz // LP_SECTOR_SIZE
        part_specs.append((name, cur_sector, num_sectors))
        total_part_bytes += sz
        print(f"  [{name:<8}] start_sector={cur_sector:<10} size={sz/(1024*1024):8.2f} MiB ({num_sectors} sectors)")
        cur_sector = align_up(cur_sector + num_sectors, align_sectors)

    if total_part_bytes > group_max_size:
        raise ValueError(f"Partitions ({total_part_bytes}) exceed group_basic max ({group_max_size})")

    geom_block = build_geometry(meta_max, slot_count, 4096)
    meta_blob = build_metadata_blob(super_size, group_max_size, alignment, first_logical_sector, part_specs)
    meta_padded = meta_blob.ljust(meta_max, b"\x00")

    # Write only up to end of last partition (rounded to 4096); img2simg encodes sparse super cleanly
    image_used_bytes = cur_sector * LP_SECTOR_SIZE
    print(f"[1/3] Writing raw super.img ({image_used_bytes/(1024*1024):.2f} MiB active / {super_size/(1024*1024):.2f} MiB partition)")
    args.raw_out.parent.mkdir(parents=True, exist_ok=True)
    with args.raw_out.open("wb") as out:
        # 4096B reserved zero + primary geometry (4096) + backup geometry (8192)
        out.write(b"\x00" * 4096)
        out.write(geom_block)
        out.write(geom_block)
        # 4 metadata copies: primary slot 0, primary slot 1, backup slot 0, backup slot 1
        for _ in range(slot_count * 2):
            out.write(meta_padded)

        # Write each partition payload at its exact aligned sector offset
        for (name, start_sector, _), (_, path) in zip(part_specs, parts_in):
            out.seek(start_sector * LP_SECTOR_SIZE)
            with path.open("rb") as src:
                shutil.copyfileobj(src, out, length=8 * 1024 * 1024)
        out.truncate(image_used_bytes)

    print("[2/3] Verifying LP v10.0 SHA-256 checksums...")
    verify_super_checksums(args.raw_out, slot_count=slot_count, meta_max=meta_max)

    print(f"[3/3] Converting to Android sparse image via img2simg -> {args.sparse_out}")
    args.sparse_out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["img2simg", str(args.raw_out), str(args.sparse_out)], check=True)
    print(f"[OK] Built sparse super.img: {args.sparse_out} ({args.sparse_out.stat().st_size/(1024*1024):.2f} MiB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
