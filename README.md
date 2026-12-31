# Samsung Galaxy XCover 5 (`SM-G525N`) — Ultra-Lightweight Zero-Lag LineageOS 21 + microG Workspace

> **Target Device:** Samsung Galaxy XCover 5 Korea (`SM-G525N`, Exynos 850 / `s5e3830`, Mali-G52 MP1, 4GB RAM)  
> **Verified Stock Base:** `G525NKXSKEZL3` (Android 14 / One UI 6.1, `KOO`, SW REV / BIT **`K`** = `0x14`, Linux **`5.10.246-android13-4`**)  
> **Architecture:** Track A (Stock Android 14 `vendor` + Lightweight LineageOS 21 TrebleDroid GSI + microG + Custom Kernel + `SM-G525N` Overlays), modularized for Mode B-2 / Track B full native port  
> **Current Status:** Phases 0–4 completed & statically verified (`overall_pass: true`); Phase 5 real-device bring-up in progress (see [BRINGUP_DIAGNOSIS.md](./BRINGUP_DIAGNOSIS.md) for exact test matrix & root-cause analysis).

---

## ⚠️ Mandatory Anti-Rollback Warning (`SM-G525N` SW REV / BIT `K`)

All binary artifacts in this release are built against **`G525NKXSKEZL3` (BIT `K` / `RP SWREV 0x14`)**.  
Never flash BIT `K` images onto a device upgraded to BIT `L` or higher, and never downgrade bootloader binaries via Odin. To return to stock One UI 6.1 at any time, flash the 4 official `G525NKXSKEZL3` files (`BL`, `AP`, `CP`, `CSC`) in Odin with `Re-Partition` unchecked.

---

## Repository Structure

| Path | Description |
| :--- | :--- |
| [PLAN.md](./PLAN.md) | Phase 0–6 roadmap, Mode B Hybrid strategy (B-1 GSI repack → B-2 CI full build), acceptance criteria |
| [RULES.md](./RULES.md) | Governance rules (workspace isolation, approval gates, no device flashing, evidence-first debugging) |
| [DEVICESPEC.md](./DEVICESPEC.md) | Evidence-verified `SM-G525N` hardware, partition table (`PIT`), LP `super`, `fstab`, HALs, kernel toolchain |
| [FLASHING_GUIDE.md](./FLASHING_GUIDE.md) | Step-by-step Windows Odin manual flashing, SHA-256 verification, Key Mapper / Obtainium / rollback guide |
| [BRINGUP_DIAGNOSIS.md](./BRINGUP_DIAGNOSIS.md) | **Phase 5 real-device bring-up test log (`v1.0`–`v1.5`), verified findings, and remaining boot blockers for review** |
| [kernel-config/](./kernel-config/) | `xcover5_lightweight.fragment` & `config_diff_baseline_vs_lightweight.txt` (Linux `5.10.246`) |
| [patches/kernel/](./patches/kernel/) | `0001-xcover5-zram-lz4-and-schedutil-2ms.patch` (`lz4` default zRAM + 2ms `schedutil` rate limit) |
| [patches/system/](./patches/system/) | Mode B-2 / Track B full-build modules (`lightweight.mk`, `Android.bp`, `WITH_DEXPREOPT=true`) |
| [microg/](./microg/) | Audited `privapp-permissions-microg.xml`, `default-permissions-microg.xml`, minimal `sysconfig-microg.xml` |
| [overlays/](./overlays/) | Static API 34 RRO (`NT36525` LCD), `gpio_keys.kl` (`key 252 F1`), `xcover5_zerolag.prop`, `init.xcover5.zerolag.rc`, `xcover5_firstboot_tune.sh`, PC-free OTA (`xcover5-ota.sh`, `obtainium_xcover5_apps.json`, public OTA X.509 cert) |
| [scripts/](./scripts/) | All reproducible Python/Bash build, unpack, repack, LP `super.img`, OTA signing, static verification, and GitHub Actions B-2 CI (`ci-b2-build-los21-gsi.yml`) scripts |
| [logs/](./logs/) | `phase4_static_verification.json`, `lp_metadata_stock.json`, `super_v1.2_lp_metadata.json`, and `PHASE4_SHA256SUMS*.txt` |

---

## Core Optimization & Feature Summary

1. **System Diet & microG (Zero GApps):**
   - Removed 35 unnecessary/bloatware packages from `lineage-21.0-20261220-UNOFFICIAL-arm64_bvN` (`3,082.84 MiB`, **972.98 MiB** smaller than stock `system.img`).
   - Restricted Signature Spoofing (`FAKE_PACKAGE_SIGNATURE` limited to `com.google.android.gms` & `com.android.vending` priv-apps), `GmsCore` + `FakeStore` `v0.3.19.252432`, `Aurora Store` `4.8.6`, and `sysconfig` Doze exemption limited strictly to `com.google.android.gms`.
2. **4GB RAM & Single-Core Mali-G52 MP1 Zero-Lag Architecture:**
   - Disabled background blur (`ro.surface_flinger.supports_background_blur=0`, `persist.sys.sf.disable_blurs=1`), set first-boot animation scale `0.5x`.
   - Switched from Samsung minfree to PSI-based LMKD (`ro.lmk.use_psi=true`, `max_cached_processes=24`, avoided blunt `ro.config.low_ram=true`), kernel zRAM default `lz4` + `swappiness=100` + `kyber` I/O.
3. **Customizable XCover Physical Button (`KEY_HOT` / scancode `252`):**
   - Mapped `key 252` to conflict-free `F1` in [overlays/keylayout/gpio_keys.kl](./overlays/keylayout/gpio_keys.kl) + preinstalled FOSS `Key Mapper` (`v4.7.3-foss`).
4. **PC-Free Update Architecture:**
   - Apps & microG: `Aurora Store` + `Obtainium` (`v1.7.4`) + 1-tap [obtainium_xcover5_apps.json](./overlays/ota/obtainium_xcover5_apps.json).
   - Kernel/OS OTA: Custom RSA-2048 OTA public cert injected into `recovery` `otacerts.zip` + [xcover5-ota.sh](./overlays/ota/xcover5-ota.sh) (private signing keys are intentionally excluded from this repository).
5. **Custom Linux `5.10.246` Kernel (`exynos850-xcover5kx_defconfig`):**
   - Compiled with exact stock-matched AOSP `clang-r450784e` (`14.0.7` build `8508608`, `LLVM=1`).
   - Stripped `DEFEX`, `FIVE`, `PROCA`, `KNOX_NCM`, `DEBUG_INFO`, `KPROBES`, `SCSC_WIFILOGGER` while preserving `PSTORE`/`ramoops`, `PSI`, `BPF`, `ZRAM`, and `SEC_INPUT_BOOSTER_SLSI`.

---

## Release Binaries & Large Artifacts

- **GitHub `artifacts` branch (`binaries/`):** Contains all core compiled & packaged deliverables (<100 MB each) — `1_SM-G525N_K_boot_baseline_v1.1.tar`, `2_SM-G525N_K_vbmeta_disabled_v1.1.tar`, `3_SM-G525N_K_boot_recovery_lightweight_v1.1.tar`, `5_SM-G525N_K_boot_recovery_diag_v1.3.tar`, `7_SM-G525N_K_stock_boot_rec_v1.5.tar`, `Image_lightweight_5.10.246-xcover5-zerolag.gz`, `treble-overlay-samsung-xcover5.apk`, `xcover5_ota_kernel_v1.0_signed.zip`, and `SHA256SUMS_RELEASE.txt` (kept on an orphan `artifacts` branch so `main` remains 100% pure source/config/scripts).
- **Large System Images (>100 MB GitHub file limit):**
  - `4_SM-G525N_K_AP_los21_microg_v1.2.tar` (3.5 GB, SHA-256 `95df4ac448f66fe56194626c29f88c7b467a03eade32b0682de7ca9915ecec73`) and `4_SM-G525N_K_los21_microg_full_ota_v1.0_signed.zip` (1.41 GB) are stored in the project Google Drive folder (`SM-G525N_ZeroLag_v1.0`: `https://drive.google.com/drive/folders/1ozCToPauNvN8OMIjISO8W3I8jsuTE9gy`) and are 100% reproducible from [scripts/repack_gsi_xcover5.py](./scripts/repack_gsi_xcover5.py) and [scripts/build_super_img.py](./scripts/build_super_img.py).
