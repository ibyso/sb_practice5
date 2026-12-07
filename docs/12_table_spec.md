# 12 · 테이블 정의서

- 작성 2026-12-04 · 제출 문서(D-017). 기준: Alembic 마이그레이션 `backend/alembic/versions/0001`~`0006`, 모델 `backend/app/models/`. 0001~0005는 테스트 DB(MariaDB 11.8.2, Alembic head `0005_raw_coord_scale`)의 `information_schema`를 읽어 컬럼 자료형·NULL 여부·인덱스·외래 키를 대조했습니다.
- 2026-12-07 갱신: 세션 만료 8시간·refresh 24시간(D-067).
- DBMS: 로컬 MariaDB 11.8. 모든 테이블 `InnoDB`, `utf8mb4` / `utf8mb4_unicode_ci`.
- 일시 컬럼은 모두 `DATETIME`(초 단위, 소수 없음)이고 **KST** 값입니다(연결마다 `SET time_zone = '+09:00'`).
- 표기: **필수** `Y` = NOT NULL, `N` = NULL 허용. **키** `PK` 기본 키, `FK→테이블.컬럼` 외래 키, `UQ` 고유 제약, `IX` 일반 인덱스.
- 2026-12-06 갱신(8.8): SYNCBOX 결과 의존 기능(D-064로 대기 해제)의 테이블 6개(리비전 `0006_results`, 7절)를 추가했습니다. 계약은 `docs/06_results.md` 1절(D-065)이고, 컬럼은 `backend/alembic/versions/0006_results.py`와 모델 `backend/app/models/results.py`로 대조했습니다. 0006 테이블의 `information_schema` 대조는 하지 않았습니다(미확인).

## 1. 테이블 목록 (22개)

| # | 테이블 | 용도 | 리비전 |
|---|---|---|---|
| 1 | `roles` | 역할 4개(코드·이름·등급) | 0001 |
| 2 | `users` | 웹앱 회원 | 0001 |
| 3 | `auth_sessions` | 로그인 1회 = 1행. refresh 회전이 이어지는 세션 묶음과 CSRF 토큰 | 0001 |
| 4 | `auth_tokens` | ACCESS·REFRESH 토큰 해시 | 0001 |
| 5 | `menus` | 메뉴 정의(이름·경로·영역·순서·활성) | 0002 |
| 6 | `menu_functions` | 메뉴별 사용 가능한 기능 | 0002 |
| 7 | `role_menu_access` | 역할별 메뉴 접근권(행 존재 = 허용) | 0002 |
| 8 | `role_function_grants` | 역할별 기능 실행권(행 존재 = 허용) | 0002 |
| 9 | `delegations` | 관리자 개인 단위 위임 범위 | 0002 |
| 10 | `permission_change_logs` | 권한·위임·메뉴 설정 변경 기록 | 0002 |
| 11 | `member_change_logs` | 회원 등록·수정·상태·역할 변경 기록 | 0003 |
| 12 | `raw_import_files` | 원본 CSV 적재 파일 기록 | 0004 |
| 13 | `raw_stations` | 원본 대여소 기준 목록(`master.csv`) | 0004, 0005 |
| 14 | `raw_bike_checkouts` | 원본 대여 이벤트(`events_checkout.csv`) | 0004 |
| 15 | `raw_bike_returns` | 원본 반납 이벤트(`events_return.csv`) | 0004 |
| 16 | `result_uploads` | 결과 업로드 이력(미리보기·반영·정리 전 과정) | 0006 |
| 17 | `result_upload_errors` | 업로드 검증 오류(오류 행 CSV 원본) | 0006 |
| 18 | `result_active` | 기준 기간별 활성 결과(현재 파일 정보) | 0006 |
| 19 | `station_hourly` | 활성 결과의 집계 행 | 0006 |
| 20 | `inspection_requests` | 점검 요청 | 0006 |
| 21 | `inspection_request_logs` | 점검 요청 처리 이력 | 0006 |
| 22 | `alembic_version` | Alembic 적용 리비전(도구 관리) | 자동 |

## 2. 관계 개요

```mermaid
erDiagram
    roles ||--o{ users : "role_code"
    users ||--o{ users : "created_by"
    users ||--o{ auth_sessions : "user_id"
    auth_sessions ||--o{ auth_tokens : "session_id"
    menus ||--o{ menu_functions : "menu_code"
    roles ||--o{ role_menu_access : "role_code"
    menus ||--o{ role_menu_access : "menu_code"
    roles ||--o{ role_function_grants : "role_code"
    menu_functions ||--o{ role_function_grants : "(menu_code, function_code)"
    users ||--o{ delegations : "grantee_user_id / granted_by / revoked_by"
    roles ||--o{ delegations : "target_role_code"
    menus ||--o{ delegations : "menu_code"
    users ||--o{ permission_change_logs : "actor_user_id"
    users ||--o{ member_change_logs : "target_user_id / actor_user_id"
    raw_import_files ||--o{ raw_stations : "import_file_id"
    raw_import_files ||--o{ raw_bike_checkouts : "import_file_id"
    raw_import_files ||--o{ raw_bike_returns : "import_file_id"
    users ||--o{ result_uploads : "uploaded_by / applied_by"
    result_uploads ||--o{ result_upload_errors : "upload_id"
    result_uploads ||--o{ result_active : "upload_id / rows_upload_id"
    users ||--o{ result_active : "applied_by"
    result_active ||--o{ station_hourly : "active_id"
    result_uploads ||--o{ station_hourly : "source_upload_id"
    users ||--o{ inspection_requests : "requested_by / handled_by"
    inspection_requests ||--o{ inspection_request_logs : "request_id"
    users ||--o{ inspection_request_logs : "actor_user_id"
```

- `raw_bike_checkouts.station_id`·`raw_bike_returns.station_id`와 `raw_stations.station_id`는 **업무 키 관계이며 FK가 없습니다**(원본에 연결되지 않는 행도 그대로 보존해야 하고, `raw_stations`는 파일마다 `station_id`가 반복되므로 단일 참조 대상이 없음).
- `station_hourly.station_id`·`inspection_requests.station_id`도 `raw_stations.station_id`와 **업무 키 관계이며 FK가 없습니다**. 결과의 대여소 존재 여부는 업로드 검증(D-026)에서 확인합니다.

## 3. 인증 (0001)

### 3.1 `roles` — 역할

| 컬럼 | 자료형 | 필수 | 키 | 설명 |
|---|---|---|---|---|
| code | VARCHAR(20) | Y | PK | `SUPER_ADMIN`, `MID_ADMIN`, `ADMIN`, `USER` |
| name | VARCHAR(30) | Y | | 최고관리자, 중간관리자, 일반 관리자, 사용자 |
| rank_no | SMALLINT | Y | UQ `uq_roles_rank_no` | 1(최고)~4(사용자). 숫자가 작을수록 상위(D-056) |

- 초기 데이터: 마이그레이션 0001에서 4행 입력.

### 3.2 `users` — 회원

| 컬럼 | 자료형 | 필수 | 키 | 설명 |
|---|---|---|---|---|
| id | BIGINT AUTO_INCREMENT | Y | PK | API에는 문자열 |
| login_id | VARCHAR(20) | Y | UQ `uq_users_login_id` | 로그인 아이디, 소문자 저장 |
| display_name | VARCHAR(50) | Y | | 표시 이름 |
| email | VARCHAR(254) | Y | UQ `uq_users_email` | 소문자 저장 |
| phone | VARCHAR(11) | N | | 숫자만 10~11자리 |
| password_hash | VARCHAR(255) | Y | | Argon2id 해시(`pwdlib[argon2]`). 원문 미저장 |
| role_code | VARCHAR(20) | Y | FK→roles.code (`fk_users_role`) | 가입·관리자 등록 시 `USER` |
| status | VARCHAR(10) | Y | | `ACTIVE` / `INACTIVE` |
| signup_source | VARCHAR(10) | Y | | `SELF`(직접 가입) / `ADMIN`(관리자 등록) / `SEED`(시드) |
| created_by | BIGINT | N | FK→users.id (`fk_users_created_by`) | 관리자 등록 시 작업자 |
| created_at | DATETIME | Y | | 가입일 |
| updated_at | DATETIME | Y | | 최종 수정 시각 |

- 아이디·이메일 중복은 UNIQUE 제약으로도 보장하고, 위반은 409로 변환합니다.

### 3.3 `auth_sessions` — 로그인 세션

| 컬럼 | 자료형 | 필수 | 키 | 설명 |
|---|---|---|---|---|
| id | BIGINT AUTO_INCREMENT | Y | PK | |
| user_id | BIGINT | Y | FK→users.id (`fk_auth_sessions_user`), IX `ix_auth_sessions_user_id` | |
| csrf_token | VARCHAR(64) | Y | | `secrets.token_urlsafe(32)`. 로그인마다 새로 생성, refresh로는 바뀌지 않음 |
| created_at | DATETIME | Y | | 로그인 시각 |
| last_refreshed_at | DATETIME | Y | | 마지막 refresh 시각 |
| revoked_at | DATETIME | N | | 폐기 시각 |
| revoke_reason | VARCHAR(20) | N | | `LOGOUT` / `DEACTIVATED` / `REUSE_DETECTED` / `PASSWORD_CHANGED` |

### 3.4 `auth_tokens` — 토큰

| 컬럼 | 자료형 | 필수 | 키 | 설명 |
|---|---|---|---|---|
| id | BIGINT AUTO_INCREMENT | Y | PK | |
| session_id | BIGINT | Y | FK→auth_sessions.id (`fk_auth_tokens_session`), IX `ix_auth_tokens_session_id` | |
| token_type | VARCHAR(10) | Y | | `ACCESS` / `REFRESH` |
| token_hash | CHAR(64) | Y | UQ `uq_auth_tokens_token_hash` | 원본 토큰의 SHA-256 hex. **원본은 저장하지 않음** |
| issued_at | DATETIME | Y | | 발급 시각 |
| expires_at | DATETIME | Y | | ACCESS = 발급 + 8시간(480분), REFRESH = 발급 + 24시간(1440분)(설정값, D-039·D-067) |
| used_at | DATETIME | N | | REFRESH가 회전에 사용된 시각(재사용 감지에 사용) |
| revoked_at | DATETIME | N | | 폐기 시각 |

## 4. 권한·메뉴·위임 (0002)

### 4.1 `menus` — 메뉴

| 컬럼 | 자료형 | 필수 | 키 | 설명 |
|---|---|---|---|---|
| code | VARCHAR(30) | Y | PK | 메뉴 코드 |
| name | VARCHAR(50) | Y | | 표시 이름(SUPER_ADMIN이 변경) |
| path | VARCHAR(100) | Y | | 프런트 경로 |
| area | VARCHAR(10) | Y | | `USER` / `ADMIN` |
| sort_order | INT | Y | | 표시 순서(0~9999) |
| is_active | TINYINT(1) (BOOLEAN) | Y | | 활성 여부. 비활성이면 SUPER_ADMIN에게도 차단 |
| updated_by | BIGINT | N | | 마지막 변경자 users.id (FK 없음) |
| updated_at | DATETIME | Y | | 마지막 변경 시각 |

- 초기 데이터 8행: `DASHBOARD`(10), `STATIONS`(20), `MY_REQUESTS`(30), `ADMIN_MEMBERS`(110), `ADMIN_PERMISSIONS`(120), `ADMIN_RESULTS`(130), `ADMIN_RAW`(140), `ADMIN_REQUESTS`(150).

### 4.2 `menu_functions` — 메뉴별 사용 가능 기능

| 컬럼 | 자료형 | 필수 | 키 | 설명 |
|---|---|---|---|---|
| menu_code | VARCHAR(30) | Y | PK, FK→menus.code (`fk_menu_functions_menu`) | |
| function_code | VARCHAR(20) | Y | PK | `view`, `create`, `update`, `status`, `download`, `apply` |

- PK(menu_code, function_code). 초기 데이터: DASHBOARD{view}, STATIONS{view, create}, MY_REQUESTS{view}, ADMIN_MEMBERS{view, create, update, status}, ADMIN_PERMISSIONS{view, update}, ADMIN_RESULTS{view, apply, download}, ADMIN_RAW{view}, ADMIN_REQUESTS{view, update}.

### 4.3 `role_menu_access` — 메뉴 접근권

| 컬럼 | 자료형 | 필수 | 키 | 설명 |
|---|---|---|---|---|
| role_code | VARCHAR(20) | Y | PK, FK→roles.code (`fk_role_menu_access_role`) | |
| menu_code | VARCHAR(30) | Y | PK, FK→menus.code (`fk_role_menu_access_menu`) | |
| granted_by | BIGINT | N | | 부여자 users.id (FK 없음, 초기 데이터는 NULL) |
| granted_at | DATETIME | Y | | 부여 시각 |

- PK(role_code, menu_code). 행이 있으면 허용, 회수하면 행 삭제. 초기 데이터는 D-035(10_requirements 6.1절).

### 4.4 `role_function_grants` — 기능 실행권

| 컬럼 | 자료형 | 필수 | 키 | 설명 |
|---|---|---|---|---|
| role_code | VARCHAR(20) | Y | PK, FK→roles.code (`fk_role_function_grants_role`) | |
| menu_code | VARCHAR(30) | Y | PK | |
| function_code | VARCHAR(20) | Y | PK | |
| granted_by | BIGINT | N | | 부여자 users.id (FK 없음) |
| granted_at | DATETIME | Y | | 부여 시각 |

- PK(role_code, menu_code, function_code). 복합 FK (menu_code, function_code)→menu_functions(menu_code, function_code) (`fk_role_function_grants_menu_function`)로 메뉴에 없는 기능 부여를 막습니다. 행이 있으면 허용.

### 4.5 `delegations` — 위임 범위

| 컬럼 | 자료형 | 필수 | 키 | 설명 |
|---|---|---|---|---|
| id | BIGINT AUTO_INCREMENT | Y | PK | |
| grantee_user_id | BIGINT | Y | FK→users.id (`fk_delegations_grantee`), IX `ix_delegations_grantee_user_id` | 위임받는 관리자 |
| target_role_code | VARCHAR(20) | Y | FK→roles.code (`fk_delegations_target_role`) | 관리할 수 있는 하위 역할 |
| menu_code | VARCHAR(30) | Y | FK→menus.code (`fk_delegations_menu`) | 대상 메뉴 |
| function_code | VARCHAR(20) | N | | 대상 기능. **NULL = 메뉴 접근권 관리 위임** |
| is_active | TINYINT(1) (BOOLEAN) | Y | | 유효 여부. 해제 시 false(행 삭제 안 함) |
| granted_by | BIGINT | Y | FK→users.id (`fk_delegations_granted_by`) | 위임한 사람 |
| granted_at | DATETIME | Y | | 위임 시각 |
| revoked_by | BIGINT | N | FK→users.id (`fk_delegations_revoked_by`) | 해제한 사람 |
| revoked_at | DATETIME | N | | 해제 시각 |

- "유효한 동일 (grantee, target_role, menu, function) 1건"은 **DB 고유 제약이 아니라** 애플리케이션이 받는 사람 행을 `SELECT … FOR UPDATE`로 잠근 뒤 확인합니다(중복 시 409).
- 판정 시점 유효성(받는 사람의 현재 역할·상태, D-058 재위임 연쇄)은 쿼리에서 계산하며 컬럼에 저장하지 않습니다.
- MariaDB가 FK 컬럼에 자동으로 만든 인덱스: `fk_delegations_granted_by`, `fk_delegations_menu`, `fk_delegations_revoked_by`, `fk_delegations_target_role`.

### 4.6 `permission_change_logs` — 권한 변경 기록

| 컬럼 | 자료형 | 필수 | 키 | 설명 |
|---|---|---|---|---|
| id | BIGINT AUTO_INCREMENT | Y | PK | |
| actor_user_id | BIGINT | Y | FK→users.id (`fk_permission_change_logs_actor`) | 변경자 |
| action | VARCHAR(20) | Y | | `GRANT_MENU`, `REVOKE_MENU`, `GRANT_FUNCTION`, `REVOKE_FUNCTION`, `DELEGATE`, `UNDELEGATE`, `MENU_UPDATE` |
| target_role_code | VARCHAR(20) | N | | 대상 역할 |
| target_user_id | BIGINT | N | | 위임 대상 사용자 users.id (FK 없음) |
| menu_code | VARCHAR(30) | N | | 대상 메뉴 |
| function_code | VARCHAR(20) | N | | 대상 기능 |
| before_value | VARCHAR(200) | N | | 변경 전(`true`/`false`, `active`/`inactive`, 메뉴 설정 JSON 요약) |
| after_value | VARCHAR(200) | N | | 변경 후 |
| created_at | DATETIME | Y | IX `ix_permission_change_logs_created_at` | 변경 시각 |

## 5. 회원 기록 (0003)

### 5.1 `member_change_logs` — 회원 변경 기록

| 컬럼 | 자료형 | 필수 | 키 | 설명 |
|---|---|---|---|---|
| id | BIGINT AUTO_INCREMENT | Y | PK | |
| target_user_id | BIGINT | Y | FK→users.id (`fk_member_change_logs_target`), IX `ix_member_change_logs_target_user_id` | 대상 회원 |
| actor_user_id | BIGINT | Y | FK→users.id (`fk_member_change_logs_actor`) | 작업자 |
| action | VARCHAR(20) | Y | | `CREATE`, `UPDATE`, `STATUS`, `ROLE` |
| before_value | VARCHAR(500) | N | | 변경 필드 요약(JSON 문자열). 비밀번호·해시 제외 |
| after_value | VARCHAR(500) | N | | |
| created_at | DATETIME | Y | | 작업 시각 |

## 6. 원본 데이터 (0004, 0005)

적재는 `tools/load_raw.py`가 합니다(한 파일 = 한 트랜잭션, 1,000행 단위 bulk insert). 웹 API는 조회만 합니다.

### 6.1 `raw_import_files` — 적재 파일

| 컬럼 | 자료형 | 필수 | 키 | 설명 |
|---|---|---|---|---|
| id | BIGINT AUTO_INCREMENT | Y | PK | 입력 파일 ID |
| file_kind | VARCHAR(20) | Y | IX `ix_raw_import_files_file_kind` | `STATIONS` / `CHECKOUTS` / `RETURNS` |
| file_name | VARCHAR(200) | Y | | 예 `master.csv` |
| sha256 | CHAR(64) | Y | | 파일 해시(같은 해시면 적재 건너뜀) |
| row_count | INT | Y | | 데이터 행 수 |
| loaded_at | DATETIME | Y | | 적재 시각(KST) |

### 6.2 `raw_stations` — 대여소 기준 목록

| 컬럼 | 자료형 | 필수 | 키 | 설명 |
|---|---|---|---|---|
| id | BIGINT AUTO_INCREMENT | Y | PK | |
| import_file_id | BIGINT | Y | FK→raw_import_files.id (`fk_raw_stations_import_file`), UQ(import_file_id, station_id) 앞 컬럼 | 적재 파일 |
| source_row_no | INT | Y | | CSV 행 번호(헤더 = 1, 첫 데이터 = 2) |
| loaded_at | DATETIME | Y | IX `ix_raw_stations_loaded_at` | 적재일(날짜 필터 기준) |
| station_id | VARCHAR(20) | Y | UQ `uq_raw_stations_file_station`(import_file_id, station_id), IX `ix_raw_stations_station_id` | 문자열, 앞자리 0 보존 |
| station_name | VARCHAR(100) | Y | | 대여소 이름 |
| region_id | VARCHAR(50) | Y | IX `ix_raw_stations_region_id` | 권역 ID |
| region_name | VARCHAR(50) | Y | | 권역 이름 |
| capacity | INT | Y | | 거치 용량(양의 정수) |
| latitude | **DECIMAL(17,15)** | N | | 위도. 원본 소수 최대 15자리 그대로(D-060, 리비전 0005) |
| longitude | **DECIMAL(18,15)** | N | | 경도. 원본 소수 최대 15자리 그대로(D-060, 리비전 0005) |

- 리비전 0004에서 `DECIMAL(10,8)`/`DECIMAL(11,8)`로 만들었고, `master.csv`의 좌표가 소수 최대 15자리여서 0005에서 확장했습니다(반올림 없이 원본 그대로 2,789행 적재).
- 좌표는 둘 다 있거나 둘 다 비어야 합니다(한쪽만 있으면 적재 거부). 범위 위도 −90~90, 경도 −180~180.

### 6.3 `raw_bike_checkouts` · `raw_bike_returns` — 대여·반납 이벤트 (같은 구조)

| 컬럼 | 자료형 | 필수 | 키 | 설명 |
|---|---|---|---|---|
| id | BIGINT AUTO_INCREMENT | Y | PK | |
| import_file_id | BIGINT | Y | FK→raw_import_files.id (`fk_<테이블>_import_file`) | 적재 파일 |
| source_row_no | INT | Y | | CSV 행 번호 |
| loaded_at | DATETIME | Y | | 적재 시각 |
| event_id | VARCHAR(40) | Y | IX `ix_<테이블>_event_id` (**UNIQUE 아님**) | 이벤트 ID. 정정 파일 대비 중복 허용(D-027) |
| station_id | VARCHAR(20) | Y | IX `ix_<테이블>_station_id` | `raw_stations.station_id`와 업무 키 관계(FK 없음) |
| event_at | DATETIME | Y | IX `ix_<테이블>_event_at` | 발생 일시 |
| event_type | VARCHAR(10) | Y | | 원본 값 그대로(`CHECKOUT`/`RETURN` 이외도 보존) |
| updated_at | DATETIME | Y | IX `ix_<테이블>_updated_at` | 원본 수정 시각 |

- `<테이블>`은 `raw_bike_checkouts` 또는 `raw_bike_returns`. `events_update.csv`(정정 파일)는 적재하지 않습니다(D-027).

## 7. 전처리 결과·점검 요청 (0006)

결과는 웹 업로드(`/api/admin/results`)로만 들어옵니다. 결과 종류·출력 Pin은 `station_hourly` 하나입니다(D-024). 계약은 `docs/06_results.md` 1절입니다.

### 7.1 `result_uploads` — 결과 업로드 이력

| 컬럼 | 자료형 | 필수 | 키 | 설명 |
|---|---|---|---|---|
| id | BIGINT AUTO_INCREMENT | Y | PK | 업로드 ID(API에는 문자열) |
| result_kind | VARCHAR(30) | Y | IX `ix_result_uploads_period` 1번째 | `station_hourly` |
| output_pin | VARCHAR(50) | Y | IX `ix_result_uploads_period` 2번째 | `station_hourly` |
| original_file_name | VARCHAR(255) | Y | | 업로드한 파일명(경로 제거) |
| stored_path | VARCHAR(500) | N | | `UPLOAD_DIR` 기준 상대 경로 `results/<id>.xlsx`. 저장 전·미보관이면 NULL |
| file_size | INT | Y | | 바이트 |
| file_sha256 | CHAR(64) | Y | | 파일 바이트 해시(진단용, 동일 내용 판정에는 쓰지 않음) |
| content_hash | CHAR(64) | N | | 정규화한 행 내용의 SHA-256. 검증 통과 시에만 |
| row_count | INT | Y | | 데이터 행 수(완전히 빈 행 제외) |
| period_start | DATETIME | N | IX `ix_result_uploads_period` 3번째 | 파일에서 확정한 기준 기간 시작. 확정 못 하면 NULL |
| period_end | DATETIME | N | IX `ix_result_uploads_period` 4번째 | 기준 기간 종료 |
| exported_at | DATETIME | N | | SYNCBOX 내보내기 시각. 확인 수단이 없어 항상 NULL(Q-13) |
| status | VARCHAR(20) | Y | IX `ix_result_uploads_status_uploaded_at` 1번째 | `VALID`, `INVALID`, `APPLIED`, `REPLACED`, `STALE`, `EXPIRED`, `FAILED` |
| error_count | INT | Y | | 전체 오류 건수(저장 상한과 무관한 실제 건수) |
| warnings | VARCHAR(1000) | N | | 경고 코드 JSON 배열 문자열(예 `["RAW_STATIONS_EMPTY"]`) |
| reused_rows | TINYINT(1) (BOOLEAN) | N | | 반영 시 동일 내용으로 기존 행 재사용 true, 새로 저장 false, 미반영 NULL |
| status_message | VARCHAR(200) | N | | 실패·정리 사유(내부 기록) |
| uploaded_by | BIGINT | Y | FK→users.id (`fk_result_uploads_uploaded_by`) | 업로드한 사람 |
| uploaded_at | DATETIME | Y | IX `ix_result_uploads_status_uploaded_at` 2번째 | 서버가 파일을 받은 시각 |
| applied_by | BIGINT | N | FK→users.id (`fk_result_uploads_applied_by`) | 반영한 사람 |
| applied_at | DATETIME | N | | 반영 시각 |
| file_deleted_at | DATETIME | N | | 저장 파일 삭제 시각 |

- 상태 전이: (생성) → `VALID`·`INVALID`. `VALID` → `APPLIED`·`STALE`·`EXPIRED`·`FAILED`·`INVALID`(반영 시 재검증 실패). `APPLIED` → `REPLACED`. `APPLIED`·`VALID` 외 상태의 저장 파일은 삭제합니다.
- 업로드·오류 기록 행은 정리 작업에서도 지우지 않습니다(내부 기록). 파일 수준 오류(400)는 행을 남기지 않습니다.

### 7.2 `result_upload_errors` — 업로드 검증 오류

| 컬럼 | 자료형 | 필수 | 키 | 설명 |
|---|---|---|---|---|
| id | BIGINT AUTO_INCREMENT | Y | PK | |
| upload_id | BIGINT | Y | FK→result_uploads.id (`fk_result_upload_errors_upload`), UQ `uq_result_upload_errors_upload_seq`(upload_id, seq) 앞 컬럼 | |
| seq | INT | Y | UQ `uq_result_upload_errors_upload_seq` | 업로드 안 순번(1부터, 행 번호 → 열 순서) |
| row_no | INT | N | | Excel 행 번호(헤더 = 1, 첫 데이터 = 2). 파일 수준 오류는 NULL |
| column_name | VARCHAR(50) | N | | 열 이름. 열과 무관한 오류는 NULL |
| code | VARCHAR(40) | Y | | 오류 코드(예 `NUMERIC_ID`, `DUPLICATE_KEY`, `STATION_NOT_FOUND`) |
| message | VARCHAR(300) | Y | | 사유(한국어). **셀 원문 값은 넣지 않음** |

- 업로드당 10,000건까지 저장합니다. 넘는 건수는 `result_uploads.error_count`에만 반영하고 CSV 마지막 줄에 `TRUNCATED`로 표시합니다(D-025).

### 7.3 `result_active` — 기준 기간별 활성 결과

| 컬럼 | 자료형 | 필수 | 키 | 설명 |
|---|---|---|---|---|
| id | BIGINT AUTO_INCREMENT | Y | PK | |
| result_kind | VARCHAR(30) | Y | UQ `uq_result_active_scope`(result_kind, output_pin, period_start, period_end) | |
| output_pin | VARCHAR(50) | Y | UQ `uq_result_active_scope` | |
| period_start | DATETIME | Y | UQ `uq_result_active_scope` | 기준 기간 시작(기간 드롭다운의 출처, D-021) |
| period_end | DATETIME | Y | UQ `uq_result_active_scope` | 기준 기간 종료 |
| upload_id | BIGINT | Y | FK→result_uploads.id (`fk_result_active_upload`) | 현재 파일(화면의 파일명·업로드 시각 출처) |
| content_hash | CHAR(64) | Y | | 현재 집계 행의 내용 해시 |
| row_count | INT | Y | | 현재 집계 행 수 |
| rows_upload_id | BIGINT | Y | FK→result_uploads.id (`fk_result_active_rows_upload`) | 현재 `station_hourly` 행을 실제로 저장한 업로드(동일 내용 재반영이면 이전 ID 유지) |
| applied_by | BIGINT | Y | FK→users.id (`fk_result_active_applied_by`) | 마지막 전환 작업자 |
| applied_at | DATETIME | Y | | 마지막 전환 시각 |
| version | INT | Y | | 전환마다 +1(진단용) |

- 같은 (결과 종류, Pin, 기준 기간)에는 활성 결과가 **항상 0개 또는 1개**(고유 제약)이고, 서로 다른 기간은 각각 하나씩 공존합니다. 반영은 이 행을 `SELECT … FOR UPDATE`로 잠가 직렬화합니다. 활성 결과 삭제 기능은 없습니다(Q-14).

### 7.4 `station_hourly` — 활성 결과의 집계 행

| 컬럼 | 자료형 | 필수 | 키 | 설명 |
|---|---|---|---|---|
| id | BIGINT AUTO_INCREMENT | Y | PK | |
| active_id | BIGINT | Y | FK→result_active.id (`fk_station_hourly_active`), IX `ix_station_hourly_active_id` | 소속 활성 결과 |
| source_upload_id | BIGINT | Y | FK→result_uploads.id (`fk_station_hourly_source_upload`) | 행을 저장한 업로드 |
| source_row_no | INT | Y | | 원본 Excel 행 번호 |
| period_start | DATETIME | Y | UQ `uq_station_hourly_key` 1번째, IX `ix_station_hourly_period_hour`(period_start, hour_start) | 기준 기간 시작 |
| period_end | DATETIME | Y | UQ `uq_station_hourly_key` 2번째 | 기준 기간 종료 |
| hour_start | DATETIME | Y | UQ `uq_station_hourly_key` 4번째 | 시간대 시작(정각) |
| station_id | VARCHAR(20) | Y | UQ `uq_station_hourly_key` 3번째, IX `ix_station_hourly_station_id` | 문자열, 앞자리 0 보존 |
| station_name | VARCHAR(100) | Y | | 대여소 이름 |
| region_id | VARCHAR(50) | Y | IX `ix_station_hourly_region_id` | 권역 ID |
| region_name | VARCHAR(50) | Y | | 권역 이름 |
| capacity | INT | Y | | 거치 용량(≥ 1) |
| checkout_count | INT | Y | | 대여 건수(≥ 0) |
| return_count | INT | Y | | 반납 건수(≥ 0) |
| net_outflow_count | INT | Y | | 순유출 = checkout_count − return_count |

- 고유 `uq_station_hourly_key`(period_start, period_end, station_id, hour_start)는 요구사항 2절의 결과 행 키입니다. 재반영해도 행이 중복될 수 없습니다.
- 활성 결과의 행만 있습니다. 내용이 다른 결과로 교체하면 전환 트랜잭션에서 이전 행을 지우고 새 행을 1,000행 단위로 넣습니다. 개발 DB 반영 실적: 6,998행, 대여소 2,643곳.

### 7.5 `inspection_requests` — 점검 요청

| 컬럼 | 자료형 | 필수 | 키 | 설명 |
|---|---|---|---|---|
| id | BIGINT AUTO_INCREMENT | Y | PK | 요청 ID(API에는 문자열) |
| station_id | VARCHAR(20) | Y | IX `ix_inspection_requests_station_id`, UQ `uq_inspection_requests_open` 2번째 | 결과 행과 업무 키 관계(FK 없음) |
| station_name | VARCHAR(100) | Y | | 요청 당시 활성 결과의 이름(표시용 사본) |
| region_id | VARCHAR(50) | Y | | 요청 당시 사본 |
| region_name | VARCHAR(50) | Y | | 요청 당시 사본 |
| period_start | DATETIME | Y | UQ `uq_inspection_requests_open` 3번째 | 요청 당시 선택 기준 기간 시작 |
| period_end | DATETIME | Y | | period_start + 3시간 |
| net_outflow_count | INT | Y | | 요청 당시 그 기간 전체(07~10시) 순유출 합(사본) |
| reason | VARCHAR(500) | Y | | 요청 사유 |
| status | VARCHAR(20) | Y | IX `ix_inspection_requests_status` | `RECEIVED`(접수), `IN_REVIEW`(검토 중), `DONE`(완료), `ON_HOLD`(보류) |
| open_key | SMALLINT | N | UQ `uq_inspection_requests_open` 4번째 | 미종결(RECEIVED·IN_REVIEW·ON_HOLD)이면 1, DONE이면 NULL |
| version | INT | Y | | 1부터, 상태 변경마다 +1(낙관적 잠금) |
| requested_by | BIGINT | Y | FK→users.id (`fk_inspection_requests_requested_by`), IX `ix_inspection_requests_requested_by`, UQ `uq_inspection_requests_open` 1번째 | 요청자 |
| requested_at | DATETIME | Y | IX `ix_inspection_requests_requested_at` | 요청 시각 |
| handled_by | BIGINT | N | FK→users.id (`fk_inspection_requests_handled_by`) | 마지막 처리자 |
| handled_at | DATETIME | N | | 마지막 처리 시각 |
| handle_reason | VARCHAR(500) | N | | 마지막 처리 사유 |
| relocation_qty | INT | N | | 재배치 참고 수량(0~999, Q-9) |

- 고유 `uq_inspection_requests_open`(requested_by, station_id, period_start, open_key): MariaDB 고유 인덱스는 NULL 중복을 허용하므로 **미종결 요청만** 같은 사용자·대여소·기간에 1건으로 제한됩니다(D-041의 DB 안전망). 앱은 먼저 조회해 409 `DUPLICATE_REQUEST`를 돌려주고, 동시 등록의 제약 위반도 409로 바꿉니다.
- 상태 변경은 이 행을 `SELECT … FOR UPDATE`로 잠그고 `version`을 확인합니다.

### 7.6 `inspection_request_logs` — 점검 요청 처리 이력

| 컬럼 | 자료형 | 필수 | 키 | 설명 |
|---|---|---|---|---|
| id | BIGINT AUTO_INCREMENT | Y | PK | |
| request_id | BIGINT | Y | FK→inspection_requests.id (`fk_inspection_request_logs_request`), IX `ix_inspection_request_logs_request_id` | |
| action | VARCHAR(20) | Y | | `CREATE`, `STATUS` |
| from_status | VARCHAR(20) | N | | CREATE는 NULL |
| to_status | VARCHAR(20) | Y | | |
| reason | VARCHAR(500) | N | | CREATE는 요청 사유, STATUS는 처리 사유 |
| relocation_qty | INT | N | | 그 처리에서 입력한 값 |
| version_after | INT | Y | | 처리 후 version |
| actor_user_id | BIGINT | Y | FK→users.id (`fk_inspection_request_logs_actor`) | 작업자 |
| created_at | DATETIME | Y | | 기록 시각 |

- 요청 등록·상태 변경과 같은 트랜잭션에서 1행을 남기며, 수정·삭제하지 않습니다.

## 8. 도구 테이블

### 8.1 `alembic_version`

| 컬럼 | 자료형 | 필수 | 키 | 설명 |
|---|---|---|---|---|
| version_num | VARCHAR(32) | Y | PK | 현재 적용 리비전(현재 `0006_results`) |

## 9. 마이그레이션 이력

| 리비전 | 내용 |
|---|---|
| `0001_auth` | roles(초기 4행), users, auth_sessions, auth_tokens |
| `0002_permissions` | menus(초기 8행), menu_functions, role_menu_access·role_function_grants(초기 권한 D-035), delegations, permission_change_logs |
| `0003_members` | member_change_logs |
| `0004_raw_data` | raw_import_files, raw_stations, raw_bike_checkouts, raw_bike_returns |
| `0005_raw_coord_scale` | raw_stations.latitude → DECIMAL(17,15), longitude → DECIMAL(18,15) (D-060) |
| `0006_results` | result_uploads, result_upload_errors, result_active, station_hourly, inspection_requests, inspection_request_logs (docs/06_results.md 1절) |

이미 적용한 마이그레이션 파일은 수정하지 않고 새 리비전을 추가합니다.
