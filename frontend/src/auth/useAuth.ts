import { useContext } from 'react';
import { AuthContext, type AuthContextValue } from './AuthContext';
import type { MenuItem } from '../api/types';

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('AuthProvider 안에서만 사용할 수 있습니다.');
  return ctx;
}

/** 메뉴 code 로 현재 사용자의 메뉴 항목을 찾습니다(없으면 접근 권한 없음). */
export function useMenu(code: string): MenuItem | undefined {
  const { menus } = useAuth();
  return menus.find((m) => m.code === code);
}

/** 메뉴의 실행권 보유 여부 */
export function useCan(code: string, fn: string): boolean {
  const menu = useMenu(code);
  return !!menu && menu.functions.includes(fn);
}
