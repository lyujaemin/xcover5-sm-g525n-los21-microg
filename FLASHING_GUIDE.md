# FLASHING_GUIDE.md — Samsung Galaxy XCover 5 (`SM-G525N`) 수동 플래싱 및 PC-Free 업데이트 가이드

> **대상 모델:** Samsung Galaxy XCover 5 국내판 (`SM-G525N`, Exynos 850 / `s5e3830`)  
> **베이스 펌웨어:** `G525NKXSKEZL3` (Android 14 / One UI 6.1, `KOO`, 보안 패치 `2026-12-05`)  
> **원칙:** 모든 실기기 조작과 Odin 플래싱은 **사용자가 Windows PC에서 직접 수행**합니다 ([RULES.md](file:///home/antigravity/xcover5-os-workspace/RULES.md) 규칙 3).

---

## ⚠️ [필수 경고] `SM-G525N` 부트로더 바이너리 버전(SW REV / BIT) 다운그레이드 금지

- 본 릴리즈의 모든 커널·리커버리·vbmeta 패키지는 **SW REV / BIT `K` (`G525NKXS[K]EZL3`)** 기반입니다.
- 삼성 기기의 Anti-Rollback 보호로 인해 **현재 기기의 BIT보다 낮은 버전의 이미지를 Odin으로 플래싱하면 `SW REV. CHECK FAIL (BOOTLOADER)` 오류 또는 영구 벽돌(Hard Brick) 위험**이 있습니다.
- **반드시 확인:** 기기 `설정 → 휴대전화 정보 → 소프트웨어 정보 → 빌드 번호`가 `...G525NKXS[K]...` (BIT `K`)인지 확인하세요.
  - 현재 기기가 BIT `K` 미만(예: `8`~`J`)이라면 **먼저 순정 `G525NKXSKEZL3` 펌웨어(`BL`+`AP`+`CP`+`CSC`)를 Odin으로 플래싱해 BIT `K`로 맞춘 뒤** 아래 절차를 진행하세요.
  - 만약 향후 기기가 BIT `L` 이상으로 올라갔다면 본 `K` 패키지를 절대 플래싱하지 말고 Phase 1부터 새 BIT로 다시 빌드해야 합니다.

---

## 1. 사전 준비 및 필수 백업 체크리스트

- [ ] **순정 복구용 원본 보관:** `SAMFW.COM_SM-G525N_KOO_G525NKXSKEZL3_fac.zip` (압축 해제된 `BL`/`AP`/`CP`/`CSC` 4개 파일) PC 보관 확인
- [ ] **개인 데이터 및 EFS 백업:** 모든 사진·연락처·인증서 외부 백업 (부트로더 언락 및 최초 설치 시 `/data` 공장 초기화 필수)
- [ ] **도구 준비 (Windows PC):** 삼성 USB 드라이버, Odin 3.14.x (Patched 또는 공식), Android Platform Tools (`adb`)
- [ ] **부트로더 언락 완료:**
  1. `설정 → 휴대전화 정보 → 소프트웨어 정보 → 빌드 번호` 7회 탭 → `개발자 옵션` 활성화
  2. `개발자 옵션 → OEM 잠금 해제` 켜기 + `USB 디버깅` 켜기
  3. 전원 끄기 → **볼륨 상 + 볼륨 하**를 동시에 누른 채 PC USB 연결 → Download Mode 경고 화면에서 **볼륨 상 길게 누르기 (Device Unlock Mode)** → 언락 승인 (기기 초기화됨)
- [ ] **산출물 SHA-256 무결성 검증 (Windows PowerShell):**
  ```powershell
  Get-FileHash .\2_SM-G525N_K_vbmeta_disabled_v1.1.tar -Algorithm SHA256
  Get-FileHash .\4_SM-G525N_K_AP_los21_microg_v1.2.tar -Algorithm SHA256
  ```
  - 출력값이 `SHA256SUMS_v1.1.txt` ([PHASE4_SHA256SUMS_v1.1.txt](file:///home/antigravity/xcover5-os-workspace/logs/PHASE4_SHA256SUMS_v1.1.txt)) 및 `SHA256SUMS_v1.2.txt` ([PHASE4_SHA256SUMS_v1.2.txt](file:///home/antigravity/xcover5-os-workspace/logs/PHASE4_SHA256SUMS_v1.2.txt))와 **1글자도 빠짐없이 일치**해야 합니다.
  - `4_SM-G525N_K_AP_los21_microg_v1.2.tar` SHA-256: `95df4ac448f66fe56194626c29f88c7b467a03eade32b0682de7ca9915ecec73`

---

## 2. Phase 5 단계별 수동 Bring-up 절차 (v1.2 순수 Odin `AP` 직플래싱 방식)

> **참고 (2026 삼성 순정 리커버리 변경 사항):** `G525NKXSKEZL3` 순정 리커버리는 수동 메뉴에서 `Apply update from ADB` / `Apply update from SD card` 항목이 제거되어 3개 메뉴(`Reboot system now`, `Wipe data/factory reset`, `Power off`)만 표시됩니다. 따라서 **`v1.2` 통합 Odin `AP` 패키지**로 `boot` + `recovery` + `super`(LineageOS 21 + microG + 순정 `vendor`/`odm`)를 Windows Odin에서 한 번에 설치합니다.
>
> **Odin 공통 옵션:** `Options` 탭에서 **`Re-Partition` 절대 체크 금지**, **`Auto Reboot` 체크 해제** 권장 (수동으로 리커버리/재부팅 제어).

### Step 1: AVB 검증 비활성화 (`v1.1`, 최초 1회)
*(이미 `2_SM-G525N_K_vbmeta_disabled_v1.1.tar`를 성공적으로 플래싱했다면 이 단계는 건너뛰고 Step 2로 바로 진행합니다.)*
1. 기기를 Download Mode(전원 꺼짐 상태에서 **볼륨 상 + 하 + USB 연결**)로 진입합니다.
2. Odin `USERDATA` 슬롯(또는 `AP` 슬롯)에 `2_SM-G525N_K_vbmeta_disabled_v1.1.tar`를 넣고 `Start` 클릭합니다.

### Step 2: 초경량 LineageOS 21 + microG + Zero-Lag 커널 통합 설치 (`v1.2`)
1. 기기를 **Download Mode**로 진입합니다:
   - 현재 리커버리 화면이라면 **`Power off`** 선택 → 전원이 완전히 꺼진 뒤 **볼륨 상 + 볼륨 하**를 동시에 누른 채 PC USB 연결 → 경고 화면에서 **볼륨 상 1회 짧게 누르기** (`Downloading...` 표시 확인).
2. Windows Odin 실행 → `Options` 탭에서 **`Re-Partition` 해제**, **`Auto Reboot` 해제** 확인.
3. **`AP` 슬롯**에 **`4_SM-G525N_K_AP_los21_microg_v1.2.tar`** (약 3.5 GB)을 선택합니다.
   - *(주의: 파일 크기가 커서 Odin이 파일 검사하는 동안 10~30초 정도 멈춘 것처럼 보일 수 있습니다. 응답 없음이 떠도 끄지 말고 기다리세요.)*
4. `Start` 클릭 → 초록색 **`PASS!`** 표시될 때까지 대기 (USB 케이블 분리 금지, 약 2~4분 소요).

### Step 3: 최초 1회 공장 초기화 후 부팅 (3개 메뉴 리커버리 화면 그대로 사용)
1. Odin `PASS!` 후 USB를 연결한 상태에서 **볼륨 하 + 전원**을 7초간 길게 눌러 강제 재부팅합니다.
2. 화면이 꺼지는 순간 **볼륨 상 + 전원**으로 바로 바꿔 길게 눌러 **Recovery Mode**로 진입합니다.
3. 리커버리 화면(3개 메뉴)에서 볼륨 키로 이동, 전원 키로 선택:
   - **`Wipe data/factory reset`** → **`Factory data reset`** 실행 (최초 설치 시 1회 필수).
   - 완료 후 **`Reboot system now`** 선택.
4. 최초 부팅은 **2~4분** 정도 소요됩니다 (LineageOS 로고 애니메이션 후 초기 설정 화면 진입).

---

## 3. 최초 부팅 후 필수 3분 설정

1. **XCover 측면 물리 버튼 자유 지정 (`Key Mapper`):**
   - 앱 서랍에서 사전 설치된 **Key Mapper** 실행 → 안내에 따라 접근성(Accessibility) 권한 허용.
   - `+` → **`트리거 기록(Record trigger)`** → 기기 좌측 **XCover 전용 버튼** 누르기 (`F1`으로 자동 인식됨).
   - **짧게 누르기 / 두 번 누르기 / 길게 누르기**별로 원하는 동작(손전등, 카메라, 원하는 앱 실행, 스크린샷, 미디어 제어 등)을 자유롭게 지정합니다.
2. **microG Self-Check & FCM 알림 활성화:**
   - `설정 → 시스템 → microG Settings` (또는 앱 서랍 microG) → **`Self-Check`** 진입.
   - Signature Spoofing 및 권한 항목 체크 확인 → **`Cloud Messaging`** 활성화 (메신저 등 푸시 알림 수신).
3. **PC 없는 향후 소프트웨어 업데이트 설정:**
   - **일반 앱 업데이트:** 사전 설치된 **Aurora Store** 사용.
   - **microG / Aurora Store / Key Mapper 업데이트 (PC 없음):**
     - 사전 설치된 **Obtainium** 실행 → `가져오기/내보내기 → Obtainium 가져오기` → `/system/etc/obtainium_xcover5_apps.json` 선택 (4개 핵심 앱 공식 소스 자동 등록).
   - **향후 OS / 커널 업데이트 (PC 없음):**
     - **커널 전용 업데이트 (`5_*_kernel_only_ota_*.zip`, ~20 MiB):** 폰에서 다운로드 후 터미널/셸에서 `xcover5-ota apply /sdcard/Download/<파일>.zip` 실행 → `/cache`에 스테이징 후 리커버리 재부팅 시 **PC·SD카드 없이 자동 적용**.
     - **OS 전체 업데이트 (`4_*_full_ota_*.zip`, 사용자 `/data` 보존):** 폰에서 새 서명 `.zip`을 microSD에 저장 → 리커버리 재부팅 → **`Apply update from SD card`** 선택 (업데이트 시에는 **`Wipe data` 하지 않음** → 앱과 데이터 그대로 유지!).

---

## 4. Phase 5 트러블슈팅 로그 추출 방법 (문제 발생 시)

부팅 오류·화면 슬립 웨이크업·밝기·오디오·Wi-Fi/BT·microG 이슈가 생기면 추측으로 수정하지 않고 아래 명령으로 추출한 파일을 `./xcover5-os-workspace/logs/`에 업로드해 주세요:
```powershell
adb logcat -d > logcat.txt
adb shell dmesg > dmesg.txt
adb shell "cat /sys/fs/pstore/console-ramoops-0 2>/dev/null || cat /sys/fs/pstore/console-ramoops 2>/dev/null" > console-ramoops.txt
```

---

## 5. 완전 순정 복구 (롤백) 절차

언제든 순정 One UI 6.1로 돌아가려면:
1. Download Mode 진입 → Odin에서 보관해 둔 순정 `G525NKXSKEZL3` 파일 4개(`BL`, `AP`, `CP`, `CSC`)를 각각 해당 슬롯에 로드.
2. `Re-Partition` 해제 확인 후 `Start` 클릭 → 순정 One UI 6.1로 완전 복구됩니다.
