#!/usr/bin/env python3
"""
AOSP Whole-File Signed Recovery OTA ZIP Builder for Samsung SM-G525N.

Packages boot.img and/or compressed system.img.gz with a self-verifying
META-INF/com/google/android/update-binary shell updater and signs the entire ZIP
using Android's whole-file RSA-SHA256 PKCS#7/CMS EOCD footer format (verified by
SM-G525N recovery_lightweight.img against /system/etc/security/otacerts.zip).

Usage:
  python3 build_ota_zip.py \\
    --key /path/to/xcover5_ota.pem \\
    --cert /path/to/xcover5_ota.x509.pem \\
    --boot boot_lightweight.img \\
    [--system system_xcover5_los21_microg.img] \\
    --out xcover5_ota_v1.0.zip
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import shutil
import struct
import subprocess
import tempfile
import zipfile
from pathlib import Path

EOCD_SIG = b"PK\x05\x06"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(4 * 1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def make_update_binary(has_boot: bool, has_system: bool, boot_sha: str, sys_gz_sha: str) -> bytes:
    script = f"""#!/sbin/sh
# XCover 5 (SM-G525N) Self-Verifying Recovery OTA Updater (PC-Free)
# Arguments passed by recovery: $1=api_version $2=outfd $3=zipfile
OUTFD="$2"
ZIPFILE="$3"
TMPDIR="/tmp/xcover5_ota"

ui_print() {{
    echo "ui_print $1" > "/proc/self/fd/$OUTFD"
    echo "ui_print" > "/proc/self/fd/$OUTFD"
}}

abort() {{
    ui_print "ERROR: $1"
    rm -rf "$TMPDIR"
    exit 1
}}

ui_print "=============================================="
ui_print "  SM-G525N Zero-Lag LineageOS 21 OTA Updater  "
ui_print "=============================================="

# Safety guard: verify device is Exynos 850 / xcover5
DEV=$(getprop ro.product.vendor.device || getprop ro.product.device)
ui_print "Detected device: ${{DEV:-unknown}}"
case "$DEV" in
    xcover5*|G525*) ;;
    "") ui_print "Warning: device prop empty in recovery, continuing..." ;;
    *) abort "Device mismatch ($DEV != xcover5)!" ;;
esac

rm -rf "$TMPDIR"
mkdir -p "$TMPDIR"
"""
    if has_boot:
        script += f"""
ui_print "[1/2] Extracting & verifying boot.img..."
unzip -o "$ZIPFILE" boot.img -d "$TMPDIR" >/dev/null || abort "Failed to extract boot.img"
ACTUAL_BOOT_SHA=$(sha256sum "$TMPDIR/boot.img" | awk '{{print $1}}')
[ "$ACTUAL_BOOT_SHA" = "{boot_sha}" ] || abort "boot.img SHA-256 mismatch!"
BOOT_DEV="/dev/block/by-name/boot"
[ -e "$BOOT_DEV" ] || BOOT_DEV="/dev/block/platform/13500000.dwmmc0/by-name/boot"
[ -e "$BOOT_DEV" ] || abort "boot block device not found!"
ui_print "Flashing boot.img -> $BOOT_DEV..."
dd if="$TMPDIR/boot.img" of="$BOOT_DEV" bs=4096 || abort "Failed to write boot.img"
sync
rm -f "$TMPDIR/boot.img"
ui_print "boot.img updated cleanly!"
"""
    if has_system:
        script += f"""
ui_print "[2/2] Extracting & verifying system.img.gz..."
unzip -o "$ZIPFILE" system.img.gz -d "$TMPDIR" >/dev/null || abort "Failed to extract system.img.gz"
ACTUAL_SYS_SHA=$(sha256sum "$TMPDIR/system.img.gz" | awk '{{print $1}}')
[ "$ACTUAL_SYS_SHA" = "{sys_gz_sha}" ] || abort "system.img.gz SHA-256 mismatch!"
SYS_DEV="/dev/block/mapper/system"
[ -e "$SYS_DEV" ] || abort "Dynamic logical partition $SYS_DEV not mapped!"
umount /system 2>/dev/null || true
umount /system_root 2>/dev/null || true
ui_print "Streaming decompressed system.img -> $SYS_DEV (this takes 1-2 min)..."
gzip -dc "$TMPDIR/system.img.gz" | dd of="$SYS_DEV" bs=1048576 || abort "Failed to write system.img"
sync
rm -f "$TMPDIR/system.img.gz"
ui_print "system.img updated cleanly (user /data preserved)!"
"""
    script += """
rm -rf "$TMPDIR"
ui_print "Update complete! Rebooting into updated OS..."
exit 0
"""
    return script.encode("utf-8")


def sign_whole_file_zip(unsigned_zip: Path, key_pem: Path, cert_pem: Path, out_zip: Path) -> None:
    """
    Append Android Recovery whole-file PKCS#7/CMS DER signature inside ZIP EOCD comment
    following AOSP signapk / bootable/recovery/otautil/verifier.cpp specification:
      - Signed region: bytes [0 .. len(unsigned_zip) - 2] (everything up to and excluding comment_len)
      - New EOCD comment: <DER PKCS#7 SignedData> + <6-byte footer: sig_start_from_end (u16 LE), 0xFFFF, comment_size (u16 LE)>
    """
    raw = unsigned_zip.read_bytes()
    eocd_pos = raw.rfind(EOCD_SIG)
    if eocd_pos == -1 or len(raw) - eocd_pos != 22:
        raise ValueError("Unsigned ZIP must have a standard 22-byte EOCD with 0-byte comment")

    # Data hashed by Android verifier is everything BEFORE the 2-byte comment length field
    # Wait: per AOSP Verifier::VerifyWholeFile, signed_len = file_size - comment_size - 2
    signed_data = raw[:-2]

    with tempfile.TemporaryDirectory(prefix="xcover5_sign_") as td:
        td_path = Path(td)
        data_file = td_path / "payload.bin"
        sig_der_file = td_path / "sig.der"
        data_file.write_bytes(signed_data)

        # Generate detached CMS/PKCS#7 SignedData (SHA-256, RSA, noattr for AOSP verifier compatibility)
        subprocess.run(
            [
                "openssl",
                "cms",
                "-sign",
                "-binary",
                "-in",
                str(data_file),
                "-signer",
                str(cert_pem),
                "-inkey",
                str(key_pem),
                "-md",
                "sha256",
                "-noattr",
                "-outform",
                "DER",
                "-out",
                str(sig_der_file),
            ],
            check=True,
        )
        sig_der = sig_der_file.read_bytes()

        # Verify our detached signature immediately against cert_pem
        subprocess.run(
            [
                "openssl",
                "cms",
                "-verify",
                "-binary",
                "-inform",
                "DER",
                "-in",
                str(sig_der_file),
                "-content",
                str(data_file),
                "-noverify",
                "-certfile",
                str(cert_pem),
                "-out",
                "/dev/null",
            ],
            check=True,
            stderr=subprocess.DEVNULL,
        )

    # Android Recovery footer: 6 bytes at very end of comment
    # comment = sig_der + pack("<HHH", sig_start_from_end, 0xFFFF, comment_size)
    comment_size = len(sig_der) + 6
    if comment_size > 0xFFFF:
        raise ValueError(f"Signature comment too large: {comment_size}")
    sig_start_from_end = comment_size  # signature starts at (eof - comment_size)
    footer = struct.pack("<HHH", sig_start_from_end, 0xFFFF, comment_size)
    comment = sig_der + footer

    signed_zip_bytes = signed_data + struct.pack("<H", comment_size) + comment
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    out_zip.write_bytes(signed_zip_bytes)
    print(f"[OK] Signed AOSP whole-file OTA ZIP: {out_zip} ({len(signed_zip_bytes)} bytes, CMS DER={len(sig_der)}B)")


def verify_whole_file_zip(signed_zip: Path, cert_pem: Path) -> None:
    raw = signed_zip.read_bytes()
    if len(raw) < 28:
        raise ValueError("File too small")
    sig_start_from_end, magic_ffff, comment_size = struct.unpack_from("<HHH", raw, len(raw) - 6)
    if magic_ffff != 0xFFFF:
        raise ValueError(f"Missing AOSP 0xFFFF footer magic (got {hex(magic_ffff)})")
    eocd_comment_len = struct.unpack_from("<H", raw, len(raw) - comment_size - 2)[0]
    if eocd_comment_len != comment_size:
        raise ValueError(f"EOCD comment_len mismatch: {eocd_comment_len} != {comment_size}")
    signed_data = raw[: len(raw) - comment_size - 2]
    sig_der = raw[len(raw) - sig_start_from_end : len(raw) - 6]

    with tempfile.TemporaryDirectory(prefix="xcover5_ver_") as td:
        td_path = Path(td)
        p = td_path / "payload.bin"
        s = td_path / "sig.der"
        p.write_bytes(signed_data)
        s.write_bytes(sig_der)
        subprocess.run(
            [
                "openssl",
                "cms",
                "-verify",
                "-binary",
                "-inform",
                "DER",
                "-in",
                str(s),
                "-content",
                str(p),
                "-noverify",
                "-certfile",
                str(cert_pem),
                "-out",
                "/dev/null",
            ],
            check=True,
        )
    print(f"[VERIFIED] Whole-file AOSP RSA-SHA256 signature PASSED for {signed_zip.name}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build & whole-file sign AOSP Recovery OTA ZIP for SM-G525N")
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--cert", type=Path, required=True)
    parser.add_argument("--boot", type=Path, help="Optional boot.img to include")
    parser.add_argument("--system", type=Path, help="Optional raw system.img to compress & include")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    if not args.boot and not args.system:
        parser.error("Provide at least one of --boot or --system")

    with tempfile.TemporaryDirectory(prefix="xcover5_ota_") as td:
        td_path = Path(td)
        boot_sha = sha256_file(args.boot) if args.boot else ""
        sys_gz_path = None
        sys_gz_sha = ""
        if args.system:
            sys_gz_path = td_path / "system.img.gz"
            print(f"[COMPRESS] Compressing {args.system.name} -> system.img.gz (level 4)...")
            with args.system.open("rb") as src, gzip.open(sys_gz_path, "wb", compresslevel=4) as dst:
                shutil.copyfileobj(src, dst, length=4 * 1024 * 1024)
            sys_gz_sha = sha256_file(sys_gz_path)
            print(f"           system.img.gz size={sys_gz_path.stat().st_size/(1024*1024):.2f} MiB sha256={sys_gz_sha}")

        unsigned_zip = td_path / "unsigned.zip"
        update_bin = make_update_binary(bool(args.boot), bool(args.system), boot_sha, sys_gz_sha)

        with zipfile.ZipFile(unsigned_zip, "w", compression=zipfile.ZIP_STORED) as zf:
            zi = zipfile.ZipInfo("META-INF/com/google/android/update-binary", date_time=(2026, 12, 29, 0, 0, 0))
            zi.external_attr = 0o100755 << 16
            zf.writestr(zi, update_bin, compress_type=zipfile.ZIP_DEFLATED)
            if args.boot:
                zf.write(args.boot, arcname="boot.img", compress_type=zipfile.ZIP_DEFLATED)
            if sys_gz_path:
                # Already gzip-compressed; store directly for fast recovery unzip
                zf.write(sys_gz_path, arcname="system.img.gz", compress_type=zipfile.ZIP_STORED)

        sign_whole_file_zip(unsigned_zip, args.key, args.cert, args.out)
        verify_whole_file_zip(args.out, args.cert)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
