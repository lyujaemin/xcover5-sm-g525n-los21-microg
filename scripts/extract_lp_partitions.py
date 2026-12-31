#!/usr/bin/env python3
"""
Pure-Python Android Dynamic Partition (super.img) reader and selective partition extractor.

Reads Android LP Metadata (primary at 0x3000) and can:
  - Dump full LP geometry, block devices, groups, and partition layouts as JSON
  - Extract selected logical partitions (e.g., vendor, system, product, odm) to raw .img files
    without requiring root or compiled lpunpack binaries.
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path
from typing import Any

LP_GEOMETRY_MAGIC = 0x616C4467
LP_HEADER_MAGIC = 0x414C5030
SECTOR_SIZE = 512


def read_lp_metadata(path: Path) -> dict[str, Any]:
    with path.open("rb") as f:
        head = f.read(4 * 1024 * 1024)

    if len(head) >= 4 and struct.unpack_from("<I", head, 0)[0] == 0xED26FF3A:
        raise ValueError("Input is an Android sparse image. Decompress with simg2img first.")

    geom_off = None
    for candidate in (4096, 8192):
        if len(head) >= candidate + 52 and struct.unpack_from("<I", head, candidate)[0] == LP_GEOMETRY_MAGIC:
            geom_off = candidate
            break
    if geom_off is None:
        raise ValueError("LP geometry magic not found in super image.")

    _, _, _, metadata_max_size, metadata_slot_count, logical_block_size = struct.unpack_from("<II32sIII", head, geom_off)

    hdr_off = 12288
    if len(head) < hdr_off + 128 or struct.unpack_from("<I", head, hdr_off)[0] != LP_HEADER_MAGIC:
        raise ValueError("Primary LP metadata header magic not found at 0x3000.")

    _, maj_ver, min_ver, hdr_size = struct.unpack_from("<IHHI", head, hdr_off)
    part_off, part_cnt, part_sz = struct.unpack_from("<3I", head, hdr_off + 80)
    ext_off, ext_cnt, ext_sz = struct.unpack_from("<3I", head, hdr_off + 92)
    grp_off, grp_cnt, grp_sz = struct.unpack_from("<3I", head, hdr_off + 104)
    blk_off, blk_cnt, blk_sz = struct.unpack_from("<3I", head, hdr_off + 116)
    tables_base = hdr_off + hdr_size

    block_devices = []
    for i in range(blk_cnt):
        o = tables_base + blk_off + i * blk_sz
        first_logical_sector, alignment, alignment_offset, size = struct.unpack_from("<QIIQ", head, o)
        name = head[o + 24 : o + 60].split(b"\x00", 1)[0].decode("utf-8", errors="replace")
        block_devices.append(
            {
                "name": name,
                "size_bytes": size,
                "alignment": alignment,
                "alignment_offset": alignment_offset,
                "first_logical_sector": first_logical_sector,
            }
        )

    groups = []
    for i in range(grp_cnt):
        o = tables_base + grp_off + i * grp_sz
        name = head[o : o + 36].split(b"\x00", 1)[0].decode("utf-8", errors="replace")
        flags, max_size = struct.unpack_from("<IQ", head, o + 36)
        groups.append({"name": name, "flags": flags, "maximum_size_bytes": max_size})

    extents = []
    for i in range(ext_cnt):
        o = tables_base + ext_off + i * ext_sz
        num_sectors, target_type, target_data, target_source = struct.unpack_from("<QIQI", head, o)
        extents.append(
            {
                "num_sectors": num_sectors,
                "target_type": target_type,
                "target_data": target_data,
                "target_source": target_source,
            }
        )

    partitions = []
    for i in range(part_cnt):
        o = tables_base + part_off + i * part_sz
        name = head[o : o + 36].split(b"\x00", 1)[0].decode("utf-8", errors="replace")
        attrs, first_ext, num_exts, grp_idx = struct.unpack_from("<4I", head, o + 36)
        part_exts = extents[first_ext : first_ext + num_exts]
        total_sectors = sum(e["num_sectors"] for e in part_exts)
        grp_name = groups[grp_idx]["name"] if grp_idx < len(groups) else str(grp_idx)
        partitions.append(
            {
                "name": name,
                "group": grp_name,
                "attributes": hex(attrs),
                "size_bytes": total_sectors * SECTOR_SIZE,
                "size_mib": round(total_sectors * SECTOR_SIZE / (1024 * 1024), 2),
                "extents": part_exts,
            }
        )

    return {
        "lp_version": f"{maj_ver}.{min_ver}",
        "metadata_max_size": metadata_max_size,
        "metadata_slot_count": metadata_slot_count,
        "logical_block_size": logical_block_size,
        "block_devices": block_devices,
        "groups": groups,
        "partitions": partitions,
    }


def extract_partitions(super_path: Path, meta: dict[str, Any], names: list[str], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    by_name = {p["name"]: p for p in meta["partitions"]}
    chunk_size = 4 * 1024 * 1024

    with super_path.open("rb") as src:
        for name in names:
            if name not in by_name:
                print(f"[WARN] Partition '{name}' not found in super metadata.", file=sys.stderr)
                continue
            part = by_name[name]
            out_path = out_dir / f"{name}.img"
            print(f"[EXTRACT] {name} -> {out_path} ({part['size_mib']} MiB)")
            with out_path.open("wb") as dst:
                for ext in part["extents"]:
                    remaining = ext["num_sectors"] * SECTOR_SIZE
                    if ext["target_type"] == 0:  # LP_TARGET_TYPE_LINEAR
                        src.seek(ext["target_data"] * SECTOR_SIZE)
                        while remaining > 0:
                            buf = src.read(min(chunk_size, remaining))
                            if not buf:
                                break
                            dst.write(buf)
                            remaining -= len(buf)
                    elif ext["target_type"] == 1:  # LP_TARGET_TYPE_ZERO
                        zeros = b"\x00" * chunk_size
                        while remaining > 0:
                            n = min(chunk_size, remaining)
                            dst.write(zeros[:n])
                            remaining -= n
                    else:
                        raise ValueError(f"Unsupported extent target_type={ext['target_type']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Read LP metadata and extract logical partitions from raw super.img")
    parser.add_argument("super_img", type=Path, help="Path to raw (non-sparse) super.img")
    parser.add_argument("--out-dir", type=Path, help="Directory to write extracted partition .img files")
    parser.add_argument("--partitions", nargs="*", default=[], help="Partition names to extract (e.g. vendor system product odm)")
    parser.add_argument("--dump-json", type=Path, help="Optional JSON file to write full LP metadata")
    args = parser.parse_args()

    meta = read_lp_metadata(args.super_img)
    if args.dump_json:
        args.dump_json.parent.mkdir(parents=True, exist_ok=True)
        args.dump_json.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    else:
        summary = {
            **{k: v for k, v in meta.items() if k != "partitions"},
            "partitions": [{k: v for k, v in p.items() if k != "extents"} for p in meta["partitions"]],
        }
        print(json.dumps(summary, indent=2))

    if args.partitions:
        if not args.out_dir:
            parser.error("--out-dir is required when --partitions is specified")
        extract_partitions(args.super_img, meta, args.partitions, args.out_dir)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
