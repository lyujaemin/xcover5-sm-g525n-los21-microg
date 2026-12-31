# DEVICESPEC.md — Samsung Galaxy XCover 5 국내판 (`SM-G525N`) 하드웨어/펌웨어 명세서

> **최종 갱신:** Phase 1 완료 (2026-12-29) — **실측 덤프 검증 완료 (TBD 0건)**  
> **검증 원본 아카이브 (격리 경로 `/home/antigravity/.external-build/phase1/downloads/`):**
> - 순정 펌웨어: `SAMFW.COM_SM-G525N_KOO_G525NKXSKEZL3_fac.zip` (4.8 GiB)
> - 삼성 오픈소스 커널: `SM-G525N_KOR_14_Opensource.zip` (194.0 MiB, `Kernel.tar.gz` + `README_Kernel.txt`)

---

## 1. 확인된 기본 기기 사양 및 중대 실측 변경 사항

| 항목 | 확정 값 | 비고 |
| :--- | :--- | :--- |
| 모델명 / 코드명 | `SM-G525N` / `xcover5` (`xcover5kx`) | 한국 자급제 (`KOO`) |
| SoC / 플랫폼 | Samsung Exynos 850 (`s5e3830` / `universal3830`) | Octa-core ARM Cortex-A55 @ 2.0GHz (Big 코어 없음) |
| GPU | ARM Mali-G52 MP1 (`ro.hardware.egl=mali`, `vulkan=mali`) | 싱글 코어 GPU — 실시간 블러·투명 레이어 취약 |
| 디스플레이 | 5.3인치 HD+ (720×1480), `ro.sf.lcd_density=340` | LDI: Novatek `NT36525` (`nt36525_xcover5`) |
| 메모리 / 저장소 | 4GB RAM / 64GB 내부 저장소 | 순정 zRAM 2GiB (`fstab.ramplus`) |
| 순정 OS 베이스 | Android 14 (One UI 6.1, `ro.build.version.oneui=60100`) | 보안 패치 `2026-12-05` |
| **순정 커널 버전 (중대 정정)** | **Linux `5.10.246-android13-4`** *(초기 가정 4.19 아님!)* | `boot.img` 배너 및 `Kernel.tar.gz` `Makefile` 100% 일치 |
| 파티션 아키텍처 | **A-only**, `super` 동적 파티션 (6,200 MiB), 표준 Fastboot 미지원 | Odin 수동 플래싱 필수, 논리 파티션 전부 `ext4` |
| 주 용도 / 구글 정책 | Wi-Fi 서브폰 (VoLTE/IMS 비차단) / microG (`GmsCore`+`FakeStore`+`Aurora Store`) | 공식 GApps 완전 배제, 제한적 Signature Spoofing |

---

## 2. Phase 1 순정 펌웨어 실측 명세

### 2.1 펌웨어 & 부트로더 식별 정보
| 항목 | 확정 실측 값 | 근거 파일 경로 |
| :--- | :--- | :--- |
| AP 파일명 | `AP_G525NKXSKEZL3_QB118631706_REV00_user_low_ship_MULTI_CERT_meta_OS14.tar.md5` | `SAMFW.COM_SM-G525N_KOO_G525NKXSKEZL3_fac.zip` |
| BL 파일명 | `BL_G525NKXSKEZL3_QB118631706_REV00_user_low_ship_MULTI_CERT.tar.md5` | `SAMFW.COM_SM-G525N_KOO_G525NKXSKEZL3_fac.zip` |
| CP 파일명 | `CP_G525NKOSKEZL1_CP37901296_QB118541550_REV00_user_low_ship_MULTI_CERT.tar.md5` | `SAMFW.COM_SM-G525N_KOO_G525NKXSKEZL3_fac.zip` |
| CSC / HOME_CSC | `CSC_KOO_G525NKOOKEZL3_*` / `HOME_CSC_KOO_G525NKOOKEZL3_*` | `SAMFW.COM_SM-G525N_KOO_G525NKXSKEZL3_fac.zip` |
| **부트로더 바이너리 (SW REV / BIT)** | **`K`** (`G525NKXS[K]EZL3`, 다운그레이드 절대 불가) | AP/BL 파일명 & `system/build.prop` |
| 빌드 ID / Incremental | `UP1A.231005.007.G525NKXSKEZL3` / `G525NKXSKEZL3` | `system/build.prop` |
| 순정 보안 패치 레벨 | `2026-12-05` (`boot.img` `os_version_raw=0x1c0001ac` → Android 14, 2026-12) | `system/build.prop`, `boot.img` 헤더 |
| 기기 코드명 / 보드 / 플랫폼 | `xcover5` / `xcover5kx` / `exynos850` / `universal3830` / `hardware=s5e3830` | `vendor/build.prop`, `boot.img` cmdline |
| `first_api_level` / SDK / VNDK | `ro.product.first_api_level=30`, `sdk=34`, `ro.vndk.version=34`, `plat_sepolicy_vers=34.0` | `vendor/build.prop`, `vendor/etc/selinux/plat_sepolicy_vers.txt` |
| 슬롯 구조 / Treble | **A-only** (non-A/B), `ro.treble.enabled=true`, `ro.boot.dynamic_partitions=true` | `system/build.prop`, `vendor/build.prop`, `super.img` LP |
| CPU ABI 목록 | `arm64-v8a,armeabi-v7a,armeabi` (64+32비트 동시 지원) | `vendor/build.prop`, `system/build.prop` |
| SELinux 버전 | `VE=SEPF_SM-G525N_14_0001` (`BD=Thu Dec 17 15:53:38 2026`) | `vendor/etc/selinux/vendor_sepolicy_version` |

### 2.2 파티션 레이아웃 & `super` 동적 파티션 (`XCOVER5_KOR_OPEN.pit` + `super.raw.img` LP v10.0)
| 파티션 / 항목 | 확정 실측 크기 / 설정 | 파일시스템 / 비고 | 근거 파일 |
| :--- | :--- | :--- | :--- |
| **`super` 전체 크기** | **`6,501,171,200` bytes (6,200.00 MiB)** | Alignment `1 MiB`, `first_logical_sector=2048` | `super.raw.img` LP, `XCOVER5_KOR_OPEN.pit` |
| **`group_basic` 최대 크기** | **`6,496,976,896` bytes (6,196.00 MiB)** | 4개 논리 파티션 합계 `5,831.57 MiB` (여유 `364.43 MiB`) | `super.raw.img` LP |
| `system` (논리) | `4,252,839,936` bytes (**4,055.82 MiB**) | `ext4` (RO, extents) — GSI 교체 시 큰 여유 확보 | `super.raw.img` LP, `file` |
| `vendor` (논리) | `466,272,256` bytes (**444.67 MiB**) | `ext4` (RO, extents) — Track A에서 순정 유지 | `super.raw.img` LP, `file` |
| `product` (논리) | `1,391,382,528` bytes (**1,326.93 MiB**) | `ext4` (RO, extents) | `super.raw.img` LP, `file` |
| `odm` (논리) | `4,349,952` bytes (**4.15 MiB**) | `ext4` (RO, extents) | `super.raw.img` LP, `file` |
| `boot` (물리) | `46,137,344` bytes (**44.00 MiB**) | Boot Header **v2**, page `2048`, kernel(gzip) `20.0MB`, ramdisk `1.53MB`, dtb `141KB` | `boot.img`, `XCOVER5_KOR_OPEN.pit` |
| `recovery` (물리) | `55,574,528` bytes (**53.00 MiB**) | Boot Header **v2**, page `2048`, kernel `20.0MB`, ramdisk `15.1MB`, recovery_dtbo `364KB`, dtb `141KB` | `recovery.img`, `XCOVER5_KOR_OPEN.pit` |
| `dtbo` (물리) | `8,388,608` bytes (**8.00 MiB**) | DTBO v0, `total_size=363,792`, **3 entries** (`r00`/`r01`/`r02`) | `dtbo.img`, `XCOVER5_KOR_OPEN.pit` |
| `vbmeta` / `vbmeta_system` | 각 **512 KiB** (`vbmeta` 9,744B, `vbmeta_system` 3,664B) | AVB `1.0` (`avbtool 1.2.0`), `algorithm_type=2`, `flags=0` | `vbmeta*.img`, `XCOVER5_KOR_OPEN.pit` |
| `efs` / `metadata` / `cache` | `20 MiB` / `32 MiB` / `200 MiB` | `ext4` (EFS 백업 필수!) | `XCOVER5_KOR_OPEN.pit`, `fstab.s5e3830` |
| `boot.img` 커널 커맨드라인 | `androidboot.hardware=s5e3830 androidboot.selinux=enforce loop.max_part=7` | `boot.img` / `recovery.img` 동일 | `boot.img` 헤더 |
| `/data` 마운트 & 암호화 | `f2fs`, `inlinecrypt`, `fileencryption=aes-256-xts:aes-256-cts:v2`, `fscompress`, `keydirectory=/metadata/vold/metadata_encryption` | `ro.crypto.volume.filenames_mode=aes-256-cts` | `vendor/etc/fstab.s5e3830`, `vendor/build.prop` |
| 순정 zRAM & LMKD | `/dev/block/zram0`, `zramsize=2147483648` (2 GiB, `auto_configure`), `ro.lmk.use_minfree_levels=true` | `/vendor/etc/init/init.ramplus.rc`에서 `swapon_all` 호출 | `vendor/etc/fstab.ramplus`, `vendor/build.prop` |

### 2.3 Vendor HAL & Treble 호환성 매트릭스 (`vendor/etc/vintf/manifest*.xml`)
| 서브시스템 | 확정 HAL 인터페이스 & 버전 | Track A (GSI) 유의사항 |
| :--- | :--- | :--- |
| **Graphics** | `composer@2.2` (HIDL), `allocator@4.0` (HIDL), `mapper@4.0` (HIDL), `ExynosHWCServiceTW@1.0` | Mali-G52 MP1; 블러 완전 비활성화 필수 |
| **Audio** | `audio@6.0` (HIDL), `audio.effect@6.0` (HIDL), `vendor.samsung.hardware.bluetooth.audio` (AIDL v2) | Samsung BT Audio AIDL v2 → GSI에서 BT 오디오 라우팅 확인 필요 |
| **Bluetooth** | `android.hardware.bluetooth@1.0` (HIDL) | SCSC WLBT 칩셋 |
| **Wi-Fi** | `wifi` (AIDL), `wifi.supplicant` (AIDL v2), `wifi.hostapd` (AIDL), `vendor.samsung.hardware.wifi` (AIDL) | 인터페이스 `swlan0`, FW `/vendor/etc/wifi` |
| **Light / Backlight** | `android.hardware.light` (AIDL `ILights/default`) | sysfs `/sys/class/backlight/panel/brightness` |
| **Power / Thermal** | `power` (AIDL v4), `thermal` (AIDL v1), `vendor.samsung.hardware.miscpower@2.0` | Deep Sleep 복귀 시 `miscpower`/DECON 동작 주의 |
| **Sensors / Vibrator** | `sensors@2.0` (HIDL), `vibrator` (AIDL v2), `gnss@2.1` (HIDL), `nfc` (AIDL v1) | — |
| **Camera / Media** | `camera.provider@2.6` (HIDL), `media.c2@1.2` (HIDL), `media.omx@1.0` (HIDL) | — |
| **Security / Crypto** | `keymaster@4.0` (HIDL), `gatekeeper@1.0` (HIDL), `vendor.samsung.hardware.security.fkeymaster` (AIDL) | `ro.hardware.keystore=mdfpp`; GSI 부팅 시 FBE/잠금화면 호환성 검증 필수 |
| **Radio (비차단)** | `radio@1.5` (HIDL), `radio.config@1.1`, `vendor.samsung.hardware.radio@2.2` | Wi-Fi 서브폰 용도 (VoLTE/IMS 비차단) |

### 2.4 XCover 5 전용 하드웨어 & Overlay 파라미터
| 항목 | 확정 실측 값 | 근거 파일 경로 |
| :--- | :--- | :--- |
| **XCover 측면 물리 키 (KEY_HOT)** | **`gpio_keys` `button@3`, Linux scancode `0xfc` (`252`), `gpio-key,wakeup = <0x01>`** | `arch/arm64/boot/dts/samsung/xcover5/xcover5_kor_open_w00_r02.dts:1228-1233` |
| 기타 물리 키 | `KEY_VOLUMEDOWN=0x72(114)`, `KEY_VOLUMEUP=0x73(115)`, `KEY_POWER=0x74(116)` (`s2mpu12-keys`) | `xcover5_kor_open_w00_r02.dts:717-724, 1216-1226` |
| 순정 Keylayout 매핑 | `system/usr/keylayout/Generic_internal.kl`: `key 252 USER` (표준 AOSP `Generic.kl`엔 252 미정의) | `system/usr/keylayout/Generic_internal.kl` |
| **백라이트 sysfs & 밝기 범위** | `/sys/class/backlight/panel/brightness`; LDI `NT36525` (`NR_STEP=256`, `HBM_STEP=51`, `TOTAL_STEP=307`); RRO `min=1`, `default=128`, `max=255`, `extendedMax=306` | `panel_bl.c:928`, `nt36525_xcover5_panel_dimming.h`, `vendor/overlay/framework-res__auto_generated_rro_vendor.apk` |
| 디스플레이 밀도 | `ro.sf.lcd_density=340` | `vendor/build.prop` |
| 오디오 믹서 설정 | `vendor/etc/mixer_paths.xml`, `mixer_gains.xml`, `audio_policy_configuration.xml` | `vendor/etc/` |
| Wi-Fi / BT 칩셋 | **Samsung SCSC WLBT (`nacho_s620_erd`)**, FW `/vendor/etc/wifi/`, BT addr `/mnt/vendor/efs/bluetooth/bt_addr`, Wi-Fi MAC `/efs/wifi/.mac.info` | `exynos850-xcover5kx_defconfig`, `vendor/etc/wifi/` |

### 2.5 Linux 5.10.246 삼성 오픈소스 커널 요건 (`Kernel.tar.gz`)
| 항목 | 확정 실측 값 | 근거 파일 경로 |
| :--- | :--- | :--- |
| **정확한 커널 버전** | **`5.10.246`** (순정 `boot.img`: `5.10.246-android13-4-29205137`, gzip 압축 `Image.gz`) | `Makefile`, `boot.img` 커널 배너 |
| **공식 `defconfig`** | **`arch/arm64/configs/exynos850-xcover5kx_defconfig`** | `build_kernel.sh`, `README_Kernel.txt` |
| **요구 툴체인 & 빌드 변수** | **AOSP Clang `clang-r450784e` (clang 14.0.7)**, `LLVM=1`, `ARCH=arm64`, `PLATFORM_VERSION=14`, `ANDROID_MAJOR_VERSION=u`, `TARGET_SOC=s5e3830`, `DTC_FLAGS="-@"` | `build_kernel.sh`, `boot.img` 커널 배너 |
| **순정 디버그/로깅 옵션 (경량화 대상)** | `CONFIG_SEC_DEBUG=y` (25+ 하위 옵션), `CONFIG_DEBUG_SNAPSHOT=y`, `CONFIG_DEBUG_INFO=y`, `CONFIG_FTRACE=y`, `CONFIG_KPROBES=y`, `CONFIG_SAMSUNG_LMKD_DEBUG=y`, `CONFIG_SCSC_WIFILOGGER`/`LOGRING`/`MXLOGGER`/`WLAN_ENHANCED_LOGGING`/`WLAN_MUTEX_DEBUG`/`WLAN_ENHANCED_BIGDATA` | `exynos850-xcover5kx_defconfig` |
| **순정 보안 옵션 (주의 선별)** | `CONFIG_SECURITY_DEFEX=y`, `CONFIG_PROCA=y`, `CONFIG_FIVE=y`, `CONFIG_KNOX_NCM=y`, `CONFIG_UH=y`, `CONFIG_KDP=y` (`UH`/`KDP`는 베이스라인 부팅 검증 후 신중 결정) | `exynos850-xcover5kx_defconfig` |
| **zRAM & 압축 / GSI 필수 옵션** | `CONFIG_ZRAM=y`, `CONFIG_ZRAM_WRITEBACK=y`, `CONFIG_ZRAM_LRU_WRITEBACK=y`, `CONFIG_CRYPTO_LZ4=y`, `CONFIG_CRYPTO_ZSTD=y`, `CONFIG_PSI=y`, `CONFIG_BPF_SYSCALL=y`, `CONFIG_CGROUP_BPF=y`, `CONFIG_OVERLAY_FS=y` | `exynos850-xcover5kx_defconfig` |
| **CPUFreq & I/O 스케줄러 / 부스트** | 기본 `schedutil` (`CONFIG_CPU_FREQ_DEFAULT_GOV_SCHEDUTIL=y`), `CONFIG_SEC_INPUT_BOOSTER=y` (`_SLSI=y`), I/O: `BFQ`, `MQ_IOSCHED_DEADLINE`, `KYBER`, `SSG` (`SSG_CGROUP`) | `exynos850-xcover5kx_defconfig` |
| **DTB / DTBO 빌드 타겟** | `dtb-y += exynos/s5e3830.dtb`, `dtbo-y += samsung/xcover5/xcover5_kor_open_w00_r0{0,1,2}.dtbo` | `arch/arm64/boot/dts/Makefile` |
