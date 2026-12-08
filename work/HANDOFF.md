# 인계 (HANDOFF)

## 1. 마지막 갱신
2026-12-08 16:50 KST · head_agent · soldesk PC 세션. 컨텍스트 사용량 때문에 사용자 지시로 인계합니다. ROADMAP 10·11단계를 완료하고 커밋·push(`7de19aa`)했고, 인계 문서도 커밋·push(`83f0454`)했습니다. `main`은 `origin/main`과 같습니다. 실행 중인 서버·에이전트는 없습니다(8000·5173·9222 미사용, MariaDB 3306 실행 중).

## 2. 상태
- **완료:** ROADMAP 0~11단계. 단계별 결과는 `work/ROADMAP.md` 인덱스와 10·11절, 변경 파일은 `git show 7de19aa --stat`에 있습니다.
- **다음 작업:** 사용자 지시 대기. 진행 중이거나 착수 대기인 태스크는 없습니다.
- **이번 세션 결정:** D-073(Codex BLOCKED 12건 무시), D-074(쿼리·경로 정수는 표준 10진 표기만 허용, 앞자리 0 거부), D-075(주소 `page`가 비표준 값이면 1페이지). `work/DECISIONS.md` 참고.
- **테스트 기준선(2026-12-08):** pytest 425, qa_api 297, qa_browser 73, qa_t6 실패 0, qa_t7_page 48/48, qa_schema 일치.
- **보류·기록만:** QA 4번은 보류, QA 2·5·9·12·13번은 기록만 했습니다(`work/TASKS.md` T5).
- 루트 `독립 QA 결과.txt`는 사용자 파일입니다. 커밋하지 않습니다.

## 3. 미결·참고
1. (기록만) 폼 입력 2곳이 `05`를 5로 받아들입니다: `PermissionsPage.tsx`(sort_order), `RequestDetailPage.tsx`(qty). 요청 본문 숫자라 D-074 대상은 아닙니다.
2. 10.2의 "삭제 0행이면 기록 생략" 경로는 pytest(스냅샷 격리 끔 조건)로만 확인했습니다. 실서버는 기본값(켬)이라 409로 처리됩니다.
3. 이전부터 남은 한계: D-058 연쇄 무효 위임이 '유효'로 표시됨, OpenAPI에 404·409 미등록.
4. **미확인:** 로그인 쿠키 `Max-Age` 브라우저 실측, 이 PC 개발 DB의 원본·계정 상태, REFRESH 24시간 실제 경과.

## 4. 다음 세션 시작 시
1. `CLAUDE.md` 3절 절차에 따라 포트와 DB 접속을 확인합니다(`cd backend && uv run alembic current` → `0006_results (head)`).
2. 새 작업은 ROADMAP에 단계를, TASKS에 태스크를 추가해 설계한 뒤 위임합니다. 각 태스크는 완료 기준 명령을 다시 실행하고 diff 범위를 확인해 완료로 판정합니다.
3. docs/10~13이나 readMe를 고치면 `cd backend && uv run python ../tools/copy_submission.py`를 실행합니다.
4. 커밋·push는 사용자 지시가 있을 때만 합니다.

## 5. 운영 규칙 (요약, 상세는 참조 경로)
- 역할 분리·로그·중지 기준은 `.claude/guides/ORCHESTRATION.md` 13·14절, qa-verifier·codex-agent 운용은 같은 문서 15절에 있습니다.
- `work/AGENT_LOG.md`의 토큰 값은 head_agent가 완료 알림의 사용량으로 채웁니다.
- `.env`는 열지 않습니다. 백엔드는 `uv run`으로 실행합니다. 새 잠금 경로는 `begin_locking(db)`로 시작합니다(docs/00 7절).
- 시스템 `python`은 실행되지 않습니다. KST 시각은 `date -u -d '+9 hours'`로 구합니다.
- 실서버 검증 스크립트는 `tools/qa/`에 있고, `backend/`에서 `PYTHONPATH=. uv run python ../tools/qa/<파일>`로 실행합니다.
  - 테스트 DB에만 씁니다. 브라우저 검증은 headless Chrome+CDP 방식입니다.
  - `qa_t6`·`qa_t7_page`는 qa_browser 다음에 실행합니다. 각 파일 상단에 사용법이 있습니다.

## 6. 개발 환경 분기 (DEV_LOC)
- `DEV_LOC` 값은 사용자가 알려 준 값을 우선합니다. 없으면 `$USERPROFILE`의 사용자명이 `soldesk`이면 `soldesk`, 그 밖이면 `etc`로 봅니다.
- 편집용 Python: `%APPDATA%\uv\python\cpython-3.12-windows-x86_64-none\python.exe -I`
- 개발 DB: 두 환경 모두 `0006_results`입니다.
  - `soldesk`: 결과 미반영, 원본·계정 미확인. 필요하면 readMe 6·7절대로 반영합니다.
  - `etc`: 결과 반영 완료. MariaDB 설정은 `work/SETUP_NEW_PC.md` 1절에 있습니다.
