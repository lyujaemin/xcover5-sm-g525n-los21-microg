#!/usr/bin/env python3
"""
Lossless non-root newc CPIO patcher to enable root ADB diagnostics in SM-G525N recovery.img.

Patches inside recovery ramdisk while preserving all existing files (including custom otacerts.zip)
and all original root uid/gid/modes:
  1. prop.default:
       - ro.secure=0
       - ro.adb.secure=0
       - ro.debuggable=1
       - ro.force.debuggable=1
       - persist.sys.usb.config=adb
       - ro.recovery.usb.vid=04E8 (Samsung VID so preinstalled Samsung USB driver binds ADB on Windows)
       - ro.recovery.usb.adb.pid=6860 (Samsung standard ADB PID)
  2. init.recovery.s5e3830.rc:
       - Ensure pstore (/sys/fs/pstore) is mounted on boot for console-ramoops-0 extraction
       - Ensure sys.usb.config=adb and start adbd on boot
"""

from __future__ import annotations

import argparse
import gzip
from pathlib import Path

from patch_recovery_otacerts import build_newc_cpio, parse_newc_cpio


PROP_OVERRIDES = {
    "ro.secure": "0",
    "ro.adb.secure": "0",
    "ro.debuggable": "1",
    "ro.force.debuggable": "1",
    "persist.sys.usb.config": "adb",
    "ro.recovery.usb.vid": "18D1",
    "ro.recovery.usb.adb.pid": "D001",
}


def patch_prop_default(text: str) -> str:
    seen = set()
    out_lines = []
    for line in text.splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, _ = line.split("=", 1)
            k = k.strip()
            if k in PROP_OVERRIDES:
                out_lines.append(f"{k}={PROP_OVERRIDES[k]}")
                seen.add(k)
                continue
        out_lines.append(line)
    for k, v in PROP_OVERRIDES.items():
        if k not in seen:
            out_lines.append(f"{k}={v}")
    return "\n".join(out_lines) + "\n"


def patch_init_recovery(text: str) -> str:
    addition = (
        "\n# Phase 5 bring-up diagnostics: unlock Samsung usb_notify, mount pstore, keep adbd active\n"
        "on boot\n"
        "    write /sys/class/usb_notify/usb_control/usb_sl SUNNY_WORK_MODE\n"
        "    mkdir /sys/fs/pstore 0750 system log\n"
        "    mount pstore pstore /sys/fs/pstore\n"
        "    setprop sys.usb.controller 13600000.dwc3\n"
        "    setprop sys.usb.configfs 1\n"
        "    setprop service.adb.root 1\n"
        "    setprop sys.usb.config adb\n"
        "    start adbd\n"
    )
    if "mount pstore pstore /sys/fs/pstore" in text:
        return text
    return text.rstrip() + "\n" + addition


def patch_recovery_init_rc(text: str) -> str:
    """Prevent /system/bin/recovery from tearing down adbd via sys.usb.config=none (non-looping no-op)."""
    old_block = (
        "on property:sys.usb.config=none && property:sys.usb.configfs=1\n"
        '    write /config/usb_gadget/g1/UDC "none"\n'
        "    stop adbd\n"
        "    stop fastbootd\n"
        "    setprop sys.usb.ffs.ready 0\n"
        "    rm /config/usb_gadget/g1/configs/b.1/f1\n"
        "    setprop sys.usb.state ${sys.usb.config}"
    )
    new_block = (
        "# Phase 5 bring-up: ignore sys.usb.config=none teardown from stock recovery (no property loop)\n"
        "on property:sys.usb.config=none && property:sys.usb.configfs=1\n"
        "    write /sys/class/usb_notify/usb_control/usb_sl SUNNY_WORK_MODE\n"
        "    start adbd"
    )
    if old_block not in text:
        raise RuntimeError("Could not find sys.usb.config=none configfs block in system/etc/init/hw/init.rc")
    return text.replace(old_block, new_block, 1)


def main() -> int:
    parser = argparse.ArgumentParser(description="Enable root ADB + pstore in SM-G525N recovery ramdisk")
    parser.add_argument("--ramdisk-in", type=Path, required=True)
    parser.add_argument("--ramdisk-out", type=Path, required=True)
    args = parser.parse_args()

    raw_cpio = gzip.decompress(args.ramdisk_in.read_bytes())
    entries = parse_newc_cpio(raw_cpio)

    patched_prop = False
    patched_rc = False
    patched_hw_init = False
    new_entries = []
    for hdr, name, body in entries:
        if name == b"prop.default":
            new_body = patch_prop_default(body.decode("utf-8", errors="replace")).encode("utf-8")
            new_entries.append((hdr, name, new_body))
            patched_prop = True
            print(f"[OK] Patched prop.default ({len(body)}B -> {len(new_body)}B)")
        elif name == b"init.recovery.s5e3830.rc":
            new_body = patch_init_recovery(body.decode("utf-8", errors="replace")).encode("utf-8")
            new_entries.append((hdr, name, new_body))
            patched_rc = True
            print(f"[OK] Patched init.recovery.s5e3830.rc ({len(body)}B -> {len(new_body)}B)")
        elif name == b"system/etc/init/hw/init.rc":
            new_body = patch_recovery_init_rc(body.decode("utf-8", errors="replace")).encode("utf-8")
            new_entries.append((hdr, name, new_body))
            patched_hw_init = True
            print(f"[OK] Patched system/etc/init/hw/init.rc ({len(body)}B -> {len(new_body)}B)")
        else:
            new_entries.append((hdr, name, body))

    if not (patched_prop and patched_rc and patched_hw_init):
        raise RuntimeError(
            f"Missing target files in recovery ramdisk (prop={patched_prop}, rc={patched_rc}, hw_init={patched_hw_init})"
        )

    rebuilt = build_newc_cpio(new_entries)
    args.ramdisk_out.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(args.ramdisk_out, "wb", compresslevel=6) as gz:
        gz.write(rebuilt)
    print(f"[OK] Wrote ADB-enabled recovery ramdisk: {args.ramdisk_out} ({args.ramdisk_out.stat().st_size}B)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
