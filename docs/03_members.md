# 03 · 관리자 회원 관리

- 작성 2026-12-04 · head_agent. 뒤 절이 앞 절보다 우선. 근거: D-033, D-036, 요구사항 5·7.1·8절. 테이블 `users`는 01_auth 1절.

## 1. 범위 규칙

- 조회(목록·상세): `ADMIN_MEMBERS.view` 이면 **전체 회원**(D-036).
- 수정·상태 변경·역할 변경: 해당 실행권 + **대상의 현재 역할이 행위자보다 하위**(rank_no가 큼). 아니면 403 `SCOPE_FORBIDDEN`. SUPER_ADMIN은 다른 SUPER_ADMIN도 상태·역할 변경 가능(자기 자신 포함, 아래 마지막 최고관리자 규칙 적용).
- 역할 변경의 새 역할도 행위자보다 하위여야 합니다(SUPER_ADMIN은 모든 역할 지정 가능).
- **마지막 활성 최고관리자** 비활성화·역할 변경 → 409 `LAST_SUPER_ADMIN`. 같은 트랜잭션에서 `SELECT … FROM users WHERE role_code='SUPER_ADMIN' AND status='ACTIVE' FOR UPDATE`로 직렬화 후 인원 확인. 삭제 API는 두지 않습니다.
- 존재하지 않는 회원 → 404 `NOT_FOUND`.

## 2. DB · `member_change_logs`

| 컬럼 | 타입 | 비고 |
|---|---|---|
| id | BIGINT PK | |
| target_user_id | BIGINT FK→users | |
| actor_user_id | BIGINT FK→users | |
| action | VARCHAR(20) | `CREATE`, `UPDATE`, `STATUS`, `ROLE` |
| before_value | VARCHAR(500) NULL | 변경 필드 요약(JSON 문자열). 비밀번호·해시 제외 |
| after_value | VARCHAR(500) NULL | |
| created_at | DATETIME | |

## 3. API

| 메서드·경로 | 권한 | 요청 → 응답 | 오류 |
|---|---|---|---|
| `GET /api/admin/members?q=&role_code=&status=&page=&size=&sort=` | view | → 페이지 `MemberSummary {id, login_id, display_name, email, role_code, role_name, status, signup_source, created_at}`. `q`는 login_id·display_name 부분 일치(OR). sort 허용: `created_at`(기본 desc), `login_id`, `display_name` | 400 |
| `GET /api/admin/members/{id}` | view | → `MemberDetail` = UserProfile + `phone`, `created_by_login_id|null`, `can_update`, `can_change_status`, `can_change_role`, `assignable_roles: string[]` | 404 |
| `POST /api/admin/members` | create | `{login_id, display_name, email, phone?, password, password_confirm}` → 201 MemberDetail. role=USER, signup_source=ADMIN, created_by=행위자 | 400, 409 DUPLICATE_* |
| `PATCH /api/admin/members/{id}` | update + 범위 | `{display_name, email, phone}` → 200 MemberDetail | 400, 403, 404, 409 DUPLICATE_EMAIL |
| `PUT /api/admin/members/{id}/status` | status + 범위 | `{status: "ACTIVE"|"INACTIVE"}` → 200. INACTIVE면 대상 세션 전체 폐기 | 403, 404, 409 LAST_SUPER_ADMIN |
| `PUT /api/admin/members/{id}/role` | update + 범위 | `{role_code}` → 200 | 400, 403, 404, 409 LAST_SUPER_ADMIN |
| `GET /api/admin/members/{id}/logs?page=&size=` | view | → 페이지 `{action, actor_login_id, before_value, after_value, created_at}` 최신순 | 404 |

- 입력 검증은 01_auth 7절과 동일. 실패 시 프런트는 일반 입력값을 유지하고 비밀번호·확인란만 비웁니다.
- 모든 변경은 같은 트랜잭션에서 `member_change_logs` 기록. 역할 변경은 `permission_change_logs`에도 action `ROLE_CHANGE`가 아닌 **member_change_logs만** 기록합니다.

## 4. 계약 보완 (2026-12-04, 앞 절보다 우선)

- `PUT /api/admin/members/{id}/status`, `PUT /api/admin/members/{id}/role` 의 200 응답 본문은 **갱신된 `MemberDetail`**.

## 5. 계약 보완 (2026-12-04, 앞 절보다 우선)

- 회원 수정·상태·역할 변경의 범위 조건은 **실행권 + 대상(및 새 역할)이 행위자보다 하위**입니다. 위임(delegations)은 권한 변경 화면(02)에만 쓰이며 회원 관리에는 적용하지 않습니다(D-036 문구 정정).
- 기록: 역할 변경 자체는 `member_change_logs`(ROLE)에만, D-057로 해제된 위임은 `permission_change_logs`(UNDELEGATE)에 남습니다.
- D-057 해제 대상은 `is_active=true`인 받은 위임 전부(판정상 이미 무효인 행 포함).
- 같은 상태·역할을 다시 지정하면 변경·기록 없이 200(현재 MemberDetail).
- `can_change_status`·`can_change_role`은 권한·범위 기준이며, 마지막 활성 최고관리자 여부는 반영하지 않습니다(요청 시 409 LAST_SUPER_ADMIN으로 거부).
- 상태·역할 변경은 활성 SUPER 행 집합을 대상 행보다 먼저 잠급니다(교착 방지).
