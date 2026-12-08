# 06 · 전처리 결과·분석·점검 요청

- 작성 2026-12-04 · general(8.1). 뒤 절이 앞 절보다 우선. 변경은 새 절을 날짜와 함께 추가합니다.
- 근거: D-001, D-003, D-014, D-020~D-026, D-030~D-036, D-040~D-042, D-057·D-058, D-060·D-064, 요구사항 1·2·3·4·5·6·7.3·7.4·7.5·8·9절. 공통 규칙(오류 형식·페이지·일시·ID 문자열·잠금)은 `docs/00_common.md`를 따릅니다.
- **미결 표시**: 본문에서 `(Q-n)`이 붙은 규칙은 11절 미결 항목의 **권장안을 잠정 적용**한 것입니다. 결정이 권장안과 다르면 이 문서에 보완 절을 추가하고 그 절이 우선합니다. 구현자는 권장안대로 구현합니다.
- 구현 분담: 8.2 xlsx 생성 스크립트(10.2절) · 8.3 업로드·반영(1·2·3절) · 8.4 대시보드·비교(5·6.1~6.3절) · 8.5 목록·상세(6.4~6.6절) · 8.6 점검 요청(7절) · 8.7 오류 행 CSV(4절). 프런트는 9절.

## 0. 실제 결과 데이터 (`datas/station_hourly.csv`, 2026-12-04 집계)

| 항목 | 값 |
|---|---|
| 인코딩 | UTF-8, BOM 없음, 모든 값 큰따옴표로 감쌈 |
| 헤더(실제 순서) | `station_id,station_name,region_id,region_name,capacity,hour_start,period_start,period_end,checkout_count,return_count,net_outflow_count` — **요구사항 2절의 순서(`period_start,period_end,region_id,…`)와 다름** (Q-1) |
| 데이터 행 | 6,998 (헤더 포함 6,999줄), 열 개수 이상 0 |
| `period_start` / `period_end` | 1종 `2026-06-01 07:00:00` / 1종 `2026-06-01 10:00:00` (길이 3시간) |
| `hour_start` | 3종: 07시 2,370행 · 08시 2,461행 · 09시 2,167행. 모두 정각, 모두 기간 안 |
| 대여소 | 2,643곳(전부 5자리 숫자 문자열, 전부 앞자리 0). 3개 시간대 모두 있는 곳 1,916 · 2개 523 · 1개 204 → **행이 없는 시간대가 있음**(Q-5) |
| 권역 | 25개. region_id와 region_name이 같은 값(예 `마포구`) |
| 위반 건수 | 결과 키 중복 0, `net = checkout − return` 불일치 0, 음수 건수 0, 필수 공백 0, 앞뒤 공백 0, 같은 대여소의 이름·권역·용량 불일치 0, checkout=return=0인 행 0 |
| 범위 | checkout 0~80, return 0~88, net −77~+34, capacity 2~62. 최대 길이 station_id 5, station_name 41, region 4 |
| raw_stations 대조(D-026) | master.csv 2,789곳, 개발 DB `raw_stations` 2,789곳(리비전 0005) — **없는 station_id 0** |
| 참고 수치 | 합계 대여 25,000 · 반납 23,694 · 순유출 +1,306. 시간대별 07시 8,661/6,799/+1,862, 08시 11,125/11,408/−283, 09시 5,214/5,487/−273 |
| 점검 후보(≥ +10) | 07~10시 전체 300곳(1위 `01167` +52, `01184` +46, `02611` +45, `00787` +42, `03789` +41). 07시만 83곳, 08시만 67곳, 09시만 4곳 |

이 값은 pytest 기대값(10.1절)에 사용합니다.

## 1. DB — 리비전 `0006_results` (down_revision `0005_raw_coord_scale`)

- 테이블 옵션은 기존과 같이 `InnoDB, utf8mb4, utf8mb4_unicode_ci`. 일시는 `DATETIME`(KST, 초 단위). FK 이름 `fk_<테이블>_<대상>`, 인덱스 `ix_<테이블>_<컬럼>`, 고유 `uq_<테이블>_<내용>`.
- 결과 종류·출력 Pin은 고정 선택지 하나: `result_kind = "station_hourly"`, `output_pin = "station_hourly"`(D-024). 다른 값은 400.

### 1.1 `result_uploads` — 업로드 이력(미리보기·반영·정리 전 과정)

| 컬럼 | 타입 | NULL | 비고 |
|---|---|---|---|
| id | BIGINT PK AUTO_INCREMENT | N | **업로드 ID**(순서 있음). 응답은 문자열 |
| result_kind | VARCHAR(30) | N | `station_hourly` |
| output_pin | VARCHAR(50) | N | `station_hourly` |
| original_file_name | VARCHAR(255) | N | 업로드한 파일명(경로 제거한 이름만). 255자 초과면 400 |
| stored_path | VARCHAR(500) | Y | `UPLOAD_DIR` 기준 상대 경로 `results/<id>.xlsx`. 저장 전·파일 미보관이면 NULL |
| file_size | INT | N | 바이트 |
| file_sha256 | CHAR(64) | N | 파일 바이트 해시(진단용, 동일 내용 판정에는 쓰지 않음) |
| content_hash | CHAR(64) | Y | 2.5절 정규화 내용 해시. 검증 통과 시에만 |
| row_count | INT | N | 데이터 행 수(완전히 빈 행 제외). 파일 수준 오류로 못 읽었으면 0 |
| period_start | DATETIME | Y | 파일에서 확정한 기간. 확정 못 하면 NULL |
| period_end | DATETIME | Y | |
| exported_at | DATETIME | Y | SYNCBOX 내보내기 시각. 확인 수단이 없어 항상 NULL(Q-13) |
| status | VARCHAR(20) | N | 1.5절 상태 |
| error_count | INT | N | 전체 오류 건수(저장 상한과 무관한 실제 건수) |
| warnings | VARCHAR(1000) | Y | 경고 코드 JSON 배열 문자열 예 `["RAW_STATIONS_EMPTY"]` |
| reused_rows | BOOLEAN | Y | 반영 시 동일 내용으로 기존 행 재사용이면 true, 새로 저장이면 false, 미반영 NULL |
| status_message | VARCHAR(200) | Y | 실패·정리 사유(내부 기록) |
| uploaded_by | BIGINT FK→users | N | |
| uploaded_at | DATETIME | N | 서버가 파일을 받은 시각 |
| applied_by | BIGINT FK→users | Y | |
| applied_at | DATETIME | Y | |
| file_deleted_at | DATETIME | Y | 저장 파일 삭제 시각 |

- 인덱스: `ix_result_uploads_status_uploaded_at(status, uploaded_at)`(정리용), `ix_result_uploads_period(result_kind, output_pin, period_start, period_end)`.

### 1.2 `result_upload_errors` — 검증 오류(D-025 오류 행 CSV 원본)

| 컬럼 | 타입 | NULL | 비고 |
|---|---|---|---|
| id | BIGINT PK | N | |
| upload_id | BIGINT FK→result_uploads | N | |
| seq | INT | N | 업로드 안 순번(1부터). `UNIQUE(upload_id, seq)` |
| row_no | INT | Y | Excel 행 번호(헤더=1, 첫 데이터=2). 파일 수준 오류는 NULL |
| column_name | VARCHAR(50) | Y | 열 이름(헤더 이름). 행 전체 오류(키 중복 등)는 대표 열, 열 무관 오류는 NULL |
| code | VARCHAR(40) | N | 2.3절 코드 |
| message | VARCHAR(300) | N | 사유(한국어). **셀 원문 값은 넣지 않음** |

- 저장 상한: 업로드당 **10,000건**(seq 순, 행 번호 → 열 순서). 넘는 건수는 `error_count`에만 반영하고 응답 `errors_truncated=true`.

### 1.3 `result_active` — 기간별 활성 결과(현재 파일 정보)

| 컬럼 | 타입 | NULL | 비고 |
|---|---|---|---|
| id | BIGINT PK | N | |
| result_kind | VARCHAR(30) | N | |
| output_pin | VARCHAR(50) | N | |
| period_start | DATETIME | N | |
| period_end | DATETIME | N | `UNIQUE uq_result_active_scope(result_kind, output_pin, period_start, period_end)` |
| upload_id | BIGINT FK→result_uploads | N | 현재 파일(화면에 보이는 파일명·업로드 시각의 출처) |
| content_hash | CHAR(64) | N | 현재 집계 행의 내용 해시 |
| row_count | INT | N | 현재 집계 행 수 |
| rows_upload_id | BIGINT FK→result_uploads | N | 현재 `station_hourly` 행을 실제로 저장한 업로드(동일 내용 재반영이면 이전 ID 유지) |
| applied_by | BIGINT FK→users | N | 마지막 전환 작업자 |
| applied_at | DATETIME | N | 마지막 전환 시각 |
| version | INT | N | 전환마다 +1(진단용. 직렬화는 행 잠금으로 함) |

- **활성 결과 규칙**: 같은 (결과 종류, Pin, 기준 기간)에는 활성 결과가 **항상 0개 또는 1개**(고유 제약). 서로 다른 기간은 각각 하나씩 공존합니다(D-021 기간 드롭다운의 출처). 활성 결과 삭제 API는 두지 않습니다(Q-14).

### 1.4 `station_hourly` — 활성 결과의 집계 행

| 컬럼 | 타입 | NULL | 비고 |
|---|---|---|---|
| id | BIGINT PK | N | |
| active_id | BIGINT FK→result_active | N | INDEX |
| source_upload_id | BIGINT FK→result_uploads | N | 행을 저장한 업로드 |
| source_row_no | INT | N | 원본 Excel 행 번호 |
| period_start | DATETIME | N | |
| period_end | DATETIME | N | |
| hour_start | DATETIME | N | |
| station_id | VARCHAR(20) | N | 문자열, 앞자리 0 보존 |
| station_name | VARCHAR(100) | N | |
| region_id | VARCHAR(50) | N | |
| region_name | VARCHAR(50) | N | |
| capacity | INT | N | ≥ 1 |
| checkout_count | INT | N | ≥ 0 |
| return_count | INT | N | ≥ 0 |
| net_outflow_count | INT | N | = checkout − return |

- 고유: `uq_station_hourly_key(period_start, period_end, station_id, hour_start)`(요구사항 2절 결과 행 키). 재반영해도 행이 중복될 수 없습니다.
- 인덱스: `ix_station_hourly_period_hour(period_start, hour_start)`, `ix_station_hourly_station_id(station_id)`, `ix_station_hourly_region_id(region_id)`.
- 활성 결과의 행만 이 테이블에 있습니다(이전 결과 행은 전환 트랜잭션에서 삭제).

### 1.5 업로드 상태 (`result_uploads.status`)

| 상태 | 의미 | 저장 파일 |
|---|---|---|
| `VALID` | 미리보기 검증 통과, 반영 대기 | 보관 |
| `INVALID` | 미리보기 검증 오류 있음(반영 불가) | 미리보기 직후 삭제 |
| `APPLIED` | 현재 활성 결과의 파일 | 보관 |
| `REPLACED` | 활성이었다가 새 업로드로 교체됨 | 전환 커밋 후 삭제 |
| `STALE` | 반영 시점에 더 최신 업로드가 이미 활성(요구사항 7.3-5) | 삭제 |
| `EXPIRED` | VALID 상태로 24시간 지나 정리됨 | 삭제 |
| `FAILED` | 반영 중 저장 실패(롤백됨) | 삭제 |

전이: (생성) → `VALID`|`INVALID`. `VALID` → `APPLIED`|`STALE`|`EXPIRED`|`FAILED`|`INVALID`(반영 시 재검증 실패). `APPLIED` → `REPLACED`. 그 외 전이 없음.

### 1.6 `inspection_requests` — 점검 요청(D-040)

| 컬럼 | 타입 | NULL | 비고 |
|---|---|---|---|
| id | BIGINT PK | N | |
| station_id | VARCHAR(20) | N | INDEX. 결과 행과 업무 키 관계(FK 없음) |
| station_name | VARCHAR(100) | N | 요청 당시 활성 결과의 이름(표시용 사본) |
| region_id | VARCHAR(50) | N | 요청 당시 사본 |
| region_name | VARCHAR(50) | N | 요청 당시 사본 |
| period_start | DATETIME | N | 요청 당시 선택 기간 시작 |
| period_end | DATETIME | N | period_start + 3시간 |
| net_outflow_count | INT | N | 요청 당시 그 기간 전체(07~10시) 순유출 합(선정 사유 표시용 사본) |
| reason | VARCHAR(500) | N | 요청 사유 |
| status | VARCHAR(20) | N | `RECEIVED`(접수) `IN_REVIEW`(검토 중) `DONE`(완료) `ON_HOLD`(보류) |
| open_key | SMALLINT | Y | 미종결(RECEIVED·IN_REVIEW·ON_HOLD)이면 1, DONE이면 NULL. (2026-12-06 보완) 당초 TINYINT로 적었으나 적용된 0006 마이그레이션이 SMALLINT이므로 코드 기준으로 정정. 값은 1/NULL뿐이라 동작 차이 없음 |
| version | INT | N | 1부터, 상태 변경마다 +1(낙관적 잠금) |
| requested_by | BIGINT FK→users | N | INDEX |
| requested_at | DATETIME | N | INDEX |
| handled_by | BIGINT FK→users | Y | 마지막 처리자 |
| handled_at | DATETIME | Y | 마지막 처리 시각 |
| handle_reason | VARCHAR(500) | Y | 마지막 처리 사유 |
| relocation_qty | INT | Y | 재배치 참고 수량(0~999, Q-9) |

- 고유: `uq_inspection_requests_open(requested_by, station_id, period_start, open_key)` — MariaDB 고유 인덱스는 NULL을 중복 허용하므로 **미종결 요청만** 1건으로 제한됩니다(D-041의 DB 안전망).
- 인덱스: `ix_inspection_requests_status(status)`, `ix_inspection_requests_station_id`, `ix_inspection_requests_requested_by`, `ix_inspection_requests_requested_at`.

### 1.7 `inspection_request_logs` — 처리 이력

| 컬럼 | 타입 | NULL | 비고 |
|---|---|---|---|
| id | BIGINT PK | N | |
| request_id | BIGINT FK→inspection_requests | N | INDEX |
| action | VARCHAR(20) | N | `CREATE`, `STATUS` |
| from_status | VARCHAR(20) | Y | CREATE는 NULL |
| to_status | VARCHAR(20) | N | |
| reason | VARCHAR(500) | Y | CREATE는 요청 사유, STATUS는 처리 사유 |
| relocation_qty | INT | Y | 그 처리에서 입력한 값 |
| version_after | INT | N | 처리 후 version |
| actor_user_id | BIGINT FK→users | N | |
| created_at | DATETIME | N | |

- 요청 등록·상태 변경은 같은 트랜잭션에서 이력 1행을 남깁니다. 이력은 수정·삭제하지 않습니다.

### 1.8 테스트 정리 대상

- `backend/tests/conftest.py`의 `MUTABLE_TABLES` 앞쪽에 FK 역순으로 `inspection_request_logs, inspection_requests, station_hourly, result_active, result_upload_errors, result_uploads`를 추가합니다(users보다 앞). 테스트 업로드 저장소는 `tmp_path`로 `UPLOAD_DIR`을 바꿔 씁니다.

## 2. 결과 업로드 처리

### 2.1 저장소

- 설정 `UPLOAD_DIR`(settings `upload_dir`, 기본 `storage/uploads`). 상대 경로면 **`backend/` 기준**으로 해석합니다(`BACKEND_DIR / upload_dir`). 결과 파일은 `<UPLOAD_DIR>/results/<upload_id>.xlsx`로 저장하고 원래 파일명은 DB에만 둡니다. 디렉터리가 없으면 만듭니다. `backend/storage/`는 Git 제외(기존 `.gitignore`).
- 업로드 원본은 `<UPLOAD_DIR>/results/<upload_id>.part`로 받은 뒤 검증 단계 전에 `.xlsx`로 이름을 바꿉니다(중간 실패 시 `.part` 삭제).

### 2.2 파일 수준 검사 (미리보기에서 400, 업로드 기록·오류 행 없음)

검사 순서대로 첫 실패에서 중단하고 400을 반환합니다. 저장한 파일이 있으면 삭제합니다. `field`는 모두 `file`(종류·Pin 오류는 해당 필드).

| 순서 | 조건 | code | message(예) |
|---|---|---|---|
| 1 | `result_kind`·`output_pin`이 `station_hourly` 아님/누락 | `VALIDATION_ERROR`(errors[].code `INVALID_CHOICE`·`REQUIRED`), field `result_kind`/`output_pin` | 결과 종류를 선택하세요. |
| 2 | 파일 누락 | `VALIDATION_ERROR`(`REQUIRED`), field `file` | 파일을 선택하세요. |
| 3 | 확장자가 `.xlsx`가 아님(대소문자 무시) | `FILE_TYPE_NOT_ALLOWED` | .xlsx 파일만 올릴 수 있습니다. |
| 4 | 크기 0 또는 **10 MiB(10,485,760바이트) 초과**(Q-10) | `FILE_TOO_LARGE`(0바이트는 `FILE_EMPTY`) | 파일 크기는 10MB 이하여야 합니다. |
| 5 | openpyxl로 열 수 없음(zip 손상, 암호화, xls 위장 등) | `FILE_UNREADABLE` | 파일을 읽을 수 없습니다. Excel에서 .xlsx로 다시 저장하세요. |
| 6 | 이름이 정확히 `result`인 시트 없음(대소문자 구분, 다른 시트는 무시) | `SHEET_NOT_FOUND` | result 시트가 없습니다. |
| 7 | 헤더 오류(2.3 헤더 규칙) | `HEADER_INVALID`, `errors[]`에 `{field: 열 이름, code: HEADER_MISSING|HEADER_UNKNOWN|HEADER_DUPLICATE|HEADER_EMPTY, message}` | 필수 열이 없습니다: hour_start |
| 8 | 데이터 행 0개 | `NO_DATA_ROWS` | 결과 행이 없어 기준 기간을 읽을 수 없습니다. |
| 9 | 데이터 행 **50,000행 초과**(Q-10) | `TOO_MANY_ROWS` | 결과 행은 50,000행 이하여야 합니다. |

- 프런트는 3~6을 '파일 유형/읽기 오류', 7~9를 '파일 내용 오류'로 구분해 표시합니다(요구사항 8절).
- openpyxl 사용: `load_workbook(path, read_only=True, data_only=True)`. 수식 셀은 저장된 값만 사용합니다.

### 2.3 헤더·행 검증 규칙 (행 오류는 미리보기 201 + 오류 목록, Q-4)

**헤더(1행)**

- 필수 열 11개: `period_start, period_end, region_id, region_name, station_id, station_name, hour_start, checkout_count, return_count, net_outflow_count, capacity`.
- **열 이름 집합이 정확히 같아야 하며 순서는 자유**(Q-1). 이름은 대소문자·공백 가공 없이 정확히 일치. 1행의 마지막 비어 있지 않은 셀까지를 헤더로 보고, 그 사이 빈 셀은 `HEADER_EMPTY`, 모르는 이름은 `HEADER_UNKNOWN`, 같은 이름 반복은 `HEADER_DUPLICATE`, 빠진 열은 `HEADER_MISSING`.
- 헤더 범위 밖 열의 값은 읽지 않습니다.

**행**

- 행 번호는 Excel 행 번호(헤더=1). **11개 셀이 모두 비어 있는(None 또는 빈 문자열) 행은 건너뛰고** 행 수에 세지 않습니다(파일 끝 서식 행 대비). 일부만 빈 행은 검사 대상입니다.
- 값은 가공하지 않습니다. 앞뒤 공백이 있는 문자열은 형식 오류이고, 공백만 있으면 `REQUIRED`입니다(docs/00 6절).
- 한 셀에 여러 문제가 있으면 첫 번째 하나만, 한 행의 여러 열은 각각 기록합니다.

| 열 | 허용 셀 | 오류 code (column_name = 그 열) |
|---|---|---|
| `station_id` | 문자열, 1~20자, 앞뒤 공백 없음 | 빈값 `REQUIRED` · **숫자 셀 `NUMERIC_ID`**('ID가 숫자로 저장되었습니다. CSV를 텍스트로 다시 가져오세요.') · 공백 `INVALID_FORMAT` · 길이 `TOO_LONG` |
| `region_id` | 문자열, 1~50자 | 위와 같음(숫자 셀 `NUMERIC_ID`) |
| `station_name` | 문자열, 1~100자 | `REQUIRED`, `INVALID_FORMAT`(앞뒤 공백·문자열 아님), `TOO_LONG` |
| `region_name` | 문자열, 1~50자 | 위와 같음 |
| `period_start`, `period_end`, `hour_start` | ① 문자열 `YYYY-MM-DD HH:mm:ss`(ASCII 숫자, 실제 달력 날짜) ② openpyxl `datetime` 객체(마이크로초 0). 둘 다 KST naive 초 단위로 정규화 | `REQUIRED`, `INVALID_DATETIME`(그 외 형식·숫자 셀·소수 초·`date`만 있는 값) |
| `capacity` | 정수 ≥ 1 | `REQUIRED`, `INVALID_INTEGER`, `NOT_POSITIVE` |
| `checkout_count`, `return_count` | 정수 ≥ 0 | `REQUIRED`, `INVALID_INTEGER`, `NEGATIVE_COUNT` |
| `net_outflow_count` | 정수(음수 허용) | `REQUIRED`, `INVALID_INTEGER` |

- **정수 셀 규칙**: `int`(bool 제외), 정수값인 `float`(예 12.0 — 값이 같으므로 허용), 문자열 `^-?[0-9]+$`(Power Query 텍스트 가져오기 대비). 소수부가 있는 float, 쉼표·단위·공백 포함 문자열은 `INVALID_INTEGER`. 범위는 −2,147,483,648~2,147,483,647.

**행 간·업무 규칙** (각 열 형식이 통과한 행만 검사)

| 규칙 | code | row / column_name |
|---|---|---|
| `net_outflow_count ≠ checkout_count − return_count` | `NET_MISMATCH` | 그 행 / `net_outflow_count` |
| `period_start >= period_end` | `INVALID_RANGE` | 그 행 / `period_end` |
| 기간 규칙: `period_start`의 시각이 `07:00:00`이고 `period_end = period_start + 3시간`(Q-2) | `PERIOD_NOT_COMMUTE` | 그 행 / `period_start` |
| 기간 혼재: 첫 유효 행의 (period_start, period_end)와 다름 | `PERIOD_MIXED` | 그 행 / 다른 쪽 열(`period_start` 또는 `period_end`) |
| `hour_start`가 정각이 아님(분·초 ≠ 0) | `HOUR_NOT_ON_HOUR` | 그 행 / `hour_start` |
| `hour_start < period_start` 또는 `>= period_end` | `HOUR_OUT_OF_PERIOD` | 그 행 / `hour_start` |
| 결과 키(period_start+period_end+station_id+hour_start) 중복. **station_id는 DB 정렬 규칙(고유 키 열과 같은 `utf8mb4_unicode_ci`) 기준으로 같으면 같은 키로 봄**(대소문자·전각/반각 등만 다른 ID 포함, 판정은 DB가 계산한 비교 키로 하며 저장 값은 원문 유지) | `DUPLICATE_KEY` | **두 번째 이후 행** / `station_id`, message에 첫 행 번호('2행과 결과 키가 중복됩니다.') |
| 같은 station_id(위와 같은 DB 정렬 규칙 기준)의 station_name·region_id·region_name·capacity가 행마다 다름(Q-3) | `STATION_ATTR_CONFLICT` | 그 station_id가 처음 나온 행과 다른 **이후 행** / 다른 열 |
| station_id가 `raw_stations`(현재 STATIONS 적재본)에 없음(D-026). **존재 여부도 위와 같은 DB 정렬 규칙(`raw_stations.station_id`와 같은 `utf8mb4_unicode_ci`) 기준으로 판정**(대소문자·전각/반각 등만 다른 ID는 있는 것으로 봄, 분석 조인과 같은 기준이며 저장 값은 원문 유지) | `STATION_NOT_FOUND` | 그 행 / `station_id` |

- **기준 기간 확정**: 형식이 올바른 첫 데이터 행의 (period_start, period_end). 모든 행이 그 한 쌍과 같아야 합니다. 형식이 올바른 행이 하나도 없으면 `period_start/end = null`. 업로드 순서·파일명·현재 시각으로 기간을 추정하지 않습니다.
- **D-026**: `raw_stations`(현재 STATIONS 적재본, `raw_import_files` 최신 1건)에 행이 하나도 없으면 검사를 생략하고 경고 `RAW_STATIONS_EMPTY`를 붙입니다.

**경고 code** (반영을 막지 않음)

| code | 조건 | message |
|---|---|---|
| `RAW_STATIONS_EMPTY` | 원본 대여소 미적재 | 원본 대여소가 적재되지 않아 대여소 ID 연결 검사를 생략했습니다. |
| `SAME_AS_ACTIVE` | 같은 범위 활성 결과와 내용 해시·행 수 동일 | 현재 반영된 결과와 내용이 같습니다. 반영하면 파일 정보만 바뀝니다. |
| `REPLACES_ACTIVE` | 같은 범위에 내용이 다른 활성 결과 있음 | 반영하면 같은 기간의 현재 결과가 교체됩니다. |

### 2.4 미리보기 처리 순서 (`POST /api/admin/results/uploads`)

1. 권한·CSRF(8절) → 2.2의 1~4 검사(스트림을 64KiB 단위로 읽으며 크기 초과 시 즉시 중단).
2. 정리 작업 2.8 실행(같은 요청 안, 실패해도 미리보기는 계속).
3. `result_uploads` 행 생성(검증 전 임시 status `INVALID`·status_message `검증 중` — 중간 실패 시 반영 불가 상태로 남도록, uploaded_at=now_kst) → 커밋해 업로드 ID 확정 → 파일 저장.
4. 2.2의 5~9 검사. 실패하면 업로드 행을 **삭제**하고 파일도 삭제한 뒤 400(파일 수준 오류는 업로드 ID를 남기지 않음, Q-16).
5. 2.3 전체 행 검증(오류가 있어도 모든 행 검사). 오류를 `result_upload_errors`에 저장(상한 10,000).
6. 오류 0건 → `VALID`, `content_hash` 저장, 경고 계산. 오류 ≥ 1건 → `INVALID`, 파일 즉시 삭제(`file_deleted_at`).
7. 201 + 3.2절 `UploadPreview`. **활성 결과는 바뀌지 않습니다.**

### 2.5 동일 내용 판정 (D-024)

- 정규화한 행을 `(station_id, hour_start)` 오름차순으로 정렬하고, 각 행을 아래 고정 열 순서의 값으로 `\x1f`(Unit Separator) 연결, 행은 `\n`으로 연결한 UTF-8 바이트의 SHA-256 hex.
  - 열 순서: `period_start, period_end, station_id, hour_start, station_name, region_id, region_name, capacity, checkout_count, return_count, net_outflow_count`
  - 일시는 `YYYY-MM-DD HH:mm:ss`, 정수는 10진 문자열(부호는 음수만 `-`).
- 동일 내용 = 같은 (결과 종류, Pin, 기간)의 활성 결과와 `content_hash` **및** `row_count`가 같음. 파일명·행 순서·열 순서·셀 형식(문자열/숫자/날짜 객체)·파일 해시는 비교에 쓰지 않습니다.

### 2.6 반영 처리 순서 (`POST /api/admin/results/uploads/{id}/apply`)

1. 권한(`ADMIN_RESULTS.apply`)·CSRF. 업로드 없음 → 404.
2. 상태 확인(잠금 전 1차): `INVALID` → 400 `UPLOAD_INVALID`(`row`·`field` = 첫 오류의 행·열, `errors[]` 앞 20건). `APPLIED`·`REPLACED`·`STALE`·`EXPIRED`·`FAILED` → 409 `UPLOAD_STATE`('이미 처리된 업로드입니다. 다시 업로드하세요.'). `uploaded_at + 24시간 <= now` → 409 `UPLOAD_EXPIRED`(정리 2.8도 수행).
3. **재검증**: 저장 파일을 다시 읽어 2.2(5~9)·2.3 전체를 다시 검사(D-026은 현재 raw_stations 기준). 파일이 없거나 오류가 생기면 업로드를 `INVALID`로 바꾸고 오류를 다시 저장한 뒤 400 `UPLOAD_INVALID`. 재계산한 content_hash가 미리보기 값과 다르면 같은 처리.
4. 전환 트랜잭션(00_common 7절):
   1. `begin_locking(db)`.
   2. `SELECT result_uploads WHERE id=:id FOR UPDATE` → status가 여전히 `VALID`인지 재확인(아니면 409 `UPLOAD_STATE`).
   3. `SELECT result_active WHERE (kind, pin, period_start, period_end) FOR UPDATE`.
   4. **최신성 비교**(요구사항 7.3-5): 활성 결과가 있고 그 업로드의 `(uploaded_at, id)`가 이 업로드보다 크면 → 이 업로드를 `STALE`(status_message 기록)로 커밋, 파일 삭제, 409 `UPLOAD_STALE`('더 최근 업로드가 이미 반영되어 있습니다. 현재 결과를 유지합니다.').
   5. **동일 내용**(2.5): 행은 그대로. `result_active.upload_id = 이 업로드`, applied_by/at, version+1. 이전 현재 업로드 → `REPLACED`. 이 업로드 → `APPLIED`, `reused_rows=true`.
   6. **다른 내용 또는 활성 결과 없음**: 활성 결과가 있으면 그 `station_hourly` 행 `DELETE` → 새 행 1,000행 단위 bulk insert → `result_active` 갱신(content_hash·row_count·upload_id·rows_upload_id·applied_*·version+1) 또는 INSERT(version=1). 이전 현재 업로드 → `REPLACED`. 이 업로드 → `APPLIED`, `reused_rows=false`.
   7. 커밋. 활성 결과가 없던 범위에 두 요청이 동시에 INSERT하면 고유 제약 위반 → 롤백 후 409 `CONFLICT`('잠시 후 다시 시도').
5. 저장 중 DB 오류(잠금 충돌 제외): 롤백 → 별도 트랜잭션으로 이 업로드를 `FAILED`(status_message), 파일 삭제 → 500 공통 응답. **현재 활성 결과와 행은 그대로**입니다.
6. 커밋 성공 후 `REPLACED`가 된 이전 업로드의 파일을 삭제하고 `file_deleted_at` 기록. 삭제 실패는 로그만 남기고 응답은 성공(2.8에서 재시도).
7. 200 + 3.3절 `ApplyResult`. 다른 기간의 결과와 원본 CSV 테이블은 건드리지 않습니다.

- **재반영**: 같은 파일(또는 같은 내용)을 다시 올려 미리보기 → 반영하면 5번 경로(`result: "ALREADY_APPLIED"`)로 '이미 반영됨'을 안내하고, 화면의 현재 파일명·업로드 시각만 새 업로드로 바뀝니다.

### 2.7 반영 직렬화 요약

- 같은 범위의 반영은 `result_active` 행 잠금으로 직렬화합니다. 1020·1213은 공통 핸들러가 409 `CONFLICT`로 응답(재시도 없음).
- 최신 판정 기준은 `(uploaded_at, id)` 사전순(같은 초면 업로드 ID가 큰 쪽이 최신).

### 2.8 이전·임시 파일 정리 (D-024 24시간)

`cleanup_result_uploads(db, now)` — 미리보기 요청마다(2.4-2), 반영 만료 시(2.6-2), CLI `uv run python -m app.cli cleanup-uploads`에서 실행.

| 대상 | 처리 |
|---|---|
| `VALID` 이고 `uploaded_at <= now − 24시간` | 파일 삭제, `EXPIRED`, `file_deleted_at` |
| `INVALID`·`REPLACED`·`STALE`·`EXPIRED`·`FAILED` 이고 `stored_path`가 있는데 `file_deleted_at IS NULL` | 파일 삭제 재시도(파일이 이미 없으면 삭제 성공으로 기록) |
| `results/` 폴더의 `.part`·DB에 없는 파일 중 수정 시각 24시간 경과 | 삭제 |

- `APPLIED` 파일은 지우지 않습니다. 업로드·오류 기록 행은 지우지 않습니다(내부 기록). 관리자·사용자 화면에 이전 업로드 목록이나 파일 다운로드를 제공하지 않습니다.

## 3. 결과 관리 API (`/api/admin/results`)

> (2026-12-06 보완) 이 문서의 경로 파라미터 `{id}`는 표기용입니다. 실제 이름은 업로드 `{upload_id}`, 점검 요청 `{req_id}`(7.2절)이며 URL과 동작은 같습니다. OpenAPI 기준 표기는 `docs/11_api_spec.md`를 따릅니다.

### 3.1 목록

| 메서드·경로 | 권한 | 요청 → 응답 | 오류 |
|---|---|---|---|
| `POST /api/admin/results/uploads` | ADMIN_RESULTS.apply | `multipart/form-data`: `result_kind`, `output_pin`, `file` → **201** `UploadPreview` | 400(2.2), 401, 403 |
| `GET /api/admin/results/uploads/{id}` | ADMIN_RESULTS.apply | → 200 `UploadPreview`(새로 고침 복원용, `preview_rows`는 저장 파일이 있을 때만, 없으면 `[]`) | 404 |
| `GET /api/admin/results/uploads/{id}/errors?page=&size=` | ADMIN_RESULTS.apply | → 페이지 `{items:[UploadError], total, page, size}` (seq 순) | 404 |
| `POST /api/admin/results/uploads/{id}/apply` | ADMIN_RESULTS.apply | 본문 없음(또는 `{}`) → 200 `ApplyResult` | 400 `UPLOAD_INVALID`, 404, 409 `UPLOAD_STATE`·`UPLOAD_EXPIRED`·`UPLOAD_STALE`·`CONFLICT` |
| `GET /api/admin/results/uploads/{id}/errors.csv` | ADMIN_RESULTS.download | → `text/csv` (4절) | 404 |
| `GET /api/admin/results/current` | ADMIN_RESULTS.view | → `ActiveResult[]` (period_start 내림차순, 없으면 `[]`) | |
| `GET /api/admin/results/rows` | ADMIN_RESULTS.view | 3.4절 → `ResultRowPage` | 400 |

### 3.2 `UploadPreview`

```json
{
  "upload_id": "12", "result_kind": "station_hourly", "output_pin": "station_hourly",
  "file_name": "station_hourly.xlsx", "file_size": 412345,
  "uploaded_at": "2026-12-04 17:10:05", "expires_at": "2026-12-05 17:10:05",
  "status": "VALID",
  "period_start": "2026-06-01 07:00:00", "period_end": "2026-06-01 10:00:00",
  "row_count": 6998,
  "preview_rows": [
    { "row_no": 2, "period_start": "2026-06-01 07:00:00", "period_end": "2026-06-01 10:00:00",
      "region_id": "마포구", "region_name": "마포구", "station_id": "00102", "station_name": "망원역 1번출구 앞",
      "hour_start": "2026-06-01 08:00:00", "checkout_count": "12", "return_count": "4",
      "net_outflow_count": "8", "capacity": "15" }
  ],
  "error_count": 0, "errors": [], "errors_truncated": false,
  "warnings": [ { "code": "SAME_AS_ACTIVE", "message": "현재 반영된 결과와 내용이 같습니다. 반영하면 파일 정보만 바뀝니다." } ],
  "active": { "upload_id": "9", "file_name": "station_hourly.xlsx", "uploaded_at": "2026-12-04 16:00:00", "row_count": 6998 },
  "can_apply": true
}
```

- `preview_rows`: 앞쪽 데이터 행 **최대 10행**. 값은 모두 **문자열 또는 null**(빈 셀). 날짜 객체는 `YYYY-MM-DD HH:mm:ss`, 숫자 셀은 `str(int)`로 표시(정수가 아닌 숫자는 `repr` 문자열). 표시용이며 검증 결과는 `errors`가 기준입니다.
- `errors`: 앞 **100건** `UploadError {row: int|null, column: string|null, code, message}`. 전체는 `/errors` 또는 CSV.
- `active`: 같은 (종류, Pin, 기간)의 현재 활성 결과. 기간 미확정이거나 없으면 null.
- `can_apply` = `status == "VALID"` 이고 만료 전. 프런트는 false면 반영 버튼 비활성(서버도 거부).
- 행 오류가 있어도 201입니다(Q-4). 이때 `status: "INVALID"`, `can_apply: false`.

### 3.3 `ApplyResult`

```json
{ "result": "APPLIED", "message": "반영했습니다.",
  "active": { "result_kind": "station_hourly", "output_pin": "station_hourly",
    "period_start": "2026-06-01 07:00:00", "period_end": "2026-06-01 10:00:00",
    "upload_id": "12", "file_name": "station_hourly.xlsx", "uploaded_at": "2026-12-04 17:10:05",
    "applied_at": "2026-12-04 17:11:00", "applied_by_login_id": "superadmin", "row_count": 6998 } }
```

- `result`: `APPLIED`(새 행 저장) | `ALREADY_APPLIED`(동일 내용, message '이미 반영된 내용입니다. 현재 파일 정보만 바꿨습니다.').
- `ActiveResult`(3.1 current)도 `active` 객체와 같은 형식입니다.

### 3.4 현재 결과 행 목록 `GET /api/admin/results/rows`

| 쿼리 | 규칙 |
|---|---|
| `period_start` | 선택. 생략 시 가장 최근 활성 기간. 활성 기간이 아니면 400 `VALIDATION_ERROR`(errors[].code `PERIOD_NOT_FOUND`, field `period_start`). 형식 오류 400 `INVALID_DATETIME` |
| `hour` | `07`\|`08`\|`09`(5.1절), 생략=전체 |
| `region_id`, `station_id` | 일치 |
| `station_name`, `region_name` | 부분 일치(LIKE 이스케이프, 기존 `escape_like`) |
| `sort` | `station_id`(기본 asc), `station_name`, `region_name`, `hour_start`, `capacity`, `checkout_count`, `return_count`, `net_outflow_count`. 2차 정렬은 항상 `station_id asc, hour_start asc` |
| `page`, `size` | 00_common 5절 |

- 응답 `ResultRowPage = { items, total, page, size, result: ResultInfo|null }`. 항목 `{id, source_row_no, period_start, period_end, hour_start, station_id, station_name, region_id, region_name, capacity, checkout_count, return_count, net_outflow_count}`(수치는 number).
- 활성 결과가 없으면 `items: [], total: 0, result: null` → 프런트 '반영된 결과가 없습니다'.

## 4. 오류 행 CSV (D-025, 추가 기능 D-003)

- `GET /api/admin/results/uploads/{id}/errors.csv`, 권한 `ADMIN_RESULTS.download`(메뉴 접근권 포함). 업로드 없음 404.
- `Content-Type: text/csv; charset=utf-8`, `Content-Disposition: attachment; filename="station_hourly_errors_<id>.csv"`.
- **UTF-8 BOM 포함**(Excel 한글 표시, Q-11), 쉼표 구분, Python `csv` 모듈(`QUOTE_MINIMAL`), 줄 끝 `\r\n`.
- 열(헤더 고정): `upload_id,row_no,column,code,message`. 파일 수준 오류는 `row_no`·`column` 빈칸. seq 순.
- 오류가 0건이면 **헤더만 있는 CSV**(200). 저장 상한(10,000)으로 잘린 경우 마지막 줄에 `upload_id,,,TRUNCATED,"오류가 N건 더 있습니다."`를 추가합니다.
- 업로드 기록이 남지 않는 파일 수준 오류(2.2)는 CSV가 없습니다(응답 본문의 errors로 표시).

## 5. 분석 공통 규칙 (8.4·8.5)

### 5.1 조회 조건

| 조건 | 규칙 |
|---|---|
| `period_start` | 활성 결과의 기간 시작(D-021). **생략 시 가장 최근(period_start 최대) 활성 기간**. 활성 기간이 아니면 400 `VALIDATION_ERROR`(`PERIOD_NOT_FOUND`, field `period_start`). 형식 오류 400 `INVALID_DATETIME`. 종료 = 시작 + 3시간(서버 계산, 입력 없음) |
| `hour` | `07`, `08`, `09` 중 하나 또는 생략(전체). 범위 `[날짜 HH:00, +1시간)`. 그 외 값은 400 `VALIDATION_ERROR`(`INVALID_CHOICE`, field `hour`) |
| `region_id` | 일치. 생략=전체 |
| `station_id` | 일치(대시보드). 목록은 `station_name` 부분 일치도 지원 |

- 기간·그룹 조건은 KPI·차트·표에 **같이** 적용합니다(요구사항 4절). 시간대 필터도 KPI에 적용합니다(Q-17).
- 모든 분석 응답은 `result: ResultInfo|null`과 `filter`를 포함합니다.
  - `ResultInfo = {period_start, period_end, file_name, uploaded_at}`(그 기간 활성 결과의 현재 파일). 프런트는 '기준 기간 … · 결과 업로드 …'와 단위 '건'을 표시합니다.
  - `filter = {period_start, period_end, hour|null, region_id|null, station_id|null}`(서버가 확정한 값).
- **활성 결과가 하나도 없으면** 모든 분석 API는 200 + `result: null`(값 필드 null/빈 배열) → '반영된 결과가 없습니다'. 이때 `period_start`를 보냈으면 400이 아니라 이 응답입니다.

### 5.2 계산식

- 범위 행 = `station_hourly` 중 `period_start`(=선택 기간)·시간대·권역·대여소 조건을 만족하는 행.
- 대여 = Σ`checkout_count`, 반납 = Σ`return_count`, 순유출 = Σ`net_outflow_count`(= 대여 − 반납, D-022). 단위 '건', 정수.
- **점검 후보**(D-023, 고정 기준) = 현재 기간 + 시간대 필터 범위에서 대여소별 순유출 합 **≥ +10**. 권역·대여소 필터는 후보 판정 값에 영향이 없습니다(대여소별 합이므로).
- 순위·정렬 동률은 `station_id` 오름차순(요구사항 7.5).
- **없는 시간대 행**(Q-5): 조건 범위(기간·권역·대여소, 시간대 제외)에 행이 1개 이상 있으면, 행이 없는 시간대의 값은 **0**으로 표시합니다(SYNCBOX는 이벤트가 있는 그룹만 출력). 범위에 행이 전혀 없으면 '데이터 없음'(null).
- 목록은 범위 행(시간대 포함)이 있는 대여소만 표시합니다(D-020, Q-6).

## 6. 분석 API

### 6.1 기간·권역 선택지 `GET /api/results/periods`, `GET /api/results/regions?period_start=`

- 권한: 로그인 + (`DASHBOARD.view` **또는** `STATIONS.view` **또는** `ADMIN_RESULTS.view`). 하나도 없으면 403 `MENU_FORBIDDEN`. 새 의존성 `require_any_permission([(menu, function), …])`를 `app/deps.py`에 추가합니다(GET이므로 CSRF 없음).
- periods → `[{period_start, period_end, file_name, uploaded_at}]`(period_start 내림차순, 없으면 `[]`).
- regions → `[{region_id, region_name}]`(region_id 오름차순, 기간 규칙은 5.1. 활성 결과 없으면 `[]`).

### 6.2 대시보드 `GET /api/dashboard`

권한 `DASHBOARD.view`. 쿼리: `period_start`, `hour`, `region_id`, `station_id`, `top`(순위 개수, 1~50, 기본 10).

```json
{
  "result": { "period_start": "2026-06-01 07:00:00", "period_end": "2026-06-01 10:00:00",
              "file_name": "station_hourly.xlsx", "uploaded_at": "2026-12-04 17:10:05" },
  "filter": { "period_start": "2026-06-01 07:00:00", "period_end": "2026-06-01 10:00:00",
              "hour": null, "region_id": null, "station_id": null },
  "has_rows": true,
  "kpi": { "checkout_count": 25000, "net_outflow_count": 1306, "return_count": 23694,
           "station_count": 2643, "candidate_count": 300 },
  "hourly": [
    { "hour_start": "2026-06-01 07:00:00", "checkout_count": 8661, "return_count": 6799, "net_outflow_count": 1862 },
    { "hour_start": "2026-06-01 08:00:00", "checkout_count": 11125, "return_count": 11408, "net_outflow_count": -283 },
    { "hour_start": "2026-06-01 09:00:00", "checkout_count": 5214, "return_count": 5487, "net_outflow_count": -273 }
  ],
  "ranking": [
    { "rank": 1, "station_id": "01167", "station_name": "마곡수명산파크3단지 교차로", "region_id": "강서구", "region_name": "강서구",
      "checkout_count": 61, "return_count": 9, "net_outflow_count": 52, "is_candidate": true }
  ]
}
```

- KPI 2개(요구사항 4절): **출근 시간 순유출** `kpi.net_outflow_count`, **출근 시간 대여 건수** `kpi.checkout_count`. 나머지(`return_count`, `station_count` 범위 대여소 수, `candidate_count` 점검 후보 수)는 보조 표시.
- 차트 1 `hourly`: 필터 시간대에 해당하는 시간대(전체면 3개, `hour` 지정 시 1개)를 시각 순으로. 5.2 0 채움 규칙.
- 차트 2 `ranking`: 범위 대여소별 순유출 합 **내림차순, 동률 station_id 오름차순** 상위 `top`개. `rank`는 1부터 연속 번호(동률도 다른 번호).
- 범위 행 없음 → `has_rows: false`, `kpi: null`, `hourly: []`, `ranking: []` → '조건에 맞는 데이터가 없습니다'. 실제 합이 0이면 0으로 응답합니다.
  - (2026-12-06 보완) `has_rows`의 "범위"는 **시간대(`hour`)를 뺀** 기간·권역·대여소 조건 기준입니다. 선택한 시간대에만 행이 없으면 `has_rows: true`이고 값은 0입니다. 6.5 상세도 같습니다.
- 활성 결과 없음 → `result: null`, `filter: null`, `has_rows: false`, 나머지 null/빈 배열.

### 6.3 기간 비교 `GET /api/dashboard/compare` (D-022)

권한 `DASHBOARD.view`. KPI는 **순유출**, 두 기간의 길이는 모두 1시간으로 같습니다.

| 쿼리 | 규칙 |
|---|---|
| `base_hour_start` | `YYYY-MM-DD HH:mm:ss`, 정각. 생략 시 가장 최근 활성 기간의 첫 시간대(07:00) |
| `compare_hour_start` | 같음. 생략 시 그 기간의 둘째 시간대(08:00) |
| `region_id`, `station_id` | 두 기간에 같은 그룹 조건 적용 |

- 각 시각은 어떤 활성 기간의 `[period_start, period_end)` 안 정각이어야 합니다(다른 기간끼리 비교 허용, Q-15). 아니면 400 `VALIDATION_ERROR`(`PERIOD_NOT_FOUND`, 해당 field). 분·초가 0이 아니면 400 `VALIDATION_ERROR`(`INVALID_HOUR`). 두 값이 같으면 400 `VALIDATION_ERROR`(`SAME_PERIOD`, field `compare_hour_start`).

```json
{
  "result": { "…": "가장 최근 기간 ResultInfo" },
  "filter": { "region_id": null, "station_id": null },
  "metric": "net_outflow_count", "unit": "건",
  "base":    { "hour_start": "2026-06-01 07:00:00", "hour_end": "2026-06-01 08:00:00", "value": 1862,
               "period_start": "2026-06-01 07:00:00", "uploaded_at": "2026-12-04 17:10:05" },
  "compare": { "hour_start": "2026-06-01 08:00:00", "hour_end": "2026-06-01 09:00:00", "value": -283,
               "period_start": "2026-06-01 07:00:00", "uploaded_at": "2026-12-04 17:10:05" },
  "diff": -2145
}
```

- `value`: 그 시간대 범위의 순유출 합. 5.2 규칙으로 그룹 범위가 그 기간에 행이 없으면 null. `diff = compare.value − base.value`, 어느 쪽이든 null이면 null. 건수이므로 단위 '건'(%p 아님). 프런트는 부호(`+`/`−`)를 붙여 표시합니다.

### 6.4 대여소 목록 `GET /api/stations`

권한 `STATIONS.view`. 쿼리: `period_start`, `hour`, `region_id`, `station_id`(일치), `station_name`(부분), `candidate_only`(`true`|`false`, 기본 false), `sort`, `page`, `size`.

- sort 허용: `net_outflow_count`(**기본 desc**), `checkout_count`, `return_count`, `capacity`, `station_id`, `station_name`, `region_name`. 2차 정렬 항상 `station_id asc`.
- 항목 `StationSummary = {station_id, station_name, region_id, region_name, capacity, checkout_count, return_count, net_outflow_count, is_candidate}`.
- `candidate_only=true` → 대여소별 순유출 합 ≥ 10만(HAVING). `candidate_only`가 `true|false` 외 값이면 400.
- 응답 `{ items, total, page, size, result, filter, threshold: 10 }`. 결과 없음/빈 결과는 6.2와 같은 규칙(`result: null` vs `items: []`).

### 6.5 대여소 상세 `GET /api/stations/{station_id}`

권한 `STATIONS.view`. 쿼리 `period_start`, `hour`. `station_id` 1~20자 아니면 400.

```json
{
  "result": { "…": "ResultInfo" }, "filter": { "period_start": "…", "period_end": "…", "hour": null },
  "has_rows": true,
  "station": { "station_id": "01167", "station_name": "마곡수명산파크3단지 교차로", "region_id": "강서구", "region_name": "강서구", "capacity": 15 },
  "totals": { "checkout_count": 61, "return_count": 9, "net_outflow_count": 52 },
  "hourly": [ { "hour_start": "2026-06-01 07:00:00", "checkout_count": 35, "return_count": 1, "net_outflow_count": 34 },
              { "hour_start": "2026-06-01 08:00:00", "checkout_count": 21, "return_count": 6, "net_outflow_count": 15 },
              { "hour_start": "2026-06-01 09:00:00", "checkout_count": 5, "return_count": 2, "net_outflow_count": 3 } ],
  "is_candidate": true,
  "candidate_reason": "2026-06-01 07:00~10:00 순유출 합계 +52건이 점검 기준 +10건 이상입니다.",
  "threshold": 10,
  "can_request": true,
  "my_requests": [ { "id": "3", "status": "RECEIVED", "reason": "…", "requested_at": "…", "handled_at": null,
                     "handle_reason": null, "relocation_qty": null, "version": 1 } ]
}
```

- `station`: 그 기간 활성 결과 행에서 가져옵니다(거치 용량은 기준값 1개 — Q-3에 따라 행마다 같음). raw_stations로 이름·용량을 보충·추정하지 않습니다.
- 그 기간에 그 대여소 행이 없으면 200 `has_rows: false`, `station: null`, `totals: null`, `hourly: []`, `is_candidate: false`, `candidate_reason: null` → '선택한 조건에 데이터가 없습니다'(D-020, 404 아님).
- `hour`를 지정하면 `totals`·`hourly`·`is_candidate`는 그 시간대 기준이고 `candidate_reason`의 시간 표기도 그 범위입니다. 행이 있는 기간이면 없는 시간대는 0(Q-5).
- `candidate_reason`: 후보일 때만 문자열, 아니면 null. 형식 `"{날짜} {HH:mm}~{HH:mm} 순유출 합계 {+N}건이 점검 기준 +10건 이상입니다."`.
- `can_request`: `STATIONS.create` 보유 && `has_rows` && 같은 기간 미종결 본인 요청 없음.
- `my_requests`: 현재 사용자가 이 대여소·이 기간에 등록한 요청(requested_at 내림차순, 최대 20). `MY_REQUESTS` 권한과 무관하게 본인 것만.

## 7. 점검 요청 (8.6)

### 7.1 상태 전이 (D-042, Q-8)

| 현재 \ 변경 | RECEIVED | IN_REVIEW | DONE | ON_HOLD |
|---|---|---|---|---|
| RECEIVED(접수) | - | ✅ 사유 선택 | ❌ | ❌ |
| IN_REVIEW(검토 중) | ❌ | - | ✅ **사유 필수** | ✅ **사유 필수** |
| ON_HOLD(보류) | ❌ | ✅ 사유 선택 | ❌ | - |
| DONE(완료) | ❌ 종결 | ❌ | ❌ | ❌ |

- 표에 없는 전이(같은 상태로 변경 포함) → 409 `INVALID_TRANSITION`. 사용자 취소·삭제 API 없음.
- 상태 변경은 대여·반납 집계에 영향을 주지 않습니다(요구사항 7.5).

### 7.2 API

| 메서드·경로 | 권한 | 요청 → 응답 | 오류 |
|---|---|---|---|
| `POST /api/stations/{station_id}/requests` | STATIONS.create | `{period_start, reason}` → **201** `RequestDetail` | 400, 404, 409 `DUPLICATE_REQUEST` |
| `GET /api/my/requests?status=&page=&size=&sort=` | MY_REQUESTS.view | → 페이지 `RequestSummary`(본인 것만) | 400 |
| `GET /api/my/requests/{id}` | MY_REQUESTS.view | → `RequestDetail`(본인 것만) | 403 `FORBIDDEN`(타인, Q-7), 404 |
| `GET /api/admin/requests?status=&station_id=&station_name=&region_id=&requester=&requested_from=&requested_to=&page=&size=&sort=` | ADMIN_REQUESTS.view | → 페이지 `AdminRequestSummary` | 400 |
| `GET /api/admin/requests/{id}` | ADMIN_REQUESTS.view | → `AdminRequestDetail` | 404 |
| `PUT /api/admin/requests/{id}/status` | ADMIN_REQUESTS.update | `{status, version, reason, relocation_qty}` → 200 `AdminRequestDetail` | 400, 404, 409 `VERSION_CONFLICT`·`INVALID_TRANSITION` |

**등록 `POST /api/stations/{station_id}/requests`** (StrictInput, extra 금지)

- `period_start`: 필수, 5.1 규칙(활성 기간이 아니면 400 `PERIOD_NOT_FOUND`). `reason`: 필수, 문자열 가공 없이 저장, `strip()`이 빈 문자열이면 400 `REQUIRED`, 500자 초과 400 `TOO_LONG`.
- 그 기간 활성 결과에 그 station_id 행이 없으면 404 `NOT_FOUND`('선택한 기간에 해당 대여소 결과가 없습니다.').
- 같은 사용자·대여소·기간에 미종결(RECEIVED·IN_REVIEW·ON_HOLD) 요청이 있으면 409 `DUPLICATE_REQUEST`(D-041, field `reason` 없음). 앱에서 먼저 조회하고, 동시 등록은 고유 제약 위반을 409로 바꿉니다.
- 저장: station_name·region_*는 활성 결과 사본, `net_outflow_count` = 그 기간 전체(시간대 무관) 순유출 합, status `RECEIVED`, version 1, open_key 1, 이력 `CREATE`.

**상태 변경 `PUT /api/admin/requests/{id}/status`** (StrictInput)

- 본문: `status`(필수, 4개 중 하나), `version`(필수, 정수 ≥ 1), `reason`(문자열|null, 500자 이하), `relocation_qty`(정수|null, 0~999).
- 입력 검증(400): DONE·ON_HOLD인데 reason이 null 또는 공백만 → `VALIDATION_ERROR`(`REQUIRED`, field `reason`).
- 처리: `begin_locking(db)` → `SELECT … FOR UPDATE` → 없음 404 → `version` 불일치 409 `VERSION_CONFLICT` → 전이 불가 409 `INVALID_TRANSITION` → 갱신(status, version+1, handled_by/at, handle_reason=reason, relocation_qty는 **null이 아니면 갱신, null이면 기존 값 유지**, open_key) → 이력 `STATUS` → 커밋.
- 409 응답은 공통 오류 형식에 **`current` 필드**를 추가합니다(요구사항 8절 '409와 현재 상태 반환', Q-18): `{"code":"VERSION_CONFLICT","message":"다른 관리자가 먼저 처리했습니다. 최신 상태를 확인하세요.","current":{"status":"IN_REVIEW","version":3,"handled_by_login_id":"mid01","handled_at":"…"},"trace_id":null}`. `AppError`에 선택 인자 `extra: dict`를 추가하고 `ErrorResponse`에 `current: dict|null`을 등록합니다.
  - (2026-12-06 보완) `current`는 `VERSION_CONFLICT`와 `INVALID_TRANSITION` 응답에 모두 포함합니다. 동시 PUT에서 진 쪽은 `VERSION_CONFLICT` 또는 `CONFLICT`를 받을 수 있으므로, 프런트는 `current`가 없으면 상세를 다시 조회합니다.
- 프런트는 409 시 입력한 사유를 유지하고 `current`로 화면 상태를 갱신합니다.

**조회 규칙**

- `status` 필터: 4개 값 중 하나(그 외 400). 관리자 `station_name`·`requester`(요청자 login_id·display_name) 부분 일치, `station_id`·`region_id` 일치, `requested_from/to`는 00_common 3절 범위(`requested_at` 기준).
- sort 허용: 사용자 `requested_at`(기본 desc), `status`; 관리자 `requested_at`(기본 desc), `status`, `station_id`, `handled_at`. 2차 정렬 `id desc`.
- DTO
  - `RequestSummary = {id, station_id, station_name, region_name, period_start, period_end, reason, status, requested_at, handled_at|null, handle_reason|null, relocation_qty|null, version}`
  - `RequestDetail = RequestSummary + {net_outflow_count, logs: RequestLog[]}`, `RequestLog = {action, from_status|null, to_status, reason|null, relocation_qty|null, actor_display_name, created_at}`(오래된 순). 사용자 화면에는 처리자의 login_id를 노출하지 않습니다.
  - `AdminRequestSummary = RequestSummary + {requester_login_id, requester_display_name, handled_by_login_id|null}`
  - (2026-12-06 보완) 사용자 행을 찾지 못하면 `requester_login_id`·`requester_display_name`·`actor_display_name`·`actor_login_id`는 null일 수 있습니다(서비스 구현 기준). 화면은 null을 '-'로 표시합니다.
  - (2026-12-06 보완) 관리자 목록은 `users`와 inner join합니다. `requested_by`는 NOT NULL FK(삭제 시 RESTRICT)이고 회원 삭제 API가 없어(비활성화만 가능) 요청자 행은 항상 존재하므로, 목록에서 빠지는 요청은 없습니다. 위 null 허용은 방어용이며 `requester` 필터가 사용자 열을 쓰기 때문에 join을 유지합니다.
  - `AdminRequestDetail = AdminRequestSummary + {net_outflow_count, current_metrics: {checkout_count, return_count, net_outflow_count}|null, allowed_next: string[], logs: AdminRequestLog[]}` — `current_metrics`는 요청 기간의 현재 활성 결과 값(없으면 null), `allowed_next`는 7.1 표의 가능한 다음 상태, `AdminRequestLog = RequestLog + {actor_login_id}`.
- 관리자 조회 범위: `ADMIN_REQUESTS.view`면 전체 요청(요청자 역할 무관).

## 8. 권한 표

검사 순서는 02_permissions 6절(인증 401 → CSRF 403 → 메뉴 403 → 기능 403 → 입력 400 → 업무). 변경 메서드는 `require_permission`이 CSRF도 검사합니다.

| API | 메뉴·실행권 | 초기 부여(0002) | 위임(D-032) |
|---|---|---|---|
| `POST /api/admin/results/uploads`, `GET …/uploads/{id}`, `GET …/uploads/{id}/errors`, `POST …/uploads/{id}/apply` | ADMIN_RESULTS.apply | MID_ADMIN (SUPER 항상) | 미적용 |
| `GET …/uploads/{id}/errors.csv` | ADMIN_RESULTS.download | MID_ADMIN | 미적용 |
| `GET /api/admin/results/current`, `GET /api/admin/results/rows` | ADMIN_RESULTS.view | ADMIN, MID_ADMIN | 미적용 |
| `GET /api/results/periods`, `GET /api/results/regions` | DASHBOARD.view 또는 STATIONS.view 또는 ADMIN_RESULTS.view | 전 역할 | 미적용 |
| `GET /api/dashboard`, `GET /api/dashboard/compare` | DASHBOARD.view | USER, ADMIN, MID_ADMIN | 미적용 |
| `GET /api/stations`, `GET /api/stations/{station_id}` | STATIONS.view | USER, ADMIN, MID_ADMIN | 미적용 |
| `POST /api/stations/{station_id}/requests` | STATIONS.create | USER, ADMIN, MID_ADMIN | 미적용 |
| `GET /api/my/requests`, `GET /api/my/requests/{id}` | MY_REQUESTS.view (+본인 것만) | USER, ADMIN, MID_ADMIN | 미적용 |
| `GET /api/admin/requests`, `GET /api/admin/requests/{id}` | ADMIN_REQUESTS.view | ADMIN, MID_ADMIN | 미적용 |
| `PUT /api/admin/requests/{id}/status` | ADMIN_REQUESTS.update | ADMIN, MID_ADMIN | 미적용 |

- **위임은 적용하지 않습니다**: 위임(D-032)은 권한·메뉴 관리 화면에서 역할 권한을 바꿀 수 있는 범위만 정합니다(docs/02 7절, docs/03 5절과 같은 원칙). 이 문서의 API는 역할의 메뉴 접근권 + 실행권만 봅니다. 위임이 바뀌어도 이 API들의 허용 여부는 변하지 않습니다(D-057·D-058 영향 없음).
- 새 메뉴·기능 코드는 만들지 않습니다. `app/core/constants.py`에 `MENU_DASHBOARD, MENU_STATIONS, MENU_MY_REQUESTS, MENU_ADMIN_RESULTS, MENU_ADMIN_REQUESTS` 상수만 추가합니다.
- 메뉴 비활성화 시 SUPER_ADMIN도 차단(02 1절).

## 9. 프런트 화면 (05_frontend 형식)

### 9.1 공통

- 차트는 **이미 설치된 `recharts`(^3.11.3)** 를 사용합니다(D-010, 설치 불필요). 계열 색: 대여 `#007A76`, 반납 `#E07A1F`, 순유출 양수 `#C0392B`·음수 `#2E6DA4`, 범례 표시. 대체안(라이브러리 문제 시): 설치 없이 `<svg>` 막대(가로 순위 막대·세로 묶음 막대)로 같은 데이터 표시.
- `src/api/client.ts` 확장(8.3 프런트): ① `api.upload<T>(path, FormData)` — `Content-Type`을 직접 넣지 않고 브라우저에 맡기며 `X-CSRF-Token`·refresh·재시도 규칙은 기존 `request`와 동일. ② `api.download(path)` — 성공 시 `Blob` + `Content-Disposition` 파일명 반환, 실패 시 JSON 오류를 `ApiError`로. 응답 헤더 노출을 위해 백엔드 CORS에 `expose_headers=["Content-Disposition"]` 추가(8.7 백엔드).
- `src/api/endpoints.ts`에 `resultsApi`, `analyticsApi`, `requestsApi`, `adminRequestsApi`를 추가하고 타입은 `types.ts`에 3·6·7절 DTO 그대로(ID는 string).
- 공통 표시: 기준 기간 `2026-06-01 07:00~10:00`, 단위 '건', '결과 업로드 {uploaded_at}'. 순유출은 부호(`+12`, `−3`, `0`). 상태 컴포넌트는 기존 `Loading / Empty / ErrorState / Forbidden`.
- 상태 문구: 활성 결과 없음(`result: null`) '반영된 결과가 없습니다' · 빈 결과 '조건에 맞는 데이터가 없습니다' · 실패 '데이터를 불러오지 못했습니다' + 다시 시도. 실패를 0·빈 목록으로 표시하지 않습니다.
- 조회 조건(`period_start, hour, region_id, station_id, station_name, candidate_only, sort, page`)은 **쿼리스트링**으로 유지합니다. 대시보드 → 목록 → 상세 → 목록 복귀 시 같은 조건·페이지 복원(요구사항 7.4).
- 상태 라벨: RECEIVED 접수, IN_REVIEW 검토 중, DONE 완료, ON_HOLD 보류.

### 9.2 라우트 (05_frontend 3절의 ⏸ 안내 화면을 대체)

| 경로 | 화면 | 접근 | 사용 API |
|---|---|---|---|
| `/dashboard` | 필터(기간·시간대·권역·대여소 ID) + KPI 2개(+보조) + 차트 2개 + 기간 비교 카드 | DASHBOARD | 6.1, 6.2, 6.3 |
| `/stations` | 필터 + '재배치 점검 후보만 보기' + 표(정렬·페이지) | STATIONS | 6.1, 6.4 |
| `/stations/:stationId` | 상세 + 점검 요청 폼 + 내 요청 상태 | STATIONS (요청은 create) | 6.5, 7.2 POST |
| `/my/requests` | 내 요청 목록(상태 필터·페이지) + 행 선택 시 상세(이력) | MY_REQUESTS | 7.2 my |
| `/admin/results` | 업로드 폼 + 미리보기 + 현재 결과(파일 정보) + 결과 행 표 | ADMIN_RESULTS | 3 |
| `/admin/requests` | 요청 목록(검색·필터·페이지) | ADMIN_REQUESTS | 7.2 admin |
| `/admin/requests/:id` | 요청 상세 + 상태 변경 폼 + 이력 | ADMIN_REQUESTS | 7.2 admin |

### 9.3 화면별

**대시보드 `/dashboard`**
- 진입: periods 조회 → `period_start` 쿼리가 없으면 첫 항목(최근). periods가 `[]`면 '반영된 결과가 없습니다'만 표시.
- 필터 바: 기간 드롭다운(periods), 시간대 `전체/07시/08시/09시`, 권역 드롭다운(regions), 대여소 ID 입력. 변경 시 쿼리스트링 갱신 → dashboard 재조회.
- KPI 카드 2개: '출근 시간 순유출'(부호), '출근 시간 대여 건수'. 보조 줄: 반납 건수·대여소 수·점검 후보 수.
- 차트 1 '시간대별 대여·반납': 묶음 막대(x=시간대, 대여·반납 2계열, 범례). 차트 2 '대여소별 순유출 순위'(상위 10, 가로 막대, 부호 색). **막대 클릭 → `/stations/{station_id}?period_start=…&hour=…`**(조건 유지, 요구사항 4절 결과 탐색).
- 비교 카드: 기준 시간대·비교 시간대 선택(기간의 시간대 목록, 기본 07 vs 08), 값 2개와 차이(`+`/`−`, 단위 건). 권역·대여소 필터를 같이 적용. compare 400은 해당 선택란 아래 표시.
- 상태: 각 영역(KPI·차트·비교)은 같은 요청 결과로 함께 로딩/빈/오류 표시. `has_rows:false` → '조건에 맞는 데이터가 없습니다'. 400 필터 오류 → 해당 필터 옆 메시지.
- 넓은 화면(≥1024px) 차트 2개 나란히, 모바일 한 열.

**대여소 목록 `/stations`**
- 필터: 기간·시간대·권역·대여소 이름(부분)·대여소 ID, 체크박스 '재배치 점검 후보만 보기'(`candidate_only`). 기준 문구 '선택 기간 순유출 합계 +10건 이상'.
- 표 열: 대여소 ID, 이름, 권역, 거치 용량, 대여, 반납, 순유출(부호), 후보 배지. 열 머리 클릭 정렬(허용 필드만), 기본 순유출 내림차순. `Pagination` 재사용, 건수 표시.
- 행 클릭 → 상세(현재 쿼리스트링을 `from`으로 보존해 복귀 시 복원).

**대여소 상세 `/stations/:stationId`**
- 기본 정보(이름·ID·권역·거치 용량), 선택 기간·시간대, 합계(대여·반납·순유출), 시간대별 표(또는 작은 막대), 후보면 `candidate_reason` 강조 표시.
- `has_rows:false` → '선택한 조건에 데이터가 없습니다'(이름·용량을 추정해 표시하지 않음).
- 점검 요청: `STATIONS.create`가 있고 `can_request`면 사유 입력(필수, 500자, 글자 수 표시) + '재배치 점검 요청' 버튼. 400은 사유 아래, 409 `DUPLICATE_REQUEST`는 '이미 처리 중인 요청이 있습니다' 표시(입력 사유 유지). 성공 시 상세 재조회. create 없으면 폼 숨김.
- '내 요청' 영역: `my_requests`의 상태·처리 사유·처리 시각. '목록으로' 버튼은 `from` 쿼리 복원.

**내 점검 요청 `/my/requests`**
- 상태 필터, 표(대여소, 기간, 요청 사유 요약, 상태, 요청 시각, 처리 시각), 페이지. 행 클릭 시 상세 패널(처리 사유·재배치 참고 수량·이력). 빈 결과 '요청 내역이 없습니다'.

**전처리 결과 관리 `/admin/results`**
- 현재 결과 카드(`/current`): 기간별 파일명·업로드 시각·반영 시각·행 수. 없으면 '반영된 결과가 없습니다'.
- 업로드 폼(`apply` 있을 때만): 결과 종류·출력 Pin 선택(각 `station_hourly` 한 항목), 파일 선택(`accept=".xlsx"`), '미리보기' 버튼. 기간 입력란 없음(요구사항 7.3). 업로드 중 버튼 비활성.
- 파일 수준 400: `FILE_TYPE_NOT_ALLOWED`·`FILE_TOO_LARGE`·`FILE_EMPTY`·`FILE_UNREADABLE`·`SHEET_NOT_FOUND` → '파일 유형/읽기 오류: 다시 선택하세요', `HEADER_INVALID`·`NO_DATA_ROWS`·`TOO_MANY_ROWS` → '파일 내용 오류' + errors 목록.
- 미리보기: 기간, 전체 행 수, 앞 10행 표, 경고, 오류 수와 오류 표(행·열·코드·사유, 100건 + '더 보기'는 `/errors` 페이지 조회), `download` 권한이 있으면 '오류 행 CSV 다운로드' 버튼(오류 ≥1일 때). 만료 시각 표시.
- '반영' 버튼: `can_apply`가 false면 비활성. 확인 대화 후 apply. `APPLIED` → '반영했습니다', `ALREADY_APPLIED` → '이미 반영됨 — 파일 정보만 바뀌었습니다'. 409 `UPLOAD_STALE`/`UPLOAD_STATE`/`UPLOAD_EXPIRED`/`CONFLICT`·400 `UPLOAD_INVALID`는 메시지 표시 후 현재 결과 재조회(현재 결과 유지됨을 안내).
- 결과 행 표(`/rows`): 기간·시간대·권역·대여소 필터, 정렬·페이지, 열 권역·대여소 ID·이름·시간대·대여·반납·순유출·거치 용량.
- `download`만 없고 `apply`가 있으면 CSV 버튼 숨김. `view`만 있으면 업로드 폼 숨김.

**조치 요청 관리 `/admin/requests`, `/admin/requests/:id`**
- 목록: 상태·대여소 ID·대여소 이름·요청자·요청 기간 필터, 표(요청 ID, 대여소, 기간, 요청자, 상태, 요청 시각, 처리자, 처리 시각), 페이지, 쿼리스트링 유지.
- 상세: 대여소·기간·요청 당시 순유출·현재 결과 값·요청 사유·처리 결과·이력. `update` 있으면 상태 변경 폼: 다음 상태 선택(`allowed_next`만), 처리 사유(DONE·ON_HOLD 필수 표시), 재배치 참고 수량(0~999 선택), 저장 시 현재 `version` 포함. 409 → 메시지 + `current`로 상태 갱신, 입력 사유 유지. DONE이면 폼 숨김('완료된 요청입니다').

## 10. 테스트

### 10.1 backend pytest (`backend/tests/`, TEST_DATABASE_URL)

파일 분할(2026-12-06 실제 파일명으로 보완): `test_results_upload.py`(8.3·8.7 오류 행 CSV 포함), `test_results_analysis.py`(8.4·8.5), `test_inspection_requests.py`(8.6). xlsx는 10.2 스크립트 함수로 `tmp_path`에 생성합니다.

**업로드·반영 (8.3)**
1. 정상 6,998행 미리보기 → 201, VALID, 기간 07:00~10:00, row_count 6998, preview_rows 10행, `00102` 앞자리 0 유지, 활성 결과 변화 없음.
2. 반영 → APPLIED, `station_hourly` 6,998행, current 1건, 파일 보관.
3. 같은 파일 재업로드·반영 → `ALREADY_APPLIED`, 행 id 그대로(재사용), current의 upload_id·uploaded_at만 새 값, 이전 업로드 REPLACED·파일 삭제.
4. 행 순서·열 순서를 바꾼 파일(shuffled) → 동일 내용 판정(ALREADY_APPLIED).
5. 숫자 1개 바꾼 파일(changed) → APPLIED(reused_rows=false), 그 값만 변경, 행 수 동일·중복 없음.
6. 확장자 .csv → 400 `FILE_TYPE_NOT_ALLOWED`; 손상 파일 → `FILE_UNREADABLE`; result 시트 없음 → `SHEET_NOT_FOUND`; 헤더만 → `NO_DATA_ROWS`(field file); 열 누락 → `HEADER_INVALID`; 10MiB 초과 → `FILE_TOO_LARGE`. 모두 업로드 기록 없음·활성 결과 유지.
7. 행 오류 케이스별 code·row·column: numeric_id(`NUMERIC_ID`), period_mixed(`PERIOD_MIXED`), bad_datetime(`INVALID_DATETIME`), duplicate_key(`DUPLICATE_KEY`), net_mismatch, negative_count, blank_required(`REQUIRED`), unknown_station(`STATION_NOT_FOUND`), attr_conflict, hour_out_of_period, period_not_commute → 201 INVALID, can_apply false, 파일 삭제.
8. INVALID 업로드 apply → 400 `UPLOAD_INVALID`(row·field), 활성 결과 그대로.
9. datetime 객체 셀 파일, 숫자를 텍스트로 쓴 파일(text_numbers) → VALID, 문자열 셀 파일과 content_hash 같음.
10. raw_stations 비었을 때 → VALID + 경고 `RAW_STATIONS_EMPTY`.
11. 만료: uploaded_at을 25시간 전으로 바꾼 VALID → apply 409 `UPLOAD_EXPIRED`, 정리 후 EXPIRED·파일 삭제.
12. 이미 APPLIED 업로드 재apply → 409 `UPLOAD_STATE`.
13. 최신성: 업로드 A(먼저)·B(나중) 미리보기 → B 반영 → A 반영 → 409 `UPLOAD_STALE`, 활성은 B.
14. 저장 실패 모의(bulk insert 예외 주입) → 500, 이전 활성 결과·행 유지, 업로드 FAILED.
15. 권한: 비로그인 401, CSRF 없음 403, USER 403 `MENU_FORBIDDEN`, ADMIN(view만) 업로드 403 `FUNCTION_FORBIDDEN`·current 200, MID 200.
16. rows 목록: 필터·정렬·페이지, 활성 없음 → `result: null`.

**오류 행 CSV (8.7)**: BOM·헤더·행 수·`\r\n`, 0건 → 헤더만, 상한 초과 TRUNCATED 줄, download 없는 ADMIN 403, 없는 ID 404, Content-Disposition 파일명.

**분석 (8.4·8.5)** — 실제 6,998행 반영 후 0절 기대값
17. dashboard 전체: 대여 25,000, 순유출 +1,306, 반납 23,694, 대여소 2,643, 후보 300; hourly 3개 값; ranking 1위 `01167` +52, 동률은 station_id 오름차순.
18. hour=07: 대여 8,661, 순유출 +1,862, 후보 83. region_id 필터 시 KPI·차트·순위 모두 같은 조건.
19. 없는 대여소 ID 필터 → has_rows false, kpi null. 활성 결과 없음 → result null.
20. compare 기본(07 vs 08) → 1,862, −283, diff −2,145. 같은 값 400 `SAME_PERIOD`, 정각 아님 400, 범위 밖 400 `PERIOD_NOT_FOUND`, 형식 오류 400 `INVALID_DATETIME`.
21. period_start 형식 오류·활성 아닌 기간 400. hour=10 400.
22. stations: 기본 정렬 순유출 desc·동률 station_id, candidate_only=true total 300, 정렬 허용 외 400, 페이지.
23. 상세: 후보 대여소 reason 문자열, 시간대 행이 없는 대여소의 0 채움, 기간에 없는 대여소 has_rows false.
24. 권한: DASHBOARD 회수 시 403, periods는 셋 중 하나만 있어도 200.

**점검 요청 (8.6)**
25. 등록 201(RECEIVED, version 1, 이력 CREATE, 사본 값), 사유 공백 400, 501자 400, 활성 아닌 기간 400, 결과에 없는 대여소 404.
26. 같은 사용자·대여소·기간 미종결 중복 409 `DUPLICATE_REQUEST`; DONE 후 재등록 201; 다른 사용자는 201.
27. 내 목록은 본인 것만, 타인 요청 상세 403, 없는 ID 404, MY_REQUESTS 회수 403.
28. 관리자 전이 표 전체(허용·거부 409 `INVALID_TRANSITION`), DONE·ON_HOLD 사유 없음 400, version 불일치 409 `VERSION_CONFLICT` + `current`, 성공 시 version+1·handled_*·이력.
29. relocation_qty 범위(−1, 1000 → 400), null이면 기존 값 유지.
30. 권한: ADMIN_REQUESTS.update 회수 시 PUT 403·GET 200, STATIONS.create 회수 시 등록 403.
31. 동시성: 같은 요청을 같은 version으로 두 번 PUT → 하나 200, 하나 409.

### 10.2 `tools/make_test_xlsx.py` (8.2, D-014, 제출물 아님)

- xlsx 라이브러리: **`openpyxl>=3.1.5`가 `backend/pyproject.toml` 의존성에 있고 venv에 3.1.5 설치됨 → 설치 불필요.** pandas는 쓰지 않습니다.
- 실행: `cd backend && uv run python ../tools/make_test_xlsx.py --src ../datas/station_hourly.csv --out <경로.xlsx> [--case CASE] [--rows N] [--text-numbers] [--datetime-cells]`
  - `--src`: UTF-8(BOM 허용) CSV, 모든 값 문자열로 읽음. `--rows N`: 앞 N 데이터 행만(기본 전체).
  - `--out`: 출력 경로. 저장소 안이면 `backend/storage/` 아래만 허용(Git 제외). 기존 파일은 덮어씀.
  - 기본 셀 형식: ID·이름·일시는 **문자열 셀**, 정수 열은 숫자 셀. `--text-numbers`: 정수 열도 문자열. `--datetime-cells`: 일시 열을 `datetime` 셀(`number_format="yyyy-mm-dd hh:mm:ss"`).
  - 시트 이름 `result`, 1행 헤더는 원본 CSV 순서 그대로(실제 파일 재현).
- `--case` (기본 `valid`). 변형 대상 행은 데이터 1행째(Excel 2행) 또는 명시한 행.

| case | 내용 | 기대 |
|---|---|---|
| `valid` | 원본 그대로 | VALID |
| `shuffled` | 행 역순 + 열 순서를 요구사항 2절 순서로 | VALID, 동일 내용 |
| `changed` | 2행 checkout_count +1, net_outflow_count +1 | VALID, 내용 다름 |
| `numeric_id` | 2행 station_id를 숫자 셀(`00102`→102) | `NUMERIC_ID` |
| `period_mixed` | 3행 period_start를 `2026-06-02 07:00:00`, period_end `2026-06-02 10:00:00` | `PERIOD_MIXED` |
| `bad_datetime` | 2행 hour_start를 `2026-06-01T08:00:00` | `INVALID_DATETIME` |
| `blank_required` | 2행 station_name 빈 셀 | `REQUIRED` |
| `duplicate_key` | 2행을 복제해 끝에 추가 | `DUPLICATE_KEY` |
| `net_mismatch` | 2행 net_outflow_count +1 | `NET_MISMATCH` |
| `negative_count` | 2행 return_count −1(net 맞춤) | `NEGATIVE_COUNT` |
| `unknown_station` | 2행 station_id `99999` | `STATION_NOT_FOUND`(raw 적재 시) |
| `attr_conflict` | 같은 대여소 둘째 행 capacity +1 | `STATION_ATTR_CONFLICT` |
| `hour_out_of_period` | 2행 hour_start `2026-06-01 10:00:00` | `HOUR_OUT_OF_PERIOD` |
| `period_not_commute` | 모든 행 period_end를 +1시간 | `PERIOD_NOT_COMMUTE` |
| `missing_header` | hour_start 열 제거 | 400 `HEADER_INVALID` |
| `no_sheet` | 시트 이름 `Sheet1` | 400 `SHEET_NOT_FOUND` |
| `header_only` | 데이터 행 없음 | 400 `NO_DATA_ROWS` |

- pytest용 함수: `build_workbook(src_csv: Path, case: str = "valid", rows: int | None = None, text_numbers=False, datetime_cells=False) -> bytes`(xlsx 바이트). 테스트는 `importlib`로 `../tools/make_test_xlsx.py`를 불러 씁니다.
- 종료 코드: 성공 0, 인자·입력 오류 1(메시지 한국어). 비밀값을 읽지 않습니다(DB 접속 없음).

### 10.3 프런트 확인 (D-063 기능 오류만)

- `npm run build`·`npm run lint` 통과. 브라우저: 결과 없음 화면, 업로드 미리보기·오류 표시·반영·이미 반영됨, 대시보드 필터 변경 시 KPI·차트 동시 갱신, 순위 클릭 → 상세 조건 유지, 목록 복귀 시 조건 복원, 점검 요청 등록·중복 409, 관리자 상태 변경·409, 권한 없는 버튼 숨김, 콘솔 오류 없음.

## 11. 결정 목록 (2026-12-04 head_agent 확정, D-065 — 아래 권장안을 모두 채택, 본문이 기준)

| ID | 사항 | 선택지 | 권장안 |
|---|---|---|---|
| Q-1 | `result` 시트 헤더 순서. 실제 CSV 순서가 요구사항 2절 순서와 다름 | A 2절 순서와 정확히 일치(실제 파일 거부됨) · B 실제 CSV 순서와 일치 · C 이름 집합 일치, 순서 자유 | **C** — 요구사항은 '같은 헤더'를 요구하고 내용 비교에서 열 순서를 쓰지 않음(7.3). 실제 제공 파일을 거부하지 않음 |
| Q-2 | 기준 기간 형식 강제 | A 시작 07:00:00 + 길이 3시간 강제 · B 길이 3시간만 · C 시작<종료만 | **A** — 조회는 시작+3시간으로만 찾고(7.3) 시간대 필터가 07/08/09 고정(D-021). 다른 기간은 화면에서 조회 불가 |
| Q-3 | 같은 station_id의 이름·권역·용량이 행마다 다를 때 | A 오류 · B 경고 후 첫 행 값 사용 | **A** — 값을 조용히 고르지 않음(00 6절), 상세의 용량은 기준값 1개(7.5). 실데이터 0건 |
| Q-4 | 행 오류가 있을 때 미리보기 응답 | A 201 + `status: INVALID` + 오류 목록, 반영 시 400(row·field) · B 미리보기에서 바로 400 | **A** — 오류 행 CSV(D-025)는 업로드 ID가 필요하고, 미리보기에 오류 목록을 보여야 함(7.3·8절). 400+row/field는 반영 요청에서 충족 |
| Q-5 | 대여소·그룹에 일부 시간대 행이 없을 때(실데이터 727곳) | A 그 기간에 행이 있으면 없는 시간대는 0 · B '데이터 없음' | **A** — SYNCBOX는 이벤트 있는 그룹만 출력하므로 실제 0 |
| Q-6 | 시간대 필터 시 그 시간대 행이 없는 대여소 | A 목록 제외 · B 0으로 포함 | **A** — D-020 '결과에 없는 대여소는 목록 제외', 순위·후보에 영향 없음 |
| Q-7 | 타인 요청 상세 접근 | A 403 `FORBIDDEN` · B 404 | **A** — 요구사항 8절 '인증된 계정에 권한이 없으면 403' |
| Q-8 | 접수 → 완료/보류 직접 전환 | A 불가(검토 중 거쳐야 함) · B 허용 | **A** — D-042 문구 '접수→검토 중→완료/보류' |
| Q-9 | 재배치 참고 수량 범위·입력 시점 | A 0~999 정수, 모든 상태 변경에서 선택 입력, null은 유지 · B 완료 시만 | **A** — 운영자 참고값(5절), 보류에도 기록 가능 |
| Q-10 | 업로드 상한 | 크기 10 MiB · 행 50,000 (실파일 6,998행, CSV 약 1MB) | **10 MiB / 50,000행**(코드 상수, 필요 시 설정화) |
| Q-11 | 오류 행 CSV BOM | A BOM 포함 · B 없음 | **A** — Excel에서 한글이 깨지지 않음 |
| Q-12 | 미리보기·오류 목록 조회 권한 | A `apply` · B `view` | **A** — 미리보기는 반영 절차의 일부(5절 '반영 권한이 있는 관리자가 미리보기와 검증을 거쳐 저장') |
| Q-13 | `exported_at` | A 항상 NULL · B xlsx 문서 속성 `modified` 사용 | **A** — 문서 속성은 Excel 저장 시각이지 SYNCBOX 내보내기 시각이 아님('확인되는 경우에만') |
| Q-14 | 활성 결과 삭제·비활성 기능 | A 없음 · B 관리자 삭제 API | **A** — 요구사항에 없음 |
| Q-15 | 기간 비교에서 서로 다른 기간(다른 날짜)의 시간대 비교 | A 허용 · B 같은 기간 안만 | **A** — 7.3 '비교할 때는 시작 시각 두 개를 각각 선택', 길이는 1시간으로 같음 |
| Q-16 | 파일 수준 오류(헤더 등)의 업로드 기록·CSV | A 기록·CSV 없음(400 본문으로만) · B 업로드 ID 발급 + CSV | **A** — 행 단위 오류가 아니고 응답 errors로 충분 |
| Q-17 | 시간대 필터를 KPI에 적용 | A 적용(라벨에 범위 표시) · B KPI는 항상 07~10 | **A** — 4절 '같은 조건을 KPI·차트·표에 적용' |
| Q-18 | 409 응답의 현재 상태 반환 방식 | A 공통 오류 JSON에 `current` 필드 추가 · B 클라이언트가 재조회 | **A** — 8절 '409와 현재 상태를 반환'. 00_common 4절의 선택 필드 추가(다른 API 영향 없음) |
