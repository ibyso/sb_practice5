# 02 · 역할·메뉴·권한·위임

- 작성 2026-12-04 · head_agent. 뒤 절이 앞 절보다 우선. 근거: D-030~D-036, 요구사항 5·7.2절.

## 1. 개념

- **메뉴 접근권**(role × menu)과 **기능 실행권**(role × menu × function)은 별개입니다. 둘 다 있어야 기능을 쓸 수 있습니다.
- 실행권 종류: `view`(조회), `create`(등록), `update`(수정), `status`(회원 상태 변경), `download`(다운로드), `apply`(파일 반영).
- `SUPER_ADMIN`은 DB 값과 무관하게 모든 메뉴·기능 허용(변경 불가). 단, **비활성 메뉴는 SUPER_ADMIN에게도 차단**합니다(`ADMIN_PERMISSIONS`는 비활성화 불가).
- 권한 변경은 **다음 요청부터** 적용(매 요청 DB 조회, 캐시 없음).

## 2. 메뉴 목록 (마이그레이션 초기 데이터)

| code | 기본 이름 | path | area | 순서 | 사용 가능 기능 | 구현 |
|---|---|---|---|---|---|---|
| `DASHBOARD` | 대시보드 | `/dashboard` | USER | 10 | view | ⏸ D-004 |
| `STATIONS` | 대여소 목록 | `/stations` | USER | 20 | view, create(점검 요청 등록) | ⏸ |
| `MY_REQUESTS` | 내 점검 요청 | `/my/requests` | USER | 30 | view | ⏸ |
| `ADMIN_MEMBERS` | 회원 관리 | `/admin/members` | ADMIN | 110 | view, create, update, status | 구현 |
| `ADMIN_PERMISSIONS` | 권한·메뉴 관리 | `/admin/permissions` | ADMIN | 120 | view, update | 구현 |
| `ADMIN_RESULTS` | 전처리 결과 관리 | `/admin/results` | ADMIN | 130 | view, apply, download | ⏸ |
| `ADMIN_RAW` | 별도 데이터 관리 | `/admin/raw` | ADMIN | 140 | view | 구현 |
| `ADMIN_REQUESTS` | 조치 요청 관리 | `/admin/requests` | ADMIN | 150 | view, update | ⏸ |

'내 정보'(`/me`)는 로그인 사용자 모두 허용, 메뉴 테이블에 넣지 않습니다.

## 3. DB

| 테이블 | 컬럼 | 비고 |
|---|---|---|
| `menus` | code VARCHAR(30) PK, name VARCHAR(50), path VARCHAR(100), area VARCHAR(10), sort_order INT, is_active BOOL, updated_by BIGINT NULL, updated_at DATETIME | |
| `menu_functions` | menu_code FK, function_code VARCHAR(20), PK(menu_code, function_code) | 2절 '사용 가능 기능' |
| `role_menu_access` | role_code FK, menu_code FK, PK(둘), granted_by BIGINT NULL, granted_at | 행 존재 = 허용 |
| `role_function_grants` | role_code FK, menu_code, function_code, PK(셋), FK(menu_code,function_code)→menu_functions, granted_by, granted_at | 행 존재 = 허용 |
| `delegations` | id PK, grantee_user_id FK→users, target_role_code FK→roles, menu_code FK, function_code VARCHAR(20) NULL(=메뉴 접근권 관리), is_active BOOL, granted_by FK, granted_at, revoked_by NULL, revoked_at NULL | 유효한 동일 (grantee, role, menu, function)은 1건만 |
| `permission_change_logs` | id PK, actor_user_id FK, action VARCHAR(20), target_role_code NULL, target_user_id NULL, menu_code NULL, function_code NULL, before_value VARCHAR(200) NULL, after_value VARCHAR(200) NULL, created_at | action: `GRANT_MENU`,`REVOKE_MENU`,`GRANT_FUNCTION`,`REVOKE_FUNCTION`,`DELEGATE`,`UNDELEGATE`,`MENU_UPDATE` |

## 4. 초기 권한 (D-035, SUPER_ADMIN 제외)

| 메뉴 | USER | ADMIN | MID_ADMIN |
|---|---|---|---|
| DASHBOARD | 접근·view | 접근·view | 접근·view |
| STATIONS | 접근·view·create | 접근·view·create | 접근·view·create |
| MY_REQUESTS | 접근·view | 접근·view | 접근·view |
| ADMIN_MEMBERS | - | 접근·view·create | 접근·view·create·update·status |
| ADMIN_PERMISSIONS | - | 접근·view·update | 접근·view·update |
| ADMIN_RESULTS | - | 접근·view | 접근·view·apply·download |
| ADMIN_RAW | - | 접근·view | 접근·view |
| ADMIN_REQUESTS | - | 접근·view·update | 접근·view·update |

초기 위임(`delegations`)은 없습니다. 최고관리자가 위임하기 전까지 중간·일반 관리자는 권한 화면을 **조회만** 할 수 있습니다.

## 5. 메뉴 응답 (`MeResponse.menus`)

```
MenuItem { code, name, path, area, sort_order, functions: string[] }
```
- 로그인 사용자가 접근 가능하고 활성인 메뉴만, `sort_order` 순. `functions`는 그 메뉴에서 허용된 실행권.

## 6. 서버 검사 (FastAPI 의존성)

- `require_menu(menu_code)`: 인증 → 메뉴 활성 → (SUPER가 아니면) role_menu_access 존재. 실패 403 `MENU_FORBIDDEN`.
- `require_permission(menu_code, function_code)`: `require_menu` + (SUPER가 아니면) role_function_grants 존재. 실패 403 `FUNCTION_FORBIDDEN`. 상태 변경 메서드면 CSRF 검사도 포함.
- 예: `Depends(require_permission("ADMIN_RAW", "view"))`.
- 검사 순서: 인증(401) → CSRF(403 CSRF_INVALID, 변경 요청만) → 메뉴(403) → 기능(403) → 입력 검증(400) → 범위(403 SCOPE_FORBIDDEN) → 업무 처리.
  - 단, FastAPI가 본문 검증을 의존성보다 먼저 할 수 있으므로 **권한 실패가 400보다 먼저 나와야 하는 테스트**는 본문이 올바른 요청으로 작성합니다.

## 7. 권한 변경 규칙

**누가 무엇을 바꿀 수 있나**

| 행위자 | 변경 가능한 대상 역할 | 조건 |
|---|---|---|
| SUPER_ADMIN | MID_ADMIN, ADMIN, USER | 제한 없음 |
| MID_ADMIN | ADMIN, USER | `ADMIN_PERMISSIONS.update` + 자신에게 유효한 위임 `(self, 대상 역할, 메뉴, 기능)` 존재. 메뉴 접근권 변경은 function NULL 위임 필요 |
| ADMIN | USER | 위와 같음 |
| USER | 없음 | |

- 자기 역할·동급·상위 역할 대상 → 403 `SCOPE_FORBIDDEN`. 위임 범위 밖 → 403 `SCOPE_FORBIDDEN`. 변경은 저장하지 않습니다.
- 메뉴 설정(이름 1~50자·순서 0~9999·활성)은 **SUPER_ADMIN만**. `ADMIN_PERMISSIONS` 비활성화 시도 → 400 `VALIDATION_ERROR`(field is_active).
- 메뉴에 없는 기능(menu_functions 밖) 부여 → 400.

**위임**

| 행위자 | 위임받는 사람 | 위임 가능한 범위 |
|---|---|---|
| SUPER_ADMIN | MID_ADMIN 또는 ADMIN 역할의 활성 사용자 | 받는 사람의 하위 역할(MID→ADMIN·USER, ADMIN→USER) × 모든 메뉴 × 기능/NULL |
| MID_ADMIN | ADMIN 역할의 활성 사용자 | target_role=USER 이고, 자신이 같은 (USER, 메뉴, 기능) 위임을 유효하게 가진 경우만 |
| ADMIN, USER | 불가 | |

- 위임 해제는 위임을 만든 사람 또는 SUPER_ADMIN. 해제 시 `is_active=false`, revoked_by/at 기록(행 삭제 안 함).
- 위임받은 사람의 역할이 바뀌거나 비활성화되면 그 사람의 위임은 판정 시 무효로 봅니다(판정 쿼리에서 grantee의 현재 역할·상태 확인).

모든 변경은 같은 트랜잭션에서 `permission_change_logs`에 기록합니다.

## 8. API

| 메서드·경로 | 권한 | 요청 → 응답 |
|---|---|---|
| `GET /api/admin/permissions/matrix?role_code=` | ADMIN_PERMISSIONS view | → `{role_code, menus:[{code,name,area,is_active,available_functions[], menu_access:bool, functions:{view:bool,…}, editable_menu_access:bool, editable_functions:{…}}]}` (editable_*: 현재 사용자가 바꿀 수 있는지) |
| `PUT /api/admin/permissions/menu-access` | ADMIN_PERMISSIONS update | `{role_code, menu_code, granted:bool}` → 200 갱신된 matrix 행 |
| `PUT /api/admin/permissions/function` | ADMIN_PERMISSIONS update | `{role_code, menu_code, function_code, granted:bool}` → 200 |
| `GET /api/admin/menus` | ADMIN_PERMISSIONS view | → 전체 메뉴 목록(비활성 포함) |
| `PATCH /api/admin/menus/{code}` | SUPER_ADMIN만 (+ADMIN_PERMISSIONS update) | `{name?, sort_order?, is_active?}` → 200 메뉴 |
| `GET /api/admin/delegations?grantee_user_id=&active=` | ADMIN_PERMISSIONS view | → 목록 `{id, grantee:{id,login_id,display_name,role_code}, target_role_code, menu_code, function_code|null, is_active, granted_by_login_id, granted_at, revoked_at}` |
| `POST /api/admin/delegations` | ADMIN_PERMISSIONS update | `{grantee_user_id, target_role_code, menu_code, function_code|null}` → 201 / 409 CONFLICT(이미 유효) |
| `DELETE /api/admin/delegations/{id}` | ADMIN_PERMISSIONS update | → 204 |
| `GET /api/admin/permissions/logs?role_code=&menu_code=&page=&size=` | ADMIN_PERMISSIONS view | → 페이지 `{id, actor_login_id, action, target_role_code, target_user_login_id, menu_code, function_code, before_value, after_value, created_at}` (최신순) |

## 9. 계약 보완 (2026-12-04, 앞 절보다 우선)

- `GET /api/admin/menus` 응답: **배열** `MenuAdmin[]` = `{code, name, path, area, sort_order, is_active, available_functions: string[], updated_at}` (sort_order 순). `PATCH /api/admin/menus/{code}` 응답: 갱신된 `MenuAdmin` 하나.
- `GET /api/admin/delegations` 응답: **배열**(페이지 아님, granted_at 최신순). `active` 쿼리는 `true|false`, 생략 시 전체. `POST` 201 응답은 같은 항목 객체 하나.
- **신규** `GET /api/admin/delegations/candidates` (권한 ADMIN_PERMISSIONS view): 현재 사용자가 위임할 수 있는 활성 사용자 배열 `{id, login_id, display_name, role_code}`. SUPER_ADMIN → MID_ADMIN·ADMIN 역할 활성 사용자, MID_ADMIN → ADMIN 역할 활성 사용자, 그 외 → 빈 배열. login_id 순.
- `PUT /api/admin/permissions/menu-access`, `PUT /api/admin/permissions/function` 응답: 해당 역할의 matrix에서 바뀐 메뉴 행 하나(8절 matrix `menus[]` 원소 형식).

## 10. 계약 보완 (2026-12-04, 앞 절보다 우선) — 위임 유효성

- **재위임 연쇄(D-058)**: MID_ADMIN이 만든 위임은 판정 시점에 **위임한 사람(granted_by)이 같은 (USER, 메뉴, 기능) 위임을 유효하게 가지고 있고, 활성·MID_ADMIN 역할일 때만** 유효합니다. SUPER가 MID의 위임을 해제하거나 MID가 비활성·역할 변경되면 그 MID가 내준 하위 위임도 즉시 무효로 판정합니다(행은 그대로, 판정에서 제외). SUPER가 만든 위임은 이 조건 없음.
- **역할 변경 시 위임 해제(D-057)**: `PUT /api/admin/members/{id}/role`로 역할이 바뀌면 그 사용자가 **받은** 유효 위임을 모두 같은 트랜잭션에서 해제(is_active=false, revoked_by=행위자, revoked_at)하고 `permission_change_logs`에 `UNDELEGATE`로 기록합니다. 역할을 되돌려도 위임은 복원되지 않습니다. (구현은 4단계 회원 관리에서)
- 판정의 "grantee 현재 역할·활성 확인"(7절)은 그대로 유지합니다.
- 메뉴 설정 PATCH의 비SUPER 거부 코드는 `403 FORBIDDEN`으로 확정. 메뉴 이름은 앞뒤 공백을 자르지 않고 그대로 저장(00_common 6절의 허용 정규화 대상 아님), 공백만이면 400.
