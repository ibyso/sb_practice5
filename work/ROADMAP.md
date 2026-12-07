# 개발 진행 순서 (ROADMAP)

- 작성 2026-12-04 · head_agent. 사용자 지시(2026-12-04)에 따라 **한 번에 한 단계씩** 순차 진행하며, 단계를 시작할 때마다 사용자 지시를 받습니다.
- 상태: ✅ 완료 · 🔄 진행 중 · ⬜ 대기 · ⏸ 보류(사용자 결정·외부 의존). 작업 ID는 `work/TASKS.md`, 결정 ID는 `work/DECISIONS.md`, 계약은 `docs/`.
- 각 단계의 개발·검수·보완은 backend-dev/frontend-dev에 위임하고(검수·수정 최대 2회차, 미해결·중대 결정은 보고 후 정지), head_agent는 **완료 기준 명령을 1회 재실행**해 ✅로 바꿉니다. 확인하지 못한 항목은 "미확인"으로 남깁니다.
- qa는 **6.1 통합 검증에서만** 실시(D-061, 2026-12-04). 이전 기준(1.4·2·3단계·5.3 직전·8.3)은 폐지. 1.4·2·3단계 qa는 이미 완료.
- 서브에이전트 로그: `work/AGENT_LOG.md`. 세션 중지 조건: 컨텍스트 40% 이상 또는 5시간 토큰 한도 90% 이상 소모(ORCHESTRATION 14절, D-059).

**▶ 현재 위치: 9단계(독립 QA 결함 수정) 완료(2026-12-07, 미커밋). 새로 보고된 결정 사항(9절 끝 "미결") 대기. 이전 단계 0~8·6.3은 완료**

## 전체 인덱스

| 단계 | 이름 | 작업 ID | 상태 |
|---|---|---|---|
| 0 | 준비: 요구사항 검토·결정·설계·환경 | T0-1~T0-8 | ✅ |
| 1 | 백엔드 기반 (설정·DB·오류 처리·마이그레이션) | T1-1 | ✅ |
| 2 | 인증·세션·CSRF + 로그인·가입·내 정보 화면 | T1-2, T2-1, T2-2 | ✅ (2.3 시드는 D-064로 해소) |
| 3 | 권한·메뉴·위임 + 권한·메뉴 관리 화면 | T1-3, T2-3 일부 | ✅ |
| 4 | 관리자 회원 관리 + 회원 관리 화면 | T1-4, T2-3 일부 | ✅ |
| 5 | 원본 CSV 적재·조회 + 별도 데이터 관리 화면 | T1-5, T2-3 일부 | ✅ |
| 6 | 통합 검증 (qa) | T3-1 | ✅ (6.3 2026-12-06 포함) |
| 7 | 제출 문서 (readMe·요구사항 정의서·API 명세서·테이블 정의서·아키텍처) | T3-2 | ✅ |
| 8 | SYNCBOX 결과 의존 기능 | T4-1~T4-6 | ✅ (D-064로 착수, 2026-12-06 완료) |
| 9 | 독립 QA(Codex 정적) 결함 수정 | T5-1~T5-7 | ✅ (D-071, 2026-12-07 완료, 미커밋) |

## 일시 정지 항목 대조 (2026-12-04)

병렬 선행 구현(0.10)을 ROADMAP 단계에 대응시켰습니다. 선행 코드는 버리지 않고 각 단계의 '코드 리뷰 → 테스트 → 연동'에서 검수·보완합니다.

| 일시 정지 작업 | 선행 구현 상태 | 이어 받는 ROADMAP 번호 |
|---|---|---|
| T1-1 백엔드 기반 | 코드·Alembic 0001~0004, 단위 테스트 17건 통과 | 1.1~1.4 |
| T1-2 인증 | API 8개, test_auth 17건(미실행) | 2.1~2.3 |
| T1-3 권한 | API 10개, 테스트 없음 | 3.1~3.2 |
| T1-4 회원 관리 | API 7개, 테스트 없음 | 4.1~4.2 |
| T1-5 원본 데이터 | API 4개, load_raw.py(미실행), 테스트 없음 | 5.1~5.3 |
| T2-1·T2-2 프런트 기반·인증 화면 | 구현, build·lint 통과 | 2.4~2.5 |
| T2-3 관리자 화면 | 구현, build·lint 통과 | 3.3·4.3·5.4 |
| T4-1~T4-6 SYNCBOX 의존 | 미착수 | 8단계(⏸ D-004) |

---

## 0. 준비 ✅

| 번호 | 작업 | 상태 | 결과·근거 |
|---|---|---|---|
| 0.1 | 요구사항 검토, 확인·결정 사항 질의 | ✅ | `work/REQUIREMENTS_REVIEW.md`. SYNCBOX·재활용 제외(D-001·D-002) |
| 0.2 | 결정 확정 | ✅ | `work/DECISIONS.md` D-001~D-042. P-9는 refresh token 방식으로 변경(D-039) |
| 0.3 | 범위 확정 | ✅ | 추가 기능은 오류 행 CSV만(D-003), SYNCBOX 의존 단계는 대기(D-004) |
| 0.4 | 환경: git 초기화, Python 3.12(uv), Node 24 확인 | ✅ | `.gitignore` 작성, 커밋은 요청 시에만(D-013) |
| 0.5 | 설계 계약 `docs/00~05` (+ 2026-12-04 보완 절) | ✅ | 공통·인증·권한·회원·원본·화면 |
| 0.6 | 에이전트 정의 | ✅ | `.claude/agents/backend-dev·frontend-dev·qa-verifier.md` |
| 0.7 | DB 초기화 SQL, `.env.example`(루트) | ✅ | `tools/db_init.sql`. `.env`는 루트, 열람 금지(D-019) |
| 0.8 | 사용자 DB 생성·`.env` 작성 → 접속 확인 | ✅ | 2026-12-04: 개발 DB `bike_reloc`·테스트 DB `bike_reloc_test` 접속 성공, MariaDB 11.8.2, 앱 엔진 세션 `time_zone=+09:00` 확인, 테스트 DB CREATE/DROP 권한 확인 |
| 0.9 | 자전거 사진 | ✅ | `frontend/src/assets/bike.jpg` (Wikimedia Commons, 퍼블릭 도메인, 출처는 HANDOFF 5절) |
| 0.10 | 선행 구현(병렬 개발분, 사용자 지시로 일시 정지) | ✅ (1~5단계에서 검토·검증 완료) | 백엔드 API 33개 코드 존재·**미검토**, 프런트 13개 라우트 구현·build/lint 통과. 아래 1~5단계에서 단계별로 검토·검증하며 이어 감 |
| 0.11 | `.env.example`에 `SEED_ADMIN_EMAIL` 키 추가 여부 | ✅ | 추가하지 않음(D-050). 시드 이메일은 콘솔 입력 |
| 0.12 | 에이전트 운영 지침 보완 | ✅ | 역할 분리·검수 2회 한도·일시 정지·작업 로그·qa 축소·세션 중지 조건(D-051~D-054). `work/AGENT_LOG.md` 신설 |

## 1. 백엔드 기반 ✅ (T1-1, 계약 `docs/00_common.md`)

| 번호 | 작업 | 완료 기준 |
|---|---|---|
| 1.1 ✅ | 기반 코드 리뷰: settings·db·errors·datetime_kst·main(CORS·예외 핸들러)·Alembic env | 2026-12-04 계약 일치. 수정 3건: 유니코드 숫자 일시 거부, 깨진 JSON의 field 제거, 개발 DB 접속 차단 가드 보강 |
| 1.2 ✅ | 테스트 DB에 `alembic upgrade head` → `downgrade base` → 다시 `upgrade head` | 2026-12-04 왕복 성공, 테이블 15개. roles 4·menus 8·menu_functions 16·role_menu_access 19·role_function_grants 32 (설계 일치). `alembic.ini` 한글 주석이 cp949 오류를 내 ASCII화 |
| 1.3 ✅ | 단위 테스트 | 2026-12-04 17→33건, 33 passed (head 재실행 확인) |
| 1.4 ✅ | 개발 DB 마이그레이션 | 2026-12-04 qa 4/5 통과(rank_no 타입 1건은 문서 수정, D-056) → 사용자 승인 → `bike_reloc` head `0004_raw_data`, 16테이블, 초기 데이터 4·8·16·19·32, 업무 테이블 0행(head 재확인) |

## 2. 인증·세션·CSRF ✅ (T1-2·T2-1·T2-2, 계약 `docs/01_auth.md`)

| 번호 | 작업 | 완료 기준 |
|---|---|---|
| 2.1 ✅ | 인증 코드 리뷰 (토큰 해시 저장, refresh 회전·재사용 감지, CSRF 상수 시간 비교, Origin 검사, 쿠키 속성) | 01_auth 2~5절과 일치 |
| 2.2 ✅ | `tests/test_auth.py` 실행·보완 (2026-12-04 17→38건, 전체 71 passed. 500 로그 SQL 파라미터 숨김 추가. 실서버 qa 8/8 통과) | 01_auth 테스트 목록 전부 포함(CSRF 3종, TOKEN_EXPIRED, refresh 재사용, 비활성화 후 401 등), 전부 통과 |
| 2.3 ✅ | 최초 최고관리자 시드 | D-064: head_agent가 `superadmin` 생성(비밀번호는 문서·저장소에 기록하지 않음). 새 PC 개발 DB도 `superadmin` 1명(2026-12-06) |
| 2.4 ✅ | 두 서버 실행 후 실연동: 가입→로그인→새로고침 유지→토큰 만료 후 자동 연장→로그아웃 | 브라우저 또는 HTTP 호출로 쿠키·CORS·CSRF 동작 확인 |
| 2.5 ✅ | 내 정보 조회·수정·취소, 비밀번호 변경 화면 연동 | 필드 오류 표시, 409 중복 표시, 저장 후 최신값 표시 |

## 3. 권한·메뉴·위임 ✅ (T1-3, 계약 `docs/02_permissions.md`)

| 번호 | 작업 | 완료 기준 |
|---|---|---|
| 3.1 ✅ | 권한 코드 리뷰 (require_menu/require_permission, 위임 판정, 변경 기록) | 02 6·7절과 일치 |
| 3.2 ✅ | 권한 테스트 작성·실행 | 수정권만 회수 시 조회 200·수정 403, 메뉴 회수·비활성 시 403, 동급·상위 403, 위임 범위 안/밖, 메뉴 설정은 SUPER만, 변경 기록 남음 |
| 3.3 ✅ | 권한·메뉴 관리 화면 연동 (매트릭스·메뉴 설정·위임·기록 4개 탭) | 역할별 버튼 활성/비활성, 권한 변경 후 다음 요청부터 메뉴 반영 |

## 4. 관리자 회원 관리 ✅ (T1-4, 계약 `docs/03_members.md`)

| 번호 | 작업 | 완료 기준 |
|---|---|---|
| 4.1 ✅ | 회원 관리 코드 리뷰 | 03 1·3절과 일치 |
| 4.2 ✅ | 테스트 작성·실행 | 등록은 USER·ADMIN 경로, 범위 밖 403, 마지막 최고관리자 409, 비활성화 시 세션 폐기, 변경 기록 |
| 4.3 ✅ | 회원 목록·등록·상세 화면 연동 | 검색·필터·페이지, 목록 복귀 시 조건 유지, 상태·역할 변경 |

## 5. 원본 CSV 적재·조회 ✅ (T1-5, 계약 `docs/04_raw_data.md`)

| 번호 | 작업 | 완료 기준 |
|---|---|---|
| 5.1 | `tools/load_raw.py`·조회 API 코드 리뷰 | 04 2·3·4절과 일치, 값 무단 변경 없음 — ✅ 좌표 열 확장 0005(D-060) |
| 5.2 | 테스트 DB 적재·조회 테스트 | 2,789 / 25,000 / 25,000행, 앞자리 0 보존, 필터·정렬·페이지·오류 400 — ✅ head 재실행 234 passed(xfail 0), test_raw 86건 |
| 5.3 | 개발 DB 적재 | ✅ 2026-12-04 `bike_reloc` 0005 적용, 2,789/25,000/25,000행, 재실행 시 건너뜀 확인(D-062 확인 없이 진행). 재적재 방법은 HANDOFF, readMe는 7단계 |
| 5.4 | 별도 데이터 관리 화면 연동 | ✅ 조건 URL 유지·조회 건수·400 안내, 실연동 75/75(에이전트), head build·lint 재실행 통과. 브라우저 렌더링·데이터 없음 화면은 6.2 |

## 6. 통합 검증 ✅ (T3-1)

| 번호 | 작업 | 완료 기준 |
|---|---|---|
| 6.1 | qa-verifier 독립 검증 (전체 pytest + 실호출 + 빌드) | ✅ 2026-12-04 86/86 통과(pytest 234, build·lint, 마이그레이션 왕복, OpenAPI 30경로 대조, 실서버 81건). 코드 결함 0 |
| 6.2 | 브라우저 기능 확인 (빈 결과·오류 안내·권한 접근·메뉴 갱신·원본 화면 기능·콘솔 오류). 반응형·로고·사진·포커스는 제외(D-063) | ✅ 15/15, 403 시 me 재조회로 메뉴 갱신 보완(client.ts·AuthContext.tsx), head build·lint 재실행 통과 |
| 6.3 | 제출 전 통합 재검증(8단계 포함, qa-verifier). 스크립트 `tools/qa/`, mermaid 제외(D-066) | ✅ 2026-12-06 375/375 통과(A 3·B 2·C 5·D 292·E 73), 결함 0. head pytest 288·build·lint 재실행 통과 |

## 7. 제출 문서 ✅ (T3-2, D-017)

| 번호 | 작업 | 완료 기준 |
|---|---|---|
| 7.1 | `readMe.Md`: 두 서버 설치·실행, 주소, MariaDB·`.env` 키, 시드, 원본 적재, 쿠키·CORS, 사진 출처 | ✅ 2026-12-04 문서 명령으로 :8000(/docs 200, me 401, CORS 사전 요청)·:5173(200) 실행 확인, pytest 234. seed-admin은 사용자 실행 대기(→ D-064로 해소) |
| 7.2 | 요구사항 정의서, API 명세서(OpenAPI 대조), 테이블 정의서, 아키텍처 구성도 | ✅ docs/10~13 작성, head 대조 API 30/30·테이블 16/16, D-039 차이 명시 |

## 8. SYNCBOX 결과 의존 기능 ✅ (D-064로 착수, 2026-12-04)

| 번호 | 작업 | 작업 ID |
|---|---|---|
| 8.1 | 결과·분석·점검 요청 계약 문서 `docs/06_results.md` 작성 | - | ✅ D-065
| 8.2 | 테스트용 `station_hourly.xlsx` 생성 스크립트 | T4-6 | ✅ tools/make_test_xlsx.py
| 8.3 | 결과 업로드: 미리보기·검증·반영·재반영·이전 파일 정리 | T4-1 | ✅ 0006_results, API 7, test 40건, head 274 passed · 화면 ✅ 2026-12-06
| 8.4 | 대시보드 KPI 2개·차트 2개·기간 비교 | T4-2 | ✅ 백엔드(테스트 DB), 화면 ✅ 2026-12-06(build·lint, 6.3 브라우저 검증 통과)
| 8.5 | 대여소 목록·상세·점검 후보 필터 | T4-3 | ✅ 백엔드(테스트 DB), 화면 ✅ 2026-12-06(build·lint, 6.3 브라우저 검증 통과)
| 8.6 | 점검 요청·관리자 조치 요청 관리 | T4-4 | ✅ 백엔드(테스트 DB), 화면 ✅ 2026-12-06(build·lint, 6.3 브라우저 검증 통과)
| 8.7 | 오류 행 CSV 다운로드 | T4-5 | ✅ errors.csv(BOM) · 화면 다운로드 버튼 ✅ 2026-12-06
| 8.8 | 제출 문서 갱신 | - | ✅ 2026-12-06 readMe·docs/10~13

## 9. 독립 QA(Codex 정적) 결함 수정 ✅ (T5, D-071, 2026-12-07 사용자 지시)

- 대상: QA 1·3·6·7·8·10·11번(head_agent 타당성 검토 후 사용자 지정). 4번 보류, 2·5·9·12·13번은 기록만(`work/TASKS.md` T5 표).
- **공통 규칙:** 수정 영역 밖 파일의 코드 수정은 최소화. 수정 기능의 다른 사용처(호출부·화면·`tools/qa/`·테스트)에 영향이 있는지 확인해 보고에 "영향 확인" 항목으로 적음. API·DTO·쿠키 값·DB 스키마 변경이 필요하면 구현하지 않고 정지-결정. 새 잠금 경로는 `begin_locking(db)`로 시작(docs/00 7절). 각 태스크에 재현 테스트를 추가(수정 전 실패 → 수정 후 통과를 확인).
- **실행 순서:** 백엔드는 테스트 DB를 공유하므로 9.2 → 9.3 → 9.6 → 9.4 → 9.5 순차. 9.1(프런트)은 방식 확정 후 백엔드와 병렬 가능. 마지막에 9.7 통합 검증.
- **완료 판정(head_agent):** 각 태스크의 완료 기준 명령 1회 재실행 + diff 범위 확인(지정 파일 밖 변경 여부).

| 번호 | 작업 | ID | 상태 |
|---|---|---|---|
| 9.1 | ACCESS 쿠키 만료 시 열린 화면 자동 연장 (QA 1) | T5-1 | ✅ 2026-12-07 client.ts 조건 1줄, docs/01·05·10·13·submission 02·05, head build·lint 재실행, 9.7 실서버(쿠키 1개 삭제 시 refresh 후 성공, 동시 요청 refresh 1회) 통과 |
| 9.2 | 로그인·비밀번호 변경 경합 (QA 3) | T5-2 | ✅ 2026-12-07 사용자 행 잠금 직렬화, 재현 테스트 2건(수정 전 실패·후 통과), head pytest 290 passed 재실행 |
| 9.3 | 권한 동시 부여 500 → 409 (QA 6) | T5-3 | ✅ 2026-12-07 PUT 2곳 1062→409, 재현 테스트 10건(스냅샷 격리 끔 조건에서 수정 전 500·후 409), head pytest 300 passed 재실행. 미결: 스냅샷 격리 끔 환경의 동시 회수 시 REVOKE 기록 2건(범위 밖, 사용자 결정) |
| 9.4 | 결과 미리보기 키 중복 판정·긴 정수 (QA 7·8) | T5-4 | ✅ 2026-12-07 DB WEIGHT_STRING(utf8mb4_unicode_ci) 비교 키, 10자리 초과 INVALID_INTEGER, 재현 테스트 6건(수정 전 실패·후 통과), 정상 파일 VALID 유지(+0.06초), head pytest 312 passed 재실행. 미결: STATION_NOT_FOUND는 문자열 비교 유지(사용자 결정) |
| 9.5 | 원본 적재 동시 실행 (QA 10) | T5-5 | ✅ 2026-12-07 종류별 GET_LOCK(`load_raw:<DB 이름>:<file_kind>`, 60초) 직렬화, 재현 테스트 5건(수정 전 4 실패·후 통과), head pytest 317 passed 재실행. 별도 OS 프로세스 동시 실행은 미확인 |
| 9.6 | 상태 변경 정수 필드 엄격 검증 (QA 11) | T5-6 | ✅ 2026-12-07 StrictInt, 재현 테스트 6건(수정 전 실패·후 통과), head pytest 306 passed 재실행. 요청 본문 모델은 모두 Strict, 쿼리·경로 int의 lax 변환("1.0"·"2_0"·" 2 ")은 사용자 결정 |
| 9.7 | 통합 검증 | T5-7 | ✅ 2026-12-07 qa-verifier PASS 23·FAIL 1(기존 결함): pytest 317, qa_schema 일치, qa_api 297/297, qa_browser 73/73, build·lint, 9.2~9.6 실서버 동시성 스모크 500 0건, load_raw 별도 프로세스 동시 실행 확인 |

### 9.1 ACCESS 쿠키 만료 시 자동 연장 (QA 1, frontend-dev)
- **원인:** `session_token` 쿠키 `Max-Age`(28800)가 DB `expires_at`과 같아, 만료 시 브라우저가 쿠키를 먼저 지움 → 서버는 `deps.py:43`에서 `AUTH_REQUIRED` 반환 → `client.ts:269-289`는 회전 경합이 아니면 `/login`으로 보냄. REFRESH(24시간)가 유효해도 연장되지 않아 01_auth 2절 "ACCESS 만료 후 refresh로 연장"과 어긋남.
- **처리 방식: A 확정**(사용자 지시 2026-12-07)
  - **A (확정, 프런트만):** 일반 API의 401 `AUTH_REQUIRED`도 refresh 1회 시도 후 원 요청 1회 재시도(앱 시작 경로 `AuthContext.tsx:103`과 같은 처리). refresh 실패(401) 시 기존대로 세션 만료 → `/login`. API·DTO·쿠키 값 변경 없음. 계약 문구 보완: docs/01 9절 139행, docs/05 8·50·56행(05의 '계약 외 승인 처리'를 갱신).
  - B (채택 안 함, 백엔드): ACCESS 쿠키 `Max-Age`를 토큰 만료보다 길게(예: REFRESH와 같은 24시간) 두어 서버가 `TOKEN_EXPIRED`를 돌려주게 함. 쿠키 값 계약(docs/01 2절, D-067 `Max-Age=28800`) 변경 필요.
- **수정 파일(A):** `frontend/src/api/client.ts`(필요 시 `AuthContext.tsx`), docs/01·docs/05 문구 → `submission/` 재복사(readMe 12.1절).
- **영향 확인:** 로그아웃 후·계정 비활성화·세션 폐기(`AUTH_REQUIRED`)에서 refresh 실패 → 로그인 이동이 유지되는지, 무한 재시도 없음(재시도 1회), `noAuthRecovery`·`AUTH_ENTRY` 경로, 기존 refresh 경합 보정(05 56행), `tools/qa/qa_browser.py` 시나리오.
- **완료 기준:** `npm run build`·lint 통과. 쿠키 없는 상태+유효 REFRESH에서 보호 API 호출 시 refresh 후 성공(실서버 또는 qa_browser), REFRESH 무효 시 `/login` 이동.

### 9.2 로그인·비밀번호 변경 경합 (QA 3, backend-dev)
- **원인:** `services/auth.py:61-78` 로그인은 사용자 행을 잠그지 않고 읽고 → 비밀번호 검증(느림) → 세션 저장. `api/me.py:59-72` 비밀번호 변경도 잠금 없이 그 시점 세션만 폐기. 로그인이 변경 커밋 뒤에 커밋되면 예전 비밀번호로 검증된 세션이 남음.
- **방식:** 두 경로를 같은 사용자 행 잠금으로 직렬화. 로그인은 비밀번호 검증 뒤 `begin_locking` + 사용자 행 `FOR UPDATE`로 다시 읽어 `password_hash`가 검증한 값과 같고 `ACTIVE`인지 재확인한 뒤 세션 저장(다르면 같은 401 `LOGIN_FAILED`). 비밀번호 변경은 사용자 행 `FOR UPDATE` 후 검증·변경·다른 세션 폐기. API·DTO 변경 없음.
- **수정 파일:** `backend/app/services/auth.py`(login), `backend/app/api/me.py`(change_password), `backend/tests/test_auth.py`(경합 재현 테스트).
- **영향 확인:** 로그인 호출부(`api/auth.py`, `tools/qa/`, 시드), refresh·`get_current_user`·회원 비활성화(`revoke_user_sessions`) 동작 불변, 잠금 순서 교착 여부(회원 관리의 SUPER 잠금 순서, docs/00 7절), 1020·1213 → 409 안전망.
- **완료 기준:** `uv run pytest tests/test_auth.py` 전부 통과 + 경합 재현 테스트(변경 커밋 후 로그인 커밋 시 세션 미발급 또는 폐기) 통과, `uv run pytest` 전체 통과.

### 9.3 권한 동시 부여 500 → 409 (QA 6, backend-dev)
- **원인:** `api/admin_permissions.py:132-134`·`:156-160`가 `db.get()` 확인 후 잠금 없이 INSERT → 동시 요청 시 PK 중복 1062 → 공통 처리기(`core/errors.py:156-165`)가 1020·1213만 409로 바꿔 500. 11_api 112행은 DB 무결성 충돌을 409 `CONFLICT`로 규정.
- **방식:** 두 PUT 처리기에서 커밋 시 `IntegrityError` 1062를 잡아 rollback 후 409 `CONFLICT`(공통 메시지) 반환. **공통 처리기 `core/errors.py`는 수정하지 않음**(다른 영역 영향 최소화).
- **수정 파일:** `backend/app/api/admin_permissions.py`, `backend/tests/test_permissions.py`.
- **영향 확인:** 회수(granted=false) 동시 요청 동작, 변경 기록(`permission_change_logs`)이 실패 요청에서 남지 않음, 프런트 `PermissionsPage.tsx`가 PUT 409를 오류 안내로 표시하는지(수정하지 않고 확인만, 문제 있으면 보고), 다른 처리기의 `IntegrityError` 처리(`services/users.py`·`inspection.py`·`results.py`) 불변.
- **완료 기준:** 동시 부여 재현 테스트(두 세션 INSERT 경합) 409 확인, `uv run pytest tests/test_permissions.py`·전체 통과.

### 9.4 결과 미리보기 키 중복 판정·긴 정수 (QA 7·8, backend-dev)
- **원인 7:** 미리보기 결과 키·대여소 속성 비교는 Python 문자열 그대로(대소문자 구분, `result_file.py:353-365`), DB 고유 키는 `utf8mb4_unicode_ci`(대소문자 등 구분 안 함). 원본 대여소가 비면 `STATION_NOT_FOUND`도 생략되어 미리보기 VALID → 반영 시 1062 → "다른 반영과 동시에" 409(`results.py:554-555`)로 원인과 다른 안내.
- **원인 8:** `_integer`가 정규식 통과 후 `int(value)` → Python 정수 문자열 자릿수 제한(4300) 초과 시 `ValueError`가 `_CellError` 처리 밖으로 나가 500(2026-12-07 실행 재현).
- **방식 7:** 결과 키·대여소 속성 충돌 판정의 대여소 ID 비교를 **DB 정렬 규칙과 같은 기준**으로 함. Python의 `lower()`·`casefold()` 근사는 쓰지 않고 MariaDB `WEIGHT_STRING(… COLLATE utf8mb4_unicode_ci)` 등 DB 기준 비교 키를 사용(호출부에서 DB로 계산해 전달). 저장 값은 가공하지 않음(원문 유지, content_hash 불변). 판정 기준은 docs/06 2.3절 `DUPLICATE_KEY` 행에 문구로 명시 → `submission/` 재복사.
- **방식 8:** 자릿수 초과 등 변환 실패를 `_CellError("INVALID_INTEGER", … 허용 범위)`로 처리(변환 전 길이 검사 또는 `ValueError` 포착).
- **수정 파일:** `backend/app/services/result_file.py`(+필요 시 `services/results.py` 미리보기 호출부), `backend/tests/test_results_upload.py`, `docs/06_results.md` 문구.
- **영향 확인:** `parse_file`/`validate_rows` 호출부 전체(미리보기·재반영·`tools/make_test_xlsx.py`·`tools/qa/`), 기존 정상 파일(`backend/storage/station_hourly.xlsx`, 6,998행) 미리보기 결과·소요 시간 변화 없음, 이미 반영된 결과의 `ALREADY_APPLIED` 판정 불변, 오류 CSV 출력.
- **완료 기준:** 대소문자만 다른 대여소 ID 두 행 → 미리보기 `DUPLICATE_KEY`(원본 대여소 빈 상태 포함), 5,000자리 정수 문자열 → `INVALID_INTEGER` 행 오류(201), `uv run pytest tests/test_results_upload.py tests/test_results_analysis.py`·전체 통과.

### 9.5 원본 적재 동시 실행 (QA 10, backend-dev)
- **원인:** `tools/load_raw.py:236-262`가 잠금 없는 SELECT로 기존 적재본을 확인 후 INSERT. `raw_import_files.file_kind`는 일반 인덱스, `raw_stations` 고유 키는 (import_file_id, station_id) → 빈 DB에서 두 프로세스가 동시에 같은 종류를 적재하면 둘 다 커밋.
- **방식:** **스키마 변경 없이** 종류별 직렬화(예: 트랜잭션 시작 시 MariaDB `GET_LOCK('load_raw:<file_kind>', timeout)` → 확인·적재 → `RELEASE_LOCK`). 잠금을 못 얻으면 그 파일은 `[실패]`로 사유 출력(종료 코드 1). docs/04 2절 문구에 동시 실행 처리 한 줄 추가 → `submission/` 재복사.
- **수정 파일:** `tools/load_raw.py`, `backend/tests/test_raw.py`, `docs/04_raw_data.md` 문구.
- **영향 확인:** `--replace`·`--use-test-db`·건너뜀(같은 sha256)·거부 동작 불변, 조회 API(`/api/admin/raw/*`)·결과 미리보기의 원본 대여소 조회 영향 없음, 잠금 해제 누락(예외 경로) 없음.
- **완료 기준:** 테스트 DB에서 같은 종류 동시 적재 재현 테스트 → 적재본 1건만 커밋, `uv run pytest tests/test_raw.py`·전체 통과. 개발 DB에는 적재하지 않음.

### 9.6 상태 변경 정수 필드 엄격 검증 (QA 11, backend-dev)
- **원인:** `api/requests.py:31-35` `StatusChange`의 `version`·`relocation_qty`가 lax `int` → JSON `true`→1, `"2"`→2, `1.0`→1로 조용히 변환(2026-12-07 실행 재현). docs/00 77행 "값을 조용히 바꾸지 않습니다" 위반.
- **방식:** 두 필드를 `StrictInt`(기존 `schemas/permissions.py`와 같은 방식)로 바꾸고 범위 검사 유지. 위반 시 기존 400 `VALIDATION_ERROR` 형식.
- **수정 파일:** `backend/app/api/requests.py`, `backend/tests/test_inspection_requests.py`.
- **영향 확인:** 프런트 `RequestDetailPage.tsx`는 `version`·`relocation_qty`를 number로 보냄(head 확인), `tools/qa/qa_api.py`도 정수 전송(head 확인) — 실제 호출로 재확인. **다른 요청 스키마의 lax int·bool 필드는 수정하지 않고 목록만 보고**(사용자 결정용).
- **완료 기준:** `true`·`"2"`·`1.0` 입력 400, 정수 입력 정상, `uv run pytest tests/test_inspection_requests.py`·전체 통과.

### 9.7 통합 검증 (qa-verifier, D-069)
- 9.1~9.6 완료 후 전체 `uv run pytest`(테스트 DB), `tools/qa/qa_api.py`·`qa_browser.py`·`qa_schema.py` 회귀, 프런트 build·lint. 개발 DB는 쓰지 않음. 결과 수치를 이전 기준선(pytest 288, qa_api 297, qa_browser 73)과 비교.


### 9단계 미결 (사용자 결정, 2026-12-07)
1. **세션 만료 안내 누락(9.7 발견, 기존 결함)**: refresh 실패 후 `/login`으로 가지만 "세션이 만료되었습니다" 안내가 안 보임(docs/01 9절 위반). `AuthContext.tsx` 65~72행 `clear()` 직후 `navigate(state:{message})`를 `Guards.tsx` 29행 `RequireAuth`의 `<Navigate state={{from}}>`가 덮어쓰는 경합으로 보임. TOKEN_EXPIRED 경로에서도 재현(9.1 이전부터).
2. 9.3: 스냅샷 격리 끔 환경에서 동시 회수 시 REVOKE 기록 2건(11.8 기본 설정에서는 없음). 선택지: 회수 행 FOR UPDATE / 삭제 0행이면 기록 생략.
3. 9.6: 쿼리·경로 int의 lax 변환("1.0"·"2_0"·" 2 "·"+2") 엄격화 여부(page·size·top·capacity_min/max·grantee_user_id·경로 ID).
4. 9.4: `STATION_NOT_FOUND`는 문자열 비교 유지(대소문자만 다른 원본 ID는 오류) — DB 정렬 기준으로 맞출지.
---

## 진행 기록

| 날짜 | 내용 |
|---|---|
| 2026-12-04 | 0단계 완료. 에이전트 운영 지침 보완(D-051~D-054), SEED_ADMIN_EMAIL 미추가(D-050). 병렬 선행 구현(백엔드·프런트)은 사용자 지시로 일시 정지, 이후 순차 진행으로 전환. `.env` 루트 이동·열람 금지(D-019), DB 접속 확인 완료 |
| 2026-12-04 | 1.1~1.3 완료(backend-dev, 110.0k). `.env.example`의 `MARIA_PASSWORD`가 실제 값으로 보임 → 사용자 확인 요청 |
| 2026-12-04 | 1단계 완료: qa(65.2k), 개발 DB 마이그레이션(43.3k). 중지 기준을 '40% 도달 시'로 보완(D-055) |
| 2026-12-04 | 2.1~2.2 완료(97.6k+3.3k), 인증 qa 실서버 8/8 통과(71.7k). 연동 서버는 테스트 DB 연결 런처 사용 |
| 2026-12-04 | 2.4~2.5 완료(103.5k): DTO 일치, client 시나리오 26/26, refresh 경합 버그 1건 수정(05_frontend 6절). 2.3은 사용자 실행 대기로 두고 3단계 진행 |
| 2026-12-04 | 3.1~3.2a 완료(95.4k+7.5k): 권한 테스트 37건, 전체 108 passed. 위임 유효성 D-057(4단계 구현)·D-058 확정 |
| 2026-12-04 | 권한 실서버 qa 9/9 통과(91.0k) |
| 2026-12-04 | 3.3 완료: 권한 화면 실서버 시나리오 58/58·DTO 17/17, 자기 역할 잠금·해제 버튼 조건·필드 오류 연결 보완. 3단계 종료 |
| 2026-12-04 | 4.1~4.2 완료(100.9k): 회원 테스트 40건, 전체 148 passed, D-057 구현, SUPER 잠금 순서 교착 수정 |
| 2026-12-04 | 회원 qa(99.4k): 6/7 통과, 동시 SUPER 비활성화 시 MariaDB 1020으로 500(72/120회) → 4.2b 수정 위임. 불변식·교착 없음은 충족 |
| 2026-12-04 | 4.2b(35.4k): 잠금 전 스냅샷 종료(begin_locking) + 1020·1213→409 안전망. head 재검증 148 passed, 동시성 5종×20회 500 0건 (docs/00 7절) |
| 2026-12-04 | 4.3 완료: 회원 화면 실서버 시나리오 65/65·DTO 19/19, 오류 안내(범위·마지막 최고관리자·충돌) 보완. 4단계 종료 |
| 2026-12-04 | 5.1~5.2(117.9k): load_raw 보완(ASCII 숫자·INT 상한·DB 오류 파일 단위 FAILED·`--use-test-db`), test_raw 83건, 전체 230 passed·1 xfailed. 실제 master.csv 26행 좌표가 소수 8자리 초과(DECIMAL(10,8)/(11,8)) → 정지-결정 |
| 2026-12-04 | 자원 중지 기준 변경: 5시간 토큰 한도 80%→90%(D-059). 세션 인계 정리 |

| 2026-12-04 | 5~7단계 완료(D-060~D-063), 시드 superadmin(D-064), 8.1 계약 확정(D-065), 8.2~8.7 백엔드 완료(B1 274→B2 288 passed). 컨텍스트 50% 초과로 사용자 지시 인계 |
| 2026-12-06 | 새 PC 세팅(work/SETUP_NEW_PC.md)·개발 DB 결과 반영, 8.3~8.7 화면(F1~F3) 완료, docs/06 보완, 8.8 제출 문서 갱신. 사용자 지시로 인계 |
| 2026-12-06 | main push, docs/06 계약 차이 3건 보완, 6.3 제출 전 통합 재검증 375/375(D-066, `tools/qa/` 4개), 문서 상태 표기 정리 |
| 2026-12-07 | (ROADMAP 밖 사용자 지시) `submission/` 제출 폴더·아키텍처 구성도 갱신(SVG·PNG), 세션 만료 8시간·refresh 24시간(D-067), codex-agent·qa-verifier 운용(D-068·D-069), `tools/copy_submission.py`. 커밋·push |
| 2026-12-07 | (ROADMAP 밖 사용자 지시) Codex 독립 QA: 정적 1회(결함 13건, 미검토), 실제 실행 1회(492건 중 PASS 480·BLOCKED 12, 결함 0, 검증 미완료). Codex QA 지침 D-070(`work/QA_TASKS.md`, 실제 실행 필수) 커밋·push |
| 2026-12-07 | 정적 QA 13건 타당성 검토(타당 10·부분 타당 3, 8·11번 실행 재현) → 사용자 지정으로 9단계 T5 태스크 생성(1·3·6·7·8·10·11 수정, 4 보류, 2·5·9·12·13 기록만, D-071). 착수 지시 대기, 9.1 방식 A 확정 |
| 2026-12-07 | 9단계 착수(사용자 지시): 9.1(frontend-dev)·9.2(backend-dev) 병렬 위임 |
| 2026-12-07 | 9단계 완료: 9.2→9.3→9.6→9.4→9.5 순차, 9.1 병렬, 9.7 통합 검증(PASS 23·FAIL 1 기존 결함). pytest 317. 미커밋. 미결 4건(9절 끝) |
