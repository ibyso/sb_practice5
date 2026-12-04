// 보호 라우트
// - 비로그인 → /login (돌아올 경로 기억)
// - 메뉴 권한 없음(현재 menus 에 없는 메뉴) → '접근 권한이 없습니다'
import type { ReactNode } from 'react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../auth/useAuth';
import { ErrorState, Forbidden, Loading } from './StatusViews';

function BootGate({ children }: { children: ReactNode }) {
  const { status, bootError, retryBoot } = useAuth();
  if (status === 'loading') return <Loading text="로그인 상태를 확인하는 중입니다…" />;
  if (status === 'error')
    return (
      <div className="boot-error">
        <ErrorState error={bootError} onRetry={retryBoot} />
      </div>
    );
  return <>{children}</>;
}

export function RequireAuth() {
  const { status } = useAuth();
  const location = useLocation();
  return (
    <BootGate>
      {status === 'authenticated' ? (
        <Outlet />
      ) : (
        <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
      )}
    </BootGate>
  );
}

/** 비로그인 전용. 로그인되면 기억한 경로(state.from) 또는 / 로 이동합니다. */
export function GuestOnly() {
  const { status } = useAuth();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from;
  const target = from && from.startsWith('/') && !from.startsWith('/login') ? from : '/';
  return <BootGate>{status === 'authenticated' ? <Navigate to={target} replace /> : <Outlet />}</BootGate>;
}

/** 메뉴 code 접근 확인. fn 을 주면 해당 실행권도 확인합니다. */
export function RequireMenu({ code, fn, children }: { code: string; fn?: string; children: ReactNode }) {
  const { menus } = useAuth();
  const menu = menus.find((m) => m.code === code);
  if (!menu || (fn && !menu.functions.includes(fn))) return <Forbidden />;
  return <>{children}</>;
}
