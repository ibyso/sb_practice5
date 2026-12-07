<!-- 원본: readMe.Md 의 복사본입니다. 원본을 고친 뒤 다시 복사합니다. -->
# 공공자전거 재배치 점검 웹앱

서울시 공공자전거 대여소 원본 데이터와 SYNCBOX 전처리 결과로 재배치 점검을 지원하는 웹앱입니다.
프런트엔드(React·Vite·TypeScript)와 백엔드(Python 3.12·FastAPI·SQLAlchemy 2·Alembic)를 따로 실행하고, 로컬 MariaDB 11.8에 연결합니다.

## 목차

1. [개요와 구현 범위](#1-개요와-구현-범위)
2. [사전 준비](#2-사전-준비)
3. [환경 변수](#3-환경-변수)
4. [백엔드 (FastAPI)](#4-백엔드-fastapi)
5. [최초 관리자 생성](#5-최초-관리자-생성)
6. [원본 CSV 적재](#6-원본-csv-적재)
7. [SYNCBOX 결과 반영](#7-syncbox-결과-반영)
8. [프런트엔드 (React·Vite)](#8-프런트엔드-reactvite)
9. [쿠키 로그인과 CORS](#9-쿠키-로그인과-cors)
10. [날짜·시간 규칙](#10-날짜시간-규칙)
11. [이미지 출처와 사용 위치](#11-이미지-출처와-사용-위치)
12. [제출 문서 위치](#12-제출-문서-위치)

---

## 1. 개요와 구현 범위

| 구분 | 기능 | 상태 |
|---|---|---|
| 인증 | 직접 회원가입, 로그인·로그아웃, 쿠키 세션과 refresh 연장, CSRF | 구현 |
| 내 정보 | 내 회원 상세·정보 수정·비밀번호 변경 | 구현 |
| 권한·메뉴 | 역할별 메뉴 접근권·기능 실행권, 권한 위임 | 구현 |
| 회원 관리 | 관리자 회원 목록·상세·신규 등록·상태 변경 | 구현 |
| 원본 데이터 | 적재 스크립트(`tools/load_raw.py`)와 관리자 원본 조회 화면 | 구현 |
| 전처리 결과 관리 | 결과 xlsx 업로드·미리보기·검증·반영, 현재 결과·결과 행 조회, 오류 행 CSV 다운로드, 임시·이전 파일 정리 명령(`cleanup-uploads`) | 구현 |
| 대시보드 | KPI 2개(출근 시간 순유출·대여 건수)와 보조 지표, 차트 2개(시간대별 대여·반납, 대여소별 순유출 순위), 기간 비교 | 구현 |
| 대여소 목록·상세 | 기간·시간대·권역 필터, 재배치 점검 후보(순유출 합 ≥ +10)만 보기, 정렬·페이지, 상세의 시간대별 값·후보 사유 | 구현 |
| 점검 요청·조치 요청 관리 | 대여소 상세에서 점검 요청 등록, 내 점검 요청 조회, 관리자 요청 목록·상세·상태 변경(409 충돌 시 현재 상태 반환) | 구현 |

SYNCBOX 결과 데이터에 의존하는 기능은 D-064로 대기를 해제하고 `docs/06_results.md`(D-065) 계약대로 구현했습니다. 백엔드는 pytest로 확인했고, 화면은 `npm run build`·`npm run lint` 통과를 확인했습니다. 2026-12-06 통합 qa(ROADMAP 6.3, D-066)에서 화면 기능 검사 E 73건을 포함한 375건이 모두 통과했습니다(근거 `work/HANDOFF.md` 4절). 실서버에서 하지 않은 일부 항목(REFRESH 24시간 만료 실제 경과, 동시 반영 409 등)은 HANDOFF 4절에 미확인으로 남아 있습니다.

### 폴더 구성

| 경로 | 내용 |
|---|---|
| `backend/` | FastAPI 앱(`app/`), Alembic 마이그레이션(`alembic/`), 테스트(`tests/`) |
| `frontend/` | React·Vite·TypeScript 화면 |
| `tools/` | DB 초기화 SQL(`db_init.sql`), 원본 CSV 적재 스크립트(`load_raw.py`), 결과 CSV → 시험용 xlsx 변환 스크립트(`make_test_xlsx.py`), 실서버 검증 스크립트 `qa/`(테스트 DB 전용: `qa_api.py` API 실호출, `qa_browser.py` 화면 기능, `qa_schema.py` 스키마 대조, `qa_common.py` 공통) |
| `datas/` | 원본 CSV(`master.csv`, `events_checkout.csv`, `events_return.csv`, `events_update.csv`)와 SYNCBOX 결과(`station_hourly.csv`) |
| `docs/` | 기능별 설계 계약과 제출 문서 |
| `logo/` | 제공된 EDU 로고 원본 |

## 2. 사전 준비

| 도구 | 버전·비고 |
|---|---|
| Python | 3.12 |
| uv | Python 가상환경·의존성 관리 (`backend/.venv`) |
| Node.js·npm | 프런트엔드 의존성 설치·실행 |
| MariaDB | 로컬 MariaDB 11.8 |

### 로컬 MariaDB 생성

개발 DB `bike_reloc`와 테스트 DB `bike_reloc_test`를 만듭니다. `tools/db_init.sql`과 같은 내용이며, root 계정으로 한 번 실행합니다.
`<APP_DB_USER>`, `<APP_DB_PASSWORD>`는 자리표시자입니다. 실제 비밀번호는 이 문서나 저장소에 쓰지 말고 루트 `.env`에만 기입합니다.

```sql
CREATE DATABASE IF NOT EXISTS bike_reloc      CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS bike_reloc_test CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS '<APP_DB_USER>'@'localhost' IDENTIFIED BY '<APP_DB_PASSWORD>';
CREATE USER IF NOT EXISTS '<APP_DB_USER>'@'127.0.0.1' IDENTIFIED BY '<APP_DB_PASSWORD>';

GRANT ALL PRIVILEGES ON bike_reloc.*      TO '<APP_DB_USER>'@'localhost', '<APP_DB_USER>'@'127.0.0.1';
GRANT ALL PRIVILEGES ON bike_reloc_test.* TO '<APP_DB_USER>'@'localhost', '<APP_DB_USER>'@'127.0.0.1';
FLUSH PRIVILEGES;
```

실행 예: `"C:\Program Files\MariaDB 11.8\bin\mariadb.exe" -u root -p`로 접속한 뒤 위 SQL을 붙여 넣습니다.

## 3. 환경 변수

루트의 `.env.example`을 복사해 **프로젝트 루트**에 `.env`로 저장하고 값을 채웁니다. 백엔드 앱·Alembic·테스트·`tools/load_raw.py`는 모두 루트 `.env`를 읽습니다(`backend/app/core/settings.py`). 실제 `.env`는 Git과 제출물에서 제외합니다.

| 키 | 필수 | 설명 | 코드 기본값 |
|---|---|---|---|
| `DATABASE_URL` | 필수 | 개발 DB 연결 문자열. 형식 `mariadb+pymysql://<계정>:<비밀번호>@127.0.0.1:3306/bike_reloc?charset=utf8mb4` | 없음 |
| `TEST_DATABASE_URL` | 테스트 시 | pytest·`--use-test-db` 적재용 테스트 DB(`bike_reloc_test`) 연결 문자열. 비어 있으면 DB 테스트는 건너뜀 | 없음 |
| `FRONTEND_ORIGIN` | 선택 | CORS 허용 Origin이자 signup·login·refresh의 Origin 검사 기준 | `http://localhost:5173` |
| `COOKIE_SECURE` | 선택 | 인증 쿠키의 `Secure` 속성. 로컬 HTTP에서는 `false` | `false` |
| `ACCESS_TOKEN_MINUTES` | 선택 | `session_token`(ACCESS) 수명(분) | `480` |
| `REFRESH_IDLE_MINUTES` | 선택 | `refresh_token` 만료(분, 마지막 발급 시점부터) | `1440` |
| `UPLOAD_DIR` | 선택 | 결과 업로드 파일 저장 폴더. 상대 경로면 `backend/` 기준이며 파일은 `<UPLOAD_DIR>/results/<업로드 ID>.xlsx`로 저장 | `storage/uploads` |
| `SEED_ADMIN_LOGIN_ID` | 선택 | 최초 최고관리자 아이디. 없으면 콘솔에서 입력 | 없음 |
| `SEED_ADMIN_PASSWORD` | 선택 | 최초 최고관리자 비밀번호. 없으면 콘솔에서 숨김 입력 | 없음 |

- `SEED_ADMIN_EMAIL`은 `.env.example`에 없는 **선택 환경변수**입니다. 환경변수(또는 `.env`)에 있으면 사용하고, 없으면 콘솔에서 입력받습니다(D-050).
- 시드용 값은 `.env`에 계속 두지 말고 실행할 때만 지정하거나 콘솔 입력을 쓰는 것을 권장합니다.

## 4. 백엔드 (FastAPI)

작업 디렉터리는 `backend/`입니다.

```bash
cd backend
uv sync                          # 의존성 설치 (backend/.venv)
uv run alembic upgrade head      # 스키마 적용 (head: 0006_results)
uv run alembic current           # 적용 리비전 확인
uv run python -m uvicorn app.main:app --host localhost --port 8000
```

| 항목 | 값 |
|---|---|
| 서버 주소 | http://localhost:8000 |
| API 기본 주소 | `http://localhost:8000` (모든 API 경로는 `/api`로 시작, 예: `/api/auth/me`) |
| API 문서 | http://localhost:8000/docs (Swagger UI), http://localhost:8000/openapi.json |
| 앱 진입점 | `backend/app/main.py`의 `app` (`app.main:app`) |

마이그레이션 리비전: `0001_auth` → `0002_permissions` → `0003_members` → `0004_raw_data` → `0005_raw_coord_scale` → `0006_results`.

### 테스트

```bash
cd backend
uv run pytest -q
```

테스트는 `TEST_DATABASE_URL`의 테스트 DB만 사용하며, 개발 DB 접속을 시도하면 실패하도록 막혀 있습니다. 작성 시점 결과는 `288 passed`입니다.

## 5. 최초 관리자 생성

마이그레이션을 적용한 뒤 한 번 실행합니다.

```bash
cd backend
uv run python -m app.cli seed-admin
```

동작(`backend/app/cli.py`, `docs/01_auth.md` 8절):

1. 아이디: `SEED_ADMIN_LOGIN_ID` 환경변수 → 루트 `.env` 값 순서로 찾고, 없으면 `최고관리자 아이디: `를 콘솔에서 입력받습니다. 형식이 틀리면 오류 메시지와 함께 종료합니다.
2. 같은 아이디가 이미 있으면 `이미 존재하는 아이디입니다: <아이디> (변경하지 않음)`을 출력하고 종료합니다(종료 코드 0). 비밀번호를 덮어쓰지 않습니다.
3. 이메일: `SEED_ADMIN_EMAIL` 환경변수 → `.env` 값, 없으면 `최고관리자 이메일: ` 콘솔 입력.
4. 비밀번호: `SEED_ADMIN_PASSWORD` 환경변수 → `.env` 값, 없으면 `비밀번호(12~128자): `와 `비밀번호 확인: `을 화면에 표시되지 않게 입력받습니다. 두 값이 다르면 종료 코드 1로 끝납니다.
5. 표시 이름 `최고관리자`, 역할 최고관리자(가입 경로 `SEED`)로 계정을 만들고 `최고관리자를 만들었습니다: <아이디>`를 출력합니다.

비밀번호는 출력하거나 로그에 남기지 않습니다.

> **주의:** `.env`의 `SEED_ADMIN_PASSWORD`가 비밀번호 정책(12~128자)을 만족하지 않으면, 콘솔에서 다시 묻지 않고 `비밀번호 값이 올바르지 않습니다`를 출력한 뒤 종료 코드 1로 끝납니다. 이때는 `.env` 값을 고치거나, 실행할 때 환경변수로 넘깁니다. 환경변수가 `.env`보다 먼저 적용됩니다.
>
> ```bash
> cd backend
> SEED_ADMIN_LOGIN_ID=<아이디> SEED_ADMIN_EMAIL=<이메일> SEED_ADMIN_PASSWORD='<12자 이상 비밀번호>' uv run python -m app.cli seed-admin
> ```
>
> PowerShell에서는 `$env:SEED_ADMIN_PASSWORD='<비밀번호>'`처럼 먼저 설정한 뒤 실행합니다.

## 6. 원본 CSV 적재

원본 적재는 화면이 아니라 스크립트로 합니다(화면은 조회만). 작업 디렉터리는 `backend/`입니다.

```bash
cd backend
uv run python ../tools/load_raw.py --data-dir ../datas                 # 개발 DB(DATABASE_URL)에 적재
uv run python ../tools/load_raw.py --data-dir ../datas --replace       # 기존 적재본을 지우고 다시 적재
uv run python ../tools/load_raw.py --data-dir ../datas --use-test-db   # 테스트 DB(TEST_DATABASE_URL)에 적재
```

| 원본 파일 | 적재 테이블 | 행 수 |
|---|---|---|
| `master.csv` | `raw_stations` | 2,789 |
| `events_checkout.csv` | `raw_bike_checkouts` | 25,000 |
| `events_return.csv` | `raw_bike_returns` | 25,000 |

- `events_update.csv`(갱신 입력 2행)는 적재하지 않습니다(D-027). `station_hourly.csv`는 SYNCBOX 결과 파일이며 이 스크립트의 대상이 아닙니다(7절의 웹 업로드로 반영).
- 파일은 UTF-8(BOM 허용)로 읽고, 모든 값을 문자열로 읽은 뒤 검증해서 변환합니다. 값을 고쳐서 넣지 않습니다(좌표는 소수 15자리까지 반올림 없이 저장, D-060).
- 한 파일은 한 트랜잭션이며 1,000행 단위로 넣습니다.
- 같은 sha256의 파일이 이미 적재돼 있으면 `[건너뜀]`을 출력하고 넘어갑니다.
- 같은 종류에 sha256이 다른 파일이 이미 있으면 `--replace` 없이는 거부합니다. `--replace`를 주면 그 종류의 기존 행과 파일 기록을 지우고 다시 적재합니다.
- `--use-test-db`는 `TEST_DATABASE_URL`이 비어 있거나 개발 DB와 같은 DB면 적재하지 않고 종료 코드 1로 끝납니다.

종료 코드(`docs/04_raw_data.md` 2절):

| 종료 코드 | 조건 |
|---|---|
| 0 | 모든 파일이 적재되거나 건너뜀 |
| 1 | 하나 이상의 파일이 실패(헤더 불일치, 값 검증 실패 — 행 번호·열·사유를 최대 20건 출력, 같은 종류의 다른 파일이 이미 있음, DB 오류), 또는 DB 주소 미설정·`--data-dir` 폴더 없음 |

### 원본 헤더와 표준 헤더 대응

`datas/`의 실제 원본 헤더와 `tools/load_raw.py`의 표준 헤더를 대조한 결과, 순서와 이름이 모두 같습니다. 별도 변환 없이 그대로 적재합니다.

| 파일 | 원본 헤더 | 표준 헤더 | 일치 |
|---|---|---|---|
| `master.csv` | `station_id,station_name,region_id,region_name,capacity,latitude,longitude` | `station_id,station_name,region_id,region_name,capacity,latitude,longitude` | 같음 |
| `events_checkout.csv` | `event_id,station_id,event_at,event_type,updated_at` | `event_id,station_id,event_at,event_type,updated_at` | 같음 |
| `events_return.csv` | `event_id,station_id,event_at,event_type,updated_at` | `event_id,station_id,event_at,event_type,updated_at` | 같음 |

헤더가 표준과 정확히 같지 않은 파일은 적재하지 않습니다.

## 7. SYNCBOX 결과 반영

SYNCBOX 결과(`station_hourly`)는 스크립트가 아니라 **전처리 결과 관리 화면**(`/admin/results`)에서 `.xlsx` 파일을 올려 반영합니다(`docs/06_results.md` 2·3절). 결과의 `station_id`를 `raw_stations`와 대조하므로(D-026) 6절의 원본 적재를 먼저 합니다. 원본이 적재되지 않았으면 이 검사를 생략하고 경고 `RAW_STATIONS_EMPTY`를 붙입니다.

### 7.1 결과 CSV를 xlsx로 변환

웹 업로드는 `.xlsx`만 받으므로 `datas/station_hourly.csv`를 `tools/make_test_xlsx.py`로 변환합니다. 작업 디렉터리는 `backend/`입니다.

```bash
cd backend
uv run python ../tools/make_test_xlsx.py --src ../datas/station_hourly.csv --out storage/station_hourly.xlsx
```

| 인자 | 설명 |
|---|---|
| `--src` | 필수. 원본 CSV(UTF-8, BOM 허용). 모든 값을 문자열로 읽음 |
| `--out` | 필수. 출력 `.xlsx` 경로. **저장소 안이면 `backend/storage/` 아래만 허용**(Git 제외 폴더). 기존 파일은 덮어씀 |
| `--case` | 선택, 기본 `valid`(원본 그대로). 그 밖의 값은 오류 케이스 시험용(`docs/06_results.md` 10.2절) |
| `--rows N` | 선택. 앞 N 데이터 행만(1 이상) |
| `--text-numbers` | 선택. 정수 열도 문자열 셀로 저장 |
| `--datetime-cells` | 선택. 일시 열을 datetime 셀로 저장 |

- 시트 이름은 `result`, 1행 헤더는 원본 CSV 순서 그대로입니다. ID·이름·일시는 문자열 셀이라 `station_id`의 앞자리 0이 유지됩니다.
- DB에 접속하지 않고 비밀값을 읽지 않습니다. 종료 코드: 성공 0(`생성: <경로> (case=valid, N바이트)` 출력), 인자·입력 오류 1.

### 7.2 업로드·미리보기·반영

1. `ADMIN_RESULTS.apply` 권한이 있는 관리자(초기값: 중간관리자, 최고관리자)로 로그인합니다.
2. **전처리 결과 관리**(`/admin/results`)에서 결과 종류·출력 Pin(각각 `station_hourly` 고정 선택지)을 고르고, 7.1에서 만든 파일을 선택한 뒤 **미리보기**를 누릅니다(`POST /api/admin/results/uploads`).
   - 파일 유형·크기(10 MiB 이하)·`result` 시트·헤더·행 수(1~50,000행) 오류는 400으로 바로 표시되고 업로드 기록이 남지 않습니다.
   - 통과하면 업로드 ID가 발급되고 기준 기간, 전체 행 수, 앞 10행, 경고, 행 오류 목록이 표시됩니다. 이 단계에서는 현재 결과가 바뀌지 않습니다.
3. 오류가 없으면 **반영**을 누릅니다(`POST /api/admin/results/uploads/{id}/apply`). 서버가 저장 파일을 다시 검증한 뒤 같은 기준 기간의 활성 결과를 한 트랜잭션에서 전환합니다. 실패하면 직전 결과가 그대로 유지됩니다.
4. 미리보기 후 24시간이 지나면 반영할 수 없습니다(409 `UPLOAD_EXPIRED`). 다시 업로드합니다.

개발 DB에 `datas/station_hourly.csv` 전체를 반영한 결과는 `station_hourly` 6,998행, 대여소 2,643곳입니다.

### 7.3 오류 행 CSV 다운로드

행 오류가 있는 업로드는 미리보기의 **오류 행 CSV 다운로드** 버튼(`ADMIN_RESULTS.download` 권한, 초기값: 중간관리자, 최고관리자)으로 내려받습니다(`GET /api/admin/results/uploads/{id}/errors.csv`).

- 파일명 `station_hourly_errors_<업로드 ID>.csv`, UTF-8 BOM 포함, 줄 끝 `\r\n`, 열 `upload_id,row_no,column,code,message`.
- 셀 원문 값은 넣지 않습니다. 저장 상한(업로드당 10,000건)을 넘으면 마지막 줄에 `TRUNCATED` 행이 붙습니다.
- 파일 수준 오류(400)는 업로드 기록이 없으므로 CSV가 없고, 화면의 오류 목록으로만 확인합니다.

### 7.4 임시·이전 파일 정리 (`cleanup-uploads`)

```bash
cd backend
uv run python -m app.cli cleanup-uploads
```

`backend/app/cli.py`의 `cleanup-uploads`는 현재 시각(KST) 기준으로 정리를 실행하고 `정리 완료: 만료 N건, 파일 삭제 재시도 N건, 임시·고아 파일 N건`을 출력합니다(종료 코드 0). 같은 정리는 미리보기 요청마다 자동으로도 실행됩니다.

| 대상 | 처리 |
|---|---|
| `VALID` 상태로 24시간 지난 업로드 | `EXPIRED`로 바꾸고 저장 파일 삭제 |
| `INVALID`·`REPLACED`·`STALE`·`EXPIRED`·`FAILED`인데 파일이 남은 업로드 | 파일 삭제 재시도 |
| `<UPLOAD_DIR>/results/`의 `.part`·DB에 없는 파일 중 24시간 지난 것 | 삭제 |

- 현재 반영된(`APPLIED`) 파일과 업로드·오류 기록 행은 지우지 않습니다.

### 7.5 재반영·재적재

| 상황 | 방법과 결과 |
|---|---|
| 같은 결과를 다시 반영 | 같은 파일(또는 행·열 순서만 다른 같은 내용)을 다시 미리보기 → 반영하면 `ALREADY_APPLIED`('이미 반영됨'). 집계 행은 그대로 두고 현재 파일명·업로드 시각만 새 업로드로 바뀝니다(내용 해시 + 행 수로 판정, D-024) |
| 내용이 바뀐 결과로 교체 | 같은 기준 기간의 새 파일을 미리보기 → 반영하면 `APPLIED`. 그 기간의 이전 집계 행을 지우고 새 행으로 바꿉니다. 다른 기간의 결과는 그대로입니다 |
| 먼저 올린 업로드를 나중에 반영 | 같은 기간에 더 최근 업로드가 이미 반영돼 있으면 409 `UPLOAD_STALE`, 현재 결과 유지 |
| 원본 CSV 재적재 | 6절의 `--replace`로 다시 적재합니다. 이미 반영된 결과는 바뀌지 않으며, `station_id` 대조(D-026)는 다음 미리보기·반영 때 현재 `raw_stations` 기준으로 다시 합니다 |

- 반영된 결과를 지우는 API·명령은 없습니다(`docs/06_results.md` Q-14).

## 8. 프런트엔드 (React·Vite)

작업 디렉터리는 `frontend/`입니다. 백엔드와 별도 터미널에서 실행합니다.

```bash
cd frontend
npm install                                                  # 의존성 설치
npm run dev -- --host localhost --port 5173 --strictPort     # 개발 서버 (npm run dev 만 실행해도 기본 5173)
npm run build                                                # 타입 검사 + 빌드 (dist/)
npm run lint                                                 # oxlint
```

| 항목 | 값 |
|---|---|
| 접속 주소 | http://localhost:5173 |
| API 기본 주소 | `frontend/src/api/client.ts`의 `API_BASE` = 환경변수 `VITE_API_BASE`, 없으면 `http://localhost:8000` |

Vite 프록시는 쓰지 않습니다. 브라우저가 http://localhost:8000 으로 직접 요청하고, 모든 요청에 `credentials: "include"`를 지정해 쿠키를 보냅니다. API 주소를 바꾸려면 `frontend/.env.local` 등에 `VITE_API_BASE`를 지정하고, 백엔드 `FRONTEND_ORIGIN`도 프런트 주소와 맞춥니다.

## 9. 쿠키 로그인과 CORS

### 인증 쿠키 (`docs/01_auth.md` 2절, D-039·D-067)

| 쿠키 | 수명 | 속성 |
|---|---|---|
| `session_token` | 8시간 (`ACCESS_TOKEN_MINUTES`=480) | `HttpOnly; SameSite=Lax; Path=/api; Max-Age=ACCESS_TOKEN_MINUTES*60` |
| `refresh_token` | 마지막 발급 후 24시간 (`REFRESH_IDLE_MINUTES`=1440), 사용할 때마다 회전 | `HttpOnly; SameSite=Strict; Path=/api/auth; Max-Age=REFRESH_IDLE_MINUTES*60` |

- Domain은 생략하고, `Secure`는 `COOKIE_SECURE`로 정합니다(로컬은 `false`). 토큰은 JSON 본문·localStorage·sessionStorage에 넣지 않습니다.
- 보호 API가 401 `TOKEN_EXPIRED`를 돌려주면 프런트가 `POST /api/auth/refresh`로 두 토큰을 새로 받고 원 요청을 1회 재시도합니다(동시 요청은 refresh 1회를 공유). refresh하면 두 토큰이 다시 8시간·24시간으로 발급되고, 마지막 발급 후 24시간 동안 refresh가 없으면 재로그인이 필요합니다. 이미 사용한 refresh token이 다시 쓰이면 그 로그인 묶음 전체를 폐기합니다.
- **요구사항 7.1과 다른 점**: 요구사항은 세션 쿠키를 `Max-Age=28800`(로그인 후 8시간 절대 만료)으로 정합니다. 이 프로젝트는 처음 8시간 절대 만료(D-038)로 설계했다가, 사용자 지시(2026-12-04)에 따라 **ACCESS + 회전형 REFRESH의 연장 방식(D-039)으로 대체**했습니다. 수치는 사용자 지시(2026-12-07)로 ACCESS 8시간·REFRESH 마지막 발급 후 24시간입니다(D-067). ACCESS의 8시간은 요구사항과 같지만 절대 만료가 아니라 refresh로 연장되고, 절대 상한은 두지 않습니다.

### CSRF

- 로그인 상태의 모든 `POST/PUT/PATCH/DELETE`는 `X-CSRF-Token` 헤더가 필요합니다. 프런트는 로그인·refresh 직후 `GET /api/auth/csrf`로 토큰을 받아 메모리에만 둡니다. 없거나 다르면 403 `CSRF_INVALID`.
- `signup`·`login`·`refresh`는 CSRF 대신 `Origin` 헤더를 검사합니다. `Origin`이 `FRONTEND_ORIGIN`과 다르면 403 `ORIGIN_FORBIDDEN`.

### CORS (`backend/app/main.py`)

| 항목 | 값 |
|---|---|
| `allow_origins` | `[FRONTEND_ORIGIN]` (기본 `http://localhost:5173`) |
| `allow_credentials` | `True` |
| `allow_methods` | `GET, POST, PUT, PATCH, DELETE` |
| `allow_headers` | `Content-Type, X-CSRF-Token` |
| `expose_headers` | `Content-Disposition` (오류 행 CSV 파일명 전달) |

## 10. 날짜·시간 규칙

- 시간대는 `Asia/Seoul`(KST, UTC+09:00)로 고정합니다. DB는 초 단위 `DATETIME`이며 연결마다 `SET time_zone = '+09:00'`을 적용합니다.
- API 입력·응답의 일시는 `YYYY-MM-DD HH:mm:ss` 문자열만 씁니다. 날짜만, `T` 구분자, 타임존 접미사, 소수 초, 없는 날짜는 400 `INVALID_DATETIME`입니다.
- 범위 조건은 `시작 <= 값 < 종료`이며 시작 ≥ 종료면 400 `INVALID_RANGE`입니다(`docs/00_common.md` 3절).

## 11. 이미지 출처와 사용 위치

| 이미지 | 파일 | 사용 위치 | 출처 |
|---|---|---|---|
| 자전거 사진 | `frontend/src/assets/bike.jpg` | 로그인(첫) 화면 | Wikimedia Commons “Bicycle-sharing station at Hangang bikeway 3.jpg”, 작성자 Sarang, 퍼블릭 도메인 — https://commons.wikimedia.org/wiki/File:Bicycle-sharing_station_at_Hangang_bikeway_3.jpg |
| EDU 로고 | `frontend/src/assets/edu_logo.png` (`logo/EDU_로고.png` 복사본) | 로그인 화면 로고와 사용자·관리자 공통 헤더 왼쪽, 대체 텍스트 `EDU` | 과제 제공 로고 |

이미지 import 위치는 `frontend/src/assets/index.ts` 한 곳에 모아 두었습니다.

## 12. 제출 문서 위치

| 문서 | 경로 |
|---|---|
| 요구사항 정의서 | [docs/10_requirements.md](../02_요구사항_정의서/요구사항_정의서.md) |
| API 명세서 | [docs/11_api_spec.md](../03_API_명세서/API_명세서.md) |
| 테이블 정의서 | [docs/12_table_spec.md](../04_테이블_정의서/테이블_정의서.md) |
| 아키텍처 구성도 | [docs/13_architecture.md](../05_아키텍처_구성도/아키텍처_구성도.md) |

기능별 설계 계약은 `docs/00_common.md`~`docs/06_results.md`에 있습니다.

### 12.1 제출 폴더 `submission/`

제출용 문서는 `submission/` 폴더에 모읍니다.

| 폴더 | 파일 | 원본 |
|---|---|---|
| `submission/01_readMe/` | `readMe.Md` | 루트 `readMe.Md` |
| `submission/02_요구사항_정의서/` | `요구사항_정의서.md` | `docs/10_requirements.md` |
| `submission/03_API_명세서/` | `API_명세서.md` | `docs/11_api_spec.md` |
| `submission/04_테이블_정의서/` | `테이블_정의서.md` | `docs/12_table_spec.md` |
| `submission/05_아키텍처_구성도/` | `아키텍처_구성도.md`, `아키텍처_구성도.svg`, `아키텍처_구성도.png` | `docs/13_architecture.md` (SVG·PNG는 이 폴더가 원본) |

`submission/`의 `.md` 파일은 `docs/`와 루트 원본의 **복사본**입니다. 내용을 고칠 때는 원본을 먼저 고친 뒤 `submission/`에 다시 복사합니다. 복사본만 고치지 않습니다. 다시 복사는 `cd backend && uv run python ../tools/copy_submission.py`로 합니다(문서 간 상대 링크를 새 위치 기준으로 고침).
