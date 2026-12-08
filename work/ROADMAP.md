# 개발 진행 순서 (ROADMAP)

- 작성 2026-12-04 · head_agent. 사용자 지시(2026-12-04)에 따라 **한 번에 한 단계씩** 순차 진행하며, 단계를 시작할 때마다 사용자 지시를 받습니다.
- 상태: ✅ 완료 · 🔄 진행 중 · ⬜ 대기 · ⏸ 보류(사용자 결정·외부 의존). 작업 ID는 `work/TASKS.md`, 결정 ID는 `work/DECISIONS.md`, 계약은 `docs/`.
- 각 단계의 개발·검수·보완은 backend-dev/frontend-dev에 위임하고(검수·수정 최대 2회차, 미해결·중대 결정은 보고 후 정지), head_agent는 **완료 기준 명령을 1회 재실행**해 ✅로 바꿉니다. 확인하지 못한 항목은 "미확인"으로 남깁니다.
- qa는 **6.1 통합 검증에서만** 실시(D-061, 2026-12-04). 이전 기준(1.4·2·3단계·5.3 직전·8.3)은 폐지. 1.4·2·3단계 qa는 이미 완료.
- 서브에이전트 로그: `work/AGENT_LOG.md`. 세션 중지 조건: 컨텍스트 40% 이상 또는 5시간 토큰 한도 90% 이상 소모(ORCHESTRATION 14절, D-059).

**▶ 현재 위치: 10·11단계 완료·커밋·push(2026-12-08). 다음 지시 대기**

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
| 10 | 9단계 후속 수정(만료 안내·회수 기록·STATION_NOT_FOUND·정수 파라미터) | T6-1~T6-5 | ✅ (D-072·D-074, 2026-12-08 완료) |
| 11 | 주소 page 값 정규화(05→1페이지) | T7-1~T7-2 | ✅ (D-075, 2026-12-08 완료) |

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

### 9단계 설계·결과 요약
- 태스크별 원인·방식·수정 파일·영향 확인·완료 기준 원문은 커밋 `5afcfbb`의 이 절, 구현은 `ecaa1ca`(`git show ecaa1ca --stat`)에 있습니다.
- 9.1 `client.ts`: 401 `AUTH_REQUIRED`도 refresh 1회 후 원 요청 1회 재시도. 9.2 로그인·비밀번호 변경 사용자 행 `FOR UPDATE` 직렬화. 9.3 권한 PUT 1062→409(`_commit_change`). 9.4 `station_id_keys`(DB `WEIGHT_STRING … COLLATE utf8mb4_unicode_ci`)로 `DUPLICATE_KEY`·`STATION_ATTR_CONFLICT` 판정, 10자리 초과 정수 `INVALID_INTEGER`. 9.5 `load_raw.py` `GET_LOCK('load_raw:<DB 이름>:<file_kind>', 60)`. 9.6 `StatusChange` StrictInt.
- 테스트 기준선(2026-12-07): pytest 317, qa_api 297, qa_browser 73, qa_schema 일치.
- 후속 미결 4건은 D-072로 결정되어 10단계로 이관.

## 10. 9단계 후속 수정 ✅ (T6, D-072·D-074, 2026-12-08 완료)

- **공통 규칙:** 9절과 같음(영역 밖 수정 최소화·"영향 확인" 보고, API·DTO·쿠키·스키마 변경 필요 시 정지-결정, 새 잠금 경로는 `begin_locking(db)`, 재현 테스트 수정 전 실패 → 후 통과, 검수 2회 한도). 지시문에는 이전 태스크의 미커밋 파일을 건드리지 말고 stash·checkout·reset을 쓰지 말라는 문구를 넣습니다.
- **실행 순서:** 백엔드 10.2 → 10.3 → 10.4 순차(테스트 DB 공유), 10.1(프런트)은 병렬 가능하되 **실서버·테스트 DB 접근은 백엔드 태스크 종료 후**. 마지막 10.5 통합 검증.
- **완료 판정(head_agent):** 완료 기준 명령 1회 재실행(전체 pytest 약 3분) + diff 범위 확인.

| 번호 | 작업 | ID | 상태 |
|---|---|---|---|
| 10.1 | 세션 만료 안내 표시 | T6-1 | ✅ 2026-12-08 AuthContext sessionNotice(Context 전달), head build·lint 재실행, 10.5 실서버 AUTH_REQUIRED 5/5·TOKEN_EXPIRED 5/5·비활성화 3/3 표시 |
| 10.2 | 권한 회수 기록 중복 방지 | T6-2 | ✅ 2026-12-08 Core DELETE rowcount 0이면 기록 생략, 재현 테스트 3건(수정 전 기록 2건 실패·후 통과), head pytest 320 passed 재실행 |
| 10.3 | `STATION_NOT_FOUND` DB 정렬 규칙 기준 | T6-3 | ✅ 2026-12-08 정렬 규칙 utf8mb4_unicode_ci 확인, 원본 ID도 station_id_keys 비교 키로 판정(result_file.py), 재현 테스트 2건(수정 전 실패·후 통과), 정상 파일 VALID·해시 불변·시간 차이 없음, docs/06 2.3절, head pytest 322 passed 재실행 |
| 10.4 | 쿼리·경로 정수 파라미터 엄격 검증 | T6-4 | ✅ 2026-12-08 공통 BeforeValidator(`paging.py` IntParam·STRICT_INT_PARAM) 26개 파라미터, 앞자리 0·음수 거부(D-074), 경로 -1은 404→400, test_int_params 103건(수정 전 63 실패), OpenAPI 표기 불변, docs/00·11·submission 갱신, RawDataPage INT_RE 맞춤, head pytest 425·build·lint 재실행 |
| 10.5 | 통합 검증 | T6-5 | ✅ 2026-12-08 qa-verifier 전 항목 PASS: pytest 425, qa_schema 일치, qa_api 297/297, qa_browser 73/73, build·lint, 새 `tools/qa/qa_t6.py`(10.1~10.4 실서버·브라우저) 실패 0, 동시 회수 500 0건 |

### 10.1 세션 만료 안내 표시 (frontend-dev)
- **현상(9.7 실측):** refresh 실패(401 `SESSION_EXPIRED`) 후 `/login`으로 이동하지만 "세션이 만료되었습니다. 다시 로그인하세요." 안내가 없음(docs/01 9절 위반). `history.state.usr`가 `{from}`뿐. AUTH_REQUIRED 경로 5/5, 기존 TOKEN_EXPIRED 경로 3/3 재현, 계정 비활성화 후에도 같음. StrictMode로 refresh가 2회 나가면 가끔 표시(경합).
- **추정 원인:** `frontend/src/auth/AuthContext.tsx` 65~72행 세션 만료 처리기가 `clear()`(status→anonymous) 후 `navigate('/login', {state:{message}})`를 부르는데, `frontend/src/components/Guards.tsx` 29행 `RequireAuth`가 `<Navigate to="/login" state={{from}}>`로 덮어씀.
- **방식:** 만료 안내가 가드 이동에 덮이지 않게 함(예: 만료 메시지를 상태로 보관해 로그인 화면이 읽게 하거나, 가드가 만료 메시지를 함께 넘기게 함). 원인 확정 후 최소 수정. API 변경 없음.
- **재현 절차:** 로그인 → `/me` "수정" → 쿠키 `session_token`·`refresh_token` 모두 삭제 → "저장" → `/login`의 `.notice` 확인. 보호 화면 조회(회원 목록 검색)와 다른 컨텍스트에서 계정 비활성화 후 동작도 확인.
- **영향 확인:** 로그인 화면의 기존 `from` 복귀 동작, 로그아웃 버튼(안내 없이 이동), 앱 시작 시 비로그인 접근(안내 없음이 맞음), `tools/qa/qa_browser.py` 시나리오.
- **완료 기준:** build·lint 통과, 위 재현 절차에서 안내 표시(실서버, 백엔드 태스크 종료 후 또는 10.5에서 확인).

### 10.2 권한 회수 기록 중복 방지 (backend-dev)
- **현상(9.3 보고):** `innodb_snapshot_isolation`이 꺼진 MariaDB에서 같은 권한을 동시에 회수하면 두 요청 모두 200, 나중 DELETE는 0행(SAWarning)인데 REVOKE 변경 기록이 2건 남음. 11.8 기본(켬)에서는 1020→409라 발생하지 않음.
- **방식(D-072):** 회수 시 실제로 지운 행 수가 0이면 변경 기록(`permission_change_logs`)을 남기지 않음(응답은 기존과 같은 200, 최종 상태 불변). 잠금 추가 방식은 쓰지 않음.
- **수정 파일:** `backend/app/api/admin_permissions.py`(메뉴 접근·기능 PUT 회수 경로), `backend/tests/test_permissions.py`(9.3의 `snapshot_isolation` 픽스처·동시 회수 테스트 재사용, 스냅샷 끔 조건 추가).
- **영향 확인:** 부여 경로·9.3의 1062→409 처리 불변, 단건 회수 기록 1건 유지, 이미 없는 행 회수(기존 200·기록 없음) 불변, 변경 기록 조회 화면.
- **완료 기준:** 스냅샷 끔 동시 회수 시 기록 1건(수정 전 2건 실패 확인), `uv run pytest tests/test_permissions.py`·전체 통과.

### 10.3 `STATION_NOT_FOUND` DB 정렬 규칙 기준 (backend-dev)
- **현상(9.4 보고):** `DUPLICATE_KEY`·`STATION_ATTR_CONFLICT`는 9.4에서 DB 비교 키(`station_id_keys`, `WEIGHT_STRING … utf8mb4_unicode_ci`)로 판정하지만, `STATION_NOT_FOUND`(원본 대여소 존재 확인)는 Python 문자열 비교라 원본 `ST-1`·파일 `st-1`이면 오류. 분석 조인은 ci 정렬이라 같은 대여소로 봄.
- **방식(D-072):** 원본 대여소 ID 집합도 같은 DB 비교 키로 바꿔 존재 여부를 판정(저장 값은 원문 유지). 먼저 `raw_stations.station_id`의 실제 정렬 규칙이 `utf8mb4_unicode_ci`인지 확인하고, 다르면 정지-결정. docs/06 2.3절 `STATION_NOT_FOUND` 행 문구 갱신.
- **수정 파일:** `backend/app/services/result_file.py`, `backend/app/services/results.py`(raw_ids 조회·키 계산), `backend/tests/test_results_upload.py`, `docs/06_results.md`.
- **영향 확인:** 정상 파일 `backend/storage/station_hourly.xlsx`(6,998행) VALID·content_hash·미리보기 시간(9.4 기준 약 0.74초), 반영 재검증(`_revalidate`), 9.4 테스트, 원본 대여소가 빈 경우.
- **완료 기준:** 원본과 대소문자만 다른 ID → `STATION_NOT_FOUND` 없음(수정 전 실패 확인), `uv run pytest tests/test_results_upload.py tests/test_results_analysis.py`·전체 통과.

### 10.4 쿼리·경로 정수 파라미터 엄격 검증 (backend-dev)
- **현상(9.6 보고):** 요청 본문 모델은 모두 Strict이지만, 쿼리·경로의 lax `int`가 `"1.0"`→1, `" 2 "`→2, `"+2"`→2, `"2_0"`→20, `"02"`→2로 조용히 변환(`"0x10"`·`"1e3"`은 거부). docs/00 77행 원칙 위반.
- **대상:** `app/api/paging.py:23-24` page·size(목록 API 전체), `analytics.py:73` top, `admin_raw.py:79-80` capacity_min·max, `admin_permissions.py:208` grantee_user_id(쿼리), 경로 ID `admin_members.py`(member_id 5곳)·`admin_permissions.py:305`(delegation_id)·`admin_results.py:112,119,130,141`(upload_id)·`requests.py:95,162,168`(req_id). 줄 번호는 9단계 커밋 시점 기준.
- **방식(D-072):** 문자열로 받아 ASCII 숫자만(`^[0-9]+$`, 길이 상한) 검사하는 공통 의존성/타입으로 바꾸고, 위반 시 기존 400 `VALIDATION_ERROR`(field 지정) 형식. 앞자리 0(`"02"`) 처리는 docs/00의 기존 정수 규칙을 따르고, 규칙이 없으면 정지-결정. 범위 검사(ge·le) 유지, OpenAPI 타입 표기 변화가 있으면 docs/11과 대조해 보고.
- **수정 파일:** 위 대상 파일, 공통 의존성(예: `app/api/paging.py` 또는 새 공통 모듈), 관련 테스트, 필요 시 docs/00·11 문구 → `submission/` 재복사.
- **영향 확인:** 프런트가 보내는 page·size·ID 형식(`frontend/src/api/endpoints.ts`), `tools/qa/qa_api.py`의 쿼리 사용, 경로 ID 404/400 순서, 기존 테스트.
- **완료 기준:** 위 lax 입력 모두 400(수정 전 실패 확인), 정상 정수 입력 불변, 전체 pytest 통과.

### 10.5 통합 검증 (qa-verifier, D-069)
- 전체 pytest, `tools/qa/` qa_schema·qa_api·qa_browser 회귀(기준선 pytest 317·qa_api 297·qa_browser 73), build·lint, 10.1 실서버 안내 표시, 10.2~10.4 실서버 스모크. 개발 DB 쓰기 금지, 서버 종료 확인.

---

## 11. 주소 page 값 정규화 수정 🔄 (T7, D-075, 2026-12-08 사용자 지시)

- 현상: 화면 4곳(`RawDataPage`·`ResultsPage`·`MemberListPage`·`analytics/StationListPage`)과 `utils/requests.ts`가 주소의 `page`를 `/^\d+$/` 검사 후 `Number()`로 바꿔 `05`→5로 조용히 변환. 방식(D-075): 표준 표기 `^[1-9][0-9]*$`만 그 값, 그 밖은 1페이지.

| 번호 | 작업 | ID | 상태 |
|---|---|---|---|
| 11.1 | page 파싱 5곳 수정(frontend-dev) | T7-1 | ✅ 2026-12-08 공통 헬퍼 `utils/pageParam.ts`(6개 화면), head build·lint 재실행 |
| 11.2 | 검증(head build·lint, qa-verifier 브라우저 소규모 + qa_browser 회귀) | T7-2 | ✅ 2026-12-08 qa_browser 73/73, 새 `tools/qa/qa_t7_page.py` 48/48(6개 화면 page=2·비표준 값 1페이지·이동·목록 복귀) |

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
| 2026-12-07 | 9단계 커밋·push(`ecaa1ca`). 후속 4건 사용자 결정(D-072) → 10단계 T6 태스크 생성, 9절 설계 본문은 요약으로 압축. 다음 세션 착수 |
| 2026-12-08 | 10단계 완료: 10.1·10.2 병렬 → 10.3 → 10.4(앞자리 0 거부 D-074, RawDataPage 입력 규칙 포함) → 10.5 통합 검증 전 항목 PASS. pytest 425. Codex BLOCKED 12건 무시(D-073). 미커밋 |
| 2026-12-08 | 11단계 완료(D-075): 주소 page 비표준 값 1페이지, qa_browser 73/73·qa_t7_page 48/48. 10·11단계 커밋·push(사용자 지시) |
