// 인증 상태 Context (docs/01_auth.md 9절)
// - 앱 시작: GET /api/auth/me → 401(TOKEN_EXPIRED/AUTH_REQUIRED)이면 refresh 1회 → 실패 시 비로그인
// - 로그인·refresh 직후 CSRF 토큰이 메모리에 없으면 GET /api/auth/csrf
// - refresh 실패(세션 만료) → 상태 초기화 후 /login 으로 이동하며 '세션이 만료되었습니다' 안내
import { createContext, useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ensureCsrfToken,
  isApiError,
  refreshSession,
  setCsrfToken,
  setPermissionDeniedHandler,
  setRefreshedHandler,
  setSessionExpiredHandler,
} from '../api/client';
import { authApi } from '../api/endpoints';
import type { MeResponse, MenuItem, UserProfile } from '../api/types';

export type AuthStatus = 'loading' | 'authenticated' | 'anonymous' | 'error';

export interface AuthContextValue {
  status: AuthStatus;
  user: UserProfile | null;
  menus: MenuItem[];
  /** 앱 시작 시 서버 연결 실패 등 */
  bootError: unknown;
  retryBoot: () => void;
  login: (loginId: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  /** 내 정보 수정 후 헤더 표시 이름 등을 갱신 */
  updateUser: (u: UserProfile) => void;
  /** 메뉴 권한이 바뀌었을 수 있을 때 me 를 다시 조회 */
  reloadMe: () => Promise<void>;
}

// eslint-disable-next-line react-refresh/only-export-components
export const AuthContext = createContext<AuthContextValue | null>(null);

export const SESSION_EXPIRED_MESSAGE = '세션이 만료되었습니다. 다시 로그인하세요.';

export function AuthProvider({ children }: { children: ReactNode }) {
  const navigate = useNavigate();
  const [status, setStatus] = useState<AuthStatus>('loading');
  const [me, setMe] = useState<MeResponse | null>(null);
  const [bootError, setBootError] = useState<unknown>(null);
  const [bootTick, setBootTick] = useState(0);
  const loggingOut = useRef(false);
  /** 403 권한 오류로 me 재조회 중인지(동시 403 은 한 번만 조회) */
  const meReloading = useRef(false);

  const applyMe = useCallback((m: MeResponse) => {
    setMe(m);
    setStatus('authenticated');
  }, []);

  const clear = useCallback(() => {
    setCsrfToken(null);
    setMe(null);
    setStatus('anonymous');
  }, []);

  // client.ts 처리기 등록
  useEffect(() => {
    setRefreshedHandler((m) => applyMe(m));
    setSessionExpiredHandler(() => {
      clear();
      if (loggingOut.current) return;
      navigate('/login', {
        replace: true,
        state: { message: SESSION_EXPIRED_MESSAGE, from: window.location.pathname + window.location.search },
      });
    });
    // 메뉴·실행권 403: 역할·권한이 바뀌었을 수 있으므로 me 를 다시 읽어 헤더 메뉴와 화면 권한을 맞춥니다.
    setPermissionDeniedHandler(() => {
      if (meReloading.current) return;
      meReloading.current = true;
      authApi
        .me()
        .then((m) => applyMe(m))
        .catch(() => undefined)
        .finally(() => {
          meReloading.current = false;
        });
    });
    return () => {
      setRefreshedHandler(null);
      setSessionExpiredHandler(null);
      setPermissionDeniedHandler(null);
    };
  }, [applyMe, clear, navigate]);

  // 앱 시작 시 로그인 상태 확인
  useEffect(() => {
    let alive = true;
    (async () => {
      setStatus('loading');
      setBootError(null);
      try {
        let m: MeResponse;
        try {
          m = await authApi.meNoRecovery();
        } catch (e) {
          if (isApiError(e) && e.status === 401 && (e.code === 'TOKEN_EXPIRED' || e.code === 'AUTH_REQUIRED')) {
            try {
              m = await refreshSession();
            } catch (re) {
              if (isApiError(re) && re.status === 401) {
                if (alive) clear();
                return;
              }
              throw re;
            }
          } else if (isApiError(e) && e.status === 401) {
            if (alive) clear();
            return;
          } else {
            throw e;
          }
        }
        if (!alive) return;
        applyMe(m);
        // CSRF 토큰 확보 (실패해도 변경 요청 시 다시 시도)
        ensureCsrfToken().catch(() => undefined);
      } catch (e) {
        if (!alive) return;
        setBootError(e);
        setStatus('error');
      }
    })();
    return () => {
      alive = false;
    };
  }, [bootTick, applyMe, clear]);

  const login = useCallback(
    async (loginId: string, password: string) => {
      const m = await authApi.login(loginId, password);
      // 로그인마다 CSRF 토큰이 새로 생성되므로 이전 값을 버리고 다시 받습니다.
      setCsrfToken(null);
      applyMe(m);
      await ensureCsrfToken().catch(() => undefined);
    },
    [applyMe],
  );

  const logout = useCallback(async () => {
    loggingOut.current = true;
    try {
      await authApi.logout();
    } catch {
      // 서버 오류여도 화면 상태는 초기화합니다.
    } finally {
      loggingOut.current = false;
      clear();
      navigate('/login', { replace: true });
    }
  }, [clear, navigate]);

  const updateUser = useCallback((u: UserProfile) => {
    setMe((prev) => (prev ? { ...prev, user: u } : prev));
  }, []);

  const reloadMe = useCallback(async () => {
    const m = await authApi.me();
    applyMe(m);
  }, [applyMe]);

  const retryBoot = useCallback(() => setBootTick((t) => t + 1), []);

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      user: me?.user ?? null,
      menus: me?.menus ?? [],
      bootError,
      retryBoot,
      login,
      logout,
      updateUser,
      reloadMe,
    }),
    [status, me, bootError, retryBoot, login, logout, updateUser, reloadMe],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
