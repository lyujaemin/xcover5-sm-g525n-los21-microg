# Core Final Build Binaries (`SM-G525N` BIT `K` / `G525NKXSKEZL3`)

This orphan `artifacts` branch stores the core compiled & packaged binary deliverables (<100 MB each) so the `main` branch stays 100% pure source/config/scripts (`RULES.md` Rule 1).

> **⚠️ Anti-Rollback Warning:** All binaries are for **Samsung Galaxy XCover 5 (`SM-G525N`) BIT `K` (`RP SWREV 0x14`)** only. Never downgrade bootloader binaries.

## Included Binaries (`binaries/`)
- `1_SM-G525N_K_boot_baseline_v1.1.tar` (21 MB) — Baseline stock-config Linux `5.10.246` kernel (`SignerVer03`)
- `2_SM-G525N_K_vbmeta_disabled_v1.1.tar` (20 KB) — Stock `vbmeta.img` + `vbmeta_system.img` patched in-place (`flags=3`, `SignerVer03` preserved)
- `3_SM-G525N_K_boot_recovery_lightweight_v1.1.tar` (55 MB) — Lightweight kernel + custom OTA-cert Recovery (verified booting Recovery on real SM-G525N)
- `5_SM-G525N_K_boot_recovery_diag_v1.3.tar` (55 MB) — Lightweight kernel with `avb`/`product`-patched `fstab.s5e3830`
- `7_SM-G525N_K_stock_boot_rec_v1.5.tar` (55 MB) — Unmodified stock Samsung kernel + patched `fstab.s5e3830` + `v1.1` Recovery
- `Image_lightweight_5.10.246-xcover5-zerolag.gz` (20 MB) — Compiled lightweight kernel binary (`5.10.246-xcover5-zerolag`)
- `treble-overlay-samsung-xcover5.apk` (8.4 KB) — Signed API 34 static Framework RRO (`NT36525` LCD)
- `xcover5_ota_kernel_v1.0_signed.zip` (21 MB) — AOSP whole-file RSA-2048 signed kernel OTA package
- `SHA256SUMS_RELEASE.txt` — Verified SHA-256 checksums for all assets above + 3.5 GB `v1.2` `super.img` AP tar

## Large System Images (>100 MB GitHub File Limit)
- `4_SM-G525N_K_AP_los21_microg_v1.2.tar` (3.5 GB, SHA-256 `95df4ac448f66fe56194626c29f88c7b467a03eade32b0682de7ca9915ecec73`)
- `4_SM-G525N_K_los21_microg_full_ota_v1.0_signed.zip` (1.41 GB)
- Available in Google Drive folder: https://drive.google.com/drive/folders/1ozCToPauNvN8OMIjISO8W3I8jsuTE9gy
