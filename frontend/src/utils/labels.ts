// 코드 → 화면 표시 이름
export const ROLE_OPTIONS: { code: string; name: string }[] = [
  { code: 'SUPER_ADMIN', name: '최고관리자' },
  { code: 'MID_ADMIN', name: '중간관리자' },
  { code: 'ADMIN', name: '일반 관리자' },
  { code: 'USER', name: '사용자' },
];

export function roleName(code: string | null | undefined): string {
  if (!code) return '-';
  return ROLE_OPTIONS.find((r) => r.code === code)?.name ?? code;
}

export const STATUS_LABEL: Record<string, string> = { ACTIVE: '활성', INACTIVE: '비활성' };
export const SOURCE_LABEL: Record<string, string> = { SELF: '직접 가입', ADMIN: '관리자 등록', SEED: '초기 생성' };
export const AREA_LABEL: Record<string, string> = { USER: '분석·요청', ADMIN: '관리' };

export const FUNCTION_CODES = ['view', 'create', 'update', 'status', 'download', 'apply'] as const;
export const FUNCTION_LABEL: Record<string, string> = {
  view: '조회',
  create: '등록',
  update: '수정',
  status: '상태 변경',
  download: '다운로드',
  apply: '반영',
};

export const PERMISSION_ACTION_LABEL: Record<string, string> = {
  GRANT_MENU: '메뉴 접근 부여',
  REVOKE_MENU: '메뉴 접근 회수',
  GRANT_FUNCTION: '기능 부여',
  REVOKE_FUNCTION: '기능 회수',
  DELEGATE: '위임',
  UNDELEGATE: '위임 해제',
  MENU_UPDATE: '메뉴 설정 변경',
};

export const MEMBER_ACTION_LABEL: Record<string, string> = {
  CREATE: '등록',
  UPDATE: '정보 수정',
  STATUS: '상태 변경',
  ROLE: '역할 변경',
};

export function label(map: Record<string, string>, code: string | null | undefined): string {
  if (code === null || code === undefined || code === '') return '-';
  return map[code] ?? code;
}
