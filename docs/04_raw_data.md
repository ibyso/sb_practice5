# 04 · 별도 데이터 관리 (원본 CSV 적재·조회)

- 작성 2026-12-04 · head_agent. 뒤 절이 앞 절보다 우선. 근거: D-027, 요구사항 2·5·7.3절(로컬 DB 테이블과 원본 조회 필터).

## 1. DB

### `raw_import_files`
| 컬럼 | 타입 | 비고 |
|---|---|---|
| id | BIGINT PK | 입력 파일 ID |
| file_kind | VARCHAR(20) | `STATIONS`/`CHECKOUTS`/`RETURNS` |
| file_name | VARCHAR(200) | 예 `master.csv` |
| sha256 | CHAR(64) | 파일 해시 |
| row_count | INT | 데이터 행 수 |
| loaded_at | DATETIME | 적재 시각 KST |

### `raw_stations`
| 컬럼 | 타입 | 비고 |
|---|---|---|
| id | BIGINT PK | |
| import_file_id | BIGINT FK→raw_import_files | |
| source_row_no | INT | CSV 행 번호(헤더=1, 첫 데이터=2) |
| loaded_at | DATETIME, INDEX | 날짜 필터(적재일) |
| station_id | VARCHAR(20) NOT NULL, UNIQUE(import_file_id, station_id), INDEX | 문자열, 앞자리 0 보존 |
| station_name | VARCHAR(100) NOT NULL | |
| region_id | VARCHAR(50) NOT NULL, INDEX | |
| region_name | VARCHAR(50) NOT NULL | |
| capacity | INT NOT NULL | 양의 정수 |
| latitude | DECIMAL(17,15) NULL | 원본 소수 최대 15자리 그대로 저장(D-060, 리비전 0005) |
| longitude | DECIMAL(18,15) NULL | 원본 소수 최대 15자리 그대로 저장(D-060, 리비전 0005) |

### `raw_bike_checkouts`, `raw_bike_returns` (같은 구조)
| 컬럼 | 타입 | 비고 |
|---|---|---|
| id | BIGINT PK | |
| import_file_id | BIGINT FK | |
| source_row_no | INT | |
| loaded_at | DATETIME | |
| event_id | VARCHAR(40) NOT NULL, INDEX (UNIQUE 아님) | |
| station_id | VARCHAR(20) NOT NULL, INDEX | `raw_stations.station_id`와 업무 키 관계(FK 없음, 테이블 정의서에 기록) |
| event_at | DATETIME NOT NULL, INDEX | |
| event_type | VARCHAR(10) NOT NULL | 원본 값 그대로 |
| updated_at | DATETIME NOT NULL, INDEX | |

## 2. 적재 스크립트 `tools/load_raw.py`

- 실행: `cd backend && uv run python ../tools/load_raw.py --data-dir ../datas [--replace]` (`DATABASE_URL` 사용, 비밀값 출력 금지)
- 테스트 DB 적재 예: `cd backend && uv run python ../tools/load_raw.py --data-dir ../datas --use-test-db` → `TEST_DATABASE_URL`의 테스트 DB(`bike_reloc_test`)에 적재. `TEST_DATABASE_URL`이 비어 있으면 `TEST_DATABASE_URL 이 설정되지 않았습니다.`, DB 이름이 `DATABASE_URL`(개발 DB)과 같으면 `TEST_DATABASE_URL 이 개발 DB 와 같습니다. 적재하지 않습니다.`를 출력하고 적재 없이 종료 코드 1.
- 대상: `master.csv`→STATIONS, `events_checkout.csv`→CHECKOUTS, `events_return.csv`→RETURNS. `events_update.csv`는 적재하지 않음.
- UTF-8(BOM 허용), `csv` 모듈, 모든 값은 문자열로 읽은 뒤 검증해 변환.
- 헤더가 02절 규격과 정확히 같지 않으면 해당 파일 적재 중단.
- 값 검증 실패(필수 공백, 정수·소수·일시 형식, 좌표 한쪽만, 범위) → **그 파일은 적재하지 않고** 행 번호·열·사유를 최대 20건 출력 후 종료 코드 1. 값을 고쳐서 넣지 않습니다.
- 소수 형식(좌표): `-?숫자[.숫자]`, 위도 정수부 2자리·경도 정수부 3자리 이내, **소수 15자리 이내**(D-060). 넘으면 반올림하지 않고 `소수 자릿수가 허용 범위(정수 N자리·소수 15자리)를 넘습니다.`로 거부. 범위는 위도 -90~90, 경도 -180~180.
- 같은 sha256이 이미 적재돼 있으면 건너뜀(`[건너뜀]`, 종료 코드에 영향 없음). 같은 file_kind로 **sha256이 다른** 파일이 이미 적재돼 있으면 `--replace` 없이는 **거부**: 그 파일은 적재하지 않고 `[실패] <종류> <파일>: 오류 1건` 아래 `같은 종류의 다른 파일이 이미 적재돼 있습니다. 교체하려면 --replace 를 사용하세요.`를 출력, 종료 코드 1(다른 종류 파일은 각자 처리). `--replace`면 해당 file_kind의 기존 행과 파일 기록을 지운 뒤 다시 적재. 한 파일 = 한 트랜잭션, 1,000행 단위 bulk insert.
- 동시 실행: 같은 file_kind의 '기존 적재본 확인 → 적재 → 커밋'은 종류별 DB 이름 잠금(`GET_LOCK('load_raw:<DB 이름>:<file_kind>')`)으로 직렬화합니다(스키마 변경 없음). 늦게 온 쪽은 잠금을 기다린 뒤 위 규칙(건너뜀·거부·`--replace` 교체)대로 처리되므로 같은 종류의 적재본은 1건만 남습니다. 60초(`LOCK_TIMEOUT_SECONDS`) 안에 잠금을 얻지 못하면 그 파일은 적재하지 않고 `[실패] <종류> <파일>: 오류 1건` 아래 `다른 적재가 진행 중이라 …초 안에 <종류> 적재 잠금을 얻지 못했습니다. 잠시 후 다시 실행하세요.`를 출력, 종료 코드 1(다른 종류 파일은 각자 처리).
- 기대 결과: STATIONS 2,789행, CHECKOUTS 25,000행, RETURNS 25,000행.

## 3. API (권한: `ADMIN_RAW.view`)

| 메서드·경로 | 설명 |
|---|---|
| `GET /api/admin/raw/files` | → `[{id, file_kind, file_name, row_count, loaded_at}]` (현재 적재본, file_kind 순서는 STATIONS → CHECKOUTS → RETURNS 고정) |
| `GET /api/admin/raw/stations` | 필터: `date_from`, `date_to`(loaded_at 기준), `station_id`(일치), `station_name`(부분), `region_id`(일치), `region_name`(부분), `capacity_min/max`, `latitude_min/max`, `longitude_min/max`. sort 허용: station_id(기본 asc), station_name, region_name, capacity |
| `GET /api/admin/raw/checkouts`, `GET /api/admin/raw/returns` | 필터: `date_field`=`event_at`(기본)\|`updated_at`, `date_from`, `date_to`, `event_id`(일치), `station_id`(일치), `event_type`(일치). sort 허용: event_at(기본 asc), updated_at, event_id, station_id |

- 응답: 00_common 5절 페이지 형식 + `file: {file_name, loaded_at, row_count}|null`. 항목에 `source_row_no`, `loaded_at` 포함. 좌표·용량은 숫자, 빈 좌표는 null.
- 일시 형식·범위 오류 400(00_common 3절). 최소 > 최대이면 400 `INVALID_RANGE`.
- 적재된 데이터가 없으면 `items: [], total: 0, file: null` (프런트는 '적재된 원본 데이터가 없습니다' 표시).

## 4. 계약 보완 (2026-12-04, 앞 절보다 우선)

- 원본 조회 항목에 **`id`(문자열)** 를 포함합니다. 항목 필드: stations `{id, source_row_no, loaded_at, station_id, station_name, region_id, region_name, capacity, latitude|null, longitude|null}`, events `{id, source_row_no, loaded_at, event_id, station_id, event_at, event_type, updated_at}`.
