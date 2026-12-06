# 인계 (HANDOFF)

## 1. 마지막 갱신
2026-12-06 16:35 KST · head_agent · 6.3 통합 재검증 완료(375/375), 문서 상태 표기 정리 완료. 3절 변경은 사용자 지시로 `main`에 커밋·push 완료. 실행 중인 에이전트·서버 없음(8000·5173·9222 비어 있음).

## 2. 진행 상태
- **ROADMAP 0~8단계와 6.3 제출 전 통합 재검증 완료(2026-12-06).** 남은 것은 사용자 지시에 따른 커밋·push입니다. 현재 위치는 `work/ROADMAP.md` 9행, 작업 상태는 `work/TASKS.md`(T4 전부 ✅)에 있습니다.
- 환경(`DEV_LOC=etc`, ibyso PC): MariaDB 11.8.2(서비스 `MariaDB`, 3306). alembic은 개발·테스트 DB 모두 `0006_results`(head)입니다.
- 개발 DB에는 원본 2,789/25,000/25,000행과 station_hourly 6,998행·2,643곳이 반영돼 있습니다. 계정은 `superadmin` 1명입니다. 상세는 `work/SETUP_NEW_PC.md` 1·2절에 있습니다.
- 다른 PC는 7절 분기를 따릅니다.

## 3. 이번 세션 변경 (2026-12-06 오후, 커밋·push 완료, 브랜치 `main`)
직전 세션 변경(8단계 화면·8.8 문서)은 커밋 `649f0c0`으로 `main`에 들어가 push됐습니다.

| 경로 | 내용 |
|---|---|
| `docs/06_results.md` | 계약 차이 3건 보완(5절) |
| `tools/qa/qa_common.py`·`qa_schema.py`·`qa_api.py`·`qa_browser.py` (신규) | 실서버 검증 스크립트(D-066, 4개 유지는 사용자 결정) |
| `readMe.Md` | `tools/` 설명에 `qa/` 추가 |
| `.claude/agents/qa-verifier.md`, `.claude/guides/VERIFICATION.md` | qa 스크립트 위치 `tools/qa/` 허용·기재 |
| `work/DECISIONS.md` | D-066 추가 |
| `work/ROADMAP.md`·`TASKS.md` | 6.3 추가·완료, 오래된 상태 표기 정리(2~7절 제목, 0.10, 2.3, 8단계 인덱스, T0-7, T4 '브라우저 미확인') |
| `work/HANDOFF.md`·`AGENT_LOG.md` | 인계·로그 |

## 4. 검증 (2026-12-06 6.3 통합 재검증, D-066)
- **qa-verifier 결과: 375건 전부 통과, 결함 0** — A 회귀 3 · B 스키마 2 · C OpenAPI 5 · D API 실호출 292 · E 화면 73. head 재실행: pytest **288 passed**, build·lint 통과.
- **테스트 기준선:** backend pytest 288, qa_api 297(C+D), qa_browser 73.
- **실서버 검증 스크립트 `tools/qa/`** (`backend/`에서 `PYTHONPATH=. uv run python ../tools/qa/<파일>`): `qa_common.py`(공통: 테스트 DB 가드·초기화·역할 계정·uvicorn), `qa_schema.py`(B), `qa_api.py`(C·D, `--serve-only`로 서버만), `qa_browser.py`(E, 먼저 `qa_api.py --serve-only`와 `npm run dev`). 모두 테스트 DB·`backend/storage/qa_uploads`만 씁니다(루트 `.env`의 `TEST_DATABASE_URL` 필요).
- **미확인(실서버에서는 미실시, pytest로만 확인):** REFRESH 30분 유휴 만료 실제 경과, 동시 PUT·동시 반영 409 `CONFLICT`, 저장 실패 500·FAILED, 메뉴 비활성·권한 회수. 화면에서 `UPLOAD_STATE`·`UPLOAD_EXPIRED` 안내 문구와 오류 표 '더 보기'(API로는 확인).
- **검증 제외:** mermaid 렌더링(D-066).
- 테스트 DB `bike_reloc_test`는 head이며 QA 데이터가 남아 있습니다(스크립트 실행 시 다시 초기화). 개발 DB는 쓰지 않았습니다.

## 5. 미결·사용자 결정
- **사용자 결정 대기:**
  1. 다음 개발 범위 미정 — 2026-12-06 후보 제시(한계 보완·D-003 추가 기능), 사용자는 문서 정리만 선택. 다른 후보는 답을 받지 않았습니다.
- 사용자 결정 완료(2026-12-06): `tools/qa/` 스크립트 4개 유지, mermaid 렌더링 검증 제외(D-066).
- 커밋·병합·push 완료(2026-12-06 15:35, `main` = `origin/main` = `649f0c0`). `setup/new-pc` 로컬 브랜치는 같은 커밋으로 남아 있습니다.
- **계약과 코드 차이 3건 정리 완료(2026-12-06, docs/06만 수정, 코드 변경 없음):**
  1. `open_key`: docs/06 1.6절을 SMALLINT로 정정(적용된 0006 마이그레이션 기준).
  2. 관리자 목록 inner join: `requested_by` NOT NULL FK(RESTRICT)·회원 삭제 API 없음 → 빠지는 요청 없음을 7.2절 DTO 항목에 명시. join은 `requester` 필터 때문에 유지.
  3. 경로 파라미터: docs/06 3절에 `{id}`는 표기용, 실제 `{upload_id}`·`{req_id}`라고 명시.
- 이전 한계는 유지합니다(D-058 연쇄 무효 위임 '유효' 표시, OpenAPI에 404·409 미등록 등).

## 6. 다음 할 일
1. 세션 시작 절차(`CLAUDE.md` 3절): 포트·DB 접속(성공/실패만)을 확인하고, `DEV_LOC`에 따라 7절 분기를 적용합니다.
2. ✅ **통합 qa(ROADMAP 6.3, D-061·D-066):** 2026-12-06 완료(4절). 재검증은 `tools/qa/` 스크립트로 합니다(설치 불필요, playwright 설치 금지).
3. ✅ 문서 상태 표기 정리(2026-12-06).
4. ✅ 3절 변경 커밋·push(2026-12-06 사용자 지시). 이후 커밋·push도 사용자 지시 시에만.
5. 계획된 개발 항목 없음. 후보(사용자 선택 시 착수): 알려진 한계 보완(D-058 연쇄 무효 위임 '유효' 표시, OpenAPI 404·409 등록), D-003에서 제외한 추가 기능.

**운영 규칙:**
- 역할 분리·로그·중지 기준은 `.claude/guides/ORCHESTRATION.md` 13·14절에 있습니다.
- 결정 사항은 `work/DECISIONS.md` D-061~D-066을 봅니다.
- `.env`는 열람하지 않습니다.
- 백엔드는 `uv run`으로 실행하고, `alembic.ini`는 ASCII만 씁니다.
- 새 잠금 경로는 `begin_locking(db)`로 시작합니다(docs/00 7절).
- 제출 문서 메모는 readMe에 반영돼 있습니다. D-039와 요구사항 7.1의 차이는 인증 쿠키 절, 사진 출처는 이미지 출처 절, 재적재는 7.5절에 있습니다.

## 7. 개발 환경 분기 (DEV_LOC, 2026-12-06 추가)
- **구분 키:** 루트 `.env`의 `DEV_LOC`(`soldesk` | `etc`)입니다. 키 설명은 `.env.example`에 있습니다.
- **판별 방법:** `.env`를 열람하지 않으므로 값을 직접 읽지 않습니다. 사용자가 알려 준 값을 우선하고, 없으면 `echo $USERPROFILE`의 사용자명이 `soldesk`이면 `soldesk`, 그 밖이면 `etc`로 봅니다.

| 항목 | `DEV_LOC=soldesk` (기존 PC) | `DEV_LOC=etc` (그 밖의 PC, 예: 현재 `ibyso` PC) |
|---|---|---|
| 작업 파일 편집용 Python | `C:\Users\soldesk\AppData\Roaming\uv\python\cpython-3.12-windows-x86_64-none\python.exe -I` (tzdata 없음 → KST는 `date -u -d '+9 hours'`) | `%APPDATA%\uv\python\cpython-3.12-windows-x86_64-none\python.exe -I` (해당 PC의 uv 관리형 Python) |
| 실서버 검증 도구 | `tools/qa/` 4개 공통(D-066). 이전 스크래치 도구(`qa2_launcher.py` 등)는 쓰지 않습니다 | `tools/qa/` 4개(`qa_common`·`qa_schema`·`qa_api`·`qa_browser`, 4절) |
| MariaDB 데이터·설정 | 기존 PC 설치 기본값 | 현재 PC: datadir `D:\DB`, 설정 `D:\DB\my.ini` (`work/SETUP_NEW_PC.md` 1절) |
| 개발 DB 상태 | 2026-12-04 기록: alembic `0005`, 결과 미반영(미확인) → `uv run alembic upgrade head` 후 readMe 7절대로 결과 반영 필요 | 현재 PC: `0006_results`, 결과 반영 완료 |
| 6절 진행 시작점 | 위 DB 반영 후 6절 5번(사용자 지시 대기) | 6절 5번(사용자 지시 대기) |

- `C:\Users\soldesk\...` 경로는 `DEV_LOC=soldesk`일 때만 사용합니다.
- 공통 사항(6절 운영 규칙)은 두 환경 모두 같습니다.
