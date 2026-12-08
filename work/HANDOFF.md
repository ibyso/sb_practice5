# 인계 (HANDOFF)

## 1. 마지막 갱신
2026-12-08 15:40 KST · head_agent · soldesk PC 세션. 10·11단계(T6·T7) 완료·커밋·push. 실행 중인 서버·에이전트 없음(8000·5173 미사용 확인). 아래 2·5·6절을 이 시점으로 갱신했고, 나머지는 직전 인계(2026-12-07) 내용입니다.

이전 기록: 2026-12-07 17:50 KST · head_agent · soldesk PC 세션(오후, 3차). 사용자 지시로 인계합니다. 이번 세션에서 **ROADMAP 9단계(독립 QA 결함 수정 T5-1~T5-7)를 완료**하고 커밋·push(`ecaa1ca`)했습니다. 이어서 후속 4건에 대한 사용자 결정(D-072)을 받아 **10단계 태스크(T6)를 설계**했고, 구현은 다음 세션에서 시작합니다. 실행 중인 서버나 에이전트는 없습니다(8000·5173 미사용, MariaDB 3306 실행 중).

## 2. 현재 목표와 진행 상태
- **2026-12-08 갱신:** ROADMAP 10단계(T6)와 11단계(T7, 주소 page 비표준 값 1페이지, D-075)를 **완료하고 커밋·push**했습니다. 결과는 ROADMAP 10·11절 표에 있습니다. 앞자리 0 정수 거부(D-074), Codex BLOCKED 12건 무시(D-073)를 결정했습니다. 새 실서버 검증 스크립트 `tools/qa/qa_t6.py`·`qa_t7_page.py`(테스트 DB 초기화 안 함, qa_browser 이후 실행)를 추가했습니다. 다음 작업은 사용자 지시 대기입니다.
- **완료:** ROADMAP 0~11단계. 테스트 기준선은 pytest 425, qa_api 297, qa_browser 73, qa_t6 실패 0, qa_t7_page 48/48이고 qa_schema는 일치합니다(2026-12-08).
- **보류:** QA 4번(두 탭이 동시에 refresh하면 `REUSE_DETECTED`로 세션 폐기). **기록만:** QA 2·5·9·12·13번(`work/TASKS.md` T5 표).
- 환경(`DEV_LOC=soldesk`): 개발 DB `bike_reloc`는 `0006_results`(head)이고 결과는 미반영입니다. 원본 적재와 계정 상태는 미확인입니다. 테스트 DB에는 9.7 검증 데이터가 남아 있으며, pytest와 `tools/qa`가 매번 초기화합니다.

## 3. 이번 세션 변경
- `ecaa1ca`(push 완료): 9단계 코드·테스트·docs/01·04·05·06·10·13·submission 02·05, `work/` 로그. 자세한 목록은 `git show ecaa1ca --stat`으로 확인합니다.
- 그 뒤 인계 커밋: `work/DECISIONS.md` D-072, `work/TASKS.md` T6, `work/ROADMAP.md` 10절(9절 설계 본문은 요약으로 압축, 원문은 `5afcfbb`), 이 문서.
- 루트 `독립 QA 결과.txt`는 사용자 파일입니다. **커밋하지 않습니다.** 사용자가 삭제할 예정입니다.

## 4. 검증
- 9단계 태스크마다 head_agent가 전체 pytest를 다시 실행했습니다(마지막 317 passed, 약 3분). 프런트 build·lint도 다시 실행했고, 매번 diff가 지정 파일 범위 안인지 확인했습니다.
- 9.7 통합 검증(qa-verifier) 결과는 PASS 23·FAIL 1입니다. FAIL 1건은 기존 결함인 만료 안내 누락이고, 10.1로 넘겼습니다.
  - 실서버에서 9.1을 확인했습니다. 쿠키 하나를 지운 상태에서는 refresh 후 요청이 성공했고, 동시 요청에서도 refresh는 1회만 나갔습니다.
  - 9.2~9.6은 동시성 스모크로 확인했고 500은 0건이었습니다.
  - `load_raw` 별도 프로세스 동시 실행도 확인했습니다.
- **미확인(유지):** 로그인 쿠키 `Max-Age` 브라우저 실측, 이 PC 개발 DB의 원본·계정 상태, REFRESH 24시간 실제 경과, 만료 안내 경합의 프로덕션 빌드 재현 여부.
- **실서버 검증 스크립트 `tools/qa/`:** `backend/`에서 `PYTHONPATH=. uv run python ../tools/qa/<파일>`로 실행합니다. 테스트 DB와 `backend/storage/qa_uploads`에만 씁니다. 브라우저는 headless Chrome+CDP 방식입니다(Playwright 아님).

## 5. 미결·사용자 결정
1. (범위 밖, 기록만) 폼 입력 2곳 `PermissionsPage.tsx`(sort_order)·`RequestDetailPage.tsx`(qty)가 `05`를 5로 받아들임(요청 본문 숫자라 D-074 대상 아님).
2. 참고: 10.2의 "DELETE 0행이면 기록 생략" 경로는 스냅샷 격리 끔 조건의 pytest로만 확인했습니다(실서버는 기본값 켬이라 409로 처리됨).
- 이전부터 남은 한계(D-058 연쇄 무효 위임이 '유효'로 표시됨, OpenAPI에 404·409 미등록)는 그대로입니다.

## 6. 다음 할 일 (우선순위)
1. 세션 시작 절차(`CLAUDE.md` 3절): 포트와 DB 접속을 확인합니다(성공/실패만, 예: `cd backend && uv run alembic current`).
2. 사용자 지시 대기(10·11단계는 커밋·push 완료).
3. 새 작업은 ROADMAP에 단계를 추가해 설계한 뒤 위임합니다.
4. docs/10~13이나 readMe를 고치면 `cd backend && uv run python ../tools/copy_submission.py`로 `submission/`에 다시 복사합니다. 복사 대상은 readMe·docs/10~13뿐이고, docs/00~06은 대상이 아닙니다.
5. 커밋·push는 사용자 지시가 있을 때만 합니다.

**참조:** 태스크 설계 `work/ROADMAP.md` 10절 · 태스크 표 `work/TASKS.md` T6 · 결정 `work/DECISIONS.md` D-061~D-072 · 계약 `docs/00~06`, `docs/11_api_spec.md` · 에이전트 정의 `.claude/agents/`

**운영 규칙:**
- 역할 분리·로그·중지 기준은 `.claude/guides/ORCHESTRATION.md` 13·14절에, codex-agent·qa-verifier 운용은 15절(D-068·D-069·D-070)에 있습니다.
- 서브에이전트 로그 `work/AGENT_LOG.md`의 토큰은 완료 알림의 사용량으로 head_agent가 채웁니다.
- `.env`는 열람하지 않습니다(설정 적용값 확인은 settings 코드로 해당 값만 출력).
- 백엔드는 `uv run`으로 실행하고, `alembic.ini`는 ASCII만 씁니다. 새 잠금 경로는 `begin_locking(db)`로 시작합니다(docs/00 7절).
- soldesk PC의 시스템 `python`은 WindowsApps 스텁이라 실행되지 않습니다. 편집 스크립트는 7절 경로의 Python에 `-I`를 붙여 씁니다.

## 7. 개발 환경 분기 (DEV_LOC, 2026-12-06 추가)
- **구분 키:** 루트 `.env`의 `DEV_LOC`(`soldesk` | `etc`)입니다. 키 설명은 `.env.example`에 있습니다.
- **판별 방법:** `.env`를 열람하지 않으므로 값을 직접 읽지 않습니다. 사용자가 알려 준 값을 우선하고, 없으면 `echo $USERPROFILE`의 사용자명이 `soldesk`이면 `soldesk`, 그 밖이면 `etc`로 봅니다.

| 항목 | `DEV_LOC=soldesk` (기존 PC) | `DEV_LOC=etc` (그 밖의 PC, 예: `ibyso` PC) |
|---|---|---|
| 작업 파일 편집용 Python | `C:\Users\soldesk\AppData\Roaming\uv\python\cpython-3.12-windows-x86_64-none\python.exe -I` (tzdata 없음 → KST는 `date -u -d '+9 hours'`) | `%APPDATA%\uv\python\cpython-3.12-windows-x86_64-none\python.exe -I` |
| 실서버 검증 도구 | `tools/qa/` 4개 공통(D-066) | 같음 |
| MariaDB 데이터·설정 | 기존 PC 설치 기본값(11.8.2, `innodb_snapshot_isolation=1`) | datadir `D:\DB`, 설정 `D:\DB\my.ini` (`work/SETUP_NEW_PC.md` 1절) |
| 개발 DB 상태 | `0006_results`(head), 결과 미반영, 원본·계정 미확인 → 필요 시 readMe 6·7절대로 확인·반영(업로드 파일 `backend/storage/station_hourly.xlsx`) | `0006_results`, 결과 반영 완료 |

- `C:\Users\soldesk\...` 경로는 `DEV_LOC=soldesk`일 때만 사용합니다.
