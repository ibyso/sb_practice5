// 권한·메뉴 관리 화면의 오류 문구 (docs/02_permissions.md 6·7·10절)
// 서버 메시지를 버리지 않고, 코드별 안내를 앞에 붙여 사용자가 원인을 알 수 있게 합니다.
import { isApiError } from '../api/client';

/** 변경 요청(PUT·PATCH·POST·DELETE) 실패 문구 */
export function permissionErrorText(e: unknown): string {
  if (!isApiError(e)) return '요청을 처리하지 못했습니다.';
  switch (e.code) {
    case 'SCOPE_FORBIDDEN':
      return `변경할 수 있는 범위(위임 범위)를 벗어났습니다. ${e.message}`;
    case 'FORBIDDEN':
      return `권한이 없습니다. ${e.message}`;
    case 'MENU_FORBIDDEN':
    case 'FUNCTION_FORBIDDEN':
      return '이 작업을 할 권한이 없습니다. 권한이 바뀌었을 수 있으니 화면을 다시 확인하세요.';
    case 'CONFLICT':
      return e.message || '이미 처리된 요청입니다.';
    default:
      return e.message;
  }
}

/** 403(권한·범위) 이면 true: 화면이 권한 정보(me·matrix)를 다시 받아야 하는 경우 */
export function isPermissionDenied(e: unknown): boolean {
  return isApiError(e) && e.status === 403 && e.code !== 'CSRF_INVALID';
}
