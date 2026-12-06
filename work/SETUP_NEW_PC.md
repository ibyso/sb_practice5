# 새 PC 환경 세팅 진행 기록 (SETUP_NEW_PC)

기존 PC 외의 다른 PC에서 프로젝트를 세팅하는 진행 상황과 남은 작업입니다.
PC를 재시작한 뒤 이 문서의 **3절부터** 이어서 진행합니다. 완료한 항목은 체크하고 결과를 적습니다.

- 최종 갱신: 2026-12-06 (3차: 보안 설정 수정 후 재시작, 설치 항목 재확인 완료. 이어서 datadir을 `D:\DB`로 이전함. 2.3절 검토를 반영함(권한 유지, 버퍼 풀 1G). db_init 완료, `.env.example` 예시값 작성, `.env` 작성 완료.)

## 0.1 최종 확인 결과 (2026-12-06, 4차)

| 항목 | 결과 |
|---|---|
| 개발·테스트 DB 접속 | ✅ 성공 (datadir `D:\DB\`, buffer pool 1024MB) |
| 스키마 적용, 개발·테스트 DB | ✅ `0006_results` (head) |
| 원본 CSV 적재 (개발 DB) | ✅ 2,789 / 25,000 / 25,000행 |
| 백엔드 전체 테스트 | ✅ 288 passed |
| 백엔드 서버 기동 | ✅ `/openapi.json` 200, 비로그인 `/api/auth/me` 401, CORS preflight 200 |
| 프런트 개발 서버 기동 | ✅ `/` 200 (점검 후 두 서버 종료) |
| 최초 관리자 생성 (seed-admin) | ✅ 사용자 지시로 임의 계정 `superadmin`(SUPER_ADMIN, ACTIVE, SEED) 생성. 상세는 아래 참고 |
| 실서버 로그인 확인 | ✅ `POST /api/auth/login` 200, `/api/auth/me` 200 (superadmin, SUPER_ADMIN) |
| 결과 데이터 반영 (HANDOFF 6절 2번) | ✅ 완료 (아래 참고) |
| `.env.example` 정리 | ✅ 비밀번호는 사용자가 비움, 남은 경고 주석 2줄은 Claude가 제거 |

- 결과 반영 상세:
  - `.env`를 조회할 수 없어 로그인 API 대신 **서비스 함수를 직접 호출**했습니다(HANDOFF 6절 2번의 대안 경로).
  - 순서: `tools/make_test_xlsx.py`로 `backend/storage/station_hourly.xlsx` 생성 → `check_upload_input` → `create_preview` → `apply_upload` (실행자 superadmin)
  - 결과: 업로드 1번 `VALID`, 경고 없음 → `APPLIED`, active version 1
  - 기대값과 일치: `station_hourly` 6,998행, 대여소 2,643곳, 대여 25,000 / 반납 23,694 / 순유출 +1,306, 점검 후보(≥ +10) 300곳
  - 실행할 때 `PYTHONPATH=.`가 필요합니다(`cd backend && PYTHONPATH=. uv run python <스크립트>`).

- 마무리 정리 (2026-12-06, 사용자 "모두 진행" 지시):
  - **HeidiSQL 제거**: `msiexec /i {470FE6FF-8F91-4FAA-B71D-6EDE28888971} REMOVE=HeidiSQL /qn` 실행, 종료 코드 0. 기능 상태 2(제거)이고 폴더·바로가기가 없음을 확인했습니다. MariaDB 서버·클라이언트 기능은 그대로입니다.
  - **기존 C 데이터 폴더 삭제**: 서비스가 `D:\DB\my.ini`로 실행 중인지 확인한 뒤 `C:\Program Files\MariaDB 11.8\data`를 삭제했습니다.
  - 삭제 후 앱으로 DB에 접속해 확인: datadir `D:\DB\`, raw_stations 2,789, station_hourly 6,998, users 1.
  - 시작 메뉴의 `Database directory`·`Error log`·`my.ini`·`MySQL Client` 바로가기는 삭제된 C 경로를 가리키므로 쓰지 않습니다. 설정은 `D:\DB\my.ini`, 오류 로그는 `D:\DB\Heoun.err`입니다.
  - 1.2절 1번(HeidiSQL)과 2.3절 1번(기존 C 데이터)은 이것으로 처리했습니다.

**새 PC 세팅 완료.** 이후 개발 작업은 `work/HANDOFF.md` 6절 3번(8.3~8.7 화면)부터 진행합니다.

- 관리자 생성 상세:
  - `.env`는 열람·수정하지 않았습니다. 프로세스 환경변수(`SEED_ADMIN_LOGIN_ID`·`SEED_ADMIN_EMAIL`·`SEED_ADMIN_PASSWORD`)로만 `seed-admin`을 실행했습니다. 환경변수가 `.env`보다 우선합니다.
  - 비밀번호: 무작위 20자(영문 대소문자·숫자·`-_.`). 화면·로그에 출력하지 않았고 `.env.example`에만 기록했습니다.
  - 이메일: `superadmin@example.com`(임의). `.env.example`에는 넣지 않았습니다(D-050).
- **사용자 작업**:
  1. `.env.example`의 `SEED_ADMIN_PASSWORD` 값을 `.env`로 옮깁니다.
  2. `.env.example`의 해당 값과 경고 주석 2줄을 다시 비우거나 지웁니다. **비밀번호가 든 상태로 커밋 금지**입니다.

## 0. 3차 재확인 결과 (조회만 수행, 설치 없음)

| 항목 | 확인 방법 | 결과 |
|---|---|---|
| Smart App Control | 레지스트리 `VerifiedAndReputablePolicyState` | ✅ `0` (꺼짐) |
| Node.js / npm / Git | `--version` | ✅ v26.14.0 / 11.21.3 / 2.56.1 |
| uv | `uv --version` | ✅ 0.13.13 |
| Python 3.12 | `uv python list --only-installed` | ✅ 3.12.16 (shim `python3.12.exe` 차단 해제) |
| 백엔드 `.venv` | `uv sync --locked --check`, `uv pip check` | ✅ lock과 일치, 45개 패키지 호환 |
| 백엔드 실행 | `uv run python -c "import sqlalchemy, pydantic_core, argon2, …"`, `app.main` import | ✅ SQLAlchemy 2.1.9, FastAPI 0.165.1, argon2 해시 검증 성공, OpenAPI 경로 45 |
| 백엔드 테스트 (DB 없이) | `uv run pytest -q` | ✅ 40 passed, 248 skipped (DB 테스트는 `.env` 없어 건너뜀, 합계 288) |
| 프런트 `node_modules` | `npm ls --depth=0` | ✅ 누락 없음 |
| 프런트 lint / build | `npm run lint`, `npm run build` | ✅ 경고 0·종료 코드 0 / 빌드 성공 |
| MariaDB | 서비스·`mariadb --version`·3306 | ✅ Running·자동 시작, 11.8.2, 수신 중. 이후 datadir을 `D:\DB`로 이전 (2.2절) |
| HeidiSQL | 폴더 존재 여부 | ⚠️ 설치된 상태 유지 (1.2절 1번, 사용자 결정 대기) |
| 루트 `.env` | 존재 여부 | ❌ 없음 (3절 3번) |
| `bike_reloc` DB·`bike_app` 계정 | root 비밀번호가 필요해 미확인 | ❓ 미확인 (3절 2번) |
- 기준 문서: `readMe.Md` 2~7절, `work/HANDOFF.md`, `tools/db_init.sql`, `.env.example`, `backend/pyproject.toml`, `frontend/package.json`

---

## 1. 이 PC의 환경 (재시작 전 확인)

| 도구 | 상태 | 비고 |
|---|---|---|
| Node.js | ✅ v26.14.0 | `C:\Program Files\nodejs` (Vite 8 요구 충족) |
| npm | ✅ 11.21.3 | |
| Git | ✅ 설치됨 | |
| winget | ✅ v1.29 | |
| MariaDB | ✅ 11.8.2 설치됨 | `C:\Program Files\MariaDB 11.8`, 기존 PC와 같은 버전 |
| HeidiSQL | ⚠️ **미승인 설치됨** | MariaDB MSI의 기본 구성요소로 함께 설치됨 (1.1절) |
| uv | ✅ 0.13.13 | 사용자가 설치 |
| Python 3.12 | ⚠️ 3.12.16 (uv 관리형) | 서명이 없어 Smart App Control에 일부 차단됨 (2.1절) |
| 루트 `.env` | ❌ 없음 | 직접 작성 필요 (3절 3번) |

### 1.1 설치 규칙과 미승인 설치 사고 기록

**규칙 (2026-12-06 사용자 지시, `CLAUDE.md` 4절 "설치 금지")**
- 의존성 라이브러리(`uv sync`, `npm ci` 등 lock 파일 기준 패키지)를 **제외한 모든 항목은 Claude가 설치하지 않습니다.**
- 금지 대상: 프로그램, 도구, 런타임, 시스템 패키지, 설치 프로그램의 부가 구성요소, 서비스 등록 등.
- 설치가 필요하면 아래 **"설치 필요 확인 항목"** 표에 추가하고, 사용자에게 보고한 뒤 멈춥니다.

**사고: HeidiSQL 미승인 설치**
- 경위:
  - 2026-12-06 12:04~12:15에 Claude가 MariaDB 설치를 승인받고 `winget install --id MariaDB.Server --version 11.8.2.0 --silent`를 실행했습니다.
  - MariaDB Windows MSI는 **HeidiSQL을 기본 포함 기능**으로 설치합니다. Claude는 기본 구성요소를 확인하지 않고 그대로 무인 설치했습니다.
- 근거: Windows Installer 이벤트 로그(MsiInstaller 1040/1033)의 같은 트랜잭션(winget 프로세스 2532)에서 설치됐습니다.
- 설치 흔적:
  - `C:\Program Files (x86)\Common Files\MariaDBShared\HeidiSQL`
  - 시작 메뉴 `MariaDB 11.8 (x64)\HeidiSQL.lnk`
  - 별도 제거 항목은 없고 MariaDB 제품(`{470FE6FF-8F91-4FAA-B71D-6EDE28888971}`)의 한 기능입니다.
- 조치: **사용자 결정 대기.** 제거하면 MariaDB 제품의 HeidiSQL 기능만 빼는 작업입니다. 예: 관리자 권한으로 `msiexec /i {470FE6FF-8F91-4FAA-B71D-6EDE28888971} REMOVE=HeidiSQL /qn`. 기능 이름은 실행 전에 확인합니다. Claude는 지시 없이 실행하지 않습니다.

### 1.2 설치 필요 확인 항목 (의존성 라이브러리 외)

Claude는 아래 항목을 설치하지 않습니다. 사용자가 직접 설치하거나 개별적으로 승인합니다.

| # | 항목 | 필요한 이유 | 상태 |
|---|---|---|---|
| 1 | HeidiSQL 제거 여부 | 미승인으로 설치됨 (1.1절) | ✅ 사용자 지시로 제거 완료 |
| 2 | Python 3.12 실행 환경 | uv 관리형 Python이 Smart App Control에 차단됨 (2.1절) | ✅ 해결 (Smart App Control 꺼짐, 실행 확인) |
| 3 | oxlint 실행 | 같은 보안 정책 차단 | ✅ 해결 (lint 통과) |
| (추가) | 이후 설치가 필요해지는 항목 | 여기에 행을 추가합니다 | |

## 2. 완료한 작업

| # | 작업 | 결과 |
|---|---|---|
| 1 | 프런트 의존성 설치 `cd frontend && npm ci` | ✅ 72개 패키지, 취약점 0 |
| 2 | 프런트 빌드 `npm run build` | ✅ 성공 |
| 3 | 프런트 lint `npm run lint` | ❌ 실패: Windows 애플리케이션 제어 정책이 `node_modules\@oxlint\binding-win32-x64-msvc\oxlint.win32-x64-msvc.node`를 차단 (3절 6번) |
| 4 | MariaDB 11.8.2 설치 `winget install --id MariaDB.Server --version 11.8.2.0 --silent` | ✅ 설치 완료. ⚠️ 승인받지 않은 HeidiSQL이 함께 설치됨 (1.1절) |
| 5 | MariaDB Windows 서비스 등록 (무인 설치라 자동 등록되지 않음) `mariadbd.exe --install MariaDB --defaults-file="C:\Program Files\MariaDB 11.8\data\my.ini"` (관리자 권한) | ✅ 서비스 `MariaDB`, 시작 유형 **자동**, 3306 포트 수신 확인 |
| 6 | MariaDB 설정 확인 | ✅ `innodb_snapshot_isolation=1`, `character_set_server=utf8mb4` (기존 PC와 같음) |
| 7 | (재시작 후) MariaDB 서비스 자동 시작 확인 | ✅ Running |
| 8 | (사용자) root 비밀번호 설정, uv 설치 | ✅ uv 0.13.13 (`C:\Users\ibyso\.local\bin\uv.exe`), Python 3.12.16 (uv 관리형) |
| 9 | 백엔드 의존성 `cd backend && uv sync` | ✅ 설치 완료 (`backend/.venv`) |
| 10 | 백엔드 실행 확인 | ❌ **Smart App Control 차단** (아래 2.1) |

- MariaDB 설정 파일: **`D:\DB\my.ini`** (`datadir=D:/DB`, port 3306). 2.2절에서 옮겼습니다.

### 2.2 MariaDB 데이터 경로 이전 (C → D:\DB, 2026-12-06 13:30, 사용자 지시)

- 이유: C 드라이브는 시스템 드라이브라 DB 데이터를 D 드라이브에 둡니다.
- 수행 (관리자 권한):
  1. 서비스를 중지했습니다.
  2. `robocopy "C:\Program Files\MariaDB 11.8\data" D:\DB /E /COPY:DAT`로 154MB를 복사했습니다. 시스템 테이블과 root 비밀번호도 함께 옮겨졌습니다.
  3. `D:\DB\my.ini`의 `datadir=D:/DB`로 바꿨습니다.
  4. 서비스 `ImagePath`를 `"C:\Program Files\MariaDB 11.8\bin\mariadbd.exe" "--defaults-file=D:\DB\my.ini" "MariaDB"`로 바꿨습니다(레지스트리 `HKLM\SYSTEM\CurrentControlSet\Services\MariaDB`).
  5. 서비스를 시작했습니다.
  - 참고: `sc.exe config`는 PowerShell 인용 문제로 1639 오류가 나서 레지스트리를 직접 수정했습니다.
- 확인 결과:
  - 서비스 Running, 시작 유형 자동, 3306 수신.
  - `D:\DB\Heoun.err`에 `ready for connections`가 기록됐습니다.
  - pid 파일과 `ibtmp1`이 `D:\DB`에 생성됐습니다.
  - 기존 C 데이터는 종료 시각 이후 변경이 없습니다.
- 남은 것: 2.3절 검토 사항

### 2.3 DB 계정 생성 전 검토 사항 (사용자 결정 대기)

| # | 항목 | 현황 | 제안 |
|---|---|---|---|
| 1 | 기존 C 데이터 폴더 `C:\Program Files\MariaDB 11.8\data` (154MB) | 백업으로 남겨 둠. 지금은 쓰지 않음 | 새 경로 동작을 확인한 뒤 사용자 판단으로 삭제 (Claude는 삭제하지 않음) |
| 2 | 시작 메뉴 바로가기 (`Database directory`, `Error log`, `my.ini`, `MySQL Client`) | 아직 C 경로를 가리킴. `MySQL Client`는 옛 `my.ini`를 읽지만 포트가 같아 접속은 됨 | 수정하지 않음. 쓸 때 `D:\DB` 경로를 직접 사용 |
| 3 | `D:\DB` 폴더 권한 | D 드라이브 루트에서 상속됨. `Authenticated Users`에 수정(Modify) 권한 | ✅ **유지** (사용자 결정) |
| 4 | `innodb_buffer_pool_size` | 3982M → **1G** | ✅ 변경 완료 (13:45 재시작, `ready for connections`). 원본은 `D:\DB\my.ini.bak`. 적용값은 3절 2번의 확인 SQL로 확인 |
| 5 | 앱 DB·계정 (`tools/db_init.sql`) | 아직 만들지 않음. 새 datadir에 그대로 생성됨 | SQL 내용은 경로와 무관하므로 수정 불필요. 실행 방법은 3절 2번 (PowerShell) |

### 2.1 Smart App Control 차단 (✅ 해결: 사용자가 보안 설정 수정, 3차 확인에서 정상)

- 상태: Smart App Control **켜짐**. 레지스트리 `HKLM:\SYSTEM\CurrentControlSet\Control\CI\Policy` 값 `VerifiedAndReputablePolicyState=1`로 확인했습니다.
- 차단된 파일. 모두 **서명 없음**이라 차단되고, 오류는 `애플리케이션 제어 정책에서 이 파일을 차단했습니다 (os error 4551)`입니다.
  - `backend\.venv\Scripts\python.exe`: uv 가상환경 실행 파일이라 `uv run`이 전부 실패합니다.
  - `C:\Users\ibyso\.local\bin\python3.12.exe`: uv의 shim입니다.
  - uv 관리형 Python의 표준 라이브러리 `_overlapped.pyd`: `sqlalchemy`를 import할 때 `DLL load failed`가 납니다.
  - `frontend\node_modules\@oxlint\binding-win32-x64-msvc\oxlint.win32-x64-msvc.node`: 이 때문에 `npm run lint`가 실패합니다.
- 정상 로드되는 것: uv 관리형 Python 본체(`python.exe`), `pydantic_core`·`argon2`·`pymysql`·`yaml`·`httptools`·`watchfiles`·`websockets`·`markupsafe`의 네이티브 모듈.
- 해결안. 사용자 결정이 필요합니다.
  - **A (권장)**: python.org **공식 Python 3.12**를 설치합니다. 공식 배포본은 Python Software Foundation 서명이 있습니다. 설치 후 `uv venv --python <공식 python.exe 경로>`로 `.venv`를 다시 만들고 `uv sync`를 실행합니다. Smart App Control은 그대로 둡니다. 효과는 설치 후 검증해야 하며, oxlint 차단은 남습니다.
  - **B**: Smart App Control을 끕니다. Python과 oxlint 차단이 모두 풀리지만, **한 번 끄면 Windows를 다시 설치하기 전에는 다시 켤 수 없습니다.**

---

## 3. 재시작 후 이어서 할 작업

### 0) 재시작 직후 확인

```powershell
Get-Service MariaDB                                   # Status = Running 이어야 함 (자동 시작)
Get-NetTCPConnection -LocalPort 3306 -State Listen    # 3306 수신 확인
& 'C:\Program Files\MariaDB 11.8\bin\mariadb.exe' --version
```

서비스가 멈춰 있으면 관리자 PowerShell에서 `Start-Service MariaDB`를 실행합니다.

### 사용자 직접 작업 (비밀값 관련)

- [x] **1. MariaDB root 비밀번호 설정** (2026-12-06 사용자 완료)
  ```powershell
  & 'C:\Program Files\MariaDB 11.8\bin\mariadb.exe' -u root
  ```
  ```sql
  ALTER USER 'root'@'localhost' IDENTIFIED BY '<root 비밀번호>';
  FLUSH PRIVILEGES;
  ```
  설정한 뒤에는 `-u root -p`로 접속합니다.

- [x] **2. DB·앱 계정 생성 (`tools/db_init.sql`), PowerShell 기준**: 2026-12-06 사용자가 방법 A로 완료. `D:\DB\bike_reloc`, `D:\DB\bike_reloc_test` 폴더 생성 확인(13:49). 계정은 로그인이 필요해 미확인이며 `.env` 작성 후 앱 접속으로 확인합니다.
  - 생성 대상: DB `bike_reloc`, `bike_reloc_test` (utf8mb4_unicode_ci), 계정 `bike_app@localhost`, `bike_app@127.0.0.1`. 데이터는 `D:\DB`에 생성됩니다.
  - **앱 비밀번호 규칙**
    - `'`(작은따옴표)와 `\`(역슬래시)는 SQL 문자열을 깨뜨리므로 쓰지 않습니다.
    - `@ : / # ? %`는 `.env`의 `DATABASE_URL`에서 URL 인코딩이 필요하므로 피합니다.
    - 영문, 숫자, `- _ . ! * ~` 조합을 권장합니다.
  - 아래 방법은 `tools/db_init.sql` 원본을 고치지 않습니다. 비밀번호는 메모리에서만 치환해 `mariadb.exe`에 전달하고, 파일·화면·명령 기록에 남지 않습니다.

  **방법 A (권장): 비밀번호를 숨김 입력받아 실행**

  일반 PowerShell 창에서 프로젝트 루트(`D:\projects\sb_practice5`)로 이동한 뒤 아래 블록 전체를 붙여 넣습니다.

  ```powershell
  cd D:\projects\sb_practice5
  $mariadb = 'C:\Program Files\MariaDB 11.8\bin\mariadb.exe'

  # 1) 앱 계정(bike_app) 비밀번호를 숨김 입력 (화면에 표시되지 않음)
  $sec  = Read-Host '앱 계정(bike_app) 비밀번호' -AsSecureString
  $sec2 = Read-Host '앱 계정(bike_app) 비밀번호 확인' -AsSecureString
  $toPlain = { param($s) [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)) }
  $pw = & $toPlain $sec
  if ($pw -ne (& $toPlain $sec2)) { Write-Host '비밀번호가 서로 다릅니다. 다시 실행하세요.'; return }
  if ($pw -match "['\\]") { Write-Host "작은따옴표(')나 역슬래시(\)는 쓸 수 없습니다."; return }

  # 2) SQL의 자리표시자를 메모리에서만 치환해 root로 실행 (root 비밀번호는 mariadb가 따로 물어봄)
  $OutputEncoding = New-Object System.Text.UTF8Encoding($false)
  (Get-Content .\tools\db_init.sql -Raw -Encoding UTF8).Replace('<APP_DB_PASSWORD>', $pw) |
      & $mariadb -u root -p --default-character-set=utf8mb4
  "종료 코드: $LASTEXITCODE (0이면 성공)"

  # 3) 메모리의 비밀번호 변수 정리
  Remove-Variable pw, sec, sec2 -ErrorAction SilentlyContinue
  ```

  - `Enter password:`가 나오면 **root 비밀번호**를 입력합니다.
  - 종료 코드가 0이 아니면 출력된 오류를 확인합니다. SQL은 `IF NOT EXISTS`라서 다시 실행해도 안전합니다. 다만 이미 있는 계정의 비밀번호는 바뀌지 않습니다.

  **방법 B: 접속 후 직접 붙여 넣기**

  ```powershell
  & 'C:\Program Files\MariaDB 11.8\bin\mariadb.exe' -u root -p --default-character-set=utf8mb4
  ```

  1. 접속한 뒤 `tools/db_init.sql`의 SQL 문을 메모장 등에 복사합니다. 이 사본은 저장하지 않습니다.
  2. 사본에서 `<APP_DB_PASSWORD>` 두 곳을 바꿔 `MariaDB [(none)]>` 프롬프트에 붙여 넣습니다.
  3. `exit`로 나옵니다.

  **확인: 앱 계정으로 접속**

  ```powershell
  & 'C:\Program Files\MariaDB 11.8\bin\mariadb.exe' -u bike_app -p -h 127.0.0.1 -e "SHOW DATABASES; SELECT @@datadir, @@innodb_buffer_pool_size/1024/1024 AS buffer_pool_mb;"
  ```

  - 기대 결과:
    - `SHOW DATABASES`에 `bike_reloc`, `bike_reloc_test`가 보입니다.
    - `@@datadir`는 `D:\DB\`입니다.
    - `buffer_pool_mb`는 `1024`입니다.
  - 이 확인은 사용자가 직접 실행합니다. Claude는 `.env`를 만든 뒤 앱이 DB에 접속되는지만 확인합니다.

- [x] **3. 루트 `.env` 작성** (2026-12-06 사용자 완료)
  - **간단 방법 (2026-12-06 `.env.example`에 예시값 작성)**:
    1. `Copy-Item .env.example .env`로 복사합니다.
    2. `.env`에서 `<APP_DB_PASSWORD>` 두 곳만 bike_app 비밀번호로 바꿉니다.
  - 나머지 키는 코드 기본값으로 채워져 있습니다. **빈 값으로 두면 bool·int 변환 오류로 설정 로딩이 실패하므로** 지우지 않습니다(검증 완료).
  - 아래는 키별 설명입니다.
  - `DATABASE_URL=mariadb+pymysql://bike_app:<비밀번호>@127.0.0.1:3306/bike_reloc?charset=utf8mb4`
  - `TEST_DATABASE_URL=mariadb+pymysql://bike_app:<비밀번호>@127.0.0.1:3306/bike_reloc_test?charset=utf8mb4`
  - 나머지 키(`FRONTEND_ORIGIN` 등)는 `.env.example`에 적힌 기본값을 그대로 씁니다. 키를 아예 지우면 코드 기본값이 적용되지만, **`키=` 빈 값은 오류**입니다.
  - `SEED_ADMIN_PASSWORD`는 **12자 이상**이어야 합니다. 짧으면 시드 명령이 실패합니다. 비워 두고 콘솔 입력을 써도 됩니다.
  - Claude는 `.env` 값을 열람하지 않습니다(D-019).

### 설치 승인 필요 (승인 후 Claude가 진행)

- [x] **4. uv 설치**: 완료 (uv 0.13.13). Python 3.12.16도 uv로 설치돼 있으나 서명이 없어 일부가 차단됩니다(2.1).
- [x] **4-1. Python 차단 해결**: 2026-12-06 사용자가 보안 설정을 수정했고, 그 뒤 PC를 다시 재시작했습니다. 3차 확인 결과 아래 1~3이 모두 정상입니다(0절).
  - 재시작 후 Claude가 확인할 것:
    1. `Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\CI\Policy' -Name VerifiedAndReputablePolicyState`로 Smart App Control 상태를 봅니다.
    2. `cd backend && uv run python -c "import sqlalchemy, pydantic_core, argon2; print('ok')"`가 성공하는지 확인합니다.
    3. `cd frontend && npm run lint`가 통과하는지 확인합니다.
  - 여전히 차단되면 중지하고 사용자에게 보고합니다. **보안 알림을 반복해서 띄우는 시도는 하지 않습니다.**
  - 설치 후 새 터미널에서 `uv --version`이 나오는지 확인합니다. 안 나오면 PATH에 반영되지 않은 것이니 터미널이나 Claude Code를 다시 시작합니다.
- [x] **5. Python 3.12 설치**: 완료 (uv 관리형 3.12.16, 0절에서 실행 확인)

### 결정 필요

- [x] **6. oxlint 차단 처리 여부**: 해결됨. 아래는 과거 기록입니다.
  - 원인: Smart App Control 또는 WDAC가 서명되지 않은 네이티브 바이너리를 차단합니다.
  - 영향: `npm run lint`만 실패하고, 빌드·개발 서버에는 영향이 없습니다.
  - 확인 위치: Windows 보안 → 앱 및 브라우저 컨트롤 → Smart App Control. **한 번 끄면 Windows를 다시 설치하기 전에는 다시 켤 수 없으니** 신중히 결정합니다. lint를 건너뛰는 것도 선택지입니다.

### 4~5번 완료 후 Claude가 진행할 작업 (1~3번 선행)

- [x] **7. 백엔드 의존성 설치** (완료. A안으로 가면 `.venv`를 다시 만든 뒤 한 번 더 실행합니다)
  ```bash
  cd backend
  uv sync
  ```
- [ ] **8. DB 접속 확인**: 접속 성공/실패만 확인합니다.
- [ ] **9. 스키마 적용**: 개발 DB와 테스트 DB 모두에 적용합니다.
  ```bash
  uv run alembic upgrade head                   # 개발 DB → head 0006_results
  uv run alembic -x target=test upgrade head    # 테스트 DB
  uv run alembic current
  ```
  테스트 DB는 `conftest.py`가 처리하는지 먼저 확인한 뒤 진행합니다.
- [ ] **10. 원본 CSV 적재**
  ```bash
  uv run python ../tools/load_raw.py --data-dir ../datas
  ```
  기대 행 수: `raw_stations` 2,789 / `raw_bike_checkouts` 25,000 / `raw_bike_returns` 25,000
- [ ] **11. 최초 관리자 생성**: `uv run python -m app.cli seed-admin` (`readMe.Md` 5절)
- [ ] **12. 백엔드 테스트**: `uv run pytest -q`. 기존 PC 기준은 **288 passed**입니다.
- [ ] **13. 결과 데이터 반영**: `work/HANDOFF.md` 6절 2번. `station_hourly.csv` → xlsx 변환 후 업로드·반영하며, 기대값은 6,998행, 대여소 2,643곳입니다.
- [ ] **14. 실행 확인**
  - 백엔드: `uv run python -m uvicorn app.main:app --host localhost --port 8000`
  - 프런트: `cd frontend && npm run dev -- --host localhost --port 5173 --strictPort`

---

## 4. 참고·주의

- 기존 PC 문서(`work/HANDOFF.md`)에 나오는 `C:\Users\soldesk\...` 경로(작업용 Python, 스크래치패드 검증 도구)는 **이 PC에 없습니다**. 이 PC에서는 `uv run`을 사용합니다.
- `alembic.ini`는 ASCII만 유지합니다(한국어 Windows의 cp949 디코딩 오류 방지).
- 세팅이 끝나면 이 문서의 결과를 확인하고, 필요하면 `work/HANDOFF.md`의 환경 관련 기술을 갱신합니다.
