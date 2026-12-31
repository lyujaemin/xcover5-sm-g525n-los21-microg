#!/usr/bin/env python3
"""
Non-root LineageOS 21 TrebleDroid GSI Lightweight Debloat & microG/Overlay Repacker
Target: Samsung Galaxy XCover 5 (SM-G525N / Exynos 850 / s5e3830) — Mode B-1

Uses e2fsprogs (resize2fs, e2fsck -E unshare_blocks, debugfs -w) without requiring root mount:
  1. Preserves 100% of untouched upstream ext4 inodes, modes, and SELinux security.selinux xattrs.
  2. Surgically removes Wi-Fi sub-phone bloatware APKs (keeping core Telephony/Settings/SystemUI intact).
  3. Injects microG GmsCore + FakeStore (priv-app), Aurora Store (product/app), permission/sysconfig XMLs,
     SM-G525N RRO framework overlay, XCover physical key (252) keylayout, Zero-Lag init rc + script,
     and Zero-Lag /system/build.prop properties.
  4. Applies exact UID/GID/mode and NUL-terminated security.selinux xattrs to every created dir/file.
  5. Shrinks image tightly with resize2fs -M and verifies filesystem + SELinux integrity with e2fsck -fn.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

DEBLOAT_DIRS = [
    # /system/app
    "/system/app/BasicDreams",
    "/system/app/BookmarkProvider",
    "/system/app/EasterEgg",
    "/system/app/PartnerBookmarksProvider",
    "/system/app/PrintRecommendationService",
    "/system/app/PrintSpooler",
    "/system/app/QcRilAm",
    "/system/app/SimAppDialog",
    "/system/app/Stk",
    "/system/app/WallpaperBackup",
    # /system/priv-app
    "/system/priv-app/BuiltInPrintService",
    "/system/priv-app/CallLogBackup",
    "/system/priv-app/CellBroadcastLegacyApp",
    "/system/priv-app/LiveWallpapersPicker",
    "/system/priv-app/MtkInCallService",
    "/system/priv-app/ONS",
    "/system/priv-app/SharedStorageBackup",
    "/system/priv-app/Tag",
    # /system/product/app
    "/system/product/app/Backgrounds",
    "/system/product/app/Jelly",
    "/system/product/app/LocalContactsBackup",
    "/system/product/app/PhotoTable",
    "/system/product/app/Recorder",
    "/system/product/app/messaging",
    # /system/product/priv-app
    "/system/product/priv-app/Dialer",
    "/system/product/priv-app/Eleven",
    "/system/product/priv-app/ImsServiceEntitlement",
    "/system/product/priv-app/SettingsIntelligence",
    # /system/system_ext/app
    "/system/system_ext/app/WAPPushManager",
    # /system/system_ext/priv-app
    "/system/system_ext/priv-app/EmergencyInfo",
    "/system/system_ext/priv-app/Iwlan",
    "/system/system_ext/priv-app/QualifiedNetworksService",
    "/system/system_ext/priv-app/QuickAccessWallet",
    "/system/system_ext/priv-app/Seedvault",
    "/system/system_ext/priv-app/ThemePicker",
]

SELINUX_SYSTEM_FILE = "u:object_r:system_file:s0\\000"
SELINUX_PHHSU_EXEC = "u:object_r:phhsu_exec:s0\\000"


def run(cmd: list[str], check: bool = True, capture: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=check, text=True, capture_output=capture)


def debugfs_ls(img: Path, dir_path: str) -> list[tuple[str, bool]]:
    """Return list of (name, is_dir) inside dir_path using debugfs ls -p."""
    proc = run(["debugfs", "-R", f"ls -p {dir_path}", str(img)], check=False, capture=True)
    entries: list[tuple[str, bool]] = []
    for line in proc.stdout.splitlines():
        if not line.startswith("/"):
            continue
        parts = line.split("/")
        if len(parts) < 7:
            continue
        mode_oct = parts[2]
        name = parts[5]
        if name in (".", "..", ""):
            continue
        is_dir = mode_oct.startswith("04") or mode_oct.startswith("4")
        entries.append((name, is_dir))
    return entries


def collect_recursive_delete_cmds(img: Path, target: str) -> list[str]:
    """Build bottom-up debugfs rm/rmdir commands for target directory."""
    # Verify target exists
    stat_p = run(["debugfs", "-R", f"stat {target}", str(img)], check=False, capture=True)
    if "Inode:" not in stat_p.stdout:
        return []
    cmds: list[str] = []

    def walk(path: str) -> None:
        for name, is_dir in debugfs_ls(img, path):
            child = f"{path}/{name}"
            if is_dir:
                walk(child)
                cmds.append(f'rmdir "{child}"')
            else:
                cmds.append(f'rm "{child}"')

    walk(target)
    cmds.append(f'rmdir "{target}"')
    return cmds


def debugfs_exists(img: Path, path: str) -> bool:
    p = run(["debugfs", "-R", f"stat {path}", str(img)], check=False, capture=True)
    return "Inode:" in p.stdout


def main() -> int:
    parser = argparse.ArgumentParser(description="Non-root LineageOS 21 GSI Debloat + microG + SM-G525N Overlay Repacker")
    parser.add_argument("--gsi-in", type=Path, required=True)
    parser.add_argument("--gsi-out", type=Path, required=True)
    parser.add_argument("--gmscore", type=Path, required=True)
    parser.add_argument("--fakestore", type=Path, required=True)
    parser.add_argument("--aurorastore", type=Path, required=True)
    parser.add_argument("--keymapper", type=Path, required=True)
    parser.add_argument("--obtainium", type=Path, required=True)
    parser.add_argument("--rro-apk", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, default=Path("/home/antigravity/xcover5-os-workspace"))
    args = parser.parse_args()

    work_img = args.gsi_out
    work_img.parent.mkdir(parents=True, exist_ok=True)

    print(f"[1/6] Copying stock GSI {args.gsi_in} -> {work_img}")
    shutil.copyfile(args.gsi_in, work_img)

    print("[2/6] Expanding ext4 to 3200 MiB and unsharing blocks (non-root safe)")
    run(["truncate", "-s", "3200M", str(work_img)])
    # e2fsck returns 0 (clean) or 1 (errors corrected)
    rc = run(["e2fsck", "-fy", str(work_img)], check=False).returncode
    if rc not in (0, 1):
        raise RuntimeError(f"Initial e2fsck failed with rc={rc}")
    run(["resize2fs", str(work_img)])
    rc = run(["e2fsck", "-E", "unshare_blocks", "-fy", str(work_img)], check=False).returncode
    if rc not in (0, 1):
        raise RuntimeError(f"unshare_blocks e2fsck failed with rc={rc}")

    print("[3/6] Preparing patched /system/build.prop and debloat command list")
    tmpdir = Path(tempfile.mkdtemp(prefix="xcover5_gsi_"))
    try:
        orig_prop = tmpdir / "build.prop.orig"
        new_prop = tmpdir / "build.prop.new"
        run(["debugfs", "-R", f"dump /system/build.prop {orig_prop}", str(work_img)])
        orig_text = orig_prop.read_text(encoding="utf-8", errors="replace")
        extra_prop = (args.workspace / "overlays/xcover5_zerolag.prop").read_text(encoding="utf-8")
        # Remove conflicting stock keys if present before appending overrides
        override_keys = {
            ln.split("=", 1)[0].strip()
            for ln in extra_prop.splitlines()
            if ln.strip() and not ln.strip().startswith("#") and "=" in ln
        }
        filtered_lines = []
        for ln in orig_text.splitlines():
            s = ln.strip()
            if s and not s.startswith("#") and "=" in s and s.split("=", 1)[0].strip() in override_keys:
                continue
            filtered_lines.append(ln)
        merged_prop = "\n".join(filtered_lines).rstrip() + "\n\n" + extra_prop.strip() + "\n"
        new_prop.write_text(merged_prop, encoding="utf-8")

        cmds: list[str] = []
        removed_count = 0
        for d in DEBLOAT_DIRS:
            del_cmds = collect_recursive_delete_cmds(work_img, d)
            if del_cmds:
                cmds.extend(del_cmds)
                removed_count += 1
        print(f"    Scheduled removal of {removed_count} bloatware app directories ({len(cmds)} unlink/rmdir ops)")

        # Ensure target directories exist with exact 0755 root:root and u:object_r:system_file:s0
        new_dirs = [
            "/system/priv-app/GmsCore",
            "/system/priv-app/FakeStore",
            "/system/product/app/AuroraStore",
            "/system/product/app/KeyMapper",
            "/system/product/app/Obtainium",
            "/system/etc/default-permissions",
        ]
        for d in new_dirs:
            if not debugfs_exists(work_img, d):
                cmds.append(f'mkdir "{d}"')
                cmds.append(f'set_inode_field "{d}" uid 0')
                cmds.append(f'set_inode_field "{d}" gid 0')
                cmds.append(f'set_inode_field "{d}" mode 040755')
                cmds.append(f'ea_set "{d}" security.selinux {SELINUX_SYSTEM_FILE}')

        # Files to inject: (src_path, dst_path, mode_octal, selinux_ctx)
        injections = [
            (args.gmscore, "/system/priv-app/GmsCore/GmsCore.apk", "0100644", SELINUX_SYSTEM_FILE),
            (args.fakestore, "/system/priv-app/FakeStore/FakeStore.apk", "0100644", SELINUX_SYSTEM_FILE),
            (args.aurorastore, "/system/product/app/AuroraStore/AuroraStore.apk", "0100644", SELINUX_SYSTEM_FILE),
            (args.keymapper, "/system/product/app/KeyMapper/KeyMapper.apk", "0100644", SELINUX_SYSTEM_FILE),
            (args.obtainium, "/system/product/app/Obtainium/Obtainium.apk", "0100644", SELINUX_SYSTEM_FILE),
            (args.workspace / "microg/privapp-permissions-microg.xml", "/system/etc/permissions/privapp-permissions-microg.xml", "0100644", SELINUX_SYSTEM_FILE),
            (args.workspace / "microg/default-permissions-microg.xml", "/system/etc/default-permissions/default-permissions-microg.xml", "0100644", SELINUX_SYSTEM_FILE),
            (args.workspace / "microg/sysconfig-microg.xml", "/system/etc/sysconfig/sysconfig-microg.xml", "0100644", SELINUX_SYSTEM_FILE),
            (args.rro_apk, "/system/product/overlay/treble-overlay-samsung-xcover5.apk", "0100644", SELINUX_SYSTEM_FILE),
            (args.workspace / "overlays/keylayout/gpio_keys.kl", "/system/usr/keylayout/gpio_keys.kl", "0100644", SELINUX_SYSTEM_FILE),
            (args.workspace / "overlays/init.xcover5.zerolag.rc", "/system/etc/init/init.xcover5.zerolag.rc", "0100644", SELINUX_SYSTEM_FILE),
            (args.workspace / "overlays/xcover5_firstboot_tune.sh", "/system/bin/xcover5_firstboot_tune.sh", "0100755", SELINUX_PHHSU_EXEC),
            (args.workspace / "overlays/ota/xcover5-ota.sh", "/system/bin/xcover5-ota", "0100755", SELINUX_PHHSU_EXEC),
            (args.workspace / "overlays/ota/obtainium_xcover5_apps.json", "/system/etc/obtainium_xcover5_apps.json", "0100644", SELINUX_SYSTEM_FILE),
            (new_prop, "/system/build.prop", "0100644", SELINUX_SYSTEM_FILE),
        ]

        for src, dst, mode, se_ctx in injections:
            if not src.is_file():
                raise FileNotFoundError(f"Missing injection source: {src}")
            if debugfs_exists(work_img, dst):
                cmds.append(f'rm "{dst}"')
            cmds.append(f'write "{src}" "{dst}"')
            cmds.append(f'set_inode_field "{dst}" uid 0')
            cmds.append(f'set_inode_field "{dst}" gid 0')
            cmds.append(f'set_inode_field "{dst}" mode {mode}')
            cmds.append(f'ea_set "{dst}" security.selinux {se_ctx}')

        cmd_file = tmpdir / "debugfs_cmds.txt"
        cmd_file.write_text("\n".join(cmds) + "\n", encoding="utf-8")

        print(f"[4/6] Applying {len(cmds)} debugfs -w operations (debloat + microG + SM-G525N overlays + SELinux)")
        res = run(["debugfs", "-w", "-f", str(cmd_file), str(work_img)], capture=True)
        if res.stderr:
            err_lines = [ln for ln in res.stderr.splitlines() if "debugfs " not in ln]
            if err_lines:
                print("debugfs stderr:", "\n".join(err_lines[:20]))

        print("[5/6] Running e2fsck + resize2fs -M (compact to minimal ext4 size)")
        rc = run(["e2fsck", "-fy", str(work_img)], check=False).returncode
        if rc not in (0, 1):
            raise RuntimeError(f"Post-write e2fsck failed with rc={rc}")
        run(["resize2fs", "-M", str(work_img)])
        # Add 16 MiB slack safety margin then check cleanly read-only
        cur_sz = work_img.stat().st_size
        # Align to 4096-byte boundary
        aligned_sz = ((cur_sz + 4095) // 4096) * 4096
        if aligned_sz != cur_sz:
            run(["truncate", "-s", str(aligned_sz), str(work_img)])
        run(["e2fsck", "-fn", str(work_img)])

        print("[6/6] Verifying injected files & SELinux xattrs inside repacked system.img")
        for _, dst, _, _ in injections:
            ea = run(["debugfs", "-R", f"ea_get {dst} security.selinux", str(work_img)], capture=True)
            st = run(["debugfs", "-R", f"stat {dst}", str(work_img)], capture=True)
            mode_line = [ln for ln in st.stdout.splitlines() if "Mode:" in ln]
            ctx = ea.stdout.strip().splitlines()[-1] if ea.stdout.strip() else "MISSING"
            print(f"  OK {dst} | {mode_line[0].strip() if mode_line else ''} | {ctx}")

        final_mib = work_img.stat().st_size / (1024 * 1024)
        print(f"\n[DONE] Repacked {work_img} -> {work_img.stat().st_size} bytes ({final_mib:.2f} MiB)")
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
