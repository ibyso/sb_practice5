# 인계 (HANDOFF)

## 1. 마지막 갱신
2026-12-07 12:15 KST · head_agent · soldesk PC 세션. 제출 폴더 `submission/` 구성, 아키텍처 구성도 갱신, 세션 만료 8시간·refresh 24시간(D-067), codex-agent 운용 규칙(D-068·D-069) 반영. 3절 변경은 사용자 지시로 `main`에 커밋·push했습니다. 서버 8000·5173은 종료했습니다(실행 중인 서버·에이전트 없음).

## 2. 진행 상태
- **ROADMAP 0~8단계와 6.3 통합 재검증 완료(2026-12-06).** 이번 세션은 ROADMAP 밖의 사용자 지시 작업(제출 폴더·세션 만료 수치·운용 규칙)만 했습니다. 계획된 개발 항목은 없습니다.
- 환경(`DEV_LOC=soldesk`, 이 PC): MariaDB 3306 실행 중. 개발 DB `bike_reloc`를 2026-12-07 `0005` → **`0006_results`(head)**로 올렸습니다(D-062).
- 이 PC 개발 DB의 원본 적재·계정 상태는 확인하지 않았습니다(미확인). **SYNCBOX 결과는 아직 반영하지 않았습니다.** 업로드용 파일 `backend/storage/station_hourly.xlsx`는 만들어 두었습니다(readMe 7.2절대로 `/admin/results`에서 업로드·반영).
- 루트 `.env`의 `ACCESS_TOKEN_MINUTES`·`REFRESH_IDLE_MINUTES`는 사용자가 수정했고, settings 실제 적용값 480/1440을 확인했습니다.
- ibyso PC(`DEV_LOC=etc`)는 7절 분기를 따릅니다.

## 3. 이번 세션 변경 (2026-12-07, 커밋·push 완료, 브랜치 `main`)

| 경로 | 내용 | 이유 |
|---|---|---|
| `submission/01_readMe/` ~ `05_아키텍처_구성도/` (신규) | 제출 문서 5종 복사본(`readMe.Md`, `요구사항_정의서.md`, `API_명세서.md`, `테이블_정의서.md`, `아키텍처_구성도.md`) + 구성도 `아키텍처_구성도.svg`·`.png`(1700×1170, SVG·PNG는 이 폴더가 원본) | 사용자 지시: 산출물별 별개 폴더. 형식은 Markdown + 이미지, 기존 파일은 복사(사용자 선택) |
| `docs/13_architecture.md` | 1·3절 구성도와 3.2절: SYNCBOX를 웹앱 밖 별도 운영으로, 결과 파일 내보내기 → xlsx 변환 → `/admin/results` 업로드 → API → 저장·DB 반영 흐름(①~⑨). 오래된 '브라우저 미확인' 표기를 6.3 결과로 정정 | 사용자 지시 |
| `readMe.Md` | 1절 '미확인' 표기 정정, 12.1절 `submission/` 구성·복사 규칙 추가, 쿠키·환경변수 표 만료값 갱신 | 위 두 작업 |
| `backend/app/core/settings.py`, `.env.example`, `backend/tests/test_auth.py` | `access_token_minutes` 15→480, `refresh_idle_minutes` 30→1440. 테스트의 `Max-Age` 단언을 설정값에서 계산하도록 변경 | 사용자 지시 1-A·2-A(D-067): refresh하면 다시 8시간·24시간, 절대 상한 없음 |
| `docs/01·10·11·12_*.md`, `docs/13_architecture.md`, `readMe.Md` | 만료 8시간(`Max-Age=28800`)·refresh 마지막 발급 후 24시간(`Max-Age=86400`), 요구사항 7.1과의 차이(절대 만료 아님) 재서술 | D-067 |
| `.claude/guides/ORCHESTRATION.md`(13절 역할 표, 15절 신규), `.claude/guides/VERIFICATION.md`(7절), `CLAUDE.md`(인덱스) | codex-agent 운용 규칙과 qa-verifier 역할 | 사용자 지시(D-068·D-069) |
| `.claude/agents/codex-agent.md` (신규, 사용자 추가) | Codex CLI 호출 전담 에이전트 정의 | 사용자가 추가 |
| `work/DECISIONS.md` | D-039 상태 표시(수치 변경됨 → D-067), D-067·D-068·D-069 추가 | 결정 기록 |
| `tools/copy_submission.py` (신규) | `submission/` 재복사 스크립트(원본 → 복사본, 상대 링크 보정). readMe 12.1절에 실행법 기재 | 사용자 지시 |
| `work/HANDOFF.md`·`ROADMAP.md`·`AGENT_LOG.md` | 인계·진행 기록·로그 | 인계 |

## 4. 검증
- **이번 세션:** 테스트는 실행하지 않았습니다(사용자 지시). 확인한 것: 서버 기동(8000 `/docs` 200, 5173 200, `/api/auth/me` 401), settings 적용값 480/1440, 아키텍처 PNG 육안 확인(겹침·깨짐 없음), `submission/` 복사본 상대 링크 정상, docs·readMe·submission에 `Max-Age=900/1800` 잔존 없음.
- **미확인:** `test_auth.py` 변경 후 pytest, 로그인 쿠키의 실제 `Max-Age=28800/86400`(계정 필요), mermaid 렌더링(D-066 제외), 이 PC 개발 DB의 원본·계정 상태.
- **테스트 기준선(2026-12-06):** backend pytest 288, qa_api 297(C+D), qa_browser 73. 6.3 통합 재검증 375/375.
- **실서버 검증 스크립트 `tools/qa/`** (`backend/`에서 `PYTHONPATH=. uv run python ../tools/qa/<파일>`): `qa_common.py`, `qa_schema.py`(B), `qa_api.py`(C·D, `--serve-only`), `qa_browser.py`(E). 테스트 DB·`backend/storage/qa_uploads`만 씁니다.
- **이전부터 미확인(pytest로만 확인):** REFRESH 24시간 만료 실제 경과, 동시 PUT·동시 반영 409 `CONFLICT`, 저장 실패 500·FAILED, 메뉴 비활성·권한 회수, 화면의 `UPLOAD_STATE`·`UPLOAD_EXPIRED` 안내와 오류 표 '더 보기'.

## 5. 미결·사용자 결정
- **사용자 확인 필요:**
  1. **pytest 재실행** — 이번 세션은 테스트 미실행 지시였습니다. 다음 검증 시 qa-verifier(D-069)로 pytest 288 기준선을 확인할지 결정이 필요합니다.
  2. 다음 개발 범위 미정(2026-12-06 후보: 한계 보완·D-003 추가 기능, 답 없음).
- 이번 세션 결정 완료: 커밋·push(2026-12-07), 재복사 스크립트 `tools/copy_submission.py` 보관, 제출 폴더 구조·복사·Markdown+이미지, 세션 만료 1-A·2-A(D-067), codex-agent는 통합 검증에서 사용자 요청 시에만·qa-verifier는 단위·소규모·통합 기본(D-068·D-069).
- 이전 한계 유지: D-058 연쇄 무효 위임 '유효' 표시, OpenAPI에 404·409 미등록.

## 6. 다음 할 일
1. 세션 시작 절차(`CLAUDE.md` 3절): 포트·DB 접속(성공/실패만) 확인, `DEV_LOC`에 따라 7절 분기 적용.
2. ✅ 3절 변경 커밋·push(2026-12-07). 이후 커밋·push도 사용자 지시 시에만.
3. soldesk PC: 관리자 로그인 후 `/admin/results`에서 `backend/storage/station_hourly.xlsx` 업로드·반영(원본 미적재면 readMe 6절 먼저). 원본·계정 상태부터 확인합니다.
4. 사용자가 결정하면 pytest 재실행(qa-verifier).
5. 계획된 개발 항목 없음(5절 4번 후보).

**운영 규칙:**
- 역할 분리·로그·중지 기준은 `.claude/guides/ORCHESTRATION.md` 13·14절, codex-agent·qa-verifier 운용은 15절(D-068·D-069)에 있습니다.
- 결정 사항은 `work/DECISIONS.md` D-061~D-069를 봅니다.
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
