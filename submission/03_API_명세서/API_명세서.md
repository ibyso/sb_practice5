<!-- 원본: docs/11_api_spec.md 의 복사본입니다. 원본을 고친 뒤 다시 복사합니다. -->
# 11 · API 명세서

- 작성 2026-12-04 · 제출 문서(D-017). 계약 출처: `docs/00_common.md`~`04_raw_data.md`. 실제 OpenAPI(`app.openapi()`, 30개 경로·메서드)와 `backend/app/` 코드로 대조했습니다. 문서와 코드가 다른 곳은 **코드의 실제 동작**을 적었습니다.
- 2026-12-06 갱신(8.8): SYNCBOX 결과 의존 기능(D-064로 대기 해제)의 API 19개(결과 관리 7·분석 6·점검 요청 6)를 추가했습니다(10~12절). 계약 출처는 `docs/06_results.md`(D-065)이고, 경로·메서드는 `backend/app/api/admin_results.py`·`analytics.py`·`requests.py`와 OpenAPI(**49개 경로·메서드**, 경로 문자열 45개)로 대조했습니다.
- 2026-12-07 갱신: 세션 만료 8시간·refresh 24시간(D-067).
- 실행 중인 서버에서 `http://localhost:8000/docs`(Swagger UI), `http://localhost:8000/openapi.json`으로 같은 내용을 볼 수 있습니다.

## 1. 공통

### 1.1 주소·형식

| 항목 | 값 |
|---|---|
| 기본 주소 | `http://localhost:8000`, 모든 경로는 `/api`로 시작 |
| 본문 | `application/json`, UTF-8 |
| 일시 | 입력·응답 모두 **`YYYY-MM-DD HH:mm:ss`**(KST). 날짜만, `T` 구분자, 타임존 접미사, 소수 초, 존재하지 않는 날짜는 400 `INVALID_DATETIME` + `field` |
| 범위 | `시작 <= 값 < 종료`. 일시 시작 ≥ 종료, 또는 숫자 최소 > 최대이면 400 `INVALID_RANGE` + `field`(종료·최대 필드 이름) |
| ID | 응답에서 **문자열**(`"id": "12"`). 경로 파라미터(`member_id`, `delegation_id`, `upload_id`, `req_id`)는 표준 10진 정수 표기(`0` 또는 앞자리 0 없는 ASCII 숫자, 19자리·BIGINT 최대값 이내, docs/00 6절)여야 하며 아니면 400 `VALIDATION_ERROR`(code `INVALID_FORMAT`). `station_id`는 1~20자 문자열(앞자리 0 보존) |
| 빈값 | 선택 필드의 빈값은 응답에서 `null` |
| 요청 본문 | 허용 필드만 받음(`extra="forbid"`). 그 외 필드는 400 `VALIDATION_ERROR`(errors[].code `NOT_ALLOWED`) |

### 1.2 목록(페이지) 형식

- 쿼리: `page`(1부터, 기본 1), `size`(기본 20, 1~100), `sort`=`필드,asc|desc`. 허용 목록 밖의 `sort`는 400 `VALIDATION_ERROR`(field `sort`, code `INVALID_VALUE`). `page`·`size` 범위 밖은 400. 쿼리 정수 파라미터(`page`·`size`·`top`·`capacity_min/max`·`grantee_user_id`)도 같은 표준 10진 표기만 받습니다(`1.0`·`+2`·`02`·`-1` 등은 400 `VALIDATION_ERROR`, code `INVALID_FORMAT`).
- 응답: `{ "items": [...], "total": 123, "page": 1, "size": 20 }`
- 원본 조회(raw)는 여기에 `file: {file_name, loaded_at, row_count} | null`이 추가됩니다.

### 1.3 인증·CSRF

| 구분 | 규칙 |
|---|---|
| 쿠키 | `session_token`(ACCESS, `HttpOnly; SameSite=Lax; Path=/api; Max-Age=28800`), `refresh_token`(REFRESH, `HttpOnly; SameSite=Strict; Path=/api/auth; Max-Age=86400`). Domain 생략, `Secure`는 설정 `COOKIE_SECURE`(로컬 false). 토큰은 JSON 본문에 넣지 않음 |
| 만료 | **요구사항 7.1의 `Max-Age=28800`(8시간 절대 만료)과 다릅니다.** D-039·D-067에 따라 ACCESS 8시간·REFRESH 마지막 발급 후 24시간(설정 `ACCESS_TOKEN_MINUTES`=480·`REFRESH_IDLE_MINUTES`=1440)이고, refresh하면 두 토큰이 다시 8시간·24시간으로 발급돼 연장되며 절대 상한은 없습니다. 8시간 절대 만료(D-038)를 대체한 이유는 [10_requirements.md](../02_요구사항_정의서/요구사항_정의서.md) 7절 |
| 프런트 호출 | 모든 요청에 `credentials: "include"` |
| 인증 판정 | 쿠키 없음 → 401 `AUTH_REQUIRED` / 토큰 조회 실패·토큰·세션 폐기 → 401 `AUTH_REQUIRED` / ACCESS 만료 → 401 **`TOKEN_EXPIRED`**(refresh 신호) / 사용자 비활성 → 그 사용자 세션 전체 폐기 후 401 `AUTH_REQUIRED` |
| CSRF | 로그인 상태의 `POST/PUT/PATCH/DELETE`는 `X-CSRF-Token` 헤더 = 세션의 CSRF 토큰(`secrets.compare_digest`). 없거나 다르면 403 `CSRF_INVALID`, 변경 없음. 인증 판정이 먼저 |
| Origin | `signup`·`login`·`refresh`는 CSRF 대신 `Origin` 검사: 헤더가 있고 `FRONTEND_ORIGIN`(`http://localhost:5173`)과 다르면 403 `ORIGIN_FORBIDDEN`. 헤더가 없으면 허용 |
| 권한 | `require_permission(메뉴, 기능)`: 메뉴 비활성 또는 접근권 없음 → 403 `MENU_FORBIDDEN`, 실행권 없음 → 403 `FUNCTION_FORBIDDEN`. SUPER_ADMIN은 활성 메뉴의 모든 기능 허용 |
| 검사 순서 | 인증(401) → CSRF(403, 변경 요청만) → 메뉴(403) → 기능(403) → 입력 검증(400) → 범위(403 `SCOPE_FORBIDDEN`) → 업무 처리. 단 FastAPI가 본문 형식 검증을 의존성보다 먼저 할 수 있어 본문이 깨진 요청은 400이 먼저 나올 수 있음 |
| CORS | `allow_origins=["http://localhost:5173"]`, `allow_credentials=True`, 메서드 `GET,POST,PUT,PATCH,DELETE`, 헤더 `Content-Type, X-CSRF-Token`, 노출 헤더 `expose_headers=["Content-Disposition"]`(오류 행 CSV 파일명) |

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
| `row` | 파일 행 오류일 때 Excel 행 번호(헤더=1). 결과 반영의 400 `UPLOAD_INVALID`에서 첫 오류의 행을 담음. 없으면 생략 |
| `current` | 상태 충돌 409일 때 대상의 현재 상태(선택, `docs/06_results.md` 7.2절·Q-18). 점검 요청 상태 변경의 `VERSION_CONFLICT`·`INVALID_TRANSITION` 응답에 포함: `{status, version, handled_by_login_id, handled_at}`. 그 외 응답에는 없음 |
| `trace_id` | 500일 때만 uuid4, 그 외 `null` |

409 `current` 예:

```json
{
  "code": "VERSION_CONFLICT",
  "message": "다른 관리자가 먼저 처리했습니다. 최신 상태를 확인하세요.",
  "current": { "status": "IN_REVIEW", "version": 3, "handled_by_login_id": "mid01", "handled_at": "2026-12-06 10:00:00" },
  "trace_id": null
}
```

- 동시 PUT에서 진 요청은 `VERSION_CONFLICT`(`current` 포함) 또는 잠금 충돌 `CONFLICT`(`current` 없음)를 받을 수 있습니다. 프런트는 `current`가 없으면 상세를 다시 조회합니다.

- FastAPI 기본 422는 쓰지 않고 **400 `VALIDATION_ERROR`**로 응답합니다(OpenAPI에서도 422 제거).
- 500은 `{"code":"INTERNAL_ERROR","message":"일시적인 오류가 발생했습니다. 잠시 후 다시 시도하세요.","trace_id":"<uuid4>"}`이고 상세는 서버 로그에만 남깁니다.
- MariaDB 잠금 충돌(1020·1213)은 409 `CONFLICT`("잠시 후 다시 시도")로 응답합니다(재시도 없음).

### 2.2 오류 코드 (백엔드 코드 대조)

| HTTP | code | 발생 위치 |
|---|---|---|
| 400 | `VALIDATION_ERROR` | 본문·쿼리 검증 실패, 허용 외 필드, 정렬·필터 값 오류, 메뉴 이름 공백, `ADMIN_PERMISSIONS` 비활성화 시도 등. 세부는 `errors[].code` |
| 400 | `PASSWORD_MISMATCH` | 가입·관리자 등록의 `password_confirm`, 비밀번호 변경의 `new_password_confirm` 불일치 |
| 400 | `CURRENT_PASSWORD_INVALID` | 비밀번호 변경의 현재 비밀번호 불일치(field `current_password`) |
| 400 | `INVALID_DATETIME` | 일시 쿼리 형식 오류(raw 조회 `date_from`·`date_to`, 분석 `period_start`·비교 시각, 요청 `requested_from`·`requested_to`) |
| 400 | `INVALID_RANGE` | 일시 시작 ≥ 종료, 숫자 최소 > 최대(raw 조회, 관리자 요청 목록) |
| 400 | `FILE_TYPE_NOT_ALLOWED`·`FILE_TOO_LARGE`·`FILE_EMPTY`·`FILE_UNREADABLE`·`SHEET_NOT_FOUND` | 결과 업로드 파일 유형·크기·읽기 오류(10.2절, field `file`) |
| 400 | `HEADER_INVALID`·`NO_DATA_ROWS`·`TOO_MANY_ROWS` | 결과 업로드 파일 내용 오류(10.2절, field `file`) |
| 400 | `UPLOAD_INVALID` | 검증 오류가 있는 업로드 반영(`row`·`field` = 첫 오류, `errors` 앞 20건) |
| 401 | `AUTH_REQUIRED` | 세션 쿠키 없음·무효·폐기, 비활성 사용자 |
| 401 | `TOKEN_EXPIRED` | ACCESS 토큰 만료(프런트는 refresh 후 1회 재시도) |
| 401 | `SESSION_EXPIRED` | refresh 실패(없음·만료·폐기·재사용·비활성). 두 쿠키 삭제 |
| 401 | `LOGIN_FAILED` | 로그인 실패(사용자 없음·비밀번호 불일치·비활성 모두 같은 응답) |
| 403 | `CSRF_INVALID` | `X-CSRF-Token` 누락·불일치 |
| 403 | `ORIGIN_FORBIDDEN` | signup·login·refresh의 `Origin` 불일치 |
| 403 | `MENU_FORBIDDEN` | 메뉴 접근권 없음 또는 비활성 메뉴 |
| 403 | `FUNCTION_FORBIDDEN` | 기능 실행권 없음 |
| 403 | `SCOPE_FORBIDDEN` | 동급·상위 역할 대상, 위임 범위 밖, 위임 해제 권한 없음 |
| 403 | `FORBIDDEN` | 메뉴 설정 변경을 SUPER_ADMIN이 아닌 사용자가 시도, 타인의 점검 요청 상세 조회 |
| 404 | `NOT_FOUND` | 회원·위임·메뉴·업로드·점검 요청 없음, 선택 기간 결과에 없는 대여소로 요청 등록, 없는 경로 |
| 405 | `METHOD_NOT_ALLOWED` | 경로는 있으나 메서드가 다름 |
| 409 | `DUPLICATE_LOGIN_ID` | 아이디 중복(field `login_id`) |
| 409 | `DUPLICATE_EMAIL` | 이메일 중복(field `email`) |
| 409 | `LAST_SUPER_ADMIN` | 마지막 활성 최고관리자 비활성화·역할 변경 |
| 409 | `CONFLICT` | 이미 유효한 같은 위임, 기타 DB 무결성 충돌, 잠금 충돌, 같은 기간 결과의 동시 첫 반영 |
| 409 | `UPLOAD_STATE` | 이미 처리된 업로드(`APPLIED`·`REPLACED`·`STALE`·`EXPIRED`·`FAILED`) 반영 |
| 409 | `UPLOAD_EXPIRED` | 업로드 후 24시간이 지난 업로드 반영 |
| 409 | `UPLOAD_STALE` | 같은 기간에 더 최근 업로드가 이미 반영됨(현재 결과 유지) |
| 409 | `DUPLICATE_REQUEST` | 같은 사용자·대여소·기간의 미종결 점검 요청이 있음 |
| 409 | `VERSION_CONFLICT` | 점검 요청 `version` 불일치(`current` 포함) |
| 409 | `INVALID_TRANSITION` | 허용되지 않은 점검 요청 상태 전이(`current` 포함) |
| 500 | `INTERNAL_ERROR` | 처리되지 않은 오류(`trace_id` 포함) |
| 기타 | `HTTP_ERROR` | 위 표에 없는 HTTP 상태의 Starlette 예외(대체값) |

**`errors[].code`(필드 오류 세부 코드)**: `REQUIRED`(필수 누락·null), `NOT_ALLOWED`(허용 외 필드, 비활성화 불가 메뉴), `TOO_LONG`, `TOO_SHORT`, `INVALID_FORMAT`(형식 오류), `INVALID_VALUE`(존재하지 않는 역할·메뉴·기능·회원, 정렬·`active`·`status` 값 오류), 그리고 위 `PASSWORD_MISMATCH`·`CURRENT_PASSWORD_INVALID`·`INVALID_DATETIME`·`INVALID_RANGE`. 결과·분석·점검 요청 API는 추가로 `INVALID_CHOICE`(결과 종류·Pin, `hour`, `candidate_only`, 요청 `status` 값 오류), `PERIOD_NOT_FOUND`(활성 결과가 있는 기준 기간·시각이 아님), `INVALID_HOUR`(비교 시각이 정각 아님), `SAME_PERIOD`(비교 두 시각이 같음)를 씁니다. 결과 파일의 헤더·행 오류 코드는 10.2절.

**OpenAPI 표기**: 모든 경로에 400·401·403 응답(`ErrorResponse`)만 등록돼 있습니다. 404·409는 코드에서 실제로 반환하지만 OpenAPI 응답 목록에는 없으므로 이 문서의 표를 기준으로 합니다.

## 3. 경로 목록 (49개)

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
| 31 | POST | `/api/admin/results/uploads` | ADMIN_RESULTS.apply | 필요 | 201 |
| 32 | GET | `/api/admin/results/uploads/{upload_id}` | ADMIN_RESULTS.apply | - | 200 |
| 33 | GET | `/api/admin/results/uploads/{upload_id}/errors` | ADMIN_RESULTS.apply | - | 200 |
| 34 | POST | `/api/admin/results/uploads/{upload_id}/apply` | ADMIN_RESULTS.apply | 필요 | 200 |
| 35 | GET | `/api/admin/results/uploads/{upload_id}/errors.csv` | ADMIN_RESULTS.download | - | 200 |
| 36 | GET | `/api/admin/results/current` | ADMIN_RESULTS.view | - | 200 |
| 37 | GET | `/api/admin/results/rows` | ADMIN_RESULTS.view | - | 200 |
| 38 | GET | `/api/results/periods` | DASHBOARD.view 또는 STATIONS.view 또는 ADMIN_RESULTS.view | - | 200 |
| 39 | GET | `/api/results/regions` | DASHBOARD.view 또는 STATIONS.view 또는 ADMIN_RESULTS.view | - | 200 |
| 40 | GET | `/api/dashboard` | DASHBOARD.view | - | 200 |
| 41 | GET | `/api/dashboard/compare` | DASHBOARD.view | - | 200 |
| 42 | GET | `/api/stations` | STATIONS.view | - | 200 |
| 43 | GET | `/api/stations/{station_id}` | STATIONS.view | - | 200 |
| 44 | POST | `/api/stations/{station_id}/requests` | STATIONS.create | 필요 | 201 |
| 45 | GET | `/api/my/requests` | MY_REQUESTS.view (본인 것만) | - | 200 |
| 46 | GET | `/api/my/requests/{req_id}` | MY_REQUESTS.view (본인 것만) | - | 200 |
| 47 | GET | `/api/admin/requests` | ADMIN_REQUESTS.view | - | 200 |
| 48 | GET | `/api/admin/requests/{req_id}` | ADMIN_REQUESTS.view | - | 200 |
| 49 | PUT | `/api/admin/requests/{req_id}/status` | ADMIN_REQUESTS.update | 필요 | 200 |

구성: 인증·내 정보 9개(#1~9), 권한·메뉴·위임 10개(#10~19), 회원 7개(#20~26), 원본 4개(#27~30), 결과 관리 7개(#31~37), 분석 6개(#38~43), 점검 요청 6개(#44~49).

- #31~49의 권한은 역할의 메뉴 접근권 + 실행권만 보며 **위임은 적용하지 않습니다**(`docs/06_results.md` 8절). `require_any_permission`(#38·39)은 셋 중 하나도 없으면 403 `MENU_FORBIDDEN`.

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

## 10. 전처리 결과 관리 (`/api/admin/results`)

계약 `docs/06_results.md` 1~4절. 결과 종류·출력 Pin은 고정 선택지 `station_hourly` 하나입니다(D-024). 권한: 업로드·조회·오류 목록·반영은 `ADMIN_RESULTS.apply`(미리보기는 반영 절차의 일부, Q-12), 오류 행 CSV는 `ADMIN_RESULTS.download`, 현재 결과·결과 행은 `ADMIN_RESULTS.view`.

```
UploadError   { row: int|null, column: string|null, code, message }
UploadPreview { upload_id, result_kind, output_pin, file_name, file_size, uploaded_at, expires_at, status,
                period_start|null, period_end|null, row_count, preview_rows: PreviewRow[], error_count,
                errors: UploadError[], errors_truncated, warnings: [{code, message}],
                active: {upload_id, file_name, uploaded_at, row_count}|null, can_apply }
PreviewRow    { row_no, period_start, period_end, region_id, region_name, station_id, station_name, hour_start,
                checkout_count, return_count, net_outflow_count, capacity }   (row_no 외 값은 모두 string|null)
ActiveResult  { result_kind, output_pin, period_start, period_end, upload_id, file_name, uploaded_at,
                applied_at, applied_by_login_id|null, row_count }
ResultInfo    { period_start, period_end, file_name, uploaded_at }
```

- 업로드 상태 `status`: `VALID`(반영 대기), `INVALID`(검증 오류, 반영 불가), `APPLIED`(현재 활성), `REPLACED`(교체됨), `STALE`(더 최근 업로드가 이미 반영), `EXPIRED`(24시간 경과 정리), `FAILED`(반영 중 저장 실패).
- `expires_at` = `uploaded_at` + 24시간. `can_apply` = `status == "VALID"` 이고 만료 전.
- 경고 `warnings[].code`: `RAW_STATIONS_EMPTY`(원본 대여소 미적재로 대여소 ID 검사 생략), `SAME_AS_ACTIVE`(현재 결과와 내용 같음), `REPLACES_ACTIVE`(같은 기간의 현재 결과를 교체). 반영을 막지 않습니다.

### 10.1 `POST /api/admin/results/uploads` — 업로드·미리보기

- 요청 `multipart/form-data`: `result_kind`(=`station_hourly`), `output_pin`(=`station_hourly`), `file`(`.xlsx`). 헤더 `X-CSRF-Token`.
- 처리: 파일 수준 검사(10.2) → 업로드 ID 발급·파일 저장(`<UPLOAD_DIR>/results/<id>.xlsx`) → 전체 행 검증(오류가 있어도 모든 행 검사, 오류는 업로드당 10,000건까지 저장) → 오류 0건이면 `VALID`, 있으면 `INVALID`(파일 즉시 삭제). 요청마다 이전·임시 파일 정리도 실행합니다. **활성 결과는 바뀌지 않습니다.**
- 응답 **201** `UploadPreview`. 행 오류가 있어도 201이며 이때 `status: "INVALID"`, `can_apply: false`(Q-4). `preview_rows`는 앞 데이터 행 최대 10행, `errors`는 앞 100건(전체는 10.3·10.5).
- 오류: 400(10.2 파일 수준 오류, 업로드 기록 없음), 401, 403 `CSRF_INVALID`·`MENU_FORBIDDEN`·`FUNCTION_FORBIDDEN`.

### 10.2 파일 수준 오류와 행 검증 코드

파일 수준 오류는 검사 순서대로 첫 실패에서 400을 반환하고 업로드 기록·오류 행을 남기지 않습니다(Q-16). `field`는 `file`(종류·Pin 오류는 해당 필드).

| 순서 | 조건 | code |
|---|---|---|
| 1 | `result_kind`·`output_pin` 누락 또는 `station_hourly` 아님 | `VALIDATION_ERROR`(errors[].code `REQUIRED`·`INVALID_CHOICE`) |
| 2 | 파일 누락(파일명 255자 초과는 `TOO_LONG`) | `VALIDATION_ERROR`(`REQUIRED`) |
| 3 | 확장자가 `.xlsx` 아님(대소문자 무시) | `FILE_TYPE_NOT_ALLOWED` |
| 4 | 0바이트 / 10 MiB(10,485,760바이트) 초과 | `FILE_EMPTY` / `FILE_TOO_LARGE` |
| 5 | openpyxl로 열 수 없음(손상·암호화·xls 위장 등) | `FILE_UNREADABLE` |
| 6 | 이름이 정확히 `result`인 시트 없음 | `SHEET_NOT_FOUND` |
| 7 | 헤더 오류(필수 11열의 이름 집합이 정확히 같아야 함, 순서 자유) | `HEADER_INVALID`, errors[].code `HEADER_MISSING`·`HEADER_UNKNOWN`·`HEADER_DUPLICATE`·`HEADER_EMPTY` |
| 8 | 데이터 행 0개 | `NO_DATA_ROWS` |
| 9 | 데이터 행 50,000행 초과 | `TOO_MANY_ROWS` |

- 필수 열: `period_start, period_end, region_id, region_name, station_id, station_name, hour_start, checkout_count, return_count, net_outflow_count, capacity`.
- 행 검증 오류 code(미리보기 201의 `errors`, `row`=Excel 행 번호, `column`=열 이름): `REQUIRED`, `NUMERIC_ID`(ID가 숫자 셀), `INVALID_FORMAT`, `TOO_LONG`, `INVALID_DATETIME`, `INVALID_INTEGER`, `NOT_POSITIVE`(capacity < 1), `NEGATIVE_COUNT`, `NET_MISMATCH`(net ≠ checkout − return), `INVALID_RANGE`(period_start ≥ period_end), `PERIOD_NOT_COMMUTE`(시작 07:00:00·길이 3시간 아님), `PERIOD_MIXED`(한 파일에 기간 여러 개), `HOUR_NOT_ON_HOUR`, `HOUR_OUT_OF_PERIOD`, `DUPLICATE_KEY`(결과 키 중복), `STATION_ATTR_CONFLICT`(같은 대여소의 이름·권역·용량 불일치), `STATION_NOT_FOUND`(`raw_stations`에 없음, D-026).
- 값은 가공하지 않습니다. 앞뒤 공백 문자열은 형식 오류이고, 11개 셀이 모두 빈 행은 건너뜁니다. 기준 기간은 파일의 `period_start`·`period_end`로만 정합니다(입력란 없음).

### 10.3 `GET /api/admin/results/uploads/{upload_id}` · `GET …/uploads/{upload_id}/errors`

- `GET …/uploads/{upload_id}`: 200 `UploadPreview`(새로 고침 복원용). 저장 파일이 이미 삭제됐으면 `preview_rows: []`.
- `GET …/uploads/{upload_id}/errors?page=&size=`: 200 페이지 `{items: UploadError[], total, page, size}`(오류 순번 순).
- 오류: 401, 403, 404 `NOT_FOUND`.

### 10.4 `POST /api/admin/results/uploads/{upload_id}/apply` — 반영

- 요청 본문 없음. 헤더 `X-CSRF-Token`.
- 처리: 상태 확인 → 저장 파일 **재검증**(현재 `raw_stations` 기준, 내용 해시가 미리보기와 다르면 실패) → 같은 (종류, Pin, 기준 기간)의 `result_active` 행을 잠그고 전환(한 트랜잭션). 같은 기간에 활성 결과는 항상 0개 또는 1개이고, 다른 기간의 결과와 원본 테이블은 건드리지 않습니다.
  - 동일 내용(내용 해시 + 행 수, D-024): 집계 행은 그대로 두고 현재 파일 정보만 이 업로드로 바꿈 → `ALREADY_APPLIED`.
  - 다른 내용 또는 활성 결과 없음: 그 기간의 기존 `station_hourly` 행을 지우고 새 행 저장 → `APPLIED`.
  - 이전 현재 업로드는 `REPLACED`가 되고 그 파일은 커밋 후 삭제합니다.
- 응답 200 `ApplyResult` = `{ result: "APPLIED" | "ALREADY_APPLIED", message, active: ActiveResult }`. message는 각각 '반영했습니다.' / '이미 반영된 내용입니다. 현재 파일 정보만 바꿨습니다.'
- 오류(모두 현재 활성 결과는 그대로):

| HTTP | code | 조건 |
|---|---|---|
| 400 | `UPLOAD_INVALID` | `INVALID` 업로드, 또는 재검증 실패(업로드를 `INVALID`로 바꿈). `row`·`field` = 첫 오류, `errors` 앞 20건 |
| 404 | `NOT_FOUND` | 업로드 없음 |
| 409 | `UPLOAD_STATE` | 이미 처리된 업로드('이미 처리된 업로드입니다. 다시 업로드하세요.') |
| 409 | `UPLOAD_EXPIRED` | `uploaded_at` + 24시간 경과 |
| 409 | `UPLOAD_STALE` | 같은 기간에 `(uploaded_at, id)`가 더 큰 업로드가 이미 활성(이 업로드는 `STALE`) |
| 409 | `CONFLICT` | 활성 결과가 없던 기간에 동시 반영, 잠금 충돌 |
| 500 | `INTERNAL_ERROR` | 저장 중 DB 오류(롤백, 이 업로드는 `FAILED`) |

### 10.5 `GET /api/admin/results/uploads/{upload_id}/errors.csv` — 오류 행 CSV (D-025)

- 권한 `ADMIN_RESULTS.download`. 응답 200 `text/csv; charset=utf-8`, `Content-Disposition: attachment; filename="station_hourly_errors_<id>.csv"`(CORS `expose_headers`로 프런트에 노출).
- **UTF-8 BOM 포함**(Q-11), 쉼표 구분, 줄 끝 `\r\n`. 헤더 `upload_id,row_no,column,code,message`, 오류 순번 순. 파일 수준 오류는 `row_no`·`column` 빈칸. 셀 원문 값은 넣지 않습니다.
- 오류 0건이면 헤더만. 저장 상한(10,000건)을 넘으면 마지막 줄 `<id>,,,TRUNCATED,오류가 N건 더 있습니다.`
- 오류: 401, 403, 404 `NOT_FOUND`.

### 10.6 `GET /api/admin/results/current` — 현재 결과

- 응답 200 **배열** `ActiveResult[]`(`period_start` 내림차순, 없으면 `[]`).

### 10.7 `GET /api/admin/results/rows` — 현재 결과 행

| 쿼리 | 설명 |
|---|---|
| `period_start` | 활성 결과의 기준 기간 시작. 생략 시 가장 최근 기간. 활성 기간이 아니면 400 `VALIDATION_ERROR`(`PERIOD_NOT_FOUND`), 형식 오류 400 `INVALID_DATETIME` |
| `hour` | `07` \| `08` \| `09`, 생략 = 전체. 그 외 400(`INVALID_CHOICE`) |
| `region_id`, `station_id` | 일치 |
| `station_name`, `region_name` | 부분 일치 |
| `sort` | `station_id`(기본 asc), `station_name`, `region_name`, `hour_start`, `capacity`, `checkout_count`, `return_count`, `net_outflow_count`. 2차 정렬 `station_id asc, hour_start asc` |
| `page`, `size` | 1.2절 |

- 응답 200 `{ items, total, page, size, result: ResultInfo|null }`. 항목 `{ id, source_row_no, period_start, period_end, hour_start, station_id, station_name, region_id, region_name, capacity, checkout_count, return_count, net_outflow_count }`(수치는 number).
- 활성 결과가 없으면 `{ items: [], total: 0, …, result: null }`(프런트 '반영된 결과가 없습니다').

## 11. 분석 (대시보드·대여소)

계약 `docs/06_results.md` 5·6절. 모든 값은 **활성 결과**(`station_hourly`)에서 계산하며(D-020) 단위는 '건'입니다.

**공통 조회 조건**

| 쿼리 | 규칙 |
|---|---|
| `period_start` | 활성 결과의 기준 기간 시작(D-021). 생략 시 가장 최근 활성 기간. 활성 기간이 아니면 400 `VALIDATION_ERROR`(`PERIOD_NOT_FOUND`, field `period_start`), 형식 오류 400 `INVALID_DATETIME`. 종료 = 시작 + 3시간(서버 계산) |
| `hour` | `07`, `08`, `09` 또는 생략(전체). 범위 `[HH:00, +1시간)`. 그 외 400(`INVALID_CHOICE`, field `hour`) |
| `region_id`, `station_id` | 일치. 생략 = 전체 |

- 응답에는 `result: ResultInfo|null`과 서버가 확정한 `filter`가 들어갑니다. **활성 결과가 하나도 없으면** 200 + `result: null`(값은 null·빈 배열)이며, 이때는 `period_start`를 보내도 400이 아닙니다.
- 계산: 대여 = Σ`checkout_count`, 반납 = Σ`return_count`, 순유출 = Σ`net_outflow_count`(= 대여 − 반납, D-022). **점검 후보** = 기간·시간대 범위에서 대여소별 순유출 합 ≥ +10(D-023, `threshold: 10`). 순위·정렬 동률은 `station_id` 오름차순.
- 조건 범위(시간대 제외)에 행이 있으면 행이 없는 시간대 값은 0, 범위에 행이 전혀 없으면 '데이터 없음'(`has_rows: false`). 목록은 범위 행이 있는 대여소만 표시합니다.

### 11.1 `GET /api/results/periods` · `GET /api/results/regions?period_start=`

- 권한: `DASHBOARD.view` 또는 `STATIONS.view` 또는 `ADMIN_RESULTS.view`(하나도 없으면 403 `MENU_FORBIDDEN`).
- periods → 200 배열 `ResultInfo[]`(`period_start` 내림차순, 없으면 `[]`). 기간 드롭다운의 출처.
- regions → 200 배열 `{ region_id, region_name }[]`(region_id 오름차순, 활성 결과 없으면 `[]`). `period_start` 규칙은 공통 조건과 같음.

### 11.2 `GET /api/dashboard` — 대시보드

- 권한 `DASHBOARD.view`. 쿼리: `period_start`, `hour`, `region_id`, `station_id`, `top`(순위 개수 1~50, 기본 10).
- 응답 200:

```
{ result: ResultInfo|null,
  filter: { period_start, period_end, hour|null, region_id|null, station_id|null } | null,
  has_rows: bool,
  kpi: { checkout_count, net_outflow_count, return_count, station_count, candidate_count } | null,
  hourly:  [ { hour_start, checkout_count, return_count, net_outflow_count } ],
  ranking: [ { rank, station_id, station_name, region_id, region_name,
               checkout_count, return_count, net_outflow_count, is_candidate } ] }
```

- KPI 2개는 `kpi.net_outflow_count`(출근 시간 순유출)와 `kpi.checkout_count`(출근 시간 대여 건수)이고, 나머지는 보조 표시입니다. 시간대 필터도 KPI에 적용합니다(Q-17).
- `hourly`: 전체면 3개, `hour` 지정 시 1개(시각 순). `ranking`: 대여소별 순유출 합 내림차순·동률 `station_id` 오름차순 상위 `top`개, `rank`는 1부터 연속.
- `has_rows`는 시간대를 뺀 기간·권역·대여소 조건 기준입니다. 범위에 행이 없으면 `has_rows: false`, `kpi: null`, `hourly: []`, `ranking: []`.
- 오류: 400(`period_start`·`hour`·`top`), 401, 403.

### 11.3 `GET /api/dashboard/compare` — 기간 비교 (D-022)

- 권한 `DASHBOARD.view`. KPI는 순유출, 두 범위의 길이는 모두 1시간.

| 쿼리 | 규칙 |
|---|---|
| `base_hour_start` | `YYYY-MM-DD HH:mm:ss`, 정각. 생략 시 가장 최근 활성 기간의 첫 시간대(07:00) |
| `compare_hour_start` | 같음. 생략 시 그 기간의 둘째 시간대(08:00) |
| `region_id`, `station_id` | 두 범위에 같은 그룹 조건 적용 |

- 각 시각은 어떤 활성 기간의 `[period_start, period_end)` 안이어야 합니다(다른 기간끼리 비교 허용, Q-15). 아니면 400 `VALIDATION_ERROR`(`PERIOD_NOT_FOUND`, 해당 field). 정각이 아니면 400(`INVALID_HOUR`), 두 값이 같으면 400(`SAME_PERIOD`, field `compare_hour_start`), 형식 오류 400 `INVALID_DATETIME`.
- 응답 200:

```
{ result: ResultInfo|null, filter: { region_id|null, station_id|null },
  metric: "net_outflow_count", unit: "건",
  base:    { hour_start, hour_end, value|null, period_start, uploaded_at } | null,
  compare: { hour_start, hour_end, value|null, period_start, uploaded_at } | null,
  diff: int|null }
```

- `value`는 그 1시간 범위의 순유출 합(그룹 범위에 행이 없으면 null). `diff = compare.value − base.value`, 어느 쪽이든 null이면 null. 활성 결과가 없으면 `result`·`base`·`compare`·`diff`가 null.

### 11.4 `GET /api/stations` — 대여소 목록

- 권한 `STATIONS.view`. 쿼리: `period_start`, `hour`, `region_id`, `station_id`(일치), `station_name`(부분 일치), `candidate_only`(`true`|`false`, 기본 false, 그 외 400), `sort`, `page`, `size`.
- `sort` 허용: `net_outflow_count`(**기본 desc**), `checkout_count`, `return_count`, `capacity`, `station_id`, `station_name`, `region_name`. 2차 정렬 `station_id asc`.
- 응답 200 `{ items: StationSummary[], total, page, size, threshold: 10, result, filter }`. `StationSummary = { station_id, station_name, region_id, region_name, capacity, checkout_count, return_count, net_outflow_count, is_candidate }`.
- `candidate_only=true`이면 대여소별 순유출 합 ≥ 10만. 활성 결과가 없으면 `items: []`, `result: null`.

### 11.5 `GET /api/stations/{station_id}` — 대여소 상세

- 권한 `STATIONS.view`. 경로 `station_id` 1~20자(아니면 400). 쿼리 `period_start`, `hour`.
- 응답 200:

```
{ result, filter: { period_start, period_end, hour|null },
  has_rows, station: { station_id, station_name, region_id, region_name, capacity } | null,
  totals: { checkout_count, return_count, net_outflow_count } | null,
  hourly: [ { hour_start, checkout_count, return_count, net_outflow_count } ],
  is_candidate, candidate_reason: string|null, threshold: 10, can_request,
  my_requests: [ { id, status, reason, requested_at, handled_at, handle_reason, relocation_qty, version } ] }
```

- `station`은 그 기간 활성 결과 행에서 가져오며 `raw_stations`로 보충·추정하지 않습니다. 그 기간에 그 대여소 행이 없으면 404가 아니라 200 `has_rows: false`, `station: null`, `totals: null`, `hourly: []`(D-020).
- `hour`를 지정하면 `totals`·`hourly`·`is_candidate`는 그 시간대 기준입니다. `candidate_reason`은 후보일 때만 `"{날짜} {HH:mm}~{HH:mm} 순유출 합계 +N건이 점검 기준 +10건 이상입니다."`.
- `can_request` = `STATIONS.create` 보유 && `has_rows` && 같은 기간 미종결 본인 요청 없음. `my_requests`는 현재 사용자가 이 대여소·이 기간에 등록한 요청(최신순, 최대 20건).

## 12. 점검 요청

계약 `docs/06_results.md` 7절. 상태: `RECEIVED`(접수), `IN_REVIEW`(검토 중), `DONE`(완료), `ON_HOLD`(보류).

```
RequestSummary      { id, station_id, station_name, region_name, period_start, period_end, reason, status,
                      requested_at, handled_at|null, handle_reason|null, relocation_qty|null, version }
RequestDetail       = RequestSummary + { net_outflow_count, logs: RequestLog[] }
RequestLog          { action, from_status|null, to_status, reason|null, relocation_qty|null,
                      actor_display_name|null, created_at }        (오래된 순)
AdminRequestSummary = RequestSummary + { requester_login_id|null, requester_display_name|null, handled_by_login_id|null }
AdminRequestDetail  = AdminRequestSummary + { net_outflow_count,
                      current_metrics: { checkout_count, return_count, net_outflow_count } | null,
                      allowed_next: string[], logs: AdminRequestLog[] }
AdminRequestLog     = RequestLog + { actor_login_id|null }
```

- `net_outflow_count`는 요청 당시 그 기간 전체(07~10시) 순유출 합(사본), `current_metrics`는 요청 기간의 현재 활성 결과 값(없으면 null). 이력 `action`: `CREATE`, `STATUS`. 사용자 화면 DTO에는 처리자의 login_id를 넣지 않습니다.

**상태 전이 (D-042, Q-8)** — 표에 없는 전이(같은 상태 포함)는 409 `INVALID_TRANSITION`. 사용자 취소·삭제 API는 없습니다.

| 현재 | 변경 가능 | 처리 사유 |
|---|---|---|
| `RECEIVED` | `IN_REVIEW` | 선택 |
| `IN_REVIEW` | `DONE`, `ON_HOLD` | **필수** |
| `ON_HOLD` | `IN_REVIEW` | 선택 |
| `DONE` | 없음(종결) | |

### 12.1 `POST /api/stations/{station_id}/requests` — 점검 요청 등록

- 권한 `STATIONS.create`. 헤더 `X-CSRF-Token`.
- 요청 `{ "period_start", "reason" }`(허용 외 필드 400). `period_start`는 11절 공통 규칙(활성 기간이 아니면 400 `PERIOD_NOT_FOUND`). `reason`은 가공 없이 저장, 공백만이면 400 `REQUIRED`, 500자 초과 400 `TOO_LONG`.
- 저장: 대여소 이름·권역은 활성 결과 사본, `status` `RECEIVED`, `version` 1, 이력 `CREATE`.
- 응답 **201** `RequestDetail`.
- 오류: 400, 401, 403, 404 `NOT_FOUND`(그 기간 결과에 대여소 없음), 409 `DUPLICATE_REQUEST`(같은 사용자·대여소·기간의 미종결 요청, D-041. 동시 등록은 고유 제약 위반을 409로 변환).

### 12.2 `GET /api/my/requests?status=&page=&size=&sort=` — 내 요청 목록

- 권한 `MY_REQUESTS.view`. 본인 요청만.
- `status`: 4개 값 중 하나(그 외 400 `INVALID_CHOICE`). `sort` 허용: `requested_at`(기본 desc), `status`. 2차 정렬 `id desc`.
- 응답 200 페이지 `RequestSummary`.

### 12.3 `GET /api/my/requests/{req_id}` — 내 요청 상세

- 권한 `MY_REQUESTS.view`. 응답 200 `RequestDetail`.
- 오류: 403 `FORBIDDEN`(타인 요청, Q-7), 404 `NOT_FOUND`.

### 12.4 `GET /api/admin/requests` — 조치 요청 목록

| 쿼리 | 설명 |
|---|---|
| `status` | 4개 값 중 하나(그 외 400) |
| `station_id`, `region_id` | 일치 |
| `station_name` | 부분 일치 |
| `requester` | 요청자 `login_id`·`display_name` 부분 일치 |
| `requested_from`, `requested_to` | `requested_at` 범위(`시작 <= 값 < 종료`, 시작 ≥ 종료면 400 `INVALID_RANGE`) |
| `sort` | `requested_at`(기본 desc), `status`, `station_id`, `handled_at`. 2차 정렬 `id desc` |
| `page`, `size` | 1.2절 |

- 권한 `ADMIN_REQUESTS.view`(요청자 역할과 무관하게 전체 요청). 응답 200 페이지 `AdminRequestSummary`.

### 12.5 `GET /api/admin/requests/{req_id}` — 조치 요청 상세

- 권한 `ADMIN_REQUESTS.view`. 응답 200 `AdminRequestDetail`. 오류: 404.

### 12.6 `PUT /api/admin/requests/{req_id}/status` — 상태 변경

- 권한 `ADMIN_REQUESTS.update`. 헤더 `X-CSRF-Token`.
- 요청 `{ "status", "version", "reason"?: string|null, "relocation_qty"?: int|null }`(허용 외 필드 400). `status` 4개 중 하나, `version` 정수 ≥ 1, `reason` 500자 이하, `relocation_qty` 0~999(재배치 참고 수량, Q-9).
- 처리: 요청 행을 `SELECT … FOR UPDATE`로 잠금 → 없음 404 → `version` 불일치 409 `VERSION_CONFLICT` → 전이 불가 409 `INVALID_TRANSITION` → 상태·`version`+1·처리자·처리 시각·처리 사유 갱신(`relocation_qty`는 null이 아니면 갱신, null이면 기존 값 유지) → 이력 `STATUS` → 커밋.
- 응답 200 `AdminRequestDetail`.
- 오류: 400 `VALIDATION_ERROR`(`DONE`·`ON_HOLD`인데 `reason`이 없거나 공백만 → `REQUIRED`, 범위 오류), 401, 403, 404, 409 `VERSION_CONFLICT`·`INVALID_TRANSITION`(둘 다 `current` 포함, 2.1절), 409 `CONFLICT`(잠금 충돌).
- 상태 변경은 대여·반납 집계에 영향을 주지 않습니다.
