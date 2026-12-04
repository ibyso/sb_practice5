# 13 · 아키텍처 구성도

- 작성 2026-12-04 · 제출 문서(D-017). 기준: `docs/00_common.md`, `docs/01_auth.md`, `docs/04_raw_data.md`, `work/DECISIONS.md`, 실제 코드(`backend/app/main.py`, `backend/app/core/`, `frontend/src/api/client.ts`, `tools/load_raw.py`).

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
            D["공통 의존성<br/>get_current_user · require_csrf<br/>require_menu · require_permission"]
            A["라우터 /api/auth · /api/me<br/>/api/admin/members · permissions · menus · raw"]
            S["services · SQLAlchemy 2 ORM<br/>PyMySQL"]
        end
        DB[("로컬 MariaDB 11.8<br/>bike_reloc (앱)<br/>bike_reloc_test (pytest)")]
        ENV[/"루트 .env<br/>DATABASE_URL 등 (키 이름만 문서화)"/]
    end

    B -- "화면 요청 (HTML·JS)" --> FE
    R -- "fetch credentials:include<br/>쿠키 session_token / refresh_token<br/>헤더 X-CSRF-Token" --> M
    M --> D --> A --> S
    S -- "SQL (연결마다 SET time_zone='+09:00')" --> DB
    ENV -. "settings.py가 읽음" .-> BE
```

| 구성 요소 | 주소·기술 | 역할 |
|---|---|---|
| 브라우저 | `http://localhost:5173` | 화면 표시. 인증 토큰은 HttpOnly 쿠키로만 보관하고 JavaScript·localStorage·sessionStorage에 두지 않음 |
| 프런트엔드 | Vite 개발 서버 `:5173`, React·TypeScript·React Router | 화면·라우트·네비게이션(`menus` 기반). `api/client.ts`가 모든 요청에 `credentials: "include"`, 변경 요청에 `X-CSRF-Token`을 붙이고, 401 `TOKEN_EXPIRED`이면 refresh(single-flight) 후 1회 재시도. API 주소 `VITE_API_BASE`(기본 `http://localhost:8000`) |
| 백엔드 | FastAPI `:8000`(uvicorn), Pydantic v2, SQLAlchemy 2, PyMySQL, Alembic | REST API(`/api/...`). 쿠키 인증, CSRF·Origin 검사, 메뉴·기능 권한 검사, 업무 처리, 공통 오류 형식 |
| DB | 로컬 MariaDB 11.8 | 앱 DB `bike_reloc`, 테스트 DB `bike_reloc_test`. 스키마는 Alembic(`0001`~`0005`), 계정·DB는 `tools/db_init.sql`로 사용자가 생성 |
| 설정 | 프로젝트 루트 `.env` | `DATABASE_URL`, `TEST_DATABASE_URL`, `FRONTEND_ORIGIN`, `COOKIE_SECURE`, `ACCESS_TOKEN_MINUTES`, `REFRESH_IDLE_MINUTES` 등. 값은 `backend/app/core/settings.py`만 읽고 문서·로그에 쓰지 않음(D-019) |

### 1.1 연결 설명

- **브라우저 → 프런트엔드**: 사용자는 `http://localhost:5173`에 접속합니다. 프런트와 API는 포트가 다른 **교차 출처**이므로 두 서버 주소를 모두 `localhost`로 통일해 쿠키가 같은 사이트로 취급되게 합니다.
- **프런트엔드 → FastAPI**: 프록시 없이 `http://localhost:8000/api/...`를 직접 호출합니다. FastAPI CORS는 `http://localhost:5173`만 허용하고(`allow_credentials=True`, 메서드 `GET,POST,PUT,PATCH,DELETE`, 헤더 `Content-Type, X-CSRF-Token`), 오류 응답에도 CORS 헤더가 붙도록 예외 처리 미들웨어를 CORS 안쪽에 둡니다.
- **FastAPI → MariaDB**: SQLAlchemy 엔진이 연결마다 `SET time_zone = '+09:00'`을 실행해 KST로 고정합니다. 잠금이 필요한 변경(refresh 회전, 상태·역할 변경, 위임 등록·해제, 메뉴 설정)은 `SELECT … FOR UPDATE`로 직렬화합니다.

## 2. 인증·요청 처리 흐름

```mermaid
sequenceDiagram
    autonumber
    participant U as 브라우저(React)
    participant F as FastAPI :8000
    participant DB as MariaDB

    U->>F: POST /api/auth/login {login_id, password} (Origin 검사)
    F->>DB: users 조회 · Argon2id 검증 · auth_sessions/auth_tokens 저장(해시만)
    F-->>U: 200 MeResponse + Set-Cookie session_token(15분, Path=/api) · refresh_token(30분, Path=/api/auth)
    U->>F: GET /api/auth/csrf (쿠키 자동 전송)
    F-->>U: {csrf_token} (Cache-Control: no-store) → 메모리 보관
    U->>F: PATCH /api/... + X-CSRF-Token
    F->>F: 인증(401) → CSRF(403) → 메뉴(403) → 기능(403) → 검증(400) → 범위(403)
    F->>DB: 업무 처리 + 변경 기록(같은 트랜잭션)
    F-->>U: 200 / 오류 {code, message, field, errors, trace_id}
    Note over U,F: 15분 뒤 ACCESS 만료
    U->>F: GET /api/... → 401 TOKEN_EXPIRED
    U->>F: POST /api/auth/refresh (refresh_token 쿠키)
    F->>DB: REFRESH used_at 기록 · 기존 ACCESS 폐기 · 새 토큰 발급
    F-->>U: 200 + 두 쿠키 재발급 → 원 요청 1회 재시도
```

- 세션은 요구사항 7.1의 `Max-Age=28800`(8시간 절대 만료)이 아니라 **D-039의 유휴 만료**입니다: `session_token` 15분, 회전형 `refresh_token` 유휴 30분. 30분 동안 API 호출이 없으면 다시 로그인해야 하고, 이미 사용된 refresh token이 다시 오면 로그인 묶음 전체를 폐기합니다. 이유는 [10_requirements.md](10_requirements.md) 7절에 있습니다.
- 권한은 매 요청 DB에서 조회하므로(캐시 없음) 권한 변경은 다음 요청부터 적용됩니다.

## 3. 데이터 흐름 (SYNCBOX → 웹앱)

```mermaid
flowchart LR
    subgraph SRC["원본 CSV (datas/)"]
        M1["master.csv<br/>대여소 기준 목록"]
        C1["events_checkout.csv<br/>대여 이벤트"]
        R1["events_return.csv<br/>반납 이벤트"]
        U1["events_update.csv<br/>정정 이벤트"]
    end

    subgraph SB["SYNCBOX (외부 시스템, 웹앱 범위 밖 D-001)"]
        LIB["LIBRARY 등록"] --> PRJ["PROJECT 정제·집계<br/>출력 Pin station_hourly"] --> REP["REPORT"]
    end

    subgraph WEB["웹앱"]
        LOAD["tools/load_raw.py<br/>(1회성 적재 스크립트)"]
        RAW[("raw_import_files<br/>raw_stations<br/>raw_bike_checkouts<br/>raw_bike_returns")]
        RAWAPI["GET /api/admin/raw/*<br/>별도 데이터 관리 화면"]
        UP["결과 업로드·미리보기·반영<br/>전처리 결과 관리 ⏸ 대기(D-004)"]
        RES[("결과 테이블<br/>⏸ 미생성")]
        DASH["대시보드·대여소 목록·상세<br/>점검 요청·오류 행 CSV<br/>⏸ 대기(D-004)"]
    end

    M1 & C1 & R1 --> LOAD --> RAW --> RAWAPI
    M1 & C1 & R1 & U1 --> LIB
    PRJ -- "station_hourly.csv<br/>(제출용 결과 CSV, 웹 업로드는 .xlsx)" --> UP
    UP -. "station_id 존재 검사(D-026)" .-> RAW
    UP --> RES --> DASH
```

### 3.1 구현된 흐름 — 원본 CSV → 로컬 DB

1. 원본 CSV 3개(`master.csv`, `events_checkout.csv`, `events_return.csv`)를 `tools/load_raw.py`로 적재합니다.
   `cd backend && uv run python ../tools/load_raw.py --data-dir ../datas [--replace]` (테스트 DB는 `--use-test-db`)
2. 스크립트는 UTF-8(BOM 허용)로 읽고 헤더·값을 검증합니다. 실패한 파일은 적재하지 않고 행·열·사유를 출력한 뒤 종료 코드 1로 끝납니다. 값을 고쳐서 넣지 않으며, 좌표는 소수 15자리까지 원본 그대로 저장합니다(D-060).
3. 파일마다 `raw_import_files`에 이름·sha256·행 수·적재 시각을 남기고, 행은 `raw_stations`·`raw_bike_checkouts`·`raw_bike_returns`에 들어갑니다. 같은 sha256은 건너뛰고, 같은 종류의 다른 파일은 `--replace`가 있어야 교체합니다.
4. 관리자는 **별도 데이터 관리**(`/admin/raw`, 권한 `ADMIN_RAW.view`)에서 파일 탭별로 기간·헤더 조건을 걸어 조회합니다.
5. `events_update.csv`(정정 파일)는 웹앱에 적재하지 않고 SYNCBOX PROJECT에서 원본과 합쳐 `event_id`별 최신 `updated_at`을 남기는 데 씁니다(D-027).

### 3.2 대기 중인 흐름 — SYNCBOX 결과 → 웹앱 (D-004)

1. SYNCBOX(외부 시스템)는 같은 원본 CSV를 LIBRARY에 등록하고, PROJECT에서 정제·집계해 출력 Pin `station_hourly`를 만든 뒤 REPORT를 구성합니다. 이 작업은 웹앱 범위 밖입니다(D-001).
2. PROJECT 출력 Pin에서 내보낸 결과는 제출물로 `station_hourly.csv`이고, 웹앱의 **전처리 결과 관리**는 이 결과를 `station_hourly.xlsx`로 받아 업로드합니다(요구사항 7.3, D-001).
3. 계획된 처리(구현 대기): 미리보기 시 업로드 ID 발급과 전체 행 검증 → 반영 시 실행권(`ADMIN_RESULTS.apply`)과 검증 재확인 → 저장과 활성 결과 전환을 한 번에 처리, 실패 시 직전 결과 유지. 동일 내용은 내용 해시+행 수로 판정해 집계 행 재사용(D-024). 결과의 `station_id`가 `raw_stations`에 없으면 오류, 원본 미적재면 검사 생략+경고(D-026). 검증 오류는 업로드 ID별로 저장해 오류 행 CSV로 내려받기(`download`, D-025).
4. 활성 결과는 대시보드·대여소 목록·상세(KPI 2개·차트 2개, 점검 후보 순유출 ≥ +10)와 점검 요청에 쓰입니다(D-020~D-023, D-040~D-042).
5. 현재는 해당 메뉴와 권한만 DB에 있고, 화면은 '준비 중 — SYNCBOX 결과 연동 대기' 안내를 표시하며, 결과 테이블과 API는 아직 없습니다.

## 4. 소스 구조

```
backend/            FastAPI (uv venv: backend/.venv)
  app/main.py       앱 생성, CORS, 예외 핸들러, 라우터 등록
  app/core/         settings, db(엔진·KST·잠금), security(Argon2id·토큰 해시), cookies, errors, datetime_kst
  app/api/          auth, me, admin_members, admin_permissions, menus, admin_raw, paging
  app/services/     auth(세션·토큰), users, permissions(권한·위임 판정)
  app/models/       SQLAlchemy 모델 (15개 업무 테이블)
  app/deps.py       get_db, get_current_user, require_csrf, require_menu, require_permission
  app/cli.py        seed-admin (최초 최고관리자)
  alembic/          마이그레이션 0001~0005
  tests/            pytest (TEST_DATABASE_URL 사용, 개발 DB 접속 차단 가드)
frontend/           React + Vite + TypeScript (src/api/client.ts, pages, AuthContext)
tools/              db_init.sql, load_raw.py
datas/              원본 CSV
docs/               계약(00~05)·제출 문서(10~13)
```
