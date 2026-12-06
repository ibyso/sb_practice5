# 새 PC 세팅 인계 (SETUP_NEW_PC)

- 최종 갱신: 2026-12-06 · 상태: **세팅 완료**. 이후 작업은 `work/HANDOFF.md`를 따릅니다.
- Git: 현재 브랜치 `setup/new-pc`, 커밋 `a9e9a8a`(push 안 함, main 미병합). 이 문서의 최신화분은 **아직 커밋하지 않았습니다**.
- 프로젝트 전반의 상태·결정은 `work/HANDOFF.md`, `work/DECISIONS.md`, 실행 방법은 `readMe.Md`를 봅니다.

## 1. 이 PC 환경 (확인 완료)

| 항목 | 값 |
|---|---|
| Node.js / npm / Git | v26.14.0 / 11.21.3 / 2.56.1 |
| uv / Python | 0.13.13 / 3.12.16 (uv 관리형) |
| MariaDB | 11.8.2, Windows 서비스 `MariaDB`(자동 시작), 포트 3306 |
| MariaDB 데이터·설정 | datadir **`D:\DB`**, 설정 `D:\DB\my.ini`(`innodb_buffer_pool_size=1G`, 변경 전 원본 `my.ini.bak`), 오류 로그 `D:\DB\Heoun.err` |
| 서비스 실행 경로 | 레지스트리 `HKLM\SYSTEM\CurrentControlSet\Services\MariaDB` ImagePath에 `--defaults-file=D:\DB\my.ini` |
| Smart App Control | 꺼짐 (사용자가 변경. 켜져 있을 때 uv Python·oxlint가 차단됐음) |

- 기존 C 데이터 폴더와 미승인으로 설치됐던 HeidiSQL은 사용자 지시로 제거했습니다. 시작 메뉴의 MariaDB 바로가기 일부(`Database directory`·`Error log`·`my.ini`·`MySQL Client`)는 삭제된 C 경로를 가리킵니다.
- `work/HANDOFF.md` 5절의 `C:\Users\soldesk\...` 경로(작업용 Python, 스크래치패드 도구)는 기존 PC 것이라 이 PC에는 없습니다.

## 2. DB·데이터 상태 (확인 완료)

| 항목 | 상태 |
|---|---|
| DB / 계정 | `bike_reloc`, `bike_reloc_test` / `bike_app` (`tools/db_init.sql`로 사용자가 생성) |
| alembic | 개발·테스트 DB 모두 `0006_results` (head) |
| 원본 적재 (개발 DB) | raw_stations 2,789 · checkouts 25,000 · returns 25,000 |
| 결과 반영 (개발 DB) | `station_hourly` 6,998행·2,643곳, 업로드 id 1 `APPLIED`. 서비스 함수 직접 호출로 반영 (HANDOFF 6절 2번 **완료**) |
| 사용자 | `superadmin` (SUPER_ADMIN, ACTIVE) 1명. 비밀번호는 사용자가 `.env`에만 보관 |

## 3. 검증 결과 (2026-12-06)

- `cd backend && uv run pytest -q` → **288 passed**
- `cd frontend && npm run build`·`npm run lint` → 통과
- uvicorn(8000)·vite(5173) 기동 확인 → `/openapi.json` 200, 비로그인 `/api/auth/me` 401, CORS preflight 200. superadmin 실서버 로그인 200. 확인 후 두 서버 종료함

## 4. 다음 진행 사항

- 2026-12-06 개발 재개 후 8단계를 완료했습니다. 이후 진행·미결은 `work/HANDOFF.md` 6절(다음 할 일)과 7절(DEV_LOC 분기)을 따릅니다.

## 5. 작업 규칙·주의 (이 PC에서 추가·확인된 것)

- **`.env`는 접근·조회·수정 금지**입니다. 값 길이 검사처럼 `.env` 값을 직접 보는 것도 금지입니다. 앱 실행(DB 접속 등) 중에 앱이 읽는 것은 괜찮습니다. 키와 예시값은 `.env.example`에서 봅니다.
- **의존성 라이브러리 외 설치 금지**입니다(`CLAUDE.md` 4절 "설치 금지"). 설치가 필요하면 목록으로 보고하고 멈춥니다. 승인된 설치라도 함께 설치되는 번들 구성요소를 먼저 확인합니다.
- 관리자 권한 작업은 UAC 창을 띄우므로 횟수를 최소화합니다. 보안 알림이 반복되면 즉시 중지합니다.
- `backend`에서 임시 스크립트를 실행할 때는 `PYTHONPATH=.`를 지정합니다. 한글 출력이 깨지면 `PYTHONIOENCODING=utf-8`을 지정합니다.
- PowerShell에서 `sc.exe config binPath=`는 인용 문제로 실패합니다(1639). 서비스 경로는 레지스트리 ImagePath로 바꿉니다.
