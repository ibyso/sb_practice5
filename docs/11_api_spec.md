# 11 · API 명세서

- 작성 2026-12-04 · 제출 문서(D-017). 계약 출처: `docs/00_common.md`~`04_raw_data.md`. 실제 OpenAPI(`app.openapi()`, 30개 경로·메서드)와 `backend/app/` 코드로 대조했습니다. 문서와 코드가 다른 곳은 **코드의 실제 동작**을 적었습니다.
- 대기(D-004) 기능(대시보드, 대여소 목록·상세, 결과 업로드, 점검·조치 요청, 오류 행 CSV)의 API는 아직 없습니다.
- 실행 중인 서버에서 `http://localhost:8000/docs`(Swagger UI), `http://localhost:8000/openapi.json`으로 같은 내용을 볼 수 있습니다.

## 1. 공통

### 1.1 주소·형식

| 항목 | 값 |
|---|---|
| 기본 주소 | `http://localhost:8000`, 모든 경로는 `/api`로 시작 |
| 본문 | `application/json`, UTF-8 |
| 일시 | 입력·응답 모두 **`YYYY-MM-DD HH:mm:ss`**(KST). 날짜만, `T` 구분자, 타임존 접미사, 소수 초, 존재하지 않는 날짜는 400 `INVALID_DATETIME` + `field` |
| 범위 | `시작 <= 값 < 종료`. 일시 시작 ≥ 종료, 또는 숫자 최소 > 최대이면 400 `INVALID_RANGE` + `field`(종료·최대 필드 이름) |
| ID | 응답에서 **문자열**(`"id": "12"`). 경로 파라미터(`member_id`, `delegation_id`)는 정수 문자열이어야 하며 아니면 400 `VALIDATION_ERROR` |
| 빈값 | 선택 필드의 빈값은 응답에서 `null` |
| 요청 본문 | 허용 필드만 받음(`extra="forbid"`). 그 외 필드는 400 `VALIDATION_ERROR`(errors[].code `NOT_ALLOWED`) |

### 1.2 목록(페이지) 형식

- 쿼리: `page`(1부터, 기본 1), `size`(기본 20, 1~100), `sort`=`필드,asc|desc`. 허용 목록 밖의 `sort`는 400 `VALIDATION_ERROR`(field `sort`, code `INVALID_VALUE`). `page`·`size` 범위 밖은 400.
- 응답: `{ "items": [...], "total": 123, "page": 1, "size": 20 }`
- 원본 조회(raw)는 여기에 `file: {file_name, loaded_at, row_count} | null`이 추가됩니다.

### 1.3 인증·CSRF

| 구분 | 규칙 |
|---|---|
| 쿠키 | `session_token`(ACCESS, `HttpOnly; SameSite=Lax; Path=/api; Max-Age=900`), `refresh_token`(REFRESH, `HttpOnly; SameSite=Strict; Path=/api/auth; Max-Age=1800`). Domain 생략, `Secure`는 설정 `COOKIE_SECURE`(로컬 false). 토큰은 JSON 본문에 넣지 않음 |
| 만료 | **요구사항 7.1의 `Max-Age=28800`(8시간 절대 만료)과 다릅니다.** D-039에 따라 ACCESS 15분·REFRESH 유휴 30분(설정 `ACCESS_TOKEN_MINUTES`·`REFRESH_IDLE_MINUTES`)이고, 동작 중에는 refresh로 연장하며 절대 상한은 없습니다. 8시간 절대 만료(D-038)를 대체한 이유는 [10_requirements.md](10_requirements.md) 7절 |
| 프런트 호출 | 모든 요청에 `credentials: "include"` |
| 인증 판정 | 쿠키 없음 → 401 `AUTH_REQUIRED` / 토큰 조회 실패·토큰·세션 폐기 → 401 `AUTH_REQUIRED` / ACCESS 만료 → 401 **`TOKEN_EXPIRED`**(refresh 신호) / 사용자 비활성 → 그 사용자 세션 전체 폐기 후 401 `AUTH_REQUIRED` |
| CSRF | 로그인 상태의 `POST/PUT/PATCH/DELETE`는 `X-CSRF-Token` 헤더 = 세션의 CSRF 토큰(`secrets.compare_digest`). 없거나 다르면 403 `CSRF_INVALID`, 변경 없음. 인증 판정이 먼저 |
| Origin | `signup`·`login`·`refresh`는 CSRF 대신 `Origin` 검사: 헤더가 있고 `FRONTEND_ORIGIN`(`http://localhost:5173`)과 다르면 403 `ORIGIN_FORBIDDEN`. 헤더가 없으면 허용 |
| 권한 | `require_permission(메뉴, 기능)`: 메뉴 비활성 또는 접근권 없음 → 403 `MENU_FORBIDDEN`, 실행권 없음 → 403 `FUNCTION_FORBIDDEN`. SUPER_ADMIN은 활성 메뉴의 모든 기능 허용 |
| 검사 순서 | 인증(401) → CSRF(403, 변경 요청만) → 메뉴(403) → 기능(403) → 입력 검증(400) → 범위(403 `SCOPE_FORBIDDEN`) → 업무 처리. 단 FastAPI가 본문 형식 검증을 의존성보다 먼저 할 수 있어 본문이 깨진 요청은 400이 먼저 나올 수 있음 |
| CORS | `allow_origins=["http://localhost:5173"]`, `allow_credentials=True`, 메서드 `GET,POST,PUT,PATCH,DELETE`, 헤더 `Content-Type, X-CSRF-Token` |

## 2. 오류 응답

### 2.1 형식

모든 오류는 다음 JSON입니다(OpenAPI 스키마 `ErrorResponse`). 입력 원문·비밀번호·토큰·SQL·스택은 넣지 않습니다.

```json
{
  "code": "VALIDATION_ERROR",
  "message": "입력값을 확인하세요.",
  "field": "email",
  "errors": [ { "field": "email", "code": "INVALID_FORMAT", "message": "이메일 형식이 올바르지 않습니다." } ],
  "trace_id": null
}
```

| 필드 | 설명 |
|---|---|
| `code` | 오류 코드(필수) |
| `message` | 화면에 표시할 문장(필수) |
| `field` | 첫 번째 오류 필드. 없으면 생략 |
| `errors` | 필드별 오류 목록 `{field, code, message}`. 입력 검증일 때 |
| `row` | 파일 행 오류일 때 행 번호(현재 구현 API에서는 사용하지 않음, 결과 업로드용 예약) |
| `trace_id` | 500일 때만 uuid4, 그 외 `null` |

- FastAPI 기본 422는 쓰지 않고 **400 `VALIDATION_ERROR`**로 응답합니다(OpenAPI에서도 422 제거).
- 500은 `{"code":"INTERNAL_ERROR","message":"일시적인 오류가 발생했습니다. 잠시 후 다시 시도하세요.","trace_id":"<uuid4>"}`이고 상세는 서버 로그에만 남깁니다.
- MariaDB 잠금 충돌(1020·1213)은 409 `CONFLICT`("잠시 후 다시 시도")로 응답합니다(재시도 없음).

### 2.2 오류 코드 (백엔드 코드 대조)

| HTTP | code | 발생 위치 |
|---|---|---|
| 400 | `VALIDATION_ERROR` | 본문·쿼리 검증 실패, 허용 외 필드, 정렬·필터 값 오류, 메뉴 이름 공백, `ADMIN_PERMISSIONS` 비활성화 시도 등. 세부는 `errors[].code` |
| 400 | `PASSWORD_MISMATCH` | 가입·관리자 등록의 `password_confirm`, 비밀번호 변경의 `new_password_confirm` 불일치 |
| 400 | `CURRENT_PASSWORD_INVALID` | 비밀번호 변경의 현재 비밀번호 불일치(field `current_password`) |
| 400 | `INVALID_DATETIME` | 일시 쿼리 형식 오류(raw 조회 `date_from`·`date_to`) |
| 400 | `INVALID_RANGE` | 일시 시작 ≥ 종료, 숫자 최소 > 최대(raw 조회) |
| 401 | `AUTH_REQUIRED` | 세션 쿠키 없음·무효·폐기, 비활성 사용자 |
| 401 | `TOKEN_EXPIRED` | ACCESS 토큰 만료(프런트는 refresh 후 1회 재시도) |
| 401 | `SESSION_EXPIRED` | refresh 실패(없음·만료·폐기·재사용·비활성). 두 쿠키 삭제 |
| 401 | `LOGIN_FAILED` | 로그인 실패(사용자 없음·비밀번호 불일치·비활성 모두 같은 응답) |
| 403 | `CSRF_INVALID` | `X-CSRF-Token` 누락·불일치 |
| 403 | `ORIGIN_FORBIDDEN` | signup·login·refresh의 `Origin` 불일치 |
| 403 | `MENU_FORBIDDEN` | 메뉴 접근권 없음 또는 비활성 메뉴 |
| 403 | `FUNCTION_FORBIDDEN` | 기능 실행권 없음 |
| 403 | `SCOPE_FORBIDDEN` | 동급·상위 역할 대상, 위임 범위 밖, 위임 해제 권한 없음 |
| 403 | `FORBIDDEN` | 메뉴 설정 변경을 SUPER_ADMIN이 아닌 사용자가 시도 |
| 404 | `NOT_FOUND` | 회원·위임·메뉴 없음, 없는 경로 |
| 405 | `METHOD_NOT_ALLOWED` | 경로는 있으나 메서드가 다름 |
| 409 | `DUPLICATE_LOGIN_ID` | 아이디 중복(field `login_id`) |
| 409 | `DUPLICATE_EMAIL` | 이메일 중복(field `email`) |
| 409 | `LAST_SUPER_ADMIN` | 마지막 활성 최고관리자 비활성화·역할 변경 |
| 409 | `CONFLICT` | 이미 유효한 같은 위임, 기타 DB 무결성 충돌, 잠금 충돌 |
| 500 | `INTERNAL_ERROR` | 처리되지 않은 오류(`trace_id` 포함) |
| 기타 | `HTTP_ERROR` | 위 표에 없는 HTTP 상태의 Starlette 예외(대체값) |

**`errors[].code`(필드 오류 세부 코드)**: `REQUIRED`(필수 누락·null), `NOT_ALLOWED`(허용 외 필드, 비활성화 불가 메뉴), `TOO_LONG`, `TOO_SHORT`, `INVALID_FORMAT`(형식 오류), `INVALID_VALUE`(존재하지 않는 역할·메뉴·기능·회원, 정렬·`active`·`status` 값 오류), 그리고 위 `PASSWORD_MISMATCH`·`CURRENT_PASSWORD_INVALID`·`INVALID_DATETIME`·`INVALID_RANGE`.

**OpenAPI 표기**: 모든 경로에 400·401·403 응답(`ErrorResponse`)만 등록돼 있습니다. 404·409는 코드에서 실제로 반환하지만 OpenAPI 응답 목록에는 없으므로 이 문서의 표를 기준으로 합니다.

## 3. 경로 목록 (30개)

| # | 메서드 | 경로 | 인증·권한 | CSRF | 성공 |
|---|---|---|---|---|---|
| 1 | POST | `/api/auth/signup` | 없음 | Origin | 201 |
| 2 | POST | `/api/auth/login` | 없음 | Origin | 200 |
| 3 | POST | `/api/auth/refresh` | `refresh_token` 쿠키 | Origin | 200 |
| 4 | POST | `/api/auth/logout` | 로그인 | 필요 | 204 |
| 5 | GET | `/api/auth/me` | 로그인 | - | 200 |
| 6 | GET | `/api/auth/csrf` | 로그인 | - | 200 |
| 7 | GET | `/api/me` | 로그인 | - | 200 |
| 8 | PATCH | `/api/me` | 로그인 | 필요 | 200 |
| 9 | PUT | `/api/me/password` | 로그인 | 필요 | 204 |
| 10 | GET | `/api/admin/permissions/matrix` | ADMIN_PERMISSIONS.view | - | 200 |
| 11 | PUT | `/api/admin/permissions/menu-access` | ADMIN_PERMISSIONS.update + 범위 | 필요 | 200 |
| 12 | PUT | `/api/admin/permissions/function` | ADMIN_PERMISSIONS.update + 범위 | 필요 | 200 |
| 13 | GET | `/api/admin/menus` | ADMIN_PERMISSIONS.view | - | 200 |
| 14 | PATCH | `/api/admin/menus/{code}` | ADMIN_PERMISSIONS.update + SUPER_ADMIN | 필요 | 200 |
| 15 | GET | `/api/admin/delegations` | ADMIN_PERMISSIONS.view | - | 200 |
| 16 | GET | `/api/admin/delegations/candidates` | ADMIN_PERMISSIONS.view | - | 200 |
| 17 | POST | `/api/admin/delegations` | ADMIN_PERMISSIONS.update + 범위 | 필요 | 201 |
| 18 | DELETE | `/api/admin/delegations/{delegation_id}` | ADMIN_PERMISSIONS.update + 만든 사람 또는 SUPER | 필요 | 204 |
| 19 | GET | `/api/admin/permissions/logs` | ADMIN_PERMISSIONS.view | - | 200 |
| 20 | GET | `/api/admin/members` | ADMIN_MEMBERS.view | - | 200 |
| 21 | POST | `/api/admin/members` | ADMIN_MEMBERS.create | 필요 | 201 |
| 22 | GET | `/api/admin/members/{member_id}` | ADMIN_MEMBERS.view | - | 200 |
| 23 | PATCH | `/api/admin/members/{member_id}` | ADMIN_MEMBERS.update + 하위 역할 | 필요 | 200 |
| 24 | PUT | `/api/admin/members/{member_id}/status` | ADMIN_MEMBERS.status + 하위 역할 | 필요 | 200 |
| 25 | PUT | `/api/admin/members/{member_id}/role` | ADMIN_MEMBERS.update + 하위 역할 | 필요 | 200 |
| 26 | GET | `/api/admin/members/{member_id}/logs` | ADMIN_MEMBERS.view | - | 200 |
| 27 | GET | `/api/admin/raw/files` | ADMIN_RAW.view | - | 200 |
| 28 | GET | `/api/admin/raw/stations` | ADMIN_RAW.view | - | 200 |
| 29 | GET | `/api/admin/raw/checkouts` | ADMIN_RAW.view | - | 200 |
| 30 | GET | `/api/admin/raw/returns` | ADMIN_RAW.view | - | 200 |

구성: 인증·내 정보 9개(#1~9), 권한·메뉴·위임 10개(#10~19), 회원 7개(#20~26), 원본 4개(#27~30).

## 4. 공통 DTO

```
UserProfile  { id, login_id, display_name, email, phone|null, role_code, role_name, status, signup_source, created_at }
MenuItem     { code, name, path, area, sort_order, functions: string[] }
MeResponse   { user: UserProfile, menus: MenuItem[] }
```

- `status`: `ACTIVE`/`INACTIVE`. `signup_source`: `SELF`(직접 가입)/`ADMIN`(관리자 등록)/`SEED`(시드). `role_code`: `SUPER_ADMIN`/`MID_ADMIN`/`ADMIN`/`USER`.
- `MeResponse.menus`: 로그인 사용자가 접근 가능하고 활성인 메뉴만, `sort_order` 순. `functions`는 그 메뉴에서 허용된 실행권(`view, create, update, status, download, apply` 순).

### 입력 검증 (가입·관리자 등록·내 정보 공통)

| 필드 | 규칙 | 오류 `errors[].code` |
|---|---|---|
| `login_id` | 앞뒤 공백 제거 → 소문자 → `^[a-z][a-z0-9_]{3,19}$` | `INVALID_FORMAT` |
| `display_name` | 앞뒤 공백 제거 후 1~50자 | `REQUIRED` / `TOO_LONG` |
| `email` | 앞뒤 공백 제거 → 소문자 → 형식 검사(배달 가능성 검사 끔), 254자 이하 | `INVALID_FORMAT` |
| `phone` | 공백·하이픈 제거 → 빈값이면 `null`, 아니면 `^\d{10,11}$` | `INVALID_FORMAT` |
| `password` | 가공 없음, 12~128자 | `TOO_SHORT` / `TOO_LONG` |
| `password_confirm` | `password`와 같음 | 최상위 `PASSWORD_MISMATCH`(400, field `password_confirm`) |

## 5. 인증 (`/api/auth`)

### 5.1 `POST /api/auth/signup` — 회원 가입

- 요청 `SignupRequest`: `{ "login_id", "display_name", "email", "phone"?: string|null, "password", "password_confirm" }`
- 응답 201 `UserProfile`(역할 `USER`, 상태 `ACTIVE`, 등록 경로 `SELF`). 쿠키는 발급하지 않음(가입 후 로그인 필요).
- 오류: 400 `VALIDATION_ERROR`·`PASSWORD_MISMATCH`, 403 `ORIGIN_FORBIDDEN`, 409 `DUPLICATE_LOGIN_ID`·`DUPLICATE_EMAIL`.

### 5.2 `POST /api/auth/login` — 로그인

- 요청 `LoginRequest`: `{ "login_id", "password" }`
- 응답 200 `MeResponse` + `Set-Cookie` 두 개(`session_token`, `refresh_token`). 로그인마다 새 세션·새 CSRF 토큰. 다른 브라우저의 기존 세션은 유지.
- 오류: 400 `VALIDATION_ERROR`, 401 `LOGIN_FAILED`("아이디 또는 비밀번호가 올바르지 않습니다."), 403 `ORIGIN_FORBIDDEN`.

### 5.3 `POST /api/auth/refresh` — 토큰 회전

- 요청 본문 없음. `refresh_token` 쿠키 사용(Path `/api/auth`라 이 경로에만 전송).
- 처리: 기존 REFRESH에 `used_at` 기록, 세션의 기존 ACCESS 폐기, 새 ACCESS·REFRESH 발급, `last_refreshed_at` 갱신(한 트랜잭션, `SELECT … FOR UPDATE`). CSRF 토큰은 바뀌지 않음.
- 응답 200 `MeResponse` + 두 쿠키 재발급.
- 오류: 401 `SESSION_EXPIRED`(쿠키 없음·만료·세션 폐기·사용자 비활성, 또는 **이미 사용된 토큰 재사용** → 세션 전체 폐기 `REUSE_DETECTED`) + 두 쿠키 삭제, 403 `ORIGIN_FORBIDDEN`.

### 5.4 `POST /api/auth/logout` — 로그아웃

- 요청 본문 없음. 헤더 `X-CSRF-Token`.
- 응답 204 + 두 쿠키 삭제(같은 이름·Path). 현재 세션 폐기(`LOGOUT`).
- 오류: 401, 403 `CSRF_INVALID`.

### 5.5 `GET /api/auth/me` — 로그인 상태

- 응답 200 `MeResponse`. 오류: 401 `AUTH_REQUIRED`·`TOKEN_EXPIRED`.
- 프런트는 앱 시작 시 이 API를 호출하고, 401이면 refresh를 1회 시도합니다.

### 5.6 `GET /api/auth/csrf` — CSRF 토큰 발급

- 응답 200 `{ "csrf_token": "..." }`, 헤더 `Cache-Control: no-store`. 오류: 401.

## 6. 내 정보 (`/api/me`)

경로에 회원 ID를 받지 않으므로 다른 회원 정보에 접근할 경로가 없습니다.

### 6.1 `GET /api/me`

- 응답 200 `UserProfile`. 오류: 401.

### 6.2 `PATCH /api/me` — 내 정보 수정

- 요청 `MeUpdateRequest`: `{ "display_name"?, "email"?, "phone"?: string|null }`. **보낸 필드만 반영**(부분 수정). `display_name`·`email`에 `null`을 보내면 400 `REQUIRED`. `phone`은 `null` 또는 `""`이면 삭제. 그 외 필드(`login_id`, `role_code` 등)는 400 `NOT_ALLOWED`.
- 응답 200 `UserProfile`(최신값).
- 오류: 400 `VALIDATION_ERROR`, 401, 403 `CSRF_INVALID`, 409 `DUPLICATE_EMAIL`(본인 기존 주소 제외).

### 6.3 `PUT /api/me/password` — 비밀번호 변경

- 요청 `PasswordChangeRequest`: `{ "current_password", "new_password", "new_password_confirm" }`
- 응답 204. **현재 세션을 제외한** 그 사용자의 다른 세션 폐기(`PASSWORD_CHANGED`).
- 오류: 400 `VALIDATION_ERROR`(길이)·`PASSWORD_MISMATCH`(field `new_password_confirm`)·`CURRENT_PASSWORD_INVALID`(field `current_password`), 401, 403 `CSRF_INVALID`.

## 7. 권한·메뉴·위임 (`/api/admin`)

### 7.1 `GET /api/admin/permissions/matrix?role_code=`

- 쿼리: `role_code`(필수, 4개 역할 중 하나. 아니면 400 `INVALID_VALUE`).
- 응답 200 `MatrixResponse`:

```
{ role_code,
  menus: [ { code, name, area, is_active, available_functions: string[],
             menu_access: bool, functions: { view: bool, ... },
             editable_menu_access: bool, editable_functions: { view: bool, ... } } ] }
```

- `editable_*`: 현재 사용자가 그 칸을 바꿀 수 있는지(실행권 `update` + 6장 범위·위임 판정). `role_code=SUPER_ADMIN`이면 모든 값 true, 편집 불가.

### 7.2 `PUT /api/admin/permissions/menu-access` — 메뉴 접근권 부여·회수

- 요청 `MenuAccessUpdate`: `{ "role_code", "menu_code", "granted": bool }`
- 응답 200: 해당 역할 matrix에서 바뀐 메뉴 행 하나(`MatrixMenu`). 실제로 바뀐 경우에만 `GRANT_MENU`/`REVOKE_MENU` 기록.
- 오류: 400 `INVALID_VALUE`(역할·메뉴 없음), 403 `SCOPE_FORBIDDEN`(동급·상위·SUPER 대상, 기능 NULL 위임 없음).

### 7.3 `PUT /api/admin/permissions/function` — 기능 실행권 부여·회수

- 요청 `FunctionGrantUpdate`: `{ "role_code", "menu_code", "function_code", "granted": bool }`
- 응답 200 `MatrixMenu`. `GRANT_FUNCTION`/`REVOKE_FUNCTION` 기록.
- 오류: 400 `INVALID_VALUE`(메뉴에 없는 기능 포함), 403 `SCOPE_FORBIDDEN`.

### 7.4 `GET /api/admin/menus` — 메뉴 목록(비활성 포함)

- 응답 200 **배열** `MenuOut[]` = `{ code, name, path, area, sort_order, is_active, available_functions: string[], updated_at }`(sort_order 순).

### 7.5 `PATCH /api/admin/menus/{code}` — 메뉴 설정

- 요청 `MenuUpdate`: `{ "name"?, "sort_order"?, "is_active"? }`(보낸 필드만, `null` 불가). 이름은 앞뒤 공백을 자르지 않고 그대로 저장, 공백만이면 400.
- 응답 200 `MenuOut`. 바뀐 값이 있으면 `MENU_UPDATE` 기록.
- 오류: 400(이름 공백·길이, 순서 범위, `ADMIN_PERMISSIONS` 비활성화 → field `is_active`, code `NOT_ALLOWED`), 403 `FORBIDDEN`(SUPER_ADMIN 아님), 404 `NOT_FOUND`.

### 7.6 `GET /api/admin/delegations?grantee_user_id=&active=`

- 쿼리: `grantee_user_id`(선택, 정수), `active`(`true`|`false`, 생략 시 전체. 그 외 값은 400 `INVALID_VALUE`).
- 응답 200 **배열**(페이지 아님, `granted_at` 최신순) `DelegationOut[]`:

```
{ id, grantee: { id, login_id, display_name, role_code }, target_role_code, menu_code,
  function_code|null, is_active, granted_by_login_id|null, granted_at, revoked_at|null }
```

### 7.7 `GET /api/admin/delegations/candidates`

- 응답 200 배열 `{ id, login_id, display_name, role_code }`(login_id 순). SUPER_ADMIN → 활성 MID_ADMIN·ADMIN, MID_ADMIN → 활성 ADMIN, 그 외 → 빈 배열.

### 7.8 `POST /api/admin/delegations` — 위임 등록

- 요청 `DelegationCreate`: `{ "grantee_user_id": string|integer, "target_role_code", "menu_code", "function_code": string|null }`(`function_code` null = 메뉴 접근권 관리 위임).
- 응답 201 `DelegationOut`. `DELEGATE` 기록.
- 오류: 400 `INVALID_VALUE`(회원·역할·메뉴·기능 없음), 403 `SCOPE_FORBIDDEN`(받는 사람이 활성 MID/ADMIN 아님, 하위 역할 아님, MID가 자기 위임 범위 밖, ADMIN·USER가 시도), 409 `CONFLICT`(이미 유효한 같은 위임).

### 7.9 `DELETE /api/admin/delegations/{delegation_id}` — 위임 해제

- 응답 204. 행은 남기고 `is_active=false`, `revoked_by`·`revoked_at` 기록, `UNDELEGATE` 기록. 이미 해제된 위임이면 변경 없이 204.
- 오류: 403 `SCOPE_FORBIDDEN`(만든 사람·SUPER_ADMIN 아님), 404 `NOT_FOUND`.

### 7.10 `GET /api/admin/permissions/logs?role_code=&menu_code=&page=&size=`

- 응답 200 페이지(최신순) `PermissionLogOut`:

```
{ id, actor_login_id, action, target_role_code, target_user_login_id, menu_code, function_code,
  before_value, after_value, created_at }
```

- `action`: `GRANT_MENU`, `REVOKE_MENU`, `GRANT_FUNCTION`, `REVOKE_FUNCTION`, `DELEGATE`, `UNDELEGATE`, `MENU_UPDATE`.

## 8. 회원 관리 (`/api/admin/members`)

범위 조건: 수정·상태·역할 변경은 실행권 + **대상(및 새 역할)이 행위자보다 하위 역할**. SUPER_ADMIN은 다른 SUPER_ADMIN(자기 자신 포함)도 상태·역할 변경 가능. 위임은 회원 관리에 적용하지 않습니다.

```
MemberSummary { id, login_id, display_name, email, role_code, role_name, status, signup_source, created_at }
MemberDetail  = UserProfile + { created_by_login_id|null, can_update, can_change_status, can_change_role,
                                assignable_roles: string[] }
```

- `can_*`은 권한·범위 기준이며 마지막 활성 최고관리자 여부는 반영하지 않습니다(요청 시 409).

### 8.1 `GET /api/admin/members?q=&role_code=&status=&page=&size=&sort=`

- `q`: `login_id`·`display_name` 부분 일치(OR). `role_code`·`status` 일치(값 오류 400 `INVALID_VALUE`). `sort` 허용: `created_at`(기본 desc), `login_id`, `display_name`.
- 응답 200 페이지 `MemberSummary`. 조회는 `view`면 전체 회원.

### 8.2 `POST /api/admin/members` — 신규 회원 등록

- 요청 `MemberCreate`: `{ "login_id", "display_name", "email", "phone"?, "password", "password_confirm" }`
- 응답 201 `MemberDetail`(역할 `USER`, 등록 경로 `ADMIN`, `created_by`=행위자). `CREATE` 기록.
- 오류: 400 `VALIDATION_ERROR`·`PASSWORD_MISMATCH`, 409 `DUPLICATE_LOGIN_ID`·`DUPLICATE_EMAIL`.

### 8.3 `GET /api/admin/members/{member_id}`

- 응답 200 `MemberDetail`. 오류: 404 `NOT_FOUND`.

### 8.4 `PATCH /api/admin/members/{member_id}` — 정보 수정

- 요청: 내 정보 수정과 같은 `MeUpdateRequest`(`display_name`·`email`·`phone`, 보낸 필드만).
- 응답 200 `MemberDetail`. 바뀐 값이 있으면 `UPDATE` 기록.
- 오류: 400, 403 `SCOPE_FORBIDDEN`, 404, 409 `DUPLICATE_EMAIL`.

### 8.5 `PUT /api/admin/members/{member_id}/status` — 상태 변경

- 요청 `MemberStatusUpdate`: `{ "status": "ACTIVE" | "INACTIVE" }`
- 응답 200 갱신된 `MemberDetail`. `INACTIVE`면 대상 세션 전체 폐기(`DEACTIVATED`). 같은 값이면 변경·기록 없이 200.
- 오류: 400, 403 `SCOPE_FORBIDDEN`, 404, 409 `LAST_SUPER_ADMIN`.

### 8.6 `PUT /api/admin/members/{member_id}/role` — 역할 변경

- 요청 `MemberRoleUpdate`: `{ "role_code" }`
- 응답 200 갱신된 `MemberDetail`. `ROLE`을 `member_change_logs`에 기록하고, 그 사용자가 받은 유효 위임을 모두 해제해 `permission_change_logs`에 `UNDELEGATE`로 기록(D-057). 같은 값이면 변경·기록 없이 200.
- 오류: 400 `INVALID_VALUE`(없는 역할), 403 `SCOPE_FORBIDDEN`, 404, 409 `LAST_SUPER_ADMIN`.

### 8.7 `GET /api/admin/members/{member_id}/logs?page=&size=`

- 응답 200 페이지(최신순) `{ action, actor_login_id, before_value, after_value, created_at }`. `action`: `CREATE`, `UPDATE`, `STATUS`, `ROLE`. `before_value`·`after_value`는 변경 필드 요약 JSON 문자열(비밀번호·해시 제외).
- 오류: 404.

## 9. 원본 데이터 (`/api/admin/raw`, 권한 `ADMIN_RAW.view`)

적재는 API가 아니라 `tools/load_raw.py`로 합니다(12_table_spec, 13_architecture 참고). 모든 조회는 각 종류의 **현재 적재 파일**(가장 최근 적재본)만 대상으로 합니다.

### 9.1 `GET /api/admin/raw/files`

- 응답 200 배열 `{ id, file_kind, file_name, row_count, loaded_at }`. 순서 STATIONS → CHECKOUTS → RETURNS 고정, 적재되지 않은 종류는 빠짐.

### 9.2 `GET /api/admin/raw/stations`

| 쿼리 | 설명 |
|---|---|
| `date_from`, `date_to` | `loaded_at`(적재일) 범위, `YYYY-MM-DD HH:mm:ss` |
| `station_id`, `region_id` | 일치 |
| `station_name`, `region_name` | 부분 일치 |
| `capacity_min`, `capacity_max` | 정수 범위 |
| `latitude_min/max`, `longitude_min/max` | 소수 범위 |
| `sort` | `station_id`(기본 asc), `station_name`, `region_name`, `capacity` |
| `page`, `size` | 1.2절 |

- 응답 200 `{ items, total, page, size, file }`. 항목 `{ id, source_row_no, loaded_at, station_id, station_name, region_id, region_name, capacity, latitude|null, longitude|null }`. 용량·좌표는 숫자(JSON number), 빈 좌표는 null.

### 9.3 `GET /api/admin/raw/checkouts`, `GET /api/admin/raw/returns`

| 쿼리 | 설명 |
|---|---|
| `date_field` | `event_at`(기본) \| `updated_at`. 그 외 값은 400 |
| `date_from`, `date_to` | `date_field` 기준 범위 |
| `event_id`, `station_id`, `event_type` | 일치 |
| `sort` | `event_at`(기본 asc), `updated_at`, `event_id`, `station_id` |
| `page`, `size` | 1.2절 |

- 응답 200 `{ items, total, page, size, file }`. 항목 `{ id, source_row_no, loaded_at, event_id, station_id, event_at, event_type, updated_at }`.

### 9.4 공통

- 적재된 데이터가 없으면 `{ "items": [], "total": 0, "page": 1, "size": 20, "file": null }`(프런트는 '적재된 원본 데이터가 없습니다').
- 오류: 400 `INVALID_DATETIME`·`INVALID_RANGE`·`VALIDATION_ERROR`, 401, 403 `MENU_FORBIDDEN`·`FUNCTION_FORBIDDEN`.
