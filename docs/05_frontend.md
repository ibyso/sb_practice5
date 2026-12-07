# 05 · 프런트엔드 화면 계약

- 작성 2026-12-04 · head_agent. 뒤 절이 앞 절보다 우선. 근거: D-010, D-015, D-018, 요구사항 4·6절. API는 01~04 문서.

## 1. 기술·구조

- React 18+ / Vite / TypeScript / React Router / Recharts(대기 화면용, 지금은 설치만 해도 됨). 상태관리 라이브러리는 쓰지 않고 Context로 인증 상태 관리.
- `src/api/client.ts`: `fetch` 래퍼. `credentials:"include"`, 변경 메서드에 `X-CSRF-Token`, 401 `TOKEN_EXPIRED`/`AUTH_REQUIRED` → single-flight refresh → 1회 재시도, refresh 실패 시 세션 만료 처리 후 `/login`(01_auth 9절). 오류는 `ApiError {status, code, message, field, errors, row}`로 throw. 네트워크 실패는 status 0.
- API 기본 주소 `import.meta.env.VITE_API_BASE ?? "http://localhost:8000"`.

## 2. 스타일 (요구사항 6절)

- 배경 `#F4F7FA`, 본문 `#12304A`, 강조 `#007A76`. 글꼴 Pretendard(웹폰트 CDN 또는 `pretendard` npm) + 시스템 대체.
- 모바일 한 열, 넓은 화면(≥ 1024px) 2열 가능. 키보드 포커스 표시(`:focus-visible` 강조색 외곽선).
- 상태 표시 공통 컴포넌트: 로딩 / 빈 결과('조건에 맞는 데이터가 없습니다') / 오류('데이터를 불러오지 못했습니다' + 다시 시도 버튼). 실패를 0이나 빈 목록으로 표시하지 않음.
- **공통 헤더**: 왼쪽에 `logo/EDU_로고.png`를 `src/assets/edu_logo.png`로 복사해 사용(`alt="EDU"`, 원본 비율·투명 배경 유지, 높이 32~40px, 모바일에서 메뉴·제목과 겹치지 않게), 옆에 서비스 이름 `공공자전거 재배치 점검`. 오른쪽에 사용자 표시 이름, 내 정보, 로그아웃.
- 로그인 화면에도 로고 + 서비스 이름. **자전거 사진**(`src/assets/bike.jpg`)은 로그인(첫) 화면에 사용.

## 3. 라우트

| 경로 | 화면 | 접근 | 구현 |
|---|---|---|---|
| `/login` | 로그인 | 비로그인 | 구현 |
| `/signup` | 회원 가입 | 비로그인 | 구현 |
| `/` | 로그인 후 `menus`의 첫 메뉴로 이동, 메뉴가 없으면 `/me` | 로그인 | 구현 |
| `/me` | 내 정보 조회·수정 | 로그인 | 구현 |
| `/me/password` | 비밀번호 변경 | 로그인 | 구현 |
| `/dashboard`, `/stations`, `/stations/:stationId`, `/my/requests` | 사용자 분석·요청 | 메뉴 권한 | ⏸ '준비 중 — SYNCBOX 결과 연동 대기' 안내 화면 |
| `/admin/members` | 회원 목록(검색·역할·상태 필터·페이지) | ADMIN_MEMBERS | 구현 |
| `/admin/members/new` | 신규 회원 등록 | ADMIN_MEMBERS create | 구현 |
| `/admin/members/:id` | 회원 상세·수정·상태·역할·변경 기록 | ADMIN_MEMBERS | 구현 |
| `/admin/permissions` | 탭: 역할별 권한 매트릭스 / 메뉴 설정(SUPER만 편집) / 위임 범위 / 변경 기록 | ADMIN_PERMISSIONS | 구현 |
| `/admin/raw` | 파일 탭(대여소·대여·반납) + 기간·헤더 필터 + 건수·페이지 | ADMIN_RAW | 구현 |
| `/admin/results`, `/admin/requests` | 전처리 결과·조치 요청 | 메뉴 권한 | ⏸ 안내 화면 |

- 보호 라우트: 비로그인 → `/login`(돌아올 경로 기억). 메뉴 권한 없음(현재 `menus`에 없는 path) → '접근 권한이 없습니다' 화면. 서버 403도 같은 화면.
- 네비게이션은 `MeResponse.menus`로만 그림(area별 그룹, sort_order 순). 버튼은 `functions`에 따라 숨김/비활성(예: update 없으면 저장 버튼 없음). 서버가 최종 판정.
- 회원 목록 → 상세 → 목록 복귀 시 검색 조건 유지(쿼리스트링 사용).

## 4. 폼 동작

- 필드 오류는 해당 입력란 아래에 표시(`errors[]`/`field` 사용). 409 중복은 해당 필드(login_id/email)에 표시.
- 가입·등록 실패 시 일반 입력값 유지, 비밀번호·확인란은 비움. 가입 성공 → `/login`으로 이동 + '가입이 완료되었습니다' 안내.
- 로그인 실패는 공통 문구. 로그아웃 → 상태 초기화 후 `/login`.
- 내 정보: 로그인 아이디·역할·상태·가입일·등록 경로는 읽기 전용. 저장 후 서버 응답으로 갱신, 취소 시 이전 값 복원.
- 비밀번호 길이 12~128자 클라이언트 검사(공백 가공 없음).

## 5. 계약 보완 (2026-12-04, 앞 절보다 우선)

- 계약 외 클라이언트 처리 승인: 401 `AUTH_REQUIRED` → refresh 1회 시도 후 성공하면 원 요청 1회 재시도, refresh 실패 시 세션 만료 처리 후 `/login`(2026-12-07 9.1 갱신, 01_auth 9절. 그 전에는 곧바로 세션 만료 처리), 403 `CSRF_INVALID` → CSRF 재발급 후 1회 재시도.
- 위임 등록의 받는 사람 선택은 `GET /api/admin/delegations/candidates` 사용(02_permissions 9절). 회원 목록 API로 대체하지 않음.
- 권한 매트릭스 역할 선택에서 SUPER_ADMIN 제외(변경 불가이므로).

## 6. 계약 보완 (2026-12-04, 앞 절보다 우선)

- refresh 경합 보정: 동시 요청 중 하나가 refresh 회전 직후 옛 ACCESS로 도착해 401 `AUTH_REQUIRED`를 받으면, 진행 중인 refresh가 있으면 그것을 기다리고, 그 사이 인증 세대(login·refresh 성공 횟수)가 바뀌었으면 새 refresh 없이 새 쿠키로 1회 재시도합니다(이미 회전된 REFRESH 재사용으로 세션이 폐기되는 것을 막음). 둘 다 아니면 5절대로 refresh 1회 후 재시도합니다(2026-12-07 9.1 갱신). API·DTO 변경 없음(2.5 실서버 연동에서 재현·수정).
