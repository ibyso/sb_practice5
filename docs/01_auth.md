# 01 · 인증·세션·CSRF·내 정보

- 작성 2026-12-04 · head_agent. 뒤 절이 앞 절보다 우선. 근거: D-037, D-039, D-067, 요구사항 4·7.1·8절.
- 2026-12-07 갱신: 세션 만료 8시간·refresh 24시간(D-067).

## 1. DB

### `roles`
| 컬럼 | 타입 | 비고 |
|---|---|---|
| code | VARCHAR(20) PK | `SUPER_ADMIN`, `MID_ADMIN`, `ADMIN`, `USER` |
| name | VARCHAR(30) NOT NULL | 최고관리자, 중간관리자, 일반 관리자, 사용자 |
| rank_no | TINYINT NOT NULL UNIQUE | 1(최고)~4(사용자). 숫자가 작을수록 상위 |

마이그레이션에서 4행을 넣습니다.

### `users`
| 컬럼 | 타입 | 비고 |
|---|---|---|
| id | BIGINT PK AUTO_INCREMENT | API에는 문자열 |
| login_id | VARCHAR(20) NOT NULL UNIQUE | 소문자 저장 |
| display_name | VARCHAR(50) NOT NULL | |
| email | VARCHAR(254) NOT NULL UNIQUE | 소문자 저장 |
| phone | VARCHAR(11) NULL | 숫자만 |
| password_hash | VARCHAR(255) NOT NULL | Argon2id (`pwdlib[argon2]`) |
| role_code | VARCHAR(20) NOT NULL FK→roles.code | 가입 시 `USER` |
| status | VARCHAR(10) NOT NULL | `ACTIVE`/`INACTIVE` |
| signup_source | VARCHAR(10) NOT NULL | `SELF`(직접 가입)/`ADMIN`(관리자 등록)/`SEED` |
| created_by | BIGINT NULL FK→users.id | 관리자 등록 시 작업자 |
| created_at, updated_at | DATETIME NOT NULL | KST |

### `auth_sessions` (로그인 1회 = 1행, refresh 회전이 이어지는 묶음)
| 컬럼 | 타입 | 비고 |
|---|---|---|
| id | BIGINT PK | |
| user_id | BIGINT NOT NULL FK | |
| csrf_token | VARCHAR(64) NOT NULL | `secrets.token_urlsafe(32)`. 로그인마다 새로 생성, refresh로는 바뀌지 않음 |
| created_at | DATETIME NOT NULL | |
| last_refreshed_at | DATETIME NOT NULL | |
| revoked_at | DATETIME NULL | 로그아웃·비활성화·재사용 감지·비밀번호 변경 |
| revoke_reason | VARCHAR(20) NULL | `LOGOUT`/`DEACTIVATED`/`REUSE_DETECTED`/`PASSWORD_CHANGED` |

### `auth_tokens`
| 컬럼 | 타입 | 비고 |
|---|---|---|
| id | BIGINT PK | |
| session_id | BIGINT NOT NULL FK→auth_sessions.id | |
| token_type | VARCHAR(10) NOT NULL | `ACCESS`/`REFRESH` |
| token_hash | CHAR(64) NOT NULL UNIQUE | 원본 토큰의 SHA-256 hex. **원본은 저장하지 않음** |
| issued_at | DATETIME NOT NULL | |
| expires_at | DATETIME NOT NULL | ACCESS = 발급+`ACCESS_TOKEN_MINUTES`(480), REFRESH = 발급+`REFRESH_IDLE_MINUTES`(1440) |
| used_at | DATETIME NULL | REFRESH가 회전에 사용된 시각 |
| revoked_at | DATETIME NULL | |

## 2. 토큰과 쿠키

| 쿠키 | 값 | 속성 |
|---|---|---|
| `session_token` | ACCESS 원본 (`secrets.token_urlsafe(32)`) | `HttpOnly; SameSite=Lax; Path=/api; Max-Age=ACCESS_TOKEN_MINUTES*60` |
| `refresh_token` | REFRESH 원본 | `HttpOnly; SameSite=Strict; Path=/api/auth; Max-Age=REFRESH_IDLE_MINUTES*60` |

- Domain 생략, `Secure`는 설정 `COOKIE_SECURE`(로컬 false). 토큰은 JSON 본문·localStorage·sessionStorage에 넣지 않습니다.
- **만료 동작**: ACCESS는 발급 후 8시간(480분, `Max-Age=28800`), REFRESH는 마지막 발급(로그인 또는 refresh) 시점부터 24시간(1440분, `Max-Age=86400`) 뒤 만료됩니다. ACCESS 만료 후 API 호출이 오면 프런트가 refresh로 새 ACCESS(다시 8시간)+REFRESH(다시 24시간)를 받아 연장하고, 마지막 발급 후 24시간 동안 refresh가 없으면 재로그인이 필요합니다. 절대 상한은 두지 않습니다(D-039, 수치 D-067).

## 3. 보호 API 인증 판정 (`get_current_user`)

1. `session_token` 쿠키 없음 → 401 `AUTH_REQUIRED`
2. 해시로 ACCESS 조회 실패, 또는 토큰·세션 폐기됨 → 401 `AUTH_REQUIRED`
3. ACCESS `expires_at <= 현재` → 401 **`TOKEN_EXPIRED`** (프런트가 refresh 시도하라는 신호)
4. 사용자 `status != ACTIVE` → 해당 사용자 세션 전체 폐기 후 401 `AUTH_REQUIRED`
5. 통과 → 요청 상태에 user, session 저장

## 4. CSRF (`require_csrf`)

- 적용: 로그인 상태의 모든 `POST/PUT/PATCH/DELETE`. **예외**: `signup`, `login`, `refresh` (세션 생성 전 또는 CSRF 토큰을 잃은 새로고침 직후에 쓰이므로 대신 `Origin` 검사).
- 순서: 인증 판정(3절) 먼저 → `X-CSRF-Token` 헤더와 세션의 `csrf_token`을 `secrets.compare_digest`로 비교 → 없거나 다르면 403 `CSRF_INVALID`, 변경 수행 안 함.
- `Origin` 검사(signup·login·refresh): `Origin` 헤더가 있고 `FRONTEND_ORIGIN`과 다르면 403 `ORIGIN_FORBIDDEN`. (헤더가 없는 TestClient·도구 요청은 허용)

## 5. API

| 메서드·경로 | 인증 | CSRF | 요청 | 성공 응답 | 주요 오류 |
|---|---|---|---|---|---|
| `POST /api/auth/signup` | 없음 | Origin | `SignupRequest` | 201 `UserProfile` | 400 VALIDATION_ERROR·PASSWORD_MISMATCH, 409 DUPLICATE_LOGIN_ID·DUPLICATE_EMAIL |
| `POST /api/auth/login` | 없음 | Origin | `{login_id, password}` | 200 `MeResponse` + 두 쿠키 Set-Cookie | 401 LOGIN_FAILED |
| `POST /api/auth/refresh` | refresh 쿠키 | Origin | 없음 | 200 `MeResponse` + 두 쿠키 재발급 | 401 SESSION_EXPIRED (쿠키 삭제) |
| `POST /api/auth/logout` | 필요 | 필요 | 없음 | 204 + 두 쿠키 삭제 | 401, 403 |
| `GET /api/auth/me` | 필요 | - | - | 200 `MeResponse` | 401 |
| `GET /api/auth/csrf` | 필요 | - | - | 200 `{csrf_token}`, `Cache-Control: no-store` | 401 |
| `GET /api/me` | 필요 | - | - | 200 `UserProfile` | 401 |
| `PATCH /api/me` | 필요 | 필요 | `{display_name, email, phone}` (phone `null`/`""` = 삭제) | 200 `UserProfile` | 400, 409 DUPLICATE_EMAIL |
| `PUT /api/me/password` | 필요 | 필요 | `{current_password, new_password, new_password_confirm}` | 204 | 400 `CURRENT_PASSWORD_INVALID`(field current_password)·PASSWORD_MISMATCH |

- 다른 회원 정보는 `/api/me` 계열로는 접근 경로 자체가 없습니다(경로에 회원 ID를 받지 않음).

### 로그인
- 아이디를 정규화해 조회. 사용자 없음·비밀번호 불일치·`INACTIVE`는 모두 **같은** 401 `LOGIN_FAILED` "아이디 또는 비밀번호가 올바르지 않습니다." (계정 상태 비공개)
- 성공: `auth_sessions` 새 행 + ACCESS·REFRESH 발급. 이전 세션은 유지(다른 브라우저).

### refresh (회전)
1. `refresh_token` 쿠키 → 해시로 REFRESH 조회. 없음·만료·세션 폐기·사용자 비활성 → 401 `SESSION_EXPIRED` + 두 쿠키 삭제.
2. **이미 `used_at`이 있는 토큰**(재사용) → 세션 전체 폐기(`REUSE_DETECTED`) 후 401 `SESSION_EXPIRED`.
3. 정상 → 기존 REFRESH `used_at` 기록, 세션의 기존 ACCESS 폐기, 새 ACCESS·REFRESH 발급, `last_refreshed_at` 갱신. 한 트랜잭션에서 `SELECT … FOR UPDATE`로 처리.

### 로그아웃·비활성화·비밀번호 변경
- 로그아웃: 현재 세션 폐기(`LOGOUT`), 같은 이름·Path로 두 쿠키 삭제.
- 계정 비활성화(03_members): 해당 사용자 모든 세션 폐기(`DEACTIVATED`).
- 비밀번호 변경 성공: **현재 세션을 제외한** 그 사용자의 세션 폐기(`PASSWORD_CHANGED`).

## 6. DTO

```
SignupRequest  { login_id, display_name, email, phone?: string|null, password, password_confirm }
UserProfile    { id, login_id, display_name, email, phone|null, role_code, role_name, status, signup_source, created_at }
MeResponse     { user: UserProfile, menus: MenuItem[] }          # MenuItem은 02_permissions 5절
```

## 7. 입력 검증 (가입·관리자 등록·내 정보 공통)

| 필드 | 규칙 | 오류 code |
|---|---|---|
| login_id | trim → 소문자 → `^[a-z][a-z0-9_]{3,19}$` | `INVALID_FORMAT` |
| display_name | trim 후 1~50자 | `REQUIRED`/`TOO_LONG` |
| email | trim → 소문자 → 형식 검사(`email-validator`, 배달 가능성 검사 끔), 254자 이하 | `INVALID_FORMAT` |
| phone | 공백·하이픈 제거 → 빈값이면 null, 아니면 `^\d{10,11}$` | `INVALID_FORMAT` |
| password | 가공 없음, 12~128자 | `TOO_SHORT`/`TOO_LONG` |
| password_confirm | password와 같음 | `PASSWORD_MISMATCH`(400, field password_confirm) |

- 중복은 DB UNIQUE 제약으로도 보장하고 `IntegrityError`를 409로 변환합니다.

## 8. 최초 최고관리자 시드

- `uv run python -m app.cli seed-admin` : `SEED_ADMIN_LOGIN_ID`·`SEED_ADMIN_PASSWORD` 환경변수, 없으면 콘솔 입력(`getpass`, 확인 입력 포함). 표시 이름 `최고관리자`, 이메일은 `SEED_ADMIN_EMAIL` 또는 콘솔 입력.
- 같은 login_id가 있으면 아무것도 바꾸지 않고 "이미 존재" 메시지로 종료(비밀번호 덮어쓰기 금지). 비밀번호는 출력·로그 금지.

## 9. 프런트 동작 계약

- 앱 시작: `GET /api/auth/me` → 401 `TOKEN_EXPIRED`/`AUTH_REQUIRED`이면 `POST /api/auth/refresh` 1회 → 성공 시 me 재사용, 실패 시 비로그인 상태.
- 로그인 직후·refresh 직후 CSRF 토큰이 메모리에 없으면 `GET /api/auth/csrf`.
- 모든 API 래퍼: 401 `TOKEN_EXPIRED`/`AUTH_REQUIRED` → refresh(**동시 요청은 하나의 refresh Promise를 공유**, single-flight) → 원 요청 1회 재시도. refresh 실패 → 상태 초기화 후 `/login`으로 이동하며 "세션이 만료되었습니다" 안내. `AUTH_REQUIRED`도 대상인 이유: ACCESS 쿠키 `Max-Age`가 서버 만료와 같아 만료 시 브라우저가 쿠키를 먼저 지우므로 서버는 `TOKEN_EXPIRED` 대신 `AUTH_REQUIRED`를 돌려줍니다(2026-12-07, 9.1). 로그아웃·비활성화·세션 폐기는 refresh도 401이므로 그대로 로그인 화면으로 이동합니다. refresh·signup·login 요청 자체와 앱 시작 me 조회(위 첫 항목)에는 이 자동 처리를 적용하지 않습니다.

## 10. 계약 보완 (2026-12-04, 앞 절보다 우선)

- `roles.rank_no` 타입은 **SMALLINT** NOT NULL UNIQUE (1절의 TINYINT 표기 대체). 값 범위 1~4로 동작 차이 없음. 1.4 직전 qa에서 발견, 마이그레이션은 바꾸지 않고 문서를 실제 스키마에 맞춤(D-056).
