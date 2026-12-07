# 13 · 아키텍처 구성도

- 작성 2026-12-04 · 제출 문서(D-017). 기준: `docs/00_common.md`, `docs/01_auth.md`, `docs/04_raw_data.md`, `work/DECISIONS.md`, 실제 코드(`backend/app/main.py`, `backend/app/core/`, `frontend/src/api/client.ts`, `tools/load_raw.py`).
- 2026-12-06 갱신(8.8): SYNCBOX 결과 의존 기능(D-064로 대기 해제, 계약 `docs/06_results.md` D-065)을 구현 상태로 고쳤습니다. 추가 기준: `backend/app/api/admin_results.py`·`analytics.py`·`requests.py`, `backend/app/services/results.py`, `backend/app/cli.py`, `tools/make_test_xlsx.py`.
- 2026-12-07 갱신: SYNCBOX를 웹앱과 별개로 운영되는 독립 시스템으로 두고, 시스템 간 직접 연결 없이 관리자가 내보낸 결과 파일을 전처리 결과 관리 화면에서 업로드해 웹앱으로 전달하는 흐름으로 1·3절 구성도와 3.2절을 고쳤습니다. 이미지판(SVG·PNG)을 추가하고, 통합 qa(ROADMAP 6.3) 결과를 반영했습니다. 추가 기준: `frontend/src/pages/admin/ResultsPage.tsx`, `frontend/src/api/endpoints.ts`, `work/HANDOFF.md` 4절.
- 2026-12-07 갱신: 세션 만료 8시간·refresh 24시간(D-067).

이미지판: `submission/05_아키텍처_구성도/아키텍처_구성도.png` (원본 SVG `submission/05_아키텍처_구성도/아키텍처_구성도.svg`)

## 1. 실행 구성

```mermaid
flowchart LR
    subgraph PC["로컬 PC (localhost)"]
        B["브라우저<br/>http://localhost:5173"]
        subgraph FE["프런트엔드 · Vite 개발 서버 :5173"]
            R["React + TypeScript<br/>React Router · AuthContext<br/>api/client.ts (fetch 래퍼)"]
        end
        subgraph BE["백엔드 · FastAPI (uvicorn) :8000"]
            M["CORS 미들웨어<br/>allow_origins = localhost:5173<br/>allow_credentials = true"]
            D["공통 의존성<br/>get_current_user · require_csrf<br/>require_menu · require_permission<br/>require_any_permission"]
            A["라우터 /api/auth · /api/me<br/>/api/admin/members · permissions · menus · raw<br/>/api/admin/results · /api/results · /api/dashboard<br/>/api/stations · /api/my/requests · /api/admin/requests"]
            FS[("업로드 저장소<br/>UPLOAD_DIR 아래 results 폴더")]
            S["services · SQLAlchemy 2 ORM<br/>PyMySQL"]
        end
        DB[("로컬 MariaDB 11.8<br/>bike_reloc (앱)<br/>bike_reloc_test (pytest)")]
        ENV[/"루트 .env<br/>DATABASE_URL 등 (키 이름만 문서화)"/]
    end

    SB["SYNCBOX (별도 운영)<br/>웹앱과 직접 연결 없음"]

    SB -. "관리자가 station_hourly.csv 내보내기<br/>→ make_test_xlsx.py로 .xlsx 변환<br/>→ 브라우저에서 파일 선택" .-> B
    B -- "화면 요청 (HTML·JS)" --> FE
    R -- "fetch credentials:include<br/>쿠키 session_token / refresh_token<br/>헤더 X-CSRF-Token" --> M
    R -- "결과 업로드 multipart<br/>POST /api/admin/results/uploads" --> M
    M --> D --> A --> S
    S -- "SQL (연결마다 SET time_zone='+09:00')" --> DB
    S -- "결과 xlsx 저장·삭제" --> FS
    ENV -. "settings.py가 읽음" .-> BE
```

- SYNCBOX는 로컬 PC 웹앱 구성 밖의 독립 시스템입니다. 웹앱은 SYNCBOX에 접속하지 않으며, 결과는 관리자가 파일로 옮겨 **전처리 결과 관리** 화면에서 업로드할 때만 들어옵니다(3.2절).

| 구성 요소 | 주소·기술 | 역할 |
|---|---|---|
| 브라우저 | `http://localhost:5173` | 화면 표시. 인증 토큰은 HttpOnly 쿠키로만 보관하고 JavaScript·localStorage·sessionStorage에 두지 않음 |
| 프런트엔드 | Vite 개발 서버 `:5173`, React·TypeScript·React Router | 화면·라우트·네비게이션(`menus` 기반). `api/client.ts`가 모든 요청에 `credentials: "include"`, 변경 요청에 `X-CSRF-Token`을 붙이고, 401 `TOKEN_EXPIRED`·`AUTH_REQUIRED`이면 refresh(single-flight) 후 원 요청 1회 재시도, refresh 실패 시 `/login`. API 주소 `VITE_API_BASE`(기본 `http://localhost:8000`) |
| 백엔드 | FastAPI `:8000`(uvicorn), Pydantic v2, SQLAlchemy 2, PyMySQL, Alembic | REST API(`/api/...`). 쿠키 인증, CSRF·Origin 검사, 메뉴·기능 권한 검사, 업무 처리, 공통 오류 형식 |
| DB | 로컬 MariaDB 11.8 | 앱 DB `bike_reloc`, 테스트 DB `bike_reloc_test`. 스키마는 Alembic(`0001`~`0006`), 계정·DB는 `tools/db_init.sql`로 사용자가 생성 |
| 업로드 저장소 | `UPLOAD_DIR`(기본 `storage/uploads`, 상대 경로면 `backend/` 기준) | 결과 업로드 파일 `<UPLOAD_DIR>/results/<업로드 ID>.xlsx`. 원래 파일명은 DB에만 저장. `backend/storage/`는 Git 제외 |
| 설정 | 프로젝트 루트 `.env` | `DATABASE_URL`, `TEST_DATABASE_URL`, `FRONTEND_ORIGIN`, `COOKIE_SECURE`, `ACCESS_TOKEN_MINUTES`, `REFRESH_IDLE_MINUTES`, `UPLOAD_DIR` 등. 값은 `backend/app/core/settings.py`만 읽고 문서·로그에 쓰지 않음(D-019) |

### 1.1 연결 설명

- **브라우저 → 프런트엔드**: 사용자는 `http://localhost:5173`에 접속합니다. 프런트와 API는 포트가 다른 **교차 출처**이므로 두 서버 주소를 모두 `localhost`로 통일해 쿠키가 같은 사이트로 취급되게 합니다.
- **프런트엔드 → FastAPI**: 프록시 없이 `http://localhost:8000/api/...`를 직접 호출합니다. FastAPI CORS는 `http://localhost:5173`만 허용하고(`allow_credentials=True`, 메서드 `GET,POST,PUT,PATCH,DELETE`, 헤더 `Content-Type, X-CSRF-Token`, 노출 헤더 `Content-Disposition` — 오류 행 CSV 파일명), 오류 응답에도 CORS 헤더가 붙도록 예외 처리 미들웨어를 CORS 안쪽에 둡니다.
- **FastAPI → MariaDB**: SQLAlchemy 엔진이 연결마다 `SET time_zone = '+09:00'`을 실행해 KST로 고정합니다. 잠금이 필요한 변경(refresh 회전, 상태·역할 변경, 위임 등록·해제, 메뉴 설정, 결과 반영의 활성 결과 전환, 점검 요청 상태 변경)은 `SELECT … FOR UPDATE`로 직렬화합니다.

## 2. 인증·요청 처리 흐름

```mermaid
sequenceDiagram
    autonumber
    participant U as 브라우저(React)
    participant F as FastAPI :8000
    participant DB as MariaDB

    U->>F: POST /api/auth/login {login_id, password} (Origin 검사)
    F->>DB: users 조회 · Argon2id 검증 · auth_sessions/auth_tokens 저장(해시만)
    F-->>U: 200 MeResponse + Set-Cookie session_token(8시간, Path=/api) · refresh_token(24시간, Path=/api/auth)
    U->>F: GET /api/auth/csrf (쿠키 자동 전송)
    F-->>U: {csrf_token} (Cache-Control: no-store) → 메모리 보관
    U->>F: PATCH /api/... + X-CSRF-Token
    F->>F: 인증(401) → CSRF(403) → 메뉴(403) → 기능(403) → 검증(400) → 범위(403)
    F->>DB: 업무 처리 + 변경 기록(같은 트랜잭션)
    F-->>U: 200 / 오류 {code, message, field, errors, trace_id}
    Note over U,F: 8시간 뒤 ACCESS 만료
    U->>F: GET /api/... → 401 TOKEN_EXPIRED 또는 AUTH_REQUIRED(만료 쿠키를 브라우저가 지운 경우)
    U->>F: POST /api/auth/refresh (refresh_token 쿠키)
    F->>DB: REFRESH used_at 기록 · 기존 ACCESS 폐기 · 새 토큰 발급
    F-->>U: 200 + 두 쿠키 재발급 → 원 요청 1회 재시도
```

- 세션은 요구사항 7.1의 `Max-Age=28800`(8시간 절대 만료)이 아니라 **D-039의 refresh 연장 방식**입니다(수치 D-067): `session_token` 8시간, 회전형 `refresh_token` 마지막 발급 후 24시간. refresh하면 두 토큰이 다시 8시간·24시간으로 발급되고, 마지막 발급 후 24시간 동안 refresh가 없으면 다시 로그인해야 하며, 이미 사용된 refresh token이 다시 오면 로그인 묶음 전체를 폐기합니다. 이유는 [10_requirements.md](10_requirements.md) 7절에 있습니다.
- 권한은 매 요청 DB에서 조회하므로(캐시 없음) 권한 변경은 다음 요청부터 적용됩니다.

## 3. 데이터 흐름 (SYNCBOX → 파일 전달 → 웹앱)

SYNCBOX는 웹앱과 별개로 운영됩니다. 두 시스템 사이에는 API·DB 연결이 없고, 관리자가 SYNCBOX 출력 Pin에서 결과 파일을 내보내 변환한 뒤 브라우저의 **전처리 결과 관리** 화면에서 업로드하는 사람 중심의 파일 전달로 데이터가 넘어옵니다. 화살표 라벨의 번호는 3.2절 단계 번호와 같습니다.

```mermaid
flowchart LR
    subgraph SRC["원본 CSV (datas/)"]
        M1["master.csv<br/>대여소 기준 목록"]
        C1["events_checkout.csv<br/>대여 이벤트"]
        R1["events_return.csv<br/>반납 이벤트"]
        U1["events_update.csv<br/>정정 이벤트"]
    end

    subgraph SB["SYNCBOX (별도 운영 · 웹앱 범위 밖 D-001)"]
        LIB["LIBRARY 등록"] --> PRJ["PROJECT 정제·집계<br/>출력 Pin station_hourly"] --> REP["REPORT"]
    end

    subgraph ADM["관리자 PC (사람이 파일을 옮김)"]
        OUT["station_hourly.csv<br/>(출력 Pin 내보내기)"]
        XLSX["tools/make_test_xlsx.py<br/>CSV → .xlsx (result 시트, D-014)"]
    end

    subgraph WEB["웹앱 (로컬 PC)"]
        BR["브라우저 · 관리자<br/>ADMIN_RESULTS.apply"]
        FE["프런트엔드 :5173<br/>전처리 결과 관리 /admin/results<br/>파일 선택 → 미리보기 → 반영"]
        API["FastAPI :8000<br/>/api/admin/results/*<br/>파일 검사·행 검증·반영"]
        FS[("업로드 저장소<br/>UPLOAD_DIR/results/업로드ID.xlsx")]
        ERR[("result_uploads<br/>result_upload_errors")]
        CSV["오류 행 CSV<br/>GET …/uploads/{upload_id}/errors.csv<br/>(ADMIN_RESULTS.download, D-025)"]
        RES[("result_active<br/>station_hourly")]
        DASH["대시보드·대여소 목록·상세<br/>/api/dashboard · /api/stations"]
        REQDB[("inspection_requests<br/>inspection_request_logs")]
        LOAD["tools/load_raw.py<br/>(1회성 적재 스크립트)"]
        RAW[("raw_import_files · raw_stations<br/>raw_bike_checkouts · raw_bike_returns")]
        RAWAPI["별도 데이터 관리 /admin/raw<br/>GET /api/admin/raw/*"]
    end

    M1 & C1 & R1 & U1 --> LIB
    PRJ -- "① 내보내기 station_hourly.csv" --> OUT
    OUT -- "② 변환" --> XLSX
    XLSX -- "③ station_hourly.xlsx 파일 선택" --> BR
    BR --> FE
    FE -- "④ POST /api/admin/results/uploads<br/>multipart · 쿠키 + X-CSRF-Token" --> API
    API -- "⑤ 파일 저장" --> FS
    API -- "⑤ 업로드·오류 기록" --> ERR
    API -. "⑤ station_id 대조 (D-026)" .-> RAW
    ERR -- "⑥ 오류 행 내려받기" --> CSV
    FE -- "⑦ POST …/uploads/{upload_id}/apply" --> API
    API -- "⑦ 재검증 후 한 트랜잭션 전환·교체" --> RES
    RES -- "⑧ 활성 결과 조회" --> DASH
    DASH -- "⑨ 점검 요청" --> REQDB
    M1 & C1 & R1 -- "별도 흐름: 원본 적재" --> LOAD --> RAW --> RAWAPI
```

### 3.1 구현된 흐름 — 원본 CSV → 로컬 DB

1. 원본 CSV 3개(`master.csv`, `events_checkout.csv`, `events_return.csv`)를 `tools/load_raw.py`로 적재합니다.
   `cd backend && uv run python ../tools/load_raw.py --data-dir ../datas [--replace]` (테스트 DB는 `--use-test-db`)
2. 스크립트는 UTF-8(BOM 허용)로 읽고 헤더·값을 검증합니다. 실패한 파일은 적재하지 않고 행·열·사유를 출력한 뒤 종료 코드 1로 끝납니다. 값을 고쳐서 넣지 않으며, 좌표는 소수 15자리까지 원본 그대로 저장합니다(D-060).
3. 파일마다 `raw_import_files`에 이름·sha256·행 수·적재 시각을 남기고, 행은 `raw_stations`·`raw_bike_checkouts`·`raw_bike_returns`에 들어갑니다. 같은 sha256은 건너뛰고, 같은 종류의 다른 파일은 `--replace`가 있어야 교체합니다.
4. 관리자는 **별도 데이터 관리**(`/admin/raw`, 권한 `ADMIN_RAW.view`)에서 파일 탭별로 기간·헤더 조건을 걸어 조회합니다.
5. `events_update.csv`(정정 파일)는 웹앱에 적재하지 않고 SYNCBOX PROJECT에서 원본과 합쳐 `event_id`별 최신 `updated_at`을 남기는 데 씁니다(D-027).

### 3.2 구현된 흐름 — SYNCBOX 결과 파일 → 전처리 결과 관리 업로드 → 웹앱 (D-064)

처음에는 대기(D-004)였으나 D-064로 대기를 해제하고 `docs/06_results.md`(D-065)대로 구현했습니다. SYNCBOX와 웹앱은 직접 연결되지 않으며, 1~3단계는 웹앱 밖 또는 브라우저 앞에서 사람이 하는 일입니다.

1. **SYNCBOX(별도 운영) 내보내기**: SYNCBOX는 같은 원본 CSV를 LIBRARY에 등록하고, PROJECT에서 정제·집계해 출력 Pin `station_hourly`를 만든 뒤 REPORT를 구성합니다. 이 작업은 웹앱 범위 밖입니다(D-001). 관리자는 출력 Pin에서 결과를 `station_hourly.csv`로 내보냅니다(제출용 결과 CSV).
2. **변환(관리자 PC)**: 전처리 결과 관리는 `.xlsx`(`result` 시트)만 받으므로(요구사항 7.3, D-014) CSV를 `tools/make_test_xlsx.py`로 변환합니다(`cd backend && uv run python ../tools/make_test_xlsx.py --src ../datas/station_hourly.csv --out storage/station_hourly.xlsx`).
3. **파일 선택(브라우저)**: `ADMIN_RESULTS.apply` 권한이 있는 관리자가 **전처리 결과 관리**(`/admin/results`)에서 결과 종류·출력 Pin(`station_hourly`)을 고르고 `.xlsx` 파일을 선택합니다.
4. **업로드·미리보기** `POST /api/admin/results/uploads`: 프런트엔드가 multipart(`result_kind`, `output_pin`, `file`)로 보내고 쿠키 인증과 `X-CSRF-Token`을 붙입니다. 미리보기는 브라우저에서 파일을 읽지 않고, 서버가 검증한 결과(`UploadPreview`, 201)를 받아 표시합니다.
5. **검사·저장(FastAPI)**: 파일 수준 검사(유형·10 MiB·`result` 시트·헤더·50,000행) → 업로드 ID 발급과 파일 저장(`<UPLOAD_DIR>/results/<업로드 ID>.xlsx`, 원래 파일명은 DB에만) → 전체 행 검증(값을 고치지 않음). 결과의 `station_id`가 `raw_stations`에 없으면 오류, 원본 미적재면 검사 생략+경고(D-026). 업로드 정보는 `result_uploads`, 오류는 `result_upload_errors`에 업로드 ID별로 저장합니다. 이 단계에서 활성 결과는 바뀌지 않습니다.
6. **오류 행 CSV** `GET /api/admin/results/uploads/{upload_id}/errors.csv`(`ADMIN_RESULTS.download`, UTF-8 BOM, 파일명 `station_hourly_errors_<업로드 ID>.csv`, D-025).
7. **반영** `POST /api/admin/results/uploads/{upload_id}/apply`: 저장 파일 재검증 → 같은 기준 기간의 `result_active` 행을 잠그고 한 트랜잭션에서 전환합니다. 동일 내용(내용 해시+행 수)이면 집계 행을 재사용하고 파일 정보만 바꾸며(`ALREADY_APPLIED`, D-024), 내용이 다르면 그 기간의 `station_hourly` 행을 새 행으로 교체합니다. 더 최근 업로드가 이미 반영돼 있으면 409 `UPLOAD_STALE`, 저장 실패면 롤백해 직전 결과를 유지합니다.
8. **활용**: 활성 결과는 대시보드·대여소 목록·상세(`/api/dashboard`, `/api/dashboard/compare`, `/api/stations`, 기간·권역 선택지 `/api/results/*`; KPI 2개·차트 2개, 점검 후보 순유출 ≥ +10)에 쓰입니다(D-020~D-023).
9. **점검 요청**: 사용자는 대여소 상세에서 점검 요청을 등록하고(`POST /api/stations/{station_id}/requests`), 관리자는 조치 요청 관리에서 상태를 바꿉니다(`PUT /api/admin/requests/{id}/status`, `version` 낙관적 잠금, 409 시 `current` 반환). 요청과 처리 이력은 `inspection_requests`·`inspection_request_logs`에 저장합니다(D-040~D-042).
10. **정리**: 미리보기 후 24시간 지난 미반영 업로드는 `EXPIRED`로 바꾸고 파일을 지웁니다. 미리보기 요청마다 자동 실행되고, `cd backend && uv run python -m app.cli cleanup-uploads`로 직접 실행할 수도 있습니다(D-024).
11. **확인 실적**: 개발 DB 반영 실적은 `station_hourly` 6,998행, 대여소 2,643곳입니다. 백엔드는 pytest 288건 통과, 화면 7개(`/admin/results`, `/dashboard`, `/stations`, `/stations/:stationId`, `/my/requests`, `/admin/requests`, `/admin/requests/:id`)는 build·lint 통과를 확인했습니다. 2026-12-06 통합 qa(ROADMAP 6.3, D-066)에서 화면 기능 검사 E 73건을 포함한 375건이 모두 통과했습니다(근거 `work/HANDOFF.md` 4절). 실서버에서 하지 않은 항목(REFRESH 24시간 만료 실제 경과, 동시 반영 409 등)은 HANDOFF 4절에 미확인으로 남아 있습니다.

## 4. 소스 구조

```
backend/            FastAPI (uv venv: backend/.venv)
  app/main.py       앱 생성, CORS, 예외 핸들러, 라우터 등록
  app/core/         settings, db(엔진·KST·잠금), security(Argon2id·토큰 해시), cookies, errors, datetime_kst
  app/api/          auth, me, admin_members, admin_permissions, menus, admin_raw, admin_results, analytics, requests, paging
  app/services/     auth(세션·토큰), users, permissions(권한·위임 판정), results(업로드·검증·반영·정리), result_file(xlsx 읽기·검증·내용 해시), analytics(집계), inspection(점검 요청)
  app/models/       SQLAlchemy 모델 (21개 업무 테이블)
  app/deps.py       get_db, get_current_user, require_csrf, require_menu, require_permission, require_any_permission
  app/cli.py        seed-admin (최초 최고관리자), cleanup-uploads (결과 업로드 정리)
  alembic/          마이그레이션 0001~0006
  storage/          결과 업로드 파일(UPLOAD_DIR 기본값, Git 제외)
  tests/            pytest (TEST_DATABASE_URL 사용, 개발 DB 접속 차단 가드)
frontend/           React + Vite + TypeScript (src/api/client.ts, pages, AuthContext)
tools/              db_init.sql, load_raw.py, make_test_xlsx.py
datas/              원본 CSV, SYNCBOX 결과 CSV(station_hourly.csv)
docs/               계약(00~06)·제출 문서(10~13)
```
