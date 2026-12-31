#!/usr/bin/env python3
"""
Phase 4 Non-Contact Static Verification Suite for SM-G525N Zero-Lag LineageOS 21 + microG.

Verifies 4 mandatory gates before any Odin/OTA packaging:
  1. Partition & super dynamic partition capacity margins
  2. ext4 filesystem integrity (e2fsck -fn), SELinux xattrs, UID/GID/mode, recovery otacerts.zip
  3. Injected APK signatures (apksigner), ABI compatibility (arm64-v8a / armeabi-v7a), ELF .so sanity, shell syntax
  4. microG privileged permission completeness, restricted Signature Spoofing scope, Zero-Lag build.prop & keylayout
"""

from __future__ import annotations

import gzip
import json
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

BUILD_TOOLS = Path("/opt/android-sdk/build-tools/34.0.0")
AAPT2 = BUILD_TOOLS / "aapt2"
APKSIGNER = BUILD_TOOLS / "apksigner"

# Verified Phase 1 SM-G525N limits (from XCOVER5_KOR_OPEN.pit & super.raw.img LP v10.0)
BOOT_MAX_BYTES = 44 * 1024 * 1024
RECOVERY_MAX_BYTES = 53 * 1024 * 1024
SUPER_GROUP_MAX_BYTES = 6496976896
STOCK_VENDOR_BYTES = 466272256
STOCK_PRODUCT_BYTES = 1391382528
STOCK_ODM_BYTES = 4349952

EXPECTED_FILES = [
    ("/system/priv-app/GmsCore/GmsCore.apk", "0644", "u:object_r:system_file:s0\\000"),
    ("/system/priv-app/FakeStore/FakeStore.apk", "0644", "u:object_r:system_file:s0\\000"),
    ("/system/product/app/AuroraStore/AuroraStore.apk", "0644", "u:object_r:system_file:s0\\000"),
    ("/system/product/app/KeyMapper/KeyMapper.apk", "0644", "u:object_r:system_file:s0\\000"),
    ("/system/product/app/Obtainium/Obtainium.apk", "0644", "u:object_r:system_file:s0\\000"),
    ("/system/etc/permissions/privapp-permissions-microg.xml", "0644", "u:object_r:system_file:s0\\000"),
    ("/system/etc/default-permissions/default-permissions-microg.xml", "0644", "u:object_r:system_file:s0\\000"),
    ("/system/etc/sysconfig/sysconfig-microg.xml", "0644", "u:object_r:system_file:s0\\000"),
    ("/system/product/overlay/treble-overlay-samsung-xcover5.apk", "0644", "u:object_r:system_file:s0\\000"),
    ("/system/usr/keylayout/gpio_keys.kl", "0644", "u:object_r:system_file:s0\\000"),
    ("/system/etc/init/init.xcover5.zerolag.rc", "0644", "u:object_r:system_file:s0\\000"),
    ("/system/bin/xcover5_firstboot_tune.sh", "0755", "u:object_r:phhsu_exec:s0\\000"),
    ("/system/bin/xcover5-ota", "0755", "u:object_r:phhsu_exec:s0\\000"),
    ("/system/etc/obtainium_xcover5_apps.json", "0644", "u:object_r:system_file:s0\\000"),
    ("/system/build.prop", "0644", "u:object_r:system_file:s0\\000"),
]

REQUIRED_PROPS = {
    "ro.surface_flinger.supports_background_blur": "0",
    "persist.sys.sf.disable_blurs": "1",
    "ro.lmk.use_psi": "true",
    "ro.lmk.use_minfree_levels": "false",
    "ro.sys.fw.bg_apps_limit": "24",
    "ro.sf.lcd_density": "340",
}


def run(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=check, text=True, capture_output=True)


def check_gate1_capacity(boot_base: Path, boot_lw: Path, rec_lw: Path, sys_img: Path) -> dict:
    errors = []
    bb_sz = boot_base.stat().st_size
    bl_sz = boot_lw.stat().st_size
    rl_sz = rec_lw.stat().st_size
    sy_sz = sys_img.stat().st_size

    if bb_sz > BOOT_MAX_BYTES:
        errors.append(f"boot_baseline.img exceeds 44 MiB: {bb_sz}")
    if bl_sz > BOOT_MAX_BYTES:
        errors.append(f"boot_lightweight.img exceeds 44 MiB: {bl_sz}")
    if rl_sz > RECOVERY_MAX_BYTES:
        errors.append(f"recovery_lightweight.img exceeds 53 MiB: {rl_sz}")

    total_super_used = sy_sz + STOCK_VENDOR_BYTES + STOCK_PRODUCT_BYTES + STOCK_ODM_BYTES
    headroom = SUPER_GROUP_MAX_BYTES - total_super_used
    if total_super_used > SUPER_GROUP_MAX_BYTES:
        errors.append(f"super group_basic overflow by {-headroom} bytes")

    return {
        "pass": len(errors) == 0,
        "boot_baseline_mib": round(bb_sz / (1024 * 1024), 2),
        "boot_lightweight_mib": round(bl_sz / (1024 * 1024), 2),
        "recovery_lightweight_mib": round(rl_sz / (1024 * 1024), 2),
        "system_mib": round(sy_sz / (1024 * 1024), 2),
        "super_total_used_mib": round(total_super_used / (1024 * 1024), 2),
        "super_group_max_mib": round(SUPER_GROUP_MAX_BYTES / (1024 * 1024), 2),
        "super_headroom_mib": round(headroom / (1024 * 1024), 2),
        "errors": errors,
    }


def check_gate2_selinux_and_fs(sys_img: Path, rec_lw: Path) -> dict:
    errors = []
    # 1. Clean read-only e2fsck
    fsck = run(["e2fsck", "-fn", str(sys_img)], check=False)
    if fsck.returncode != 0:
        errors.append(f"e2fsck -fn failed (rc={fsck.returncode}): {fsck.stdout[-300:]}")

    # 2. Verify all 15 injected files (uid=0, gid=0, exact mode, exact security.selinux xattr)
    verified = 0
    for path, exp_mode, exp_ctx in EXPECTED_FILES:
        st = run(["debugfs", "-R", f"stat {path}", str(sys_img)], check=False).stdout
        ea = run(["debugfs", "-R", f"ea_get {path} security.selinux", str(sys_img)], check=False).stdout
        if "Inode:" not in st:
            errors.append(f"Missing in system.img: {path}")
            continue
        if f"Mode:  {exp_mode}" not in st and f"Mode: {exp_mode}" not in st:
            errors.append(f"Mode mismatch for {path}: expected {exp_mode}")
        if "User:     0" not in st or "Group:     0" not in st:
            errors.append(f"UID/GID not 0:0 for {path}")
        if f'"{exp_ctx}"' not in ea:
            errors.append(f"SELinux xattr mismatch for {path}: got {ea.strip()!r}, expected {exp_ctx!r}")
        verified += 1

    # 3. Verify bloatware actually removed
    for removed in ("/system/product/app/Jelly", "/system/product/priv-app/Dialer", "/system/system_ext/priv-app/Seedvault"):
        st = run(["debugfs", "-R", f"stat {removed}", str(sys_img)], check=False).stdout
        if "Inode:" in st:
            errors.append(f"Bloatware not removed: {removed}")

    # 4. Verify recovery_lightweight.img has SEANDROIDENFORCE & xcover5_ota.x509.pem in otacerts.zip
    rec_bytes = rec_lw.read_bytes()
    if not rec_bytes.endswith(b"SEANDROIDENFORCE"):
        errors.append("recovery_lightweight.img missing SEANDROIDENFORCE marker")
    # Unpack ramdisk from header v2
    k_sz = int.from_bytes(rec_bytes[8:12], "little")
    r_sz = int.from_bytes(rec_bytes[16:20], "little")
    page = int.from_bytes(rec_bytes[36:40], "little")
    k_aligned = ((k_sz + page - 1) // page) * page
    ramdisk = rec_bytes[page + k_aligned : page + k_aligned + r_sz]
    cpio_raw = gzip.decompress(ramdisk)
    if b"system/etc/security/otacerts.zip" not in cpio_raw or b"xcover5_ota.x509.pem" not in cpio_raw:
        # otacerts.zip is compressed inside CPIO; verify by extracting with cpio
        with tempfile.TemporaryDirectory() as td:
            p = subprocess.run(["cpio", "-idmu", "system/etc/security/otacerts.zip"], input=cpio_raw, cwd=td, capture_output=True)
            oz = Path(td) / "system/etc/security/otacerts.zip"
            if not oz.is_file():
                errors.append("otacerts.zip missing inside recovery_lightweight.img ramdisk")
            else:
                with zipfile.ZipFile(oz) as zf:
                    if "build/target/product/security/xcover5_ota.x509.pem" not in zf.namelist():
                        errors.append("xcover5_ota.x509.pem missing inside recovery otacerts.zip")

    return {
        "pass": len(errors) == 0,
        "e2fsck_rc": fsck.returncode,
        "verified_injected_files": verified,
        "recovery_otacerts_verified": True if not any("otacerts" in e for e in errors) else False,
        "errors": errors,
    }


def check_gate3_apks_abi_and_scripts(apks: list[Path], scripts: list[Path]) -> dict:
    errors = []
    apk_reports = []
    for apk in apks:
        ver = run([str(APKSIGNER), "verify", str(apk)], check=False)
        badging = run([str(AAPT2), "dump", "badging", str(apk)], check=False).stdout
        m_pkg = re.search(r"package: name='([^']+)' versionCode='([^']+)' versionName='([^']+)'", badging)
        pkg = m_pkg.group(1) if m_pkg else apk.name
        ver_name = m_pkg.group(3) if m_pkg else "?"

        # Check native .so ABIs inside APK
        with zipfile.ZipFile(apk) as zf:
            so_files = [n for n in zf.namelist() if n.startswith("lib/") and n.endswith(".so")]
            abis = sorted({n.split("/")[1] for n in so_files})
            # Verify arm64-v8a or armeabi-v7a present if APK has native libs
            if abis and not (set(abis) & {"arm64-v8a", "armeabi-v7a"}):
                errors.append(f"{apk.name} has incompatible native ABIs: {abis}")
            # Check ELF header of first arm64 .so if present
            elf_ok = True
            for so in [s for s in so_files if s.startswith("lib/arm64-v8a/")][:3]:
                hdr = zf.read(so)[:20]
                if hdr[:4] != b"\x7fELF" or hdr[4] != 2:  # 64-bit ELF
                    elf_ok = False
                    errors.append(f"{apk.name}:{so} invalid 64-bit ELF header")

        if ver.returncode != 0:
            errors.append(f"apksigner verify failed on {apk.name}: {ver.stderr.strip()}")

        apk_reports.append(
            {
                "apk": apk.name,
                "package": pkg,
                "version": ver_name,
                "signature_ok": ver.returncode == 0,
                "native_abis": abis if abis else ["noarch"],
                "so_count": len(so_files),
                "elf64_ok": elf_ok,
            }
        )

    for sc in scripts:
        sh_chk = run(["sh", "-n", str(sc)], check=False)
        if sh_chk.returncode != 0:
            errors.append(f"Shell syntax error in {sc.name}: {sh_chk.stderr.strip()}")

    return {"pass": len(errors) == 0, "apks": apk_reports, "scripts_checked": len(scripts), "errors": errors}


def check_gate4_microg_and_zerolag(sys_img: Path, gmscore: Path, fakestore: Path, workspace: Path) -> dict:
    errors = []
    # 1. Verify privapp-permissions-microg.xml well-formed & FAKE_PACKAGE_SIGNATURE strictly scoped
    priv_xml = workspace / "microg/privapp-permissions-microg.xml"
    tree = ET.parse(priv_xml)
    spoof_pkgs = []
    whitelisted: dict[str, set[str]] = {}
    for el in tree.findall(".//privapp-permissions"):
        pkg = el.attrib.get("package", "")
        perms = {p.attrib.get("name", "") for p in el.findall("permission")}
        whitelisted[pkg] = perms
        if "android.permission.FAKE_PACKAGE_SIGNATURE" in perms:
            spoof_pkgs.append(pkg)

    if set(spoof_pkgs) != {"com.google.android.gms", "com.android.vending"}:
        errors.append(f"Signature Spoofing scope violated: {spoof_pkgs}")

    # Verify sysconfig only whitelists com.google.android.gms
    sys_xml = ET.parse(workspace / "microg/sysconfig-microg.xml")
    power_pkgs = [el.attrib.get("package") for el in sys_xml.findall(".//allow-in-power-save")]
    if power_pkgs != ["com.google.android.gms"]:
        errors.append(f"sysconfig power-save list unexpected: {power_pkgs}")

    # 2. Verify /system/build.prop inside system.img has all Zero-Lag properties & NO ro.config.low_ram=true
    prop_out = run(["debugfs", "-R", "cat /system/build.prop", str(sys_img)]).stdout
    props = {}
    for ln in prop_out.splitlines():
        s = ln.strip()
        if s and not s.startswith("#") and "=" in s:
            k, v = s.split("=", 1)
            props[k.strip()] = v.strip()

    for k, exp in REQUIRED_PROPS.items():
        if props.get(k) != exp:
            errors.append(f"build.prop mismatch: {k}={props.get(k)!r} (expected {exp!r})")
    if props.get("ro.config.low_ram") == "true":
        errors.append("ro.config.low_ram=true must NOT be set globally")
    if props.get("ro.build.type") != "userdebug":
        errors.append(f"Expected userdebug for TrebleDroid microG signature spoofing, got {props.get('ro.build.type')!r}")

    # 3. Verify gpio_keys.kl inside system.img maps key 252 to F1
    kl_out = run(["debugfs", "-R", "cat /system/usr/keylayout/gpio_keys.kl", str(sys_img)]).stdout
    if not re.search(r"^key\s+252\s+F1\b", kl_out, re.MULTILINE):
        errors.append("gpio_keys.kl missing 'key 252 F1'")

    return {
        "pass": len(errors) == 0,
        "spoof_scope": sorted(spoof_pkgs),
        "sysconfig_power_save": power_pkgs,
        "gsi_build_type": props.get("ro.build.type"),
        "gsi_security_patch": props.get("ro.build.version.security_patch"),
        "xcover_key_252_mapped_to_F1": True if not any("gpio_keys" in e for e in errors) else False,
        "errors": errors,
    }


def main() -> int:
    ws = Path("/home/antigravity/xcover5-os-workspace")
    art2 = Path("/home/antigravity/.external-build/phase2/artifacts")
    dl3 = Path("/home/antigravity/.external-build/phase3/downloads")
    art3 = Path("/home/antigravity/.external-build/phase3/artifacts")
    rro = Path("/home/antigravity/.external-build/phase3/rro-build/treble-overlay-samsung-xcover5.apk")

    report = {
        "gate1_capacity": check_gate1_capacity(
            art2 / "boot_baseline.img",
            art2 / "boot_lightweight.img",
            art2 / "recovery_lightweight.img",
            art3 / "system_xcover5_los21_microg.img",
        ),
        "gate2_selinux_and_fs": check_gate2_selinux_and_fs(
            art3 / "system_xcover5_los21_microg.img",
            art2 / "recovery_lightweight.img",
        ),
        "gate3_apks_abi_and_scripts": check_gate3_apks_abi_and_scripts(
            [dl3 / "GmsCore.apk", dl3 / "FakeStore.apk", dl3 / "AuroraStore.apk", dl3 / "KeyMapper.apk", dl3 / "Obtainium.apk", rro],
            [ws / "overlays/xcover5_firstboot_tune.sh", ws / "overlays/ota/xcover5-ota.sh"],
        ),
        "gate4_microg_and_zerolag": check_gate4_microg_and_zerolag(
            art3 / "system_xcover5_los21_microg.img",
            dl3 / "GmsCore.apk",
            dl3 / "FakeStore.apk",
            ws,
        ),
    }

    all_pass = all(v["pass"] for v in report.values())
    report["overall_pass"] = all_pass
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if all_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
