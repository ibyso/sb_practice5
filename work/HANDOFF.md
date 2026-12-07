# 인계 (HANDOFF)

## 1. 마지막 갱신
2026-12-07 16:14 KST · head_agent · soldesk PC 세션(오후, 2차). 컨텍스트 사용량이 높아 사용자 지시로 인계. 이번 세션은 **독립 QA(Codex 정적) 13건 타당성 검토 → 수정 태스크 생성(ROADMAP 9단계)**까지 했고 **소스 코드는 수정하지 않았습니다.** 서브에이전트를 생성하지 않았고, 실행 중인 서버·에이전트가 없습니다(8000·5173 미사용, MariaDB 3306 실행 중).

## 2. 현재 목표와 진행 상태
- **목표:** Codex 정적 QA에서 타당하다고 판정한 결함 7건(QA 1·3·6·7·8·10·11)을 수정한다. 수정 영역 밖 파일의 코드 수정은 최소화하고, 수정한 기능을 쓰는 다른 영역에 미치는 영향을 확인한다(사용자 지시, D-071).
- **완료:** ROADMAP 0~8단계와 6.3 통합 재검증(2026-12-06). 정적 QA 13건 타당성 검토(2026-12-07, 타당 10·부분 타당 3). 판정표는 `work/TASKS.md` T5 표와 `work/ROADMAP.md` 9절 각 원인 항목에 있습니다. 9단계 태스크 설계와 9.1 방식 A 확정도 끝났습니다.
- **미착수(착수 지시 대기):** ROADMAP 9.1~9.7(T5-1~T5-7). 설계(원인·방식·수정 파일·영향 확인·완료 기준)는 `work/ROADMAP.md` 9절에 있습니다.
- **보류:** QA 4번(두 탭이 동시에 refresh하면 `REUSE_DETECTED`로 세션 폐기). **기록만:** QA 2·5·9·12·13번(`work/TASKS.md` T5 표).
- **Codex 실제 실행 QA**(`qa_runs/20261207_1455/`, git 제외): 판정 "검증 미완료". PASS 480·FAIL 0·BLOCKED 12이고, 요약은 `QA_SUMMARY.md`에 있습니다.
- 환경(`DEV_LOC=soldesk`): 개발 DB `bike_reloc`는 `0006_results`(head)이고 결과는 미반영입니다. 원본 적재·계정 상태는 미확인입니다. 업로드용 파일 `backend/storage/station_hourly.xlsx`는 준비되어 있습니다.

## 3. 이번 세션 변경 (모두 미커밋)

| 경로 | 내용 |
|---|---|
| `work/TASKS.md` | T5 섹션 추가: 태스크 T5-1~T5-7, 보류·기록만 표(QA 2·4·5·9·12·13 판정) |
| `work/ROADMAP.md` | 9단계 추가(인덱스·9절 설계·현재 위치·진행 기록) |
| `work/DECISIONS.md` | D-071 추가(13건 처리 방침, 9.1 방식 A) |
| `work/HANDOFF.md`·`AGENT_LOG.md` | 인계 정리, head_agent 로그 1줄 |
| 루트 `독립 QA 결과.txt` | 사용자 파일(정적 QA 원문). **커밋 금지**, 사용자가 삭제 예정 |

- 직전 세션 변경(D-070 지침, `5a2b66c` push)은 `git show 5a2b66c --stat`으로 확인하세요.

## 4. 검증
- **정적 QA 검토 방법:** 코드와 계약 문서를 대조했습니다. 실행으로 재현한 것은 2건입니다.
  - QA 8: `_integer('1'*5000, …)`에서 `ValueError`가 발생합니다(Python 3.12.13, 자릿수 제한 4300).
  - QA 11: `StatusChange`가 `version=True`를 1로, `"2"`를 2로, `relocation_qty=1.0`을 1로 받아들입니다.
  - 나머지는 코드만 읽고 판단했으며 브라우저·API 실행으로는 확인하지 않았습니다(미확인).
- **미확인(유지):** 전체 pytest 288 재실행(이전부터 미결), 로그인 쿠키 `Max-Age` 브라우저 실측, 이 PC 개발 DB의 원본·계정 상태, REFRESH 24시간 실제 경과.
- **테스트 기준선(2026-12-06):** pytest 288, qa_api 297, qa_browser 73, 6.3 통합 재검증 375/375.
- **실서버 검증 스크립트 `tools/qa/`:** `backend/`에서 `PYTHONPATH=. uv run python ../tools/qa/<파일>`로 실행합니다. 테스트 DB와 `backend/storage/qa_uploads`에만 씁니다.

## 5. 미결·사용자 결정
1. **ROADMAP 9단계 착수 지시**(방식은 확정, 실행 지시만 남음).
2. Codex 실행 QA의 BLOCKED 12건 처리 방법(브라우저 E2E 대체 수단, DB 초기화 계열을 위한 빈 테스트 DB 사용 여부). 답을 받지 못했습니다.
3. 9.6을 진행하며 보고될 "다른 요청 스키마의 lax int·bool 필드" 목록의 수정 여부.
- 해결 시도 중인 미해결 오류는 없습니다. 이전 한계(D-058 연쇄 무효 위임이 '유효'로 표시됨, OpenAPI에 404·409 미등록)는 그대로입니다.

## 6. 다음 할 일 (우선순위)
1. 세션 시작 절차(`CLAUDE.md` 3절): 포트·DB 접속 확인(성공/실패만), `DEV_LOC` 7절 분기.
2. 사용자 착수 지시를 받으면 ROADMAP 9절대로 위임합니다. 백엔드(backend-dev)는 테스트 DB를 같이 쓰므로 **9.2 → 9.3 → 9.6 → 9.4 → 9.5 순서로 하나씩** 진행합니다. 9.1(frontend-dev, 방식 A)은 백엔드와 병렬로 진행할 수 있습니다. 지시문에는 9절 해당 항목과 공통 규칙(영역 밖 수정 최소화, 영향 확인 보고, 계약 변경이 필요하면 정지-결정, 검수 2회 한도)을 넣습니다.
3. 각 태스크가 끝나면 head_agent가 완료 기준 명령을 1회 재실행하고, diff가 지정 파일 범위 안인지 확인합니다. 그다음 9.7 통합 검증(qa-verifier, D-069)을 진행합니다.
4. docs/01·04·05·06의 문구를 고치면 `tools/copy_submission.py`로 `submission/`에 다시 복사합니다.
5. 커밋·push는 사용자 지시가 있을 때만 합니다. `독립 QA 결과.txt`는 커밋하지 않습니다.

**참조:** 태스크 설계 `work/ROADMAP.md` 9절 · 판정 표 `work/TASKS.md` T5 · 결정 `work/DECISIONS.md` D-061~D-071 · 계약 `docs/00~06`, `docs/11_api_spec.md` · 에이전트 정의 `.claude/agents/`

**운영 규칙:**
- 역할 분리·로그·중지 기준은 `.claude/guides/ORCHESTRATION.md` 13·14절, codex-agent·qa-verifier 운용은 15절(D-068·D-069·D-070)에 있습니다.
- Codex QA: `work/QA_TASKS.md` 지시서, 산출물은 `qa_runs/<YYYYMMDD_HHMM>/`(git 제외), 결과는 그대로 사용자에게 전달합니다.
- 결정 사항은 `work/DECISIONS.md` D-061~D-071을 봅니다.
- `.env`는 열람하지 않습니다(설정 적용값 확인은 settings 코드로 해당 값만 출력).
- 백엔드는 `uv run`으로 실행하고, `alembic.ini`는 ASCII만 씁니다.
- 새 잠금 경로는 `begin_locking(db)`로 시작합니다(docs/00 7절).
- 제출 문서는 원본(루트 `readMe.Md`, `docs/10~13`)을 먼저 고치고 `cd backend && uv run python ../tools/copy_submission.py`로 `submission/`에 다시 복사합니다(readMe 12.1절).
- soldesk PC의 시스템 `python`은 WindowsApps 스텁이라 실행되지 않습니다. 편집 스크립트는 `backend/.venv/Scripts/python.exe -I` 또는 7절 경로를 씁니다.

## 7. 개발 환경 분기 (DEV_LOC, 2026-12-06 추가)
- **구분 키:** 루트 `.env`의 `DEV_LOC`(`soldesk` | `etc`)입니다. 키 설명은 `.env.example`에 있습니다.
- **판별 방법:** `.env`를 열람하지 않으므로 값을 직접 읽지 않습니다. 사용자가 알려 준 값을 우선하고, 없으면 `echo $USERPROFILE`의 사용자명이 `soldesk`이면 `soldesk`, 그 밖이면 `etc`로 봅니다.

| 항목 | `DEV_LOC=soldesk` (기존 PC) | `DEV_LOC=etc` (그 밖의 PC, 예: 현재 `ibyso` PC) |
|---|---|---|
| 작업 파일 편집용 Python | `C:\Users\soldesk\AppData\Roaming\uv\python\cpython-3.12-windows-x86_64-none\python.exe -I` (tzdata 없음 → KST는 `date -u -d '+9 hours'`) | `%APPDATA%\uv\python\cpython-3.12-windows-x86_64-none\python.exe -I` (해당 PC의 uv 관리형 Python) |
| 실서버 검증 도구 | `tools/qa/` 4개 공통(D-066). 이전 스크래치 도구(`qa2_launcher.py` 등)는 쓰지 않습니다 | `tools/qa/` 4개(`qa_common`·`qa_schema`·`qa_api`·`qa_browser`, 4절) |
| MariaDB 데이터·설정 | 기존 PC 설치 기본값 | 현재 PC: datadir `D:\DB`, 설정 `D:\DB\my.ini` (`work/SETUP_NEW_PC.md` 1절) |
| 개발 DB 상태 | 2026-12-07: alembic `0006_results`(head) 적용 완료. 결과 미반영, 원본·계정 미확인 → readMe 6·7절대로 확인·반영 필요(업로드 파일 `backend/storage/station_hourly.xlsx` 준비됨) | 현재 PC: `0006_results`, 결과 반영 완료 |
| 6절 진행 시작점 | 6절 2~4번(사용자 지시 대기) | 6절 2·4번(사용자 지시 대기) |

- `C:\Users\soldesk\...` 경로는 `DEV_LOC=soldesk`일 때만 사용합니다.
- 공통 사항(6절 운영 규칙)은 두 환경 모두 같습니다.
