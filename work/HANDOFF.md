# 인계 (HANDOFF)

## 1. 마지막 갱신
2026-12-06 15:15 KST · head_agent · 사용자 지시로 인계. 실행 중인 에이전트·서버 없음(8000·5173 비어 있음 확인).

## 2. 진행 상태
- **ROADMAP 0~8단계 완료.** 남은 것은 제출 전 통합 qa(6.1)뿐입니다. 현재 위치는 `work/ROADMAP.md` 9행, 작업 상태는 `work/TASKS.md`(T4 전부 ✅)에 있습니다.
- 환경(`DEV_LOC=etc`, ibyso PC): MariaDB 11.8.2(서비스 `MariaDB`, 3306). alembic은 개발·테스트 DB 모두 `0006_results`(head)입니다.
- 개발 DB에는 원본 2,789/25,000/25,000행과 station_hourly 6,998행·2,643곳이 반영돼 있습니다. 계정은 `superadmin` 1명입니다. 상세는 `work/SETUP_NEW_PC.md` 1·2절에 있습니다.
- 다른 PC는 7절 분기를 따릅니다.

## 3. 이번 세션 변경 (2026-12-06, 미커밋, 브랜치 `setup/new-pc`)

| 경로 | 내용 |
|---|---|
| `frontend/src/api/client.ts`·`types.ts`·`endpoints.ts` | 업로드·다운로드 기능, `ApiError.current`, 8단계 DTO와 API 4묶음. 요청자·처리자 필드 4개는 null 허용 |
| `frontend/src/pages/admin/ResultsPage.tsx`·`RequestListPage.tsx`·`RequestDetailPage.tsx` | `/admin/results`, `/admin/requests`, `/admin/requests/:id` |
| `frontend/src/pages/analytics/*` | `/dashboard`, `/stations`, `/stations/:stationId` |
| `frontend/src/pages/requests/*` | `/my/requests` |
| `frontend/src/utils/{resultFormat,download,analytics,requests}.ts`, `labels.ts`, `index.css`, `App.tsx` | 공통 유틸과 라우트 교체(PendingPage 사용 0건) |
| `docs/06_results.md` | 보완 4건: 10.1 테스트 파일명, has_rows 해석, 409 `current` 범위, null 필드 |
| `readMe.Md`, `docs/10~13` | 8.8: '대기' 표기 제거, 7절 결과 반영 방법, API 19개·테이블 6개 추가 |
| `work/*`, `.env.example`(DEV_LOC, 사용자 추가) | 컨텍스트 문서 |

## 4. 검증
- **통과:** `cd frontend && npm run build`·`npm run lint`. F1·F2·F3 완료 후 각각 head가 다시 실행했습니다.
- **이번 세션 미실행:** backend pytest(288 passed는 세팅 시점 값, 백엔드 코드는 바뀌지 않음).
- **미확인:**
  - 8단계 화면 7개의 브라우저·실서버 동작(업로드·반영·409·CSV 저장·차트 클릭·조건 복원)
  - `make_test_xlsx.py`·`cleanup-uploads` 명령이 readMe 7절에 적힌 대로 실행되는지
  - mermaid 렌더링
  - 0006 테이블과 information_schema 대조

## 5. 미결·사용자 결정
- **사용자 결정 대기:** `setup/new-pc` 브랜치를 커밋·main에 병합할지, push할지(미답변).
- **계약과 코드 차이:** 8.8에서 발견했고 아직 고치지 않았습니다.
  1. `inspection_requests.open_key`: 계약은 TINYINT, 코드는 SMALLINT입니다. 문서는 코드 기준으로 적었습니다.
  2. 관리자 요청 목록은 users와 inner join이라 요청자가 없는 요청은 목록에서 빠집니다. 상세에서는 null입니다.
  3. 경로 파라미터 이름이 계약은 `{id}`, 코드는 `{upload_id}`·`{req_id}`입니다. 동작 차이는 없습니다.
- 이전 한계는 유지합니다(D-058 연쇄 무효 위임 '유효' 표시, OpenAPI에 404·409 미등록 등).

## 6. 다음 할 일
1. 세션 시작 절차(`CLAUDE.md` 3절): 포트·DB 접속(성공/실패만)을 확인하고, `DEV_LOC`에 따라 7절 분기를 적용합니다.
2. **6.1 통합 qa(qa-verifier, D-061):** 기존 6.1 범위에 8단계 화면을 더하고, 기준은 `docs/06_results.md` 10.3절입니다. 브라우저 확인은 D-063(기능 오류만)을 따릅니다. 실서버 검증 도구는 그 PC의 스크래치패드에 새로 만듭니다.
3. 5절 계약 차이 1~3을 정리합니다(문서 수정 또는 보고).
4. 사용자 결정에 따라 커밋·병합을 진행합니다.

**운영 규칙:**
- 역할 분리·로그·중지 기준은 `.claude/guides/ORCHESTRATION.md` 13·14절에 있습니다.
- 결정 사항은 `work/DECISIONS.md` D-061~D-065를 봅니다.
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
| 실서버 검증 도구(`qa2_launcher.py` 테스트 DB uvicorn, `fe_sim33`·`fe_sim43` 화면 시뮬레이터, `qa4b_conc.py` 동시성) | `C:\Users\soldesk\AppData\Local\Temp\claude\6dafc4da622396fa\cd88c814-3ef5-4c6c-bdea-cbcfbf0f6045\scratchpad\` (재부팅 시 사라질 수 있음). 실행은 `cd backend && PYTHONPATH=. uv run python <경로>` | 없음. 필요하면 그 세션의 스크래치패드에 새로 만듭니다 |
| MariaDB 데이터·설정 | 기존 PC 설치 기본값 | 현재 PC: datadir `D:\DB`, 설정 `D:\DB\my.ini` (`work/SETUP_NEW_PC.md` 1절) |
| 개발 DB 상태 | 2026-12-04 기록: alembic `0005`, 결과 미반영(미확인) → `uv run alembic upgrade head` 후 readMe 7절대로 결과 반영 필요 | 현재 PC: `0006_results`, 결과 반영 완료 |
| 6절 진행 시작점 | 위 DB 반영 후 6절 2번 | 6절 2번 |

- `C:\Users\soldesk\...` 경로는 `DEV_LOC=soldesk`일 때만 사용합니다.
- 공통 사항(6절 운영 규칙)은 두 환경 모두 같습니다.
