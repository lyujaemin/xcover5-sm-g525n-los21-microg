# BRINGUP_DIAGNOSIS.md — Phase 5 Real-Device Bring-up Log & Root-Cause Review (`SM-G525N`)

> **Date:** 2026-12-31  
> **Device:** Samsung Galaxy XCover 5 Korea (`SM-G525N`, BIT `K` / `G525NKXSKEZL3`, `OEM LOCK: OFF(U)`)  
> **Purpose:** Evidence-first record of every real-device flash test (`v1.0`–`v1.5`), what is proven working, and the exact remaining technical suspects for why normal Android OS boot fails (black screen) even when Recovery & Download Mode work.

---

## 1. Real-Device Test Matrix (`v1.0` → `v1.5`)

| Version | Flashed Package | Key Contents / Changes | Odin Result | Recovery Boot | Normal OS Boot | Confirmed Takeaway |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **`v1.0`** | `2_SM-G525N_K_vbmeta_disabled.tar` | Fresh 4096B `vbmeta.img` (`flags=3`, no `SignerVer03`) | **FAIL** (`SW REV. CHECK FAIL(VBMETA) DEVICE: 0x14, BINARY: 0x0`) | N/A | N/A | S-Boot enforces Samsung 784B `SignerVer03` (`SRPUG21A020`) footer on `vbmeta`/`boot`/`recovery`. |
| **`v1.1`** | `2_vbmeta_disabled_v1.1.tar` + `3_boot_recovery_lightweight_v1.1.tar` | Stock `vbmeta` patched in-place (`flags=3`, `SignerVer03` preserved) + lightweight kernel `boot` & `recovery` (`SEANDROIDENFORCE` + `SignerVer03`) | **PASS** | **PASS** (3-item screen; `Wipe data` OK) | *(Not tested on One UI)* | `SignerVer03` fix accepted by S-Boot; lightweight `5.10.246-xcover5-zerolag` kernel boots Recovery cleanly; 2026 stock Recovery removed `Apply update from ADB`/`SD card`. |
| **`v1.2`** | `4_SM-G525N_K_AP_los21_microg_v1.2.tar` (3.5 GB) | `boot_v1.2` (lightweight kernel, `product /product` commented out in ramdisk `fstab.s5e3830`) + `recovery_v1.1` + LP v10.0 sparse `super.img` (`system` LOS21+microG + stock `vendor` + 2 MiB `product` + stock `odm`) | **PASS** | **PASS** (`Wipe data/factory reset` completed) | **FAIL** (continuous black screen, no USB/ADB) | `super.img` verified byte-identical via `simg2img`; OS fails before `adbd` / USB gadget init. |
| **`v1.3`** | `5_SM-G525N_K_boot_recovery_diag_v1.3.tar` (55 MB) | `boot_v1.3` (stripped `avb`/`avb=vbmeta`/`avb_keys` from `fstab.s5e3830`) + `recovery_v1.3` (`prop.default` `ro.debuggable=1`, `ro.adb.secure=0`, VID `04E8`/PID `6860`) | **PASS** | **PASS** (no ADB; `/system/bin/recovery` forces `sys.usb.config=none`) | **FAIL** (black screen) | Stripping `avb` from boot ramdisk `fstab` alone did not fix OS boot; `secilc` offline test confirmed GSI + stock `vendor` CIL compiles with **exit 0** (1.2 MB `sepolicy.bin`). |
| **`v1.4`** | `6_SM-G525N_K_boot_recovery_diag_v1.4.tar` (55 MB) | Incremental kernel with `CONFIG_SECURITY_SELINUX_DEVELOP=y` + `cmdline` `androidboot.selinux=permissive enforcing=0` + neutralized `sys.usb.config=none` in recovery `init.rc` | **PASS** | **FAIL** (black screen) | **FAIL** (black screen) | **Critical finding:** Enabling `CONFIG_SECURITY_SELINUX_DEVELOP=y` / `permissive` while Samsung `CONFIG_UH=y`/`CONFIG_RKP=y`/`CONFIG_KDP=y` hypervisor is enabled breaks even Recovery! |
| **`v1.5`** | `7_SM-G525N_K_stock_boot_rec_v1.5.tar` (55 MB) | **100% stock Samsung kernel** + stock enforcing `cmdline` + `ramdisk_boot_v1.3.bin` + proven-working `recovery_lightweight_v1.1.img` | **PASS** | *(Same `v1.1` recovery)* | **FAIL** (does not boot at all) | **Rules out custom kernel (`Image.gz`) as sole cause!** Failure persists even with byte-identical stock Samsung kernel. |

---

## 2. Proven Non-Causes (Already Ruled Out by Evidence)

1. **Custom Kernel Compilation (`5.10.246-xcover5-zerolag`):** Ruled out as the sole cause — `v1.5` used the 100% unmodified stock Samsung kernel binary and still did not boot.
2. **SELinux CIL Policy Compilation (`secilc`):** Ruled out — running exact Android 14 `secilc -m -M true -G -N -c 30` on our GSI `plat_sepolicy.cil` + `mapping/34.0.cil` + `system_ext` + stock `vendor/etc/selinux/plat_pub_versioned.cil` + `vendor_sepolicy.cil` exited with **code 0** (`1.2 MB` binary policy).
3. **Sparse `super.img` Corruption:** Ruled out — `simg2img` round-trip SHA-256 (`a9d2cca2d85c48af4f8e89236a5bebb513aa9db45d8782d662578af5d2294c75`) matched `super.raw.img` 100% byte-for-byte and parsed cleanly via [extract_lp_partitions.py](./scripts/extract_lp_partitions.py).
4. **Boot/System SPL Mismatch:** Checked — stock `boot.img` `os_version=0x1c0001ac` (Android 14, `2026-12`) matches GSI `ro.build.version.security_patch=2026-12-01`.

---

## 3. High-Probability Remaining Root Causes to Investigate Next

Because `v1.5` failed with the **100% stock kernel**, the root cause is narrowed strictly to **4 concrete areas** — all inspectable in this repo:

### Suspect A: `vbmeta.img` AVB Header Structure (`make_disabled_vbmeta.py`)
- In [scripts/make_disabled_vbmeta.py](./scripts/make_disabled_vbmeta.py), `v1.1` flipped **only** byte offset `120` (`flags: 0 -> 3`) inside stock `vbmeta.img` (`len=9744`, `alg=2`, `auth_sz=576`, `aux_sz=8128`) while leaving `algorithm_type=2` (RSA4096) and all original Samsung hash/hashtree descriptors intact.
- **Check:** Compare against a proper `avbtool make_vbmeta_image --flags 2` (or `3`) with `algorithm_type=0`, `auth_sz=0`, `aux_sz=0` **plus** Samsung's 784-byte `SignerVer03` footer appended! On Samsung Exynos S-Boot, a corrupt RSA signature in `vbmeta.img` (caused by flipping byte 120 without zeroing `alg`/`auth_sz`) can be handled differently for `recovery` vs normal `boot`!

### Suspect B: `boot.img` Repack Tail / AVB Footer / Padding (`repack_bootimg.py`)
- Stock `boot.img` is padded to the full **44 MiB** (`46,137,344` bytes) with `AVB0` at `21,692,416` and `AVBf` at `46,137,280`, whereas `repack_bootimg.py` outputs an unpadded `21,691,168`-byte image without `AVB0`/`AVBf`.
- **Check:** Test flashing **100% unmodified stock `boot.img`** (with zero `repack_bootimg.py` modification, or Magisk-style boot patching that preserves Samsung's exact boot layout) to verify whether S-Boot rejects our repacked `boot.img` before kernel entry!

### Suspect C: `super.img` Sparse `total_blks` vs Partition Size & `product` Partition (`build_super_img.py`)
- In [scripts/build_super_img.py](./scripts/build_super_img.py), `super.raw.img` was truncated to `image_used_bytes` (`3,536 MiB`), so the sparse header has `total_blks * 4096 = 3,536 MiB` instead of the full `super` size `6,200 MiB` (`DONT_CARE` tail). Also compare against `SuperPatcherGSI` (`-s 2`) which XDA `SM-G525F` users confirmed works on XCover 5 (e.g., removing `product` completely vs keeping a 2 MiB `ext4` `product`, and comparing `super.img` sparse `total_blks` and `lpmake` exact metadata flags against stock `super.img.lz4`).
- Also note: `empty_product.img` was created with `64bit` ext4 feature enabled (unlike stock `vendor.img` / GSI `system.img`), though `boot_v1.3`/`v1.5` commented `product` out of `fstab.s5e3830`.

### Suspect D: Samsung Exynos 850 `/data` FBE (`fileencryption` / `inlinecrypt` / `mdfpp`) & Custom Recovery for Logs
- Stock `vendor/etc/fstab.s5e3830` uses Samsung-specific FBE flags (`fileencryption=aes-256-xts:aes-256-cts:v2,checkpoint=fs,fscompress,keydirectory=/metadata/vold/metadata_encryption` + `ro.hardware.keystore=mdfpp`).
- Because Samsung's 2026 stock recovery removed manual menus and kills `adbd`, **porting a minimal `TWRP` or `LineageOS Recovery` (`s5e3830-dev` tree)** with working ADB shell will allow direct reading of `/sys/fs/pstore/console-ramoops-0` and `dmesg` after any boot attempt, eliminating blind debugging completely.

---

## 4. Recommended Next Verification Order (When Ready)

1. **Sanity baseline:** Flash stock `G525NKXSKEZL3` (`BL`+`AP`+`CP`+`CSC`) in Odin to confirm normal One UI 6.1 boot works cleanly.
2. **Isolate `vbmeta` + `boot` on stock One UI first:** Test `vbmeta_disabled` (clean `alg=0` + `SignerVer03`) + `boot_baseline` on top of working stock One UI before touching `super.img`.
3. **Establish a working ADB-enabled custom Recovery (TWRP / Lineage Recovery for `s5e3830`):** Guarantees `console-ramoops-0` + `logcat` access and unlocks PC-free OS OTA updates.
4. **Re-flash `super.img` (built with `lpmake` matching stock `super.img.lz4` byte layout) and capture real `console-ramoops-0` / `logcat` if any boot issue remains.**
