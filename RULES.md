# RULES.md — Antigravity 절대 준수 규칙 (안전장치 & 거버넌스)

본 문서의 모든 규칙은 Phase 0부터 Phase 6까지 예외 없이 적용한다.

---

## 규칙 1. 워크스페이스 격리 (컨텍스트 폭발 방지)
- 프로젝트 공식 작업 디렉터리는 `./xcover5-os-workspace/` 하위로만 엄격히 격리한다:
  - `PLAN.md`, `RULES.md`, `DEVICESPEC.md`
  - `patches/` (커널·시스템·Bring-up 재현 가능 패치)
  - `overlays/` (`SM-G525N` 전용 RRO 오버레이 및 `.kl` 키레이아웃)
  - `kernel-config/` (경량화 커널 `defconfig` fragment 및 설정 비교표)
  - `microg/` (`privapp-permissions-microg.xml`, `sysconfig`, 패키지 메타데이터)
  - `scripts/` (덤프 분석, 빌드, 리팩, 정적 검증 자동화 스크립트)
  - `logs/` (사용자가 실기기에서 추출해 업로드한 `logcat`, `dmesg`, `console-ramoops`)
- 대용량 AOSP/LineageOS 소스 트리, 전체 커널 소스 트리, 순정 펌웨어 덤프, 대용량 `.img`/`.tar` 바이너리는 **절대 `./xcover5-os-workspace/` 내부에 두거나 에이전트 인덱싱 대상에 포함하지 않는다.**
  - 대용량 외부 빌드/추출 파일은 별도 격리 경로(예: `/home/antigravity/.external-build/`)에서 다루고, 필요한 메타데이터·패치·스크립트만 `./xcover5-os-workspace/`로 반입한다.

---

## 규칙 2. 장시간·대용량·파괴적 명령 승인 게이트 (STOP & ASK)
아래 범주에 해당하는 명령은 **절대 임의로 실행하지 않는다**:
- `repo sync`, AOSP/LineageOS 풀 빌드(`mka`, `make`), 커널 전체 클린(`make clean`, `make mrproper`)
- `rm -rf` 등 파괴적 삭제 명령
- 수백 MB ~ 수 GB 단위 펌웨어·GSI·커널 소스·툴체인 다운로드
- `sudo apt-get install` 등 시스템 패키지 대량 설치

**필수 절차:** 실행 전 반드시 아래 4가지를 먼저 보고하고 **사용자의 명시적 승인**을 받은 뒤 실행한다.
1. 실행할 **정확한 명령어**
2. **예상 소요 시간**
3. **예상 디스크 사용량** (현재 잔여 용량 대비 여유 포함)
4. **실행 목적**

---

## 규칙 3. 실기기 조작 및 플래싱 절대 금지 + `SM-G525N` 바이너리 다운그레이드 경고
- 에이전트는 `odin`, `heimdall`, `adb reboot`, `adb sideload`, `fastboot`, `dd` 등 **실기기 파티션을 읽거나 쓰거나 재부팅하는 모든 명령을 절대 실행하지 않는다.**
- 빌드 완료 시 에이전트가 제공하는 범위는 **SHA-256 체크섬이 검증된 산출물(`.img`, `.tar`)**과 **사용자가 Windows PC에서 Odin으로 직접 실행할 수동 플래싱 체크리스트**로 한정한다.

> ### ⚠️ [필수 경고] Samsung `SM-G525N` 부트로더 바이너리 버전(SW REV / BIT) 다운그레이드 금지
> - Samsung 기기(`SM-G525N`)는 부트로더에 **Anti-Rollback (SW REV / BIT, 펌웨어 빌드 문자열 뒤에서 5번째 문자)** 보호가 걸려 있다.
> - 현재 기기에 설치된 바이너리(BIT)보다 **낮은 버전의 BL/AP/커널/리커버리 이미지를 Odin으로 플래싱하면 `SW REV. CHECK FAIL (BOOTLOADER)` 오류로 거부되거나 영구 벽돌(Hard Brick) 위험**이 있다.
> - 모든 플래싱 작업 전 반드시 아래를 선행한다:
>   1. 현재 기기의 정확한 SW REV(BIT) 버전과 대상 산출물의 베이스 SW REV 버전 일치 여부 대조.
>   2. **EFS 파티션 및 순정 펌웨어 전체 백업** 확보.
>   3. 산출물 다운로드 후 Windows PC에서 `SHA-256` 체크섬 일치 여부 검증.
> - 본 경고 블록은 Phase 4의 `FLASHING_GUIDE.md` 및 모든 후속 플래싱 안내에 예외 없이 포함한다.

---

## 규칙 4. 추측 금지 (Evidence-First)
- `SM-G525N` 순정 Android 14 펌웨어 및 삼성 오픈소스 커널에서 실제 추출·확인하지 않은 아래 항목은 **절대 추측값으로 채우지 않는다**:
  - 부트로더 바이너리 버전 (SW REV / BIT)
  - `super` 파티션 전체 크기 및 내부 파티션 레이아웃/파일시스템
  - 커널 `defconfig` 파일명 및 개별 `CONFIG_*` 플래그
  - Vendor HAL 버전, `manifest.xml`, `fstab` 마운트 옵션
  - XCover 측면 물리 버튼의 Linux Keycode / Android Keylayout 매핑
  - 백라이트 `max_brightness` 및 sysfs 경로
- 확인 전 모든 미확정 값은 **`TBD (실제 덤프 필요)`** 로 표기하며, 실측값 기재 시 반드시 근거 파일 경로를 함께 기록한다.

---

## 규칙 5. 최소 패치 & 로그 기반 디버깅
- 업스트림 소스(삼성 커널, LineageOS, TrebleDroid 등)를 추적 불가능하게 직접 덮어쓰지 않는다.
- 모든 변경 사항은 재현 가능한 패치 파일(`patches/*.patch`), `kernel-config/*.fragment`, 또는 독립 오버레이(`overlays/`)로 관리해 추후 Track B(풀 네이티브 포팅) 이식 시 재사용할 수 있게 한다.
- 실기기 부팅 오류나 하드웨어 버그(슬립 웨이크업 먹통, 밝기, 오디오, Wi-Fi, 블루투스, XCover 키, microG Self-Check 오류 등)는 **추측으로 수정하지 않는다.**
  - 반드시 사용자가 `./xcover5-os-workspace/logs/`에 업로드한 `logcat`, `dmesg`, `console-ramoops`를 분석해 원인을 특정한 뒤 **최소 Diff 패치**로만 수정한다.

---

## 규칙 6. Phase 게이트 준수
- 각 Phase 종료 시 `PLAN.md`에 정의된 완료 조건(Acceptance Criteria) 점검 결과를 사용자에게 보고한다.
- **사용자의 명시적 승인 없이 다음 Phase로 자동 진행하지 않는다.**
