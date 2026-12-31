# PLAN.md — Samsung Galaxy XCover 5 (`SM-G525N`) 초경량 LineageOS 21 + microG 커스텀 OS 개발 계획

> **최종 갱신:** Phase 1 완료 (2026-12-29)  
> **대상 기기:** Samsung Galaxy XCover 5 국내판 (`SM-G525N`, Exynos 850 / `s5e3830`)  
> **목표 아키텍처:** Track A (순정 Android 14 `vendor` 유지 + 초경량 LineageOS 21 TrebleDroid GSI + microG + 전용 경량화 Linux `5.10.246` 커널 + `SM-G525N` 전용 Overlay) — 추후 Track B(풀 네이티브 LineageOS 21) 확장 대비 모듈화 설계  
> **확정 빌드 모드:** **모드 B 하이브리드 (1차 B-1 GSI 경량 리팩 Bring-up → 2차 B-2 외부 CI/원격 풀 빌드 고도화)** *(사용자 승인 완료)*

---

## 1. Phase 0 클라우드 환경 판정 요약

| 항목 | 모드 A 요구 기준 | Antigravity 실측치 | 판정 |
| :--- | :--- | :--- | :--- |
| 여유 디스크 | 300 GiB 이상 | **85 GiB** (`/dev/vda` overlay, 총 98 GiB) | 미달 (-215 GiB) |
| RAM + Swap | 32 GiB 이상 | **23 GiB** (RAM 15 GiB + Swap 8.0 GiB) | 미달 (-9 GiB) |
| CPU | 다코어 권장 | **4 vCPU** (Intel Xeon @ 2.00GHz) | 커널/오버레이 빌드 적합 |
| 권한/도구 | 루트 마운트 또는 CI | `sudo apt-get`만 허용 (일반 `mount -o loop` 제한), Android Build-Tools 34.0.0 및 `gh` CLI 인증 완료 | **모드 B 필수** |

### 확정된 모드 B 하이브리드 역할 분담
1. **Antigravity 클라우드에서 직접 수행 (전 단계 공통):**
   - Exynos 850 (`s5e3830`) Linux `5.10.246` 베이스라인 및 초경량 커스텀 커널 컴파일 (예상 디스크 소요 10~15 GiB)
   - XCover 5 리커버리 이미지 구성 및 패치
   - `SM-G525N` 전용 RRO Overlay APK 빌드 (`/opt/android-sdk/build-tools/34.0.0` 활용), `.kl` 키레이아웃, 프로퍼티, 디블로팅/패치 스크립트 작성
   - 비접촉 정적 검증(`super` 용량, SELinux, `.so` 의존성, microG 정합성) 및 빈 `vbmeta` / Odin `.tar` 패키지 조립 + SHA-256 생성
2. **LineageOS 21 + microG 시스템 이미지 하이브리드 2단계 전략:**
   - **1단계 — B-1 (GSI 경량 리팩, 실기기 Bring-up 우선):**
     - 업스트림 검증 `lineage-21.0` TrebleDroid GSI(제한적 Signature Spoofing 지원 버전 우선 선정) 언팩 → non-root ext4 리팩 도구(`debugfs`/`mke2fs -d` 등)로 디블로팅, microG(`GmsCore`·`FakeStore`·`Aurora Store`), `privapp-permissions-microg.xml`, 최소 `sysconfig`, `SM-G525N` Overlay, 무렉 `build.prop`, XCover `.kl` 주입 후 재패키징하여 빠르게 실기기 부팅·하드웨어 안정화 완료.
   - **2단계 — B-2 (외부 CI / 원격 Linux 풀 빌드 파이프라인 고도화):**
     - 1단계에서 실기기 검증이 끝난 오버레이·패치·프로퍼티를 그대로 모듈화해 `lightweight.mk`, 소스 레벨 제한적 Signature Spoofing 패치, `WITH_DEXPREOPT=true` + SystemUI/런처 `speed-profile`, 원격 빌드 파이프라인(`.github/workflows/build.yml` + Self-hosted/원격 Linux 실행 스크립트)으로 패키징해 Cortex-A55 JIT 부하까지 근본 제거.

---

## 2. Phase 0 ~ Phase 6 상세 로드맵 및 완료 조건

### Phase 0: 클라우드 환경 진단 및 거버넌스 수립 (비접촉) — `[완료]`
- **작업 항목:**
  1. 읽기 전용 명령으로 OS/커널/CPU/RAM·Swap/디스크/영속성/사전 설치 도구 점검.
  2. 모드 A vs 모드 B 판정 및 하이브리드 전략(B-1 → B-2) 확정.
  3. 격리 워크스페이스(`./xcover5-os-workspace/`) 구조 생성 및 `PLAN.md`, `RULES.md`, `DEVICESPEC.md` 작성.
- **산출물:** `PLAN.md`, `RULES.md`, `DEVICESPEC.md`, 워크스페이스 디렉터리 구조.
- **완료 조건 (Acceptance Criteria):**
  - [x] 클라우드 리소스 실측치 확보 (비접촉·읽기 전용).
  - [x] 모드 B 하이브리드 전략(B-1 → B-2) 확정 및 문서화.
  - [x] `PLAN.md`, `RULES.md`, `DEVICESPEC.md` 생성 완료 (미확인 사양 전부 `TBD` 표기).
  - [x] 사용자 검토 후 하이브리드 모드 확정 및 Phase 1 진입 승인 획득.

---

### Phase 1: `SM-G525N` 순정 펌웨어 및 커널 소스 분석 (비접촉) — `[완료]`
- **사전 승인 게이트:** `lz4`, `android-sdk-libsparse-utils`, `p7zip-full` 설치 및 Google Drive 2종 다운로드/격리 추출 승인 완료.
- **실측 완료 요약:**
  1. `SAMFW.COM_SM-G525N_KOO_G525NKXSKEZL3_fac.zip` (`AP`/`BL`/`CP`/`CSC`, SW REV/BIT **`K`**, 2026-12-05 보안 패치) 및 `SM-G525N_KOR_14_Opensource.zip` 격리 파싱 완료.
  2. **중대 실측 정정:** `SM-G525N` Android 14 순정 커널은 4.19가 아닌 **Linux `5.10.246-android13-4`** (`exynos850-xcover5kx_defconfig`, Android Clang `r450784e` / 14.0.7, `LLVM=1`)임을 `boot.img` 배너와 `Kernel.tar.gz` 양쪽에서 교차 검증.
  3. `super` 6,200 MiB (`group_basic` 6,196 MiB, A-only, 논리 파티션 4개 전부 `ext4`), `boot` 44 MiB(v2), `recovery` 53 MiB(v2), XCover 키 `KEY_HOT` (`0xfc`=252), 백라이트 `/sys/class/backlight/panel/brightness` (`NT36525`, 0~255/HBM 306), VINTF HAL 전체 목록 확정.
  4. **식별된 Track A 호환성 리스크:**
     - `/data` FBE 암호화(`aes-256-xts:aes-256-cts:v2` + `keymaster@4.0` / Samsung `fkeymaster`/`mdfpp`) — GSI 잠금화면/부팅 호환성 검증 필요.
     - `vendor.samsung.hardware.bluetooth.audio` (AIDL v2) — GSI 블루투스 오디오 라우팅 검증 필요.
     - `avb=vbmeta` 강제 마운트(`fstab.s5e3830`) — 빈 `vbmeta.img` + `vbmeta_system.img` 필수.
     - 순정 커널 `CONFIG_UH`/`CONFIG_KDP` (Samsung Hypervisor) 및 `CONFIG_SEC_DEBUG`/`DEFEX`/`PROCA`/`FIVE` — 베이스라인 부팅 검증 후 안전하게 선별 제거 필요.
     - 순정 `ro.lmk.use_minfree_levels=true` — PSI 기반 LMKD 전환으로 멀티태스킹 대폭 개선 가능.
- **산출물:** 확정된 [DEVICESPEC.md](file:///home/antigravity/xcover5-os-workspace/DEVICESPEC.md), [analyze_dump.py](file:///home/antigravity/xcover5-os-workspace/scripts/analyze_dump.py), [extract_lp_partitions.py](file:///home/antigravity/xcover5-os-workspace/scripts/extract_lp_partitions.py).
- **완료 조건 (Acceptance Criteria):**
  - [x] `DEVICESPEC.md` 내 핵심 `TBD` 항목(SW REV `K`, `super` 6,200 MiB, `fstab`, HAL 버전, `exynos850-xcover5kx_defconfig`, `clang-r450784e`) 100% 실측값으로 채워짐.
  - [x] Track A 호환성 리스크 목록화 완료.
  - [x] 사용자 Phase 1 검증 및 Phase 2 진입 승인 획득.

---

### Phase 2: `SM-G525N` Linux 5.10.246 베이스라인/경량 커널 & 리커버리 빌드 — `[완료]`
- **사전 승인 게이트:** 호스트 빌드 도구 설치, AOSP `clang-r450784e` (14.0.7, 순정 동일 빌드 `8508608`) 다운로드, Phase 1 중복 중간 파일 정리(~24 GiB 회수) 승인·완료.
- **완료 내역:**
  1. **베이스라인 커널 (`boot_baseline.img`):** 삼성 순정 `5.10.246` (`exynos850-xcover5kx_defconfig`) 0 에러 빌드 완료 (`Image.gz` `20,006,994`B — 순정 대비 9.5KB 이내 일치, `boot_baseline.img` 20.68 MiB / 한도 44 MiB) + `s5e3830.dtb` 및 `xcover5_kor_open_w00_r0{0,1,2}.dtbo` 빌드 완료.
  2. **경량화 Zero-Lag 커널 (`boot_lightweight.img`, `5.10.246-xcover5-zerolag`):**
     - [xcover5_lightweight.fragment](file:///home/antigravity/xcover5-os-workspace/kernel-config/xcover5_lightweight.fragment): `SECURITY_DEFEX`, `FIVE`, `PROCA`, `KNOX_NCM`, `DEBUG_INFO`, `FUNCTION_TRACER`, `KPROBES`, `SAMSUNG_LMKD_DEBUG`, heavy `SEC_DEBUG_*`, `SCSC_WIFILOGGER`/`MUTEX_DEBUG`/`HIP4_PROFILING`/`ENHANCED_BIGDATA` 제거 (`System.map` 0 심볼 검증) 및 `PSTORE`/`ramoops`, `PSI`, `BPF`, `ZRAM`(`LZ4`/`ZSTD`), `SEC_INPUT_BOOSTER_SLSI` 유지.
     - [0001-xcover5-zram-lz4-and-schedutil-2ms.patch](file:///home/antigravity/xcover5-os-workspace/patches/kernel/0001-xcover5-zram-lz4-and-schedutil-2ms.patch): zRAM 기본 압축 `lzo-rle → lz4` 전환, Exynos `schedutil` `transition_delay_us = 2000` (10ms → 2ms).
     - `boot_lightweight.img`: 20.69 MiB / 한도 44 MiB (`SEANDROIDENFORCE` 포함, Header v2).
  3. **XCover 5 리커버리 (`recovery_lightweight.img`):** 순정 `recovery.img`(`fastbootd` + `adbd` + `recovery_dtbo` 포함)에 경량 커널 통합 (33.99 MiB / 한도 53 MiB).
- **산출물:** [0001-xcover5-zram-lz4-and-schedutil-2ms.patch](file:///home/antigravity/xcover5-os-workspace/patches/kernel/0001-xcover5-zram-lz4-and-schedutil-2ms.patch), [xcover5_lightweight.fragment](file:///home/antigravity/xcover5-os-workspace/kernel-config/xcover5_lightweight.fragment), [config_diff_baseline_vs_lightweight.txt](file:///home/antigravity/xcover5-os-workspace/kernel-config/config_diff_baseline_vs_lightweight.txt), [build_kernel_xcover5.sh](file:///home/antigravity/xcover5-os-workspace/scripts/build_kernel_xcover5.sh), [repack_bootimg.py](file:///home/antigravity/xcover5-os-workspace/scripts/repack_bootimg.py), 격리 산출물 `boot_baseline.img` / `boot_lightweight.img` / `recovery_lightweight.img`.
- **완료 조건 (Acceptance Criteria):**
  - [x] 베이스라인 커널 및 경량화 커널 컴파일 0 에러 완료, 산출물 크기 `boot` 파티션(44 MiB) 한도 이내.
  - [x] 모든 커널 수정이 재현 가능한 `.patch` 및 `defconfig` fragment로 분리 보관됨 (순정 소스 원본 무변경).
  - [x] 리커버리 이미지 빌드/조립 완료 및 `recovery` 파티션(53 MiB) 크기 한도 충족.
  - [x] 사용자 Phase 3 진입 승인 획득.

---

### Phase 3: 초경량 LineageOS 21 + microG + `SM-G525N` Overlay 구성 — `[완료]`
- **사전 승인 게이트:** AndyYan LineageOS 21 pre-QPR2 TrebleDroid GSI (`20261220 arm64_bvN`), microG `v0.3.19.252432` (`GmsCore` + `FakeStore`), Aurora Store `4.8.6` 공식 릴리즈 다운로드 승인·완료.
- **완료 내역:**
  1. **시스템 다이어트 (B-1 35개 블로트웨어 제거, 213 unlink/rmdir):**
     - 공식 GApps 완전 배제, `BasicDreams`·`EasterEgg`·`LiveWallpapersPicker`·`Backgrounds`·`Jelly`·`messaging`·`Dialer`·`Eleven`·`ImsServiceEntitlement`·`SettingsIntelligence`·`Seedvault`·`ThemePicker`·`Iwlan`·`QualifiedNetworksService`·`QcRilAm`·`MtkInCallService` 등 35개 불필요 앱 제거 (`TeleService`/`Telecom`/`SystemUI`/`Settings` 핵심 의존성 보존).
  2. **microG 통합 (`microg/`):**
     - 업스트림 `arm64_bvN` (`userdebug`) 내장 제한적 Signature Spoofing 활용 (`com.google.android.gms`, `com.android.vending` priv-app 한정).
     - `GmsCore.apk` (`v0.3.19.252432`) + `FakeStore.apk` (`v0.3.19.252432`) + `AuroraStore.apk` (`4.8.6`) 주입.
     - `aapt2 dump permissions` 실측 기반 [privapp-permissions-microg.xml](file:///home/antigravity/xcover5-os-workspace/microg/privapp-permissions-microg.xml), [default-permissions-microg.xml](file:///home/antigravity/xcover5-os-workspace/microg/default-permissions-microg.xml), 최소 Doze 예외 [sysconfig-microg.xml](file:///home/antigravity/xcover5-os-workspace/microg/sysconfig-microg.xml) 주입.
  3. **4GB RAM & GPU/UI 무렉 최적화 + `SM-G525N` Overlay + XCover 버튼 자유 지정 + PC 없는 업데이트 (`overlays/`):**
     - API 34 정적 RRO [treble-overlay-samsung-xcover5.apk](file:///home/antigravity/xcover5-os-workspace/overlays/rro-xcover5-framework/res/values/config.xml) 빌드·서명 (`NT36525` 밝기 1~255, LCD AOD 비활성화, Doze 활성화).
     - **XCover 물리 버튼(`0xfc` = `252`) 자유 지정:** [gpio_keys.kl](file:///home/antigravity/xcover5-os-workspace/overlays/keylayout/gpio_keys.kl)에서 충돌 없는 표준 `KEYCODE_F1`로 매핑하고 오픈소스 **Key Mapper (`v4.7.3-foss`)**를 `/system/product/app/KeyMapper`에 사전 탑재해 기기에서 직접 짧게/두 번/길게 누르기 동작을 자유 지정 가능.
     - **PC 없는 소프트웨어 업데이트 (2중 구조):**
       - *앱/microG:* **Aurora Store (`4.8.6`)** + **Obtainium (`1.7.4`)** + 1탭 가져오기 설정([obtainium_xcover5_apps.json](file:///home/antigravity/xcover5-os-workspace/overlays/ota/obtainium_xcover5_apps.json)).
       - *OS/커널 OTA:* 전용 RSA-2048 OTA 공개 인증서를 `recovery_lightweight.img`의 `/system/etc/security/otacerts.zip`에 무손실 주입([patch_recovery_otacerts.py](file:///home/antigravity/xcover5-os-workspace/scripts/patch_recovery_otacerts.py))하고, 기기 내 업데이터 [xcover5-ota](file:///home/antigravity/xcover5-os-workspace/overlays/ota/xcover5-ota.sh) 및 AOSP 전체 파일 서명 OTA ZIP 빌더([build_ota_zip.py](file:///home/antigravity/xcover5-os-workspace/scripts/build_ota_zip.py)) 구성 완료 (`xcover5_ota_kernel_v1.0_signed.zip` CMS 서명 검증 통과).
     - [xcover5_zerolag.prop](file:///home/antigravity/xcover5-os-workspace/overlays/xcover5_zerolag.prop) (실시간 블러 완전 비활성화, PSI LMKD, `max_cached_processes=24`, 텔레메트리 비활성화, `340` DPI) + [init.xcover5.zerolag.rc](file:///home/antigravity/xcover5-os-workspace/overlays/init.xcover5.zerolag.rc) & [xcover5_firstboot_tune.sh](file:///home/antigravity/xcover5-os-workspace/overlays/xcover5_firstboot_tune.sh) (`swappiness=100`, `schedutil=2000us`, `kyber` I/O, 최초 부팅 `0.5x` 애니메이션).
     - non-root `debugfs -w` + `ea_set security.selinux`로 15개 주입 파일·6개 디렉터리 포함 전체 SELinux 라벨 보존, `e2fsck -fn` 0 에러 검증 완료 (`system_xcover5_los21_microg.img`: **3,082.84 MiB**, 순정 대비 **972.98 MiB 절감**).
  4. **하이브리드 2단계 (B-2 / Track B 확장 모듈):**
     - [lightweight.mk](file:///home/antigravity/xcover5-os-workspace/patches/system/lightweight.mk) (`WITH_DEXPREOPT=true`, `SystemUI`/`TrebuchetQuickStep`/`Settings`/`GmsCore` `speed-profile`/`speed`, `KeyMapper`·`Obtainium`·`xcover5-ota` 포함), [Android.bp](file:///home/antigravity/xcover5-os-workspace/patches/system/Android.bp), [ci-b2-build-los21-gsi.yml](file:///home/antigravity/xcover5-os-workspace/scripts/ci-b2-build-los21-gsi.yml) 작성 완료.
- **완료 조건 (Acceptance Criteria):**
  - [x] `system_xcover5_los21_microg.img` 생성 완료 (**3,082.84 MiB**, `super` `group_basic` 6,196 MiB 대비 1,337 MiB 여유).
  - [x] microG 권한 XML, `sysconfig`, Signature Spoofing, 블러 비활성화, PSI LMKD/zRAM, XCover 자유 매핑(`F1` + Key Mapper), PC 없는 OTA 체계(`otacerts.zip` + Obtainium + `xcover5-ota`), SELinux xattrs 모두 검증 완료.
  - [x] B-2 및 Track B 이식 가능하도록 모든 패치·오버레이·CI 파이프라인 모듈화 완료.
  - [x] 사용자 Phase 4 진입 승인 획득.

---

### Phase 4: 비접촉 정적 검증 및 Odin/리커버리 패키지 조립 — `[완료]`
- **완료 내역:**
  1. **4대 비접촉 정적 검증 (`overall_pass: true`, 0 에러 — [phase4_static_verification.json](file:///home/antigravity/xcover5-os-workspace/logs/phase4_static_verification.json)):**
     - *Gate 1 (용량):* `boot` 20.69/44 MiB, `recovery` 33.99/53 MiB, `super` 합계 4,858.59/6,196.00 MiB (**1,337.41 MiB 여유**).
     - *Gate 2 (SELinux/FS):* `e2fsck -fn` rc=0, 15개 주입 파일 `uid=0/gid=0/mode/security.selinux` 전원 PASS, `recovery_lightweight.img` `otacerts.zip` + `SEANDROIDENFORCE` 확인.
     - *Gate 3 (APK/ABI/ELF/Shell):* 6개 APK (`GmsCore`, `FakeStore`, `AuroraStore`, `KeyMapper`, `Obtainium`, `treble-overlay-samsung-xcover5`) `apksigner verify`·`arm64-v8a` ELF64 헤더 PASS, 셸 스크립트 `sh -n` PASS.
     - *Gate 4 (microG/무렉/XCover):* `FAKE_PACKAGE_SIGNATURE`가 `com.google.android.gms`·`com.android.vending`으로만 제한, `sysconfig` `com.google.android.gms` 단독 예외, 블러 OFF/PSI LMKD/`max_cached_processes=24`/`340` DPI/`low_ram` 미적용, `gpio_keys.kl` `key 252 F1` 검증 PASS.
  2. **AVB 2.0 검증 비활성화 `vbmeta`:** `vbmeta.img` + `vbmeta_system.img` (`AVB 1.0`, `flags=3`, 4096B) 생성 ([make_disabled_vbmeta.py](file:///home/antigravity/xcover5-os-workspace/scripts/make_disabled_vbmeta.py)).
  3. **Odin ustar `.tar` + 전체 서명 PC-Free OTA `.zip` + `SHA256SUMS.txt` 조립:**
     - `1_SM-G525N_K_boot_baseline.tar` (21 MiB)
     - `2_SM-G525N_K_vbmeta_disabled.tar` (10 KiB)
     - `3_SM-G525N_K_boot_recovery_lightweight.tar` (55 MiB)
     - `4_SM-G525N_K_los21_microg_full_ota_v1.0_signed.zip` (1.41 GiB, AOSP 전체 파일 RSA-SHA256 서명 CMS 검증 통과)
     - `5_SM-G525N_K_kernel_only_ota_v1.0_signed.zip` (21 MiB, `/cache` PC-Free 커널 OTA, CMS 검증 통과)
     - [PHASE4_SHA256SUMS.txt](file:///home/antigravity/xcover5-os-workspace/logs/PHASE4_SHA256SUMS.txt), [FLASHING_GUIDE.md](file:///home/antigravity/xcover5-os-workspace/FLASHING_GUIDE.md) (BIT `K` 다운그레이드 방지 경고, EFS·순정 백업, 단계별 Bring-up, Key Mapper·Obtainium·PC-Free 업데이트, 롤백 절차 포함).
- **완료 조건 (Acceptance Criteria):**
  - [x] 정적 검증 4개 항목(용량, SELinux, `.so`/APK 의존성, microG/무렉 정합성) 전원 PASS.
  - [x] 모든 산출물 SHA-256 체크섬 생성 및 검증 완료.
  - [x] `FLASHING_GUIDE.md`에 SW REV/BIT `K` 다운그레이드 방지 경고, EFS 백업, 단계별 롤백 절차 포함 확인.
  - [x] 사용자 Phase 5 진행 및 Google Drive 업로드 승인 획득.

---

### Phase 5: 사용자 수동 Bring-up 및 로그 기반 패치 루프 — `[진행 중]`
- **절대 원칙:** 에이전트는 실기기 플래싱/조작 명령을 실행하지 않음. 사용자가 PC에서 직접 수행 후 `logs/`에 로그 업로드.
- **실기기 Bring-up 발견 및 보정 내역 (Evidence-First):**
  1. **`v1.1` (`SignerVer03` BIT `K` 보존 패치 — 실기기 통과 완료):**
     - 초기 `v1.0` `vbmeta` 플래싱 시 S-Boot `SW REV. CHECK FAIL(VBMETA) DEVICE: 0x14, BINARY: 0x0` 발생 → 순정 `vbmeta.img`·`boot.img`·`recovery.img`의 784B `SignerVer03`(`SRPUG21A020`) 푸터를 보존하도록 [make_disabled_vbmeta.py](file:///home/antigravity/xcover5-os-workspace/scripts/make_disabled_vbmeta.py) 및 [repack_bootimg.py](file:///home/antigravity/xcover5-os-workspace/scripts/repack_bootimg.py) 수정 → 실기기 `vbmeta`·`boot`·`recovery` 플래싱 및 리커버리 부팅 성공 확인.
  2. **`v1.2` (순수 Odin `AP` `super.img` 통합 패키지 — 2026 3-메뉴 순정 리커버리 대응):**
     - 실기기 리커버리 화면에서 2026년 삼성 `G525NKXSKEZL3` 순정 리커버리가 수동 `Apply update from ADB`/`SD card` 메뉴를 제거(3개 항목만 제공)한 사실 확인.
     - [patch_boot_fstab.py](file:///home/antigravity/xcover5-os-workspace/scripts/patch_boot_fstab.py)(`boot_lightweight_v1.2.img` ramdisk `fstab.s5e3830`에서 `product /product` 주석 처리해 GSI `/product -> /system/product` 심볼릭 보호) + [build_super_img.py](file:///home/antigravity/xcover5-os-workspace/scripts/build_super_img.py)(LP v10.0 sparse `super.img` 생성·`simg2img` 바이트 역검증 통과)로 **`4_SM-G525N_K_AP_los21_microg_v1.2.tar`** (`boot` + `recovery` + `super`, 3.5 GiB) 조립 완료 ([PHASE4_SHA256SUMS_v1.2.txt](file:///home/antigravity/xcover5-os-workspace/logs/PHASE4_SHA256SUMS_v1.2.txt)).
- **작업 항목:**
  1. **단계별 Bring-up (사용자 수동 수행):**
     - Step 5.1: 순정 BIT `K` + `v1.1` `vbmeta_disabled` + `boot`/`recovery` 리커버리 부팅 검증 *(완료)*.
     - Step 5.2: Windows Odin `AP` 슬롯으로 `4_SM-G525N_K_AP_los21_microg_v1.2.tar` 플래싱 → 리커버리 `Wipe data/factory reset` → `Reboot system now` *(진행 중)*.
  2. **로그 기반 안정화 루프 (`logs/` 분석 → 최소 Diff 패치):**
     - 사용자가 업로드한 `logcat`, `dmesg`, `console-ramoops` 분석.
     - 주요 검증/안정화 대상: 화면 잠금 후 슬립 웨이크업(Deep Sleep 복귀), 밝기 조절, 오디오(스피커/이어폰/BT), Wi-Fi, 블루투스, XCover 물리 키 동작(`F1` + Key Mapper), microG Self-Check 전체 항목, PC 없는 업데이트(`/cache/recovery/command` 호환성 및 향후 커스텀 리커버리 옵션 점검).
- **산출물:** 원인 분석 노트, 최소 Diff 패치(`patches/bringup/*.patch`), 안정화 검증 체크리스트.
- **완료 조건 (Acceptance Criteria):**
  - [ ] 부트루프 없이 홈 화면 진입 및 10회 연속 화면 잠금/슬립 웨이크업 정상 동작.
  - [ ] Wi-Fi, 블루투스, 오디오, 밝기 조절, XCover 물리 키 정상 동작.
  - [ ] microG Self-Check 필수 항목(Signature Spoofing 포함) 전체 통과 및 Aurora Store 앱 설치 검증.
  - [ ] 사용자 Phase 6 진입 승인 획득.

---

### Phase 6: 정량 성능 검증 및 릴리즈 고정
- **작업 항목:**
  1. 순정 One UI 6.1 기준치(사용자가 측정한 베이스라인) 대비 커스텀 OS 정량 지표 비교:
     - 콜드 부팅 시간 (초)
     - 부팅 직후 가용 RAM (MB)
     - 주요 앱 콜드 스타트 시간 (ms)
     - 5개 앱 순차 전환 시 백그라운드 리로드 횟수
     - `dumpsys gfxinfo` Jank 프레임 비율 (%)
     - 대기 중 배터리 Deep Sleep 진입률 (%)
     - microG Self-Check 전체 통과 여부
  2. 미달 항목이 있으면 최종 미세 튜닝 후 재측정.
  3. 최종 패치·오버레이·커널 설정·빌드 스크립트·체크섬을 Git 태그(`v1.0-sm-g525n-los21-microg`)로 고정하고 릴리즈 노트 작성.
- **산출물:** 정량 벤치마크 비교 리포트, 최종 릴리즈 아티팩트 + SHA-256, Git 릴리즈 태그.
- **완료 조건 (Acceptance Criteria):**
  - [ ] 순정 대비 체감 성능 및 RAM/Jank/Deep Sleep 지표 개선 확인.
  - [ ] microG Self-Check 100% 통과 및 일상 서브폰 안정성 확인.
  - [ ] 모든 설정/패치가 재현 가능한 형태로 Git 태그 고정 완료.
