#!/usr/bin/env python3
"""
Phase 1 Evidence-First Parser for SM-G525N Stock Android 14 Firmware & Kernel Source.

Read-only analyzer that inspects:
  1. Extracted firmware / dumpyara tree (build.prop, fstab, vintf manifest, keylayout, mixer, init rc)
  2. Raw/unpacked partition images (boot.img, recovery.img, dtbo.img, vbmeta.img, super.img headers)
  3. Samsung Open Source kernel tree (Makefile, README_Kernel.txt, arch/arm64/configs/*, DTS)

Never mutates input files. Outputs a structured JSON + Markdown report with exact file paths
so DEVICESPEC.md can be updated strictly from verified evidence (RULES.md #4).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import struct
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


PROP_KEYS = [
    "ro.build.display.id",
    "ro.build.version.incremental",
    "ro.build.version.release",
    "ro.build.version.sdk",
    "ro.build.version.security_patch",
    "ro.build.fingerprint",
    "ro.build.ab_update",
    "ro.boot.bootloader",
    "ro.product.model",
    "ro.product.device",
    "ro.product.name",
    "ro.product.vendor.device",
    "ro.product.vendor.model",
    "ro.product.vendor.name",
    "ro.product.cpu.abi",
    "ro.product.cpu.abilist",
    "ro.product.cpu.abilist64",
    "ro.product.cpu.abilist32",
    "ro.board.platform",
    "ro.hardware",
    "ro.board.first_api_level",
    "ro.board.api_level",
    "ro.vndk.version",
    "ro.sf.lcd_density",
    "ro.treble.enabled",
    "ro.boot.dynamic_partitions",
    "ro.surface_flinger.supports_background_blur",
    "ro.config.low_ram",
]

KERNEL_CONFIG_KEYS = [
    "CONFIG_LOCALVERSION",
    "CONFIG_ARM64",
    "CONFIG_ZRAM",
    "CONFIG_ZRAM_WRITEBACK",
    "CONFIG_ZSMALLOC",
    "CONFIG_CRYPTO_LZ4",
    "CONFIG_CRYPTO_ZSTD",
    "CONFIG_PSI",
    "CONFIG_BPF_SYSCALL",
    "CONFIG_CGROUP_BPF",
    "CONFIG_OVERLAY_FS",
    "CONFIG_ANDROID_BINDER_IPC",
    "CONFIG_CPU_FREQ_DEFAULT_GOV_SCHEDUTIL",
    "CONFIG_CPU_FREQ_GOV_SCHEDUTIL",
    "CONFIG_SEC_DEBUG",
    "CONFIG_SAMSUNG_DEBUG",
    "CONFIG_SECURITY_DEFEX",
    "CONFIG_PROCA",
    "CONFIG_FIVE",
    "CONFIG_UH",
    "CONFIG_UH_RKP",
    "CONFIG_KDP",
    "CONFIG_DEBUG_INFO",
    "CONFIG_DEBUG_KERNEL",
    "CONFIG_FTRACE",
    "CONFIG_KPROBES",
    "CONFIG_BUILD_ARM64_DT_OVERLAY",
]


def parse_props(path: Path) -> dict[str, str]:
    props: dict[str, str] = {}
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            if k in PROP_KEYS or k.startswith(("ro.lmk.", "ro.zram.", "persist.sys.zram", "ro.vendor.qti", "ro.soc.")):
                props[k] = v.strip()
    except OSError:
        pass
    return props


def parse_boot_header(path: Path) -> dict[str, Any]:
    """Read Android boot image header (v0-v4) without external tools."""
    data = path.read_bytes()
    if len(data) < 64 or data[:8] != b"ANDROID!":
        return {"file": str(path), "size_bytes": len(data), "magic_ok": False}

    # Standard fields at offset 8..44
    kernel_size, kernel_addr, ramdisk_size, ramdisk_addr, second_size, second_addr, tags_addr, page_size, header_version = struct.unpack_from("<9I", data, 8)
    info: dict[str, Any] = {
        "file": str(path),
        "size_bytes": len(data),
        "magic_ok": True,
        "header_version": header_version,
        "kernel_size": kernel_size,
        "ramdisk_size": ramdisk_size,
    }
    if header_version in (0, 1, 2):
        os_version = struct.unpack_from("<I", data, 44)[0]
        cmdline = data[64 : 64 + 512].split(b"\x00", 1)[0].decode("utf-8", errors="replace")
        extra_cmdline = data[64 + 512 + 32 : 64 + 512 + 32 + 1024].split(b"\x00", 1)[0].decode("utf-8", errors="replace")
        info["page_size"] = page_size
        info["os_version_raw"] = hex(os_version)
        info["cmdline"] = (cmdline + " " + extra_cmdline).strip()
        if header_version >= 1 and len(data) >= 1648:
            recovery_dtbo_size = struct.unpack_from("<I", data, 1632)[0]
            info["recovery_dtbo_size"] = recovery_dtbo_size
        if header_version >= 2 and len(data) >= 1660:
            dtb_size = struct.unpack_from("<I", data, 1648)[0]
            info["dtb_size"] = dtb_size
    elif header_version in (3, 4):
        # Header v3/v4 layout: kernel_size(8), ramdisk_size(12), os_version(16), header_size(20), reserved(24..40), header_version(40), cmdline(44..1580)
        k_sz, r_sz, os_ver, hdr_sz = struct.unpack_from("<4I", data, 8)
        cmdline = data[44 : 44 + 1536].split(b"\x00", 1)[0].decode("utf-8", errors="replace")
        info["kernel_size"] = k_sz
        info["ramdisk_size"] = r_sz
        info["header_size"] = hdr_sz
        info["os_version_raw"] = hex(os_ver)
        info["cmdline"] = cmdline.strip()
    return info


def parse_vintf_manifest(path: Path) -> list[dict[str, str]]:
    hals: list[dict[str, str]] = []
    try:
        tree = ET.parse(path)
        root = tree.getroot()
        for hal in root.findall(".//hal"):
            name_el = hal.find("name")
            if name_el is None or not name_el.text:
                continue
            fmt = hal.attrib.get("format", "unknown")
            versions = [v.text.strip() for v in hal.findall("version") if v.text]
            fqnames = [f.text.strip() for f in hal.findall("fqname") if f.text]
            hals.append(
                {
                    "name": name_el.text.strip(),
                    "format": fmt,
                    "versions": ", ".join(versions) if versions else ", ".join(fqnames),
                    "source": str(path),
                }
            )
    except Exception as exc:
        hals.append({"error": str(exc), "source": str(path)})
    return hals


def parse_vbmeta_header(path: Path) -> dict[str, Any]:
    """Read Android Verified Boot (AVB 2.0) vbmeta header."""
    data = path.read_bytes()
    if len(data) < 256 or data[:4] != b"AVB0":
        return {"file": str(path), "size_bytes": len(data), "magic_ok": False}
    req_maj, req_min = struct.unpack_from(">2I", data, 4)
    algo_type = struct.unpack_from(">I", data, 28)[0]
    rollback_idx = struct.unpack_from(">Q", data, 112)[0]
    flags = struct.unpack_from(">I", data, 120)[0]
    release_str = data[128 : 128 + 48].split(b"\x00", 1)[0].decode("utf-8", errors="replace")
    return {
        "file": str(path),
        "size_bytes": len(data),
        "magic_ok": True,
        "avb_version": f"{req_maj}.{req_min}",
        "algorithm_type": algo_type,
        "rollback_index": rollback_idx,
        "flags": flags,
        "release_string": release_str,
    }


def parse_dtbo_header(path: Path) -> dict[str, Any]:
    """Read Android DTBO image header (magic 0xd7b7ab1e big-endian)."""
    data = path.read_bytes()
    if len(data) < 32:
        return {"file": str(path), "size_bytes": len(data), "magic_ok": False}
    magic, total_size, header_size, dt_entry_size, dt_entry_count, dt_entries_offset, page_size, version = struct.unpack_from(">8I", data, 0)
    return {
        "file": str(path),
        "size_bytes": len(data),
        "magic_ok": magic == 0xD7B7AB1E,
        "total_size": total_size,
        "dt_entry_count": dt_entry_count,
        "page_size": page_size,
        "version": version,
    }


def parse_lp_metadata(path: Path) -> dict[str, Any]:
    """Pure-Python parser for Android dynamic partition (super.img) LP metadata."""
    LP_GEOMETRY_MAGIC = 0x616C4467
    LP_HEADER_MAGIC = 0x414C5030
    SECTOR_SIZE = 512

    info: dict[str, Any] = {"file": str(path), "file_size_bytes": path.stat().st_size}
    with path.open("rb") as f:
        head = f.read(4 * 1024 * 1024)

    # Check if Android sparse image (magic 0xed26ff3a)
    if len(head) >= 4 and struct.unpack_from("<I", head, 0)[0] == 0xED26FF3A:
        info["is_sparse"] = True
        info["note"] = "Sparse image detected; decompress with simg2img before LP metadata parsing."
        return info

    info["is_sparse"] = False
    # LP Geometry sits at offset 4096 (primary) or 8192 (backup)
    geom_off = None
    for candidate in (4096, 8192):
        if len(head) >= candidate + 52 and struct.unpack_from("<I", head, candidate)[0] == LP_GEOMETRY_MAGIC:
            geom_off = candidate
            break
    if geom_off is None:
        info["lp_magic_ok"] = False
        return info

    _, struct_size, _checksum, metadata_max_size, metadata_slot_count, logical_block_size = struct.unpack_from(
        "<II32sIII", head, geom_off
    )
    info["lp_magic_ok"] = True
    info["metadata_max_size"] = metadata_max_size
    info["metadata_slot_count"] = metadata_slot_count
    info["logical_block_size"] = logical_block_size

    # Primary metadata header starts at offset 4096 + 4096 + 4096 = 12288 (0x3000)
    hdr_off = 12288
    if len(head) < hdr_off + 128 or struct.unpack_from("<I", head, hdr_off)[0] != LP_HEADER_MAGIC:
        info["header_magic_ok"] = False
        return info

    magic, maj_ver, min_ver, hdr_size = struct.unpack_from("<IHHI", head, hdr_off)
    tables_size = struct.unpack_from("<I", head, hdr_off + 44)[0]
    # Table descriptors start at hdr_off + 80 (4 descriptors x 12 bytes: offset, num_entries, entry_size)
    part_off, part_cnt, part_sz = struct.unpack_from("<3I", head, hdr_off + 80)
    ext_off, ext_cnt, ext_sz = struct.unpack_from("<3I", head, hdr_off + 92)
    grp_off, grp_cnt, grp_sz = struct.unpack_from("<3I", head, hdr_off + 104)
    blk_off, blk_cnt, blk_sz = struct.unpack_from("<3I", head, hdr_off + 116)

    tables_base = hdr_off + hdr_size
    info["lp_version"] = f"{maj_ver}.{min_ver}"
    info["tables_size"] = tables_size

    # Parse block devices (super partition total size)
    block_devices = []
    for i in range(blk_cnt):
        o = tables_base + blk_off + i * blk_sz
        first_logical_sector, alignment, alignment_offset, size = struct.unpack_from("<QIIQ", head, o)
        name = head[o + 24 : o + 60].split(b"\x00", 1)[0].decode("utf-8", errors="replace")
        block_devices.append({"name": name, "size_bytes": size, "alignment": alignment, "first_logical_sector": first_logical_sector})
    info["block_devices"] = block_devices

    # Parse groups
    groups = []
    for i in range(grp_cnt):
        o = tables_base + grp_off + i * grp_sz
        name = head[o : o + 36].split(b"\x00", 1)[0].decode("utf-8", errors="replace")
        flags, max_size = struct.unpack_from("<IQ", head, o + 36)
        groups.append({"name": name, "flags": flags, "maximum_size_bytes": max_size})
    info["groups"] = groups

    # Parse extents
    extents = []
    for i in range(ext_cnt):
        o = tables_base + ext_off + i * ext_sz
        num_sectors, target_type, target_data, target_source = struct.unpack_from("<QIQI", head, o)
        extents.append({"num_sectors": num_sectors, "target_type": target_type, "target_data": target_data, "target_source": target_source})

    # Parse partitions
    partitions = []
    for i in range(part_cnt):
        o = tables_base + part_off + i * part_sz
        name = head[o : o + 36].split(b"\x00", 1)[0].decode("utf-8", errors="replace")
        attrs, first_ext, num_exts, grp_idx = struct.unpack_from("<4I", head, o + 36)
        total_sectors = sum(extents[j]["num_sectors"] for j in range(first_ext, min(first_ext + num_exts, len(extents))))
        grp_name = groups[grp_idx]["name"] if grp_idx < len(groups) else str(grp_idx)
        partitions.append(
            {
                "name": name,
                "group": grp_name,
                "attributes": hex(attrs),
                "size_bytes": total_sectors * SECTOR_SIZE,
                "size_mib": round(total_sectors * SECTOR_SIZE / (1024 * 1024), 2),
            }
        )
    info["partitions"] = partitions
    return info


def analyze_firmware_dir(fw_dir: Path) -> dict[str, Any]:
    result: dict[str, Any] = {
        "firmware_dir": str(fw_dir),
        "props": {},
        "fstabs": {},
        "vintf_hals": [],
        "keylayouts": {},
        "boot_images": [],
        "vbmeta_images": [],
        "dtbo_images": [],
        "super_metadata": [],
        "mixer_paths": [],
        "wifi_bt_files": [],
    }

    for p in sorted(fw_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(fw_dir))
        name = p.name

        if name in ("build.prop", "default.prop", "prop.default"):
            parsed = parse_props(p)
            if parsed:
                result["props"][rel] = parsed
        elif name.startswith("fstab."):
            try:
                result["fstabs"][rel] = p.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                pass
        elif "vintf" in p.parts and name.endswith(".xml") and "manifest" in name:
            result["vintf_hals"].extend(parse_vintf_manifest(p))
        elif name.endswith(".kl") and ("keylayout" in rel or "xcover" in name.lower() or "gpio" in name.lower()):
            try:
                lines = [
                    ln.strip()
                    for ln in p.read_text(encoding="utf-8", errors="replace").splitlines()
                    if ln.strip() and not ln.strip().startswith("#")
                ]
                result["keylayouts"][rel] = lines
            except OSError:
                pass
        elif name in ("boot.img", "recovery.img", "vendor_boot.img"):
            result["boot_images"].append(parse_boot_header(p))
        elif name in ("vbmeta.img", "vbmeta_system.img", "vbmeta_vendor.img"):
            result["vbmeta_images"].append(parse_vbmeta_header(p))
        elif name == "dtbo.img":
            result["dtbo_images"].append(parse_dtbo_header(p))
        elif name in ("super.img", "super_header.bin"):
            result["super_metadata"].append(parse_lp_metadata(p))
        elif "mixer_paths" in name and name.endswith(".xml"):
            result["mixer_paths"].append(rel)
        elif ("wifi" in rel.lower() or "bluetooth" in rel.lower()) and p.suffix in (".conf", ".ini", ".xml", ".bin", ".hcd"):
            if len(result["wifi_bt_files"]) < 50:
                result["wifi_bt_files"].append(rel)

    return result


def analyze_kernel_dir(kernel_dir: Path) -> dict[str, Any]:
    result: dict[str, Any] = {
        "kernel_dir": str(kernel_dir),
        "version": {},
        "readme_excerpt": [],
        "defconfigs": {},
        "dts_xcover_matches": [],
    }

    makefile = kernel_dir / "Makefile"
    if makefile.is_file():
        for line in makefile.read_text(encoding="utf-8", errors="replace").splitlines()[:20]:
            m = re.match(r"^(VERSION|PATCHLEVEL|SUBLEVEL|EXTRAVERSION)\s*=\s*(.*)$", line.strip())
            if m:
                result["version"][m.group(1)] = m.group(2).strip()

    for readme_name in ("README_Kernel.txt", "README_Kernel", "README.txt"):
        rp = kernel_dir / readme_name
        if rp.is_file():
            result["readme_excerpt"] = rp.read_text(encoding="utf-8", errors="replace").splitlines()[:120]
            break

    cfg_dir = kernel_dir / "arch" / "arm64" / "configs"
    if cfg_dir.is_dir():
        for cfg in sorted(cfg_dir.rglob("*defconfig*")):
            if not cfg.is_file():
                continue
            cname = str(cfg.relative_to(kernel_dir))
            if any(tok in cname.lower() for tok in ("xcover", "g525", "3830", "exynos")):
                found: dict[str, str] = {}
                for line in cfg.read_text(encoding="utf-8", errors="replace").splitlines():
                    s = line.strip()
                    for key in KERNEL_CONFIG_KEYS:
                        if s.startswith(f"{key}=") or s == f"# {key} is not set":
                            found[key] = s
                result["defconfigs"][cname] = found

    dts_dir = kernel_dir / "arch" / "arm64" / "boot" / "dts"
    if dts_dir.is_dir():
        for dts in sorted(dts_dir.rglob("*.dts*")):
            if any(tok in dts.name.lower() for tok in ("xcover", "g525", "3830")):
                result["dts_xcover_matches"].append(str(dts.relative_to(kernel_dir)))

    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="SM-G525N Phase 1 Evidence-First Firmware & Kernel Analyzer")
    parser.add_argument("--firmware-dir", type=Path, help="Path to extracted firmware / dumpyara directory")
    parser.add_argument("--kernel-dir", type=Path, help="Path to extracted Samsung Open Source kernel directory")
    parser.add_argument("--out-json", type=Path, help="Optional output JSON report path")
    args = parser.parse_args()

    if not args.firmware_dir and not args.kernel_dir:
        parser.error("Provide at least one of --firmware-dir or --kernel-dir")

    report: dict[str, Any] = {}
    if args.firmware_dir:
        if not args.firmware_dir.exists():
            print(f"ERROR: firmware-dir not found: {args.firmware_dir}", file=sys.stderr)
            return 1
        report["firmware"] = analyze_firmware_dir(args.firmware_dir)

    if args.kernel_dir:
        if not args.kernel_dir.exists():
            print(f"ERROR: kernel-dir not found: {args.kernel_dir}", file=sys.stderr)
            return 1
        report["kernel"] = analyze_kernel_dir(args.kernel_dir)

    encoded = json.dumps(report, indent=2, ensure_ascii=False)
    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(encoded + "\n", encoding="utf-8")
        print(f"Report written to {args.out_json}")
    else:
        print(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
