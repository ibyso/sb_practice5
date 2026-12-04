// 회원 관리 화면의 오류 문구 (docs/03_members.md 1·3·5절, docs/00_common.md 4·7절)
// 서버 메시지를 버리지 않고, 코드별로 사용자가 다음에 할 일을 덧붙입니다.
import { isApiError } from '../api/client';

/** 회원 변경 요청(PATCH·PUT status/role) 실패 문구 */
export function memberErrorText(e: unknown): string {
  if (!isApiError(e)) return '요청을 처리하지 못했습니다.';
  switch (e.code) {
    case 'SCOPE_FORBIDDEN':
      // 대상(또는 새 역할)이 행위자보다 하위가 아님. 화면은 최신 권한으로 다시 조회합니다.
      return `${e.message} 자신보다 하위 역할의 회원만 변경할 수 있습니다.`;
    case 'MENU_FORBIDDEN':
    case 'FUNCTION_FORBIDDEN':
    case 'FORBIDDEN':
      return '이 작업을 할 권한이 없습니다. 권한이 바뀌었을 수 있으니 화면을 다시 확인하세요.';
    case 'LAST_SUPER_ADMIN':
      // can_change_* 는 마지막 최고관리자 여부를 반영하지 않으므로 여기서 안내합니다(03_members 5절).
      return `${e.message} 다른 최고관리자를 먼저 활성화하거나 지정한 뒤 다시 시도하세요.`;
    case 'CONFLICT':
      return e.message || '다른 변경과 동시에 처리되었습니다. 잠시 후 다시 시도하세요.';
    case 'NOT_FOUND':
      return '회원을 찾을 수 없습니다. 목록에서 다시 확인하세요.';
    default:
      return e.message;
  }
}

/** 권한·범위(403) 또는 대상 없음(404)이면 true: 상세(can_*)·메뉴 권한을 다시 받아야 하는 경우 */
export function needsMemberReload(e: unknown): boolean {
  return isApiError(e) && ((e.status === 403 && e.code !== 'CSRF_INVALID') || e.status === 404);
}

/** 메뉴·실행권이 바뀌었을 수 있는 403 이면 true: me(menus)를 다시 조회 */
export function needsMeReload(e: unknown): boolean {
  return isApiError(e) && e.status === 403 && (e.code === 'MENU_FORBIDDEN' || e.code === 'FUNCTION_FORBIDDEN');
}
