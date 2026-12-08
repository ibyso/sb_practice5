# 00 · 공통 계약

- 작성 2026-12-04 · head_agent. **뒤 절이 앞 절보다 우선**합니다. 변경은 새 절을 날짜와 함께 추가합니다.
- 결정 근거: `work/DECISIONS.md`

## 1. 폴더 구조

```
backend/            FastAPI (uv venv: backend/.venv)
  app/
    main.py         FastAPI 앱 생성, CORS, 예외 핸들러, 라우터 등록 (실행: uvicorn app.main:app)
    core/           settings.py, db.py, security.py(해시·토큰), errors.py, datetime_kst.py
    models/         SQLAlchemy 모델
    schemas/        Pydantic DTO
    api/            라우터 (auth.py, me.py, admin_members.py, admin_permissions.py, admin_raw.py, menus.py)
    services/       업무 로직
    deps.py         get_db, get_current_user, require_menu, require_permission, require_csrf
    cli.py          시드 명령 (python -m app.cli seed-admin)
  alembic/ , alembic.ini
  tests/            pytest (TEST_DATABASE_URL 사용)
  storage/          업로드 저장소 (Git 제외)
  pyproject.toml    uv 의존성
frontend/           React + Vite + TypeScript
tools/              db_init.sql, load_raw.py, (대기) make_test_xlsx.py
docs/               계약·제출 문서
work/               TASKS, DECISIONS, HANDOFF
```

## 2. 서버·연결

| 항목 | 값 |
|---|---|
| 프런트 | `http://localhost:5173` (`npm run dev -- --host localhost --port 5173 --strictPort`) |
| API | `http://localhost:8000` (`backend`에서 `uv run python -m uvicorn app.main:app --host localhost --port 8000`) |
| API 기본 주소 | `http://localhost:8000`, 모든 경로는 `/api` 로 시작 |
| CORS | `allow_origins=[FRONTEND_ORIGIN]`, `allow_credentials=True`, 메서드 `GET,POST,PUT,PATCH,DELETE`, 헤더 `Content-Type, X-CSRF-Token` |
| 프런트 요청 | 모든 API 호출에 `credentials: "include"` |
| DB | `DATABASE_URL`(앱), `TEST_DATABASE_URL`(pytest). 연결마다 `SET time_zone = '+09:00'` (SQLAlchemy `connect` 이벤트) |

## 3. 날짜·시간

- 모든 값은 KST. DB는 `DATETIME`(초 단위, 소수 없음). 서버의 "현재 시각"은 `datetime.now(ZoneInfo("Asia/Seoul"))`를 초 단위로 자른 naive 값으로 저장합니다.
- API 입력·응답의 일시는 **`YYYY-MM-DD HH:mm:ss`** 문자열만 허용합니다. 날짜만, `T` 구분자, 타임존 접미사, 소수 초, 존재하지 않는 날짜는 400 `INVALID_DATETIME` + `field`.
- 범위 조건은 `시작 <= 값 < 종료`. 시작 ≥ 종료면 400 `INVALID_RANGE` + `field`(종료 필드 이름).
- 선택 필드의 빈값은 응답에서 `null`.

## 4. 오류 응답

모든 오류는 다음 JSON입니다. 입력 원문·비밀번호·토큰·SQL·스택은 넣지 않습니다.

```json
{ "code": "VALIDATION_ERROR", "message": "화면에 표시할 문장", "field": "email",
  "errors": [ { "field": "email", "code": "INVALID_FORMAT", "message": "이메일 형식이 올바르지 않습니다." } ],
  "trace_id": null }
```

- `field`: 첫 번째 오류 필드(없으면 생략). `errors`: 필드별 오류 목록(입력 검증일 때). `row`: 파일 행 오류일 때.
- `RequestValidationError`는 **422 대신 400** `VALIDATION_ERROR`. OpenAPI에도 400 응답 스키마 `ErrorResponse`를 등록합니다.
- 500은 `{"code":"INTERNAL_ERROR","message":"일시적인 오류가 발생했습니다. 잠시 후 다시 시도하세요.","trace_id":"<uuid4>"}` 이고 로그에만 상세를 남깁니다.

| HTTP | 대표 code | 의미 |
|---|---|---|
| 400 | `VALIDATION_ERROR`, `INVALID_DATETIME`, `INVALID_RANGE`, `PASSWORD_MISMATCH` | 입력 오류 |
| 401 | `AUTH_REQUIRED`, `TOKEN_EXPIRED`, `SESSION_EXPIRED`, `LOGIN_FAILED` | 인증 없음·만료 (01_auth 참조) |
| 403 | `CSRF_INVALID`, `ORIGIN_FORBIDDEN`, `MENU_FORBIDDEN`, `FUNCTION_FORBIDDEN`, `SCOPE_FORBIDDEN`, `FORBIDDEN` | 권한 없음 |
| 404 | `NOT_FOUND` | 대상 없음 |
| 409 | `DUPLICATE_LOGIN_ID`, `DUPLICATE_EMAIL`, `LAST_SUPER_ADMIN`, `CONFLICT` | 중복·상태 충돌 |

## 5. 목록 조회 공통

- 쿼리: `page`(1부터, 기본 1), `size`(기본 20, 최대 100), `sort`=`필드,asc|desc`(허용 목록 외 값은 400).
- 응답: `{ "items": [...], "total": 123, "page": 1, "size": 20 }`
- ID는 응답에서 **문자열**(`"id": "12"`)로 반환합니다.

## 6. 입력 정규화 원칙

- 값을 조용히 바꾸지 않습니다. 허용된 정규화만 합니다: 아이디·표시 이름·이메일의 앞뒤 공백 제거, 아이디·이메일 소문자화, 휴대전화의 공백·하이픈 제거. **비밀번호는 절대 가공하지 않습니다.**
- 수정 API는 허용 필드만 받습니다(Pydantic `extra="forbid"` → 그 외 필드는 400).
- 쿼리·경로의 정수 파라미터(page·size·top·capacity_min/max·각종 ID 등)는 표준 10진 표기 `^(0|[1-9][0-9]*)$`(ASCII 숫자, 19자리 이내, 9223372036854775807 이하)만 받습니다. `1.0`·` 2 `·`+2`·`2_0`·`02`·`-1` 등은 정수로 바꾸지 않고 400 `VALIDATION_ERROR`(해당 `field`, 항목 code `INVALID_FORMAT`)로 거부합니다. 범위(ge·le) 위반도 같은 형식입니다 (D-072·D-074).

## 7. 계약 보완 (2026-12-04, 앞 절보다 우선) — 동시 잠금

- 잠금 읽기(`SELECT … FOR UPDATE`)를 하는 경로는 첫 잠금 직전에 `app.core.db.begin_locking(db)`를 호출해 인증·권한 확인용 스냅샷을 끝냅니다(MariaDB 11.8 `innodb_snapshot_isolation` 1020 방지). 새 잠금 경로도 같은 규칙을 따릅니다.
- 안전망: MariaDB 1020·1213은 409 `CONFLICT`("잠시 후 다시 시도")로 응답합니다(재시도 없음).
