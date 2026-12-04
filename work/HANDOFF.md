# 인계 (HANDOFF)

## 1. 마지막 갱신
2026-12-04 17:48 KST · head_agent. **사용자 지시(컨텍스트 50% 초과)로 진행 중 항목까지 마무리하고 인계합니다.** 0~7단계 완료, 8단계는 백엔드(8.2~8.7)까지 완료했습니다. 계약은 `docs/06_results.md`(D-065)입니다. 운영 기준: D-061(qa는 6.1에서만), D-062(개발 DB 쓰기·단계 진행은 개별 확인 없이), D-063(프런트 검사는 기능 오류만).

## 2. 진행 상태
- **실행 중인 에이전트·서버·예약: 없음.** 8000·5173·9222 포트 비어 있음 확인. 18:01 종료 예약은 사용자 지시로 취소함.
- 개발 DB `bike_reloc`: alembic head **`0005_raw_coord_scale`**(0006 미적용). 원본 2,789/25,000/25,000행. 사용자 `superadmin`(SUPER_ADMIN, D-064, 비밀번호는 사용자에게만 전달 — 문서에 기록하지 않음).
- 테스트: `cd backend && uv run pytest -q` → **288 passed**(head 재실행). frontend build·lint는 7단계 기준 통과(8단계 화면 미착수).
- 8단계 백엔드:
  - B1(8.2·8.3·8.7): 리비전 `0006_results`(테이블 6), `tools/make_test_xlsx.py`, 결과 업로드 API 7개, 오류 행 CSV(BOM), test_results_upload 40건. 실제 station_hourly 6,998행·2,643곳 반영 확인(테스트 DB).
  - B2(8.4~8.6): 분석 API 6개(periods·regions·dashboard·compare·stations·상세), 점검 요청 API 6개, test_results_analysis 7건·test_inspection_requests 7건. 기대값 일치(대여 25,000·반납 23,694·순유출 +1,306, 후보 300, 1위 01167 +52, 07시 +1,862 vs 08시 −283).
  - OpenAPI 경로 45개.

## 3. 변경 파일 (이번 세션 8단계)
| 경로 | 내용 |
|---|---|
| `backend/alembic/versions/0006_results.py`, `app/models/results.py` | 결과·점검 요청 테이블 6개 |
| `app/services/result_file.py`·`results.py`, `app/api/admin_results.py`, `app/schemas/results.py` | 업로드·반영·정리 |
| `app/services/analytics.py`, `app/api/analytics.py` | 분석 API |
| `app/services/inspection.py`, `app/api/requests.py` | 점검 요청 API |
| `app/core/errors.py`(extra/current), `schemas/common.py`, `deps.py`(require_any_permission), `constants.py`, `settings.py`(upload_root), `main.py`(라우터·expose_headers), `cli.py`(cleanup-uploads), `tests/conftest.py` | 공통 |
| `tools/make_test_xlsx.py` | CSV→xlsx, 오류 케이스 17종 |
| `docs/06_results.md` | 8단계 계약(D-065) |
| `readMe.Md` 5절 | 시드 실패 원인(`.env` SEED_ADMIN_PASSWORD 12자 미만)과 환경변수 우회 |

## 4. 미결·알려진 한계
- 사용자 결정이 필요한 미결: 없음.
- **루트 `.env`의 `SEED_ADMIN_PASSWORD`가 12자 미만**이라 시드 명령이 실패함(값은 열람하지 않고 검증 결과만 확인). 사용자에게 수정 권고함.
- B2 해석 사항(계약 보완 검토 대상):
  - 테스트 파일명이 docs/06 10.1절과 다름(`test_results_analysis.py`·`test_inspection_requests.py` ↔ `test_analytics.py`·`test_requests.py`) → 문서를 실제 이름에 맞출 것.
  - 대시보드·상세 `has_rows`는 시간대를 뺀 범위 기준(선택 시간대에만 행이 없으면 true + 값 0).
  - 분석·요청 API는 `response_model` 없이 dict 반환 → OpenAPI 200 스키마 비어 있음(선택 보강: `app/schemas/analytics.py`·`requests.py`).
  - 409 `current`를 INVALID_TRANSITION에도 포함. 동시 PUT 패배 측은 VERSION_CONFLICT 또는 CONFLICT.
- B1 해석 사항: 반영 재검증 실패는 `FILE_UNREADABLE`, xlsx는 메모리로 읽음(Windows 파일 잠금), 동시 최초 반영은 순서에 따라 200/409(활성 1개·중복 없음 보장).
- 실서버(uvicorn) 호출 확인 미실시(TestClient만).
- 이전 한계 유지: 원본 좌표 float 직렬화, 헤더 메뉴는 403 시에만 갱신, OpenAPI에 404·409 미등록, D-058 연쇄 무효 위임 '유효' 표시.

## 5. 주의
- **루트 `.env`는 절대 열람하지 않습니다**(D-019). 키는 `.env.example`에서 보고, 값은 `backend/app/core/settings.py`가 읽습니다. 출력은 "값 있음/없음", "접속 성공/실패"만 합니다. `SEED_ADMIN_EMAIL`은 `.env.example`에 추가하지 않습니다(D-050).
- **개발 DB(`bike_reloc`) 쓰기는 개별 확인 없이 진행합니다(D-062).** 외부 게시·설치·저장소 밖 삭제는 기존대로 확인합니다. 테스트 DB는 `bike_reloc_test`입니다. DB는 MariaDB 11.8.2(`innodb_snapshot_isolation=1`)입니다.
- 새 잠금 경로는 첫 `SELECT … FOR UPDATE` 직전에 `begin_locking(db)`를 호출합니다(docs/00 7절).
- Python은 항상 `uv run`을 씁니다(시스템 python은 Store 스텁). 작업 파일 편집용 Python은 `C:\Users\soldesk\AppData\Roaming\uv\python\cpython-3.12-windows-x86_64-none\python.exe -I`입니다. 여기에는 tzdata가 없으므로 KST 시각은 `date -u -d '+9 hours'`로 구합니다. Git Bash `date`는 UTC입니다.
- `alembic.ini`는 ASCII만 유지합니다(cp949 디코딩 오류 방지).
- 백엔드 버전: FastAPI 0.165, SQLAlchemy 2.1, Pydantic 2.14, Alembic 1.20. 경로 확인은 `app.openapi()`로 합니다.
- 실서버 검증 도구(스크래치패드, 재부팅 시 사라질 수 있음): `C:\Users\soldesk\AppData\Local\Temp\claude\6dafc4da622396fa\cd88c814-3ef5-4c6c-bdea-cbcfbf0f6045\scratchpad\`
  - `qa2_launcher.py`: 테스트 DB 연결 uvicorn. `cd backend && PYTHONPATH=. uv run python <경로>`로 실행합니다.
  - `fe_sim33`·`fe_sim43`: 화면 시뮬레이터. `qa4b_conc.py`: 동시성 검증.
- 알려진 한계와 개선 후보:
  - D-058 판정은 판정 시점의 위임자 역할을 기준으로 합니다.
  - 위임 목록에서 연쇄 무효(D-058)인 위임도 '유효'로 표시됩니다(API 필드 추가 필요).
- 미확인(6.2 브라우저 확인 대상): 화면 렌더링, 실서버의 409 `CONFLICT` 문구, 자기 역할 변경 후 메뉴 갱신.
- 제출 문서(7단계)에 넣을 것:
  - D-039 refresh token 방식이 요구사항 7.1 `Max-Age=28800`과 다르다는 점.
  - 로그인 화면 사진 출처: Wikimedia Commons “Bicycle-sharing station at Hangang bikeway 3.jpg”, 작성자 Sarang, 퍼블릭 도메인, https://commons.wikimedia.org/wiki/File:Bicycle-sharing_station_at_Hangang_bikeway_3.jpg
  - 재적재 방법.
- **운영 지침**(D-051~D-055, D-059):
  - 개발·검수·보완은 backend-dev/frontend-dev에 위임합니다. 검수·수정은 최대 2회차입니다.
  - 미해결 오류나 중대 결정은 보고 후 정지합니다.
  - 로그는 `work/AGENT_LOG.md`에 `[agent][YYYY-MM-DD HH:mm KST] 항목 - 성공여부 (토큰k) : 특이사항` 형식으로 남깁니다.
  - qa는 크리티컬 항목만 합니다.
  - **컨텍스트 40% 이상 소모 또는 5시간 토큰 한도 90% 이상 소모 시**, 도달했을 때만 중지·인계합니다.

## 6. 다음 할 일
1. 세션 시작 절차(CLAUDE.md 3절): 포트·DB 접속(성공/실패만) 확인.
2. **개발 DB 반영(D-062, 확인 없이 진행):** `cd backend && uv run alembic upgrade head`(0006) → `datas/station_hourly.csv`를 `tools/make_test_xlsx.py`로 xlsx 변환 → superadmin으로 `POST /api/admin/results/uploads` 미리보기·`apply` 반영(또는 서비스 함수 직접 호출). 기대: 6,998행, 대여소 2,643곳.
3. **8.3~8.7 화면(frontend-dev):** docs/06 9절. 결과 관리(업로드·미리보기·반영·오류 CSV 다운로드), 대시보드(KPI 2·차트 2·기간 비교, recharts 설치돼 있음), 대여소 목록·상세·점검 요청 등록, 내 점검 요청, 조치 요청 관리. `client.ts`에 multipart 업로드·Blob 다운로드 추가. 검증은 기능 오류만(D-063).
4. docs/06 보완: 10.1절 테스트 파일명, has_rows 해석, 409 current 범위 명시.
5. 8.8 제출 문서 갱신: readMe(결과 반영 방법·cleanup-uploads), docs/10~13(테이블 6·API 19 추가, 아키텍처 SYNCBOX 흐름 '대기'→구현).
6. 6.1과 같은 통합 qa는 D-061에 따라 6.1 범위에서만 — 8단계 완료 후 6.1 재실시 여부는 head_agent 판단(권장: 제출 전 1회).
