// fetch 래퍼 (docs/05_frontend.md 1절, docs/01_auth.md 9절)
// - 모든 요청에 credentials: "include"
// - 변경 메서드(POST/PUT/PATCH/DELETE)에 X-CSRF-Token (signup·login·refresh 제외)
// - 401 TOKEN_EXPIRED·AUTH_REQUIRED → single-flight refresh → 원 요청 1회 재시도
// - refresh 실패 → 등록된 세션 만료 처리기 호출(상태 초기화 + /login 이동)
// - 오류는 ApiError 로 throw, 네트워크 실패는 status 0
// - api.upload(FormData)·api.download(Blob + 파일명) 도 같은 request 경로를 씁니다(docs/06 9.1)
import type { FieldErrorItem, MeResponse } from './types';

export const API_BASE: string = import.meta.env.VITE_API_BASE ?? 'http://localhost:8000';

export class ApiError extends Error {
  status: number;
  code: string;
  field?: string;
  errors?: FieldErrorItem[];
  row?: unknown;
  traceId?: string | null;
  /** 409 응답의 현재 상태 (docs/06 7.2 Q-18, 예: VERSION_CONFLICT·INVALID_TRANSITION) */
  current?: Record<string, unknown> | null;

  constructor(init: {
    status: number;
    code: string;
    message: string;
    field?: string;
    errors?: FieldErrorItem[];
    row?: unknown;
    traceId?: string | null;
    current?: Record<string, unknown> | null;
  }) {
    super(init.message);
    this.name = 'ApiError';
    this.status = init.status;
    this.code = init.code;
    this.field = init.field;
    this.errors = init.errors;
    this.row = init.row;
    this.traceId = init.traceId;
    this.current = init.current;
  }
}

export function isApiError(e: unknown): e is ApiError {
  return e instanceof ApiError;
}

type Method = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
export type QueryValue = string | number | boolean | null | undefined;

export interface RequestOptions {
  query?: Record<string, QueryValue>;
  /** JSON 본문 (formData 와 함께 쓰지 않음) */
  body?: unknown;
  /** multipart/form-data 본문. Content-Type 은 브라우저가 boundary 와 함께 정합니다(직접 지정 금지). */
  formData?: FormData;
  /** 'blob' 이면 성공 응답을 DownloadResult 로 돌려줍니다(실패 응답은 JSON 오류 → ApiError). */
  responseType?: 'json' | 'blob';
  /** true면 401 TOKEN_EXPIRED·AUTH_REQUIRED 자동 refresh·세션 만료 처리를 하지 않음 (앱 시작 me 조회 등) */
  noAuthRecovery?: boolean;
}

/** CSRF 검사 예외 경로 (01_auth 4절) */
const CSRF_EXEMPT = new Set(['/api/auth/signup', '/api/auth/login', '/api/auth/refresh']);
/** 401이 와도 세션 만료로 보지 않는 경로 */
const AUTH_ENTRY = new Set(['/api/auth/signup', '/api/auth/login', '/api/auth/refresh']);

// ---- 메모리 상태 (토큰은 저장하지 않음, CSRF 토큰만 메모리에 보관) ----
let csrfToken: string | null = null;
let csrfPromise: Promise<string> | null = null;
let refreshPromise: Promise<MeResponse> | null = null;
let sessionExpiredHandler: (() => void) | null = null;
let refreshedHandler: ((me: MeResponse) => void) | null = null;
let permissionDeniedHandler: (() => void) | null = null;
/** 로그인·refresh 성공으로 인증 쿠키가 바뀔 때마다 1 증가 (동시 요청 경합 판단용) */
let authGeneration = 0;

export function setCsrfToken(token: string | null): void {
  csrfToken = token;
}

export function hasCsrfToken(): boolean {
  return csrfToken !== null;
}

/** 인증 Context가 등록: refresh 실패·인증 상실 시 호출 */
export function setSessionExpiredHandler(fn: (() => void) | null): void {
  sessionExpiredHandler = fn;
}

/** 인증 Context가 등록: refresh 성공 시 새 MeResponse 전달 */
export function setRefreshedHandler(fn: ((me: MeResponse) => void) | null): void {
  refreshedHandler = fn;
}

/** 인증 Context가 등록: 403 MENU_FORBIDDEN·FUNCTION_FORBIDDEN 응답 시 호출(me 재조회용) */
export function setPermissionDeniedHandler(fn: (() => void) | null): void {
  permissionDeniedHandler = fn;
}

function buildUrl(path: string, query?: Record<string, QueryValue>): string {
  const url = new URL(API_BASE.replace(/\/+$/, '') + path);
  if (query) {
    for (const [k, v] of Object.entries(query)) {
      // 빈 값은 조건 없음으로 보고 보내지 않습니다.
      if (v === undefined || v === null || v === '') continue;
      url.searchParams.set(k, String(v));
    }
  }
  return url.toString();
}

async function parseBody(res: Response): Promise<unknown> {
  if (res.status === 204) return undefined;
  const text = await res.text();
  if (!text) return undefined;
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

function toApiError(status: number, body: unknown): ApiError {
  if (body && typeof body === 'object') {
    const b = body as Record<string, unknown>;
    if (typeof b.code === 'string') {
      return new ApiError({
        status,
        code: b.code,
        message: typeof b.message === 'string' ? b.message : '요청을 처리하지 못했습니다.',
        field: typeof b.field === 'string' ? b.field : undefined,
        errors: Array.isArray(b.errors) ? (b.errors as FieldErrorItem[]) : undefined,
        row: b.row,
        traceId: typeof b.trace_id === 'string' ? b.trace_id : null,
        current: b.current && typeof b.current === 'object' ? (b.current as Record<string, unknown>) : null,
      });
    }
  }
  return new ApiError({
    status,
    code: status >= 500 ? 'INTERNAL_ERROR' : 'HTTP_ERROR',
    message:
      status >= 500
        ? '일시적인 오류가 발생했습니다. 잠시 후 다시 시도하세요.'
        : '요청을 처리하지 못했습니다.',
  });
}

/** 파일 다운로드 응답 (docs/06 9.1) */
export interface DownloadResult {
  blob: Blob;
  /** Content-Disposition 의 파일명. 헤더가 없거나 읽을 수 없으면 null */
  fileName: string | null;
}

/** Content-Disposition 에서 파일명을 꺼냅니다. filename* (RFC 5987) 을 우선합니다. */
export function parseContentDispositionFileName(header: string | null): string | null {
  if (!header) return null;
  const star = /filename\*\s*=\s*[^']*'[^']*'([^;]+)/i.exec(header);
  if (star) {
    try {
      return decodeURIComponent(star[1].trim().replace(/^"|"$/g, ''));
    } catch {
      // 해석할 수 없으면 일반 filename 으로 넘어갑니다.
    }
  }
  const quoted = /filename\s*=\s*"((?:[^"\\]|\\.)*)"/i.exec(header);
  if (quoted) return quoted[1].replace(/\\(.)/g, '$1');
  const plain = /filename\s*=\s*([^;]+)/i.exec(header);
  return plain ? plain[1].trim() : null;
}

/** 저수준 요청 1회 (재시도·refresh 없음) */
async function send<T>(method: Method, path: string, opts: RequestOptions): Promise<T> {
  const headers: Record<string, string> = {};
  const mutating = method !== 'GET';
  // FormData 는 Content-Type 을 넣지 않아야 브라우저가 multipart boundary 를 붙입니다.
  if (opts.body !== undefined && opts.formData === undefined) headers['Content-Type'] = 'application/json';
  if (mutating && !CSRF_EXEMPT.has(path)) {
    headers['X-CSRF-Token'] = await ensureCsrfToken();
  }
  let res: Response;
  try {
    res = await fetch(buildUrl(path, opts.query), {
      method,
      credentials: 'include',
      headers,
      body: opts.formData ?? (opts.body !== undefined ? JSON.stringify(opts.body) : undefined),
    });
  } catch {
    throw new ApiError({
      status: 0,
      code: 'NETWORK_ERROR',
      message: '서버에 연결할 수 없습니다. 네트워크 상태를 확인하세요.',
    });
  }
  if (opts.responseType === 'blob' && res.ok) {
    let blob: Blob;
    try {
      blob = await res.blob();
    } catch {
      throw new ApiError({
        status: 0,
        code: 'NETWORK_ERROR',
        message: '파일을 받는 중 연결이 끊어졌습니다. 다시 시도하세요.',
      });
    }
    const result: DownloadResult = {
      blob,
      fileName: parseContentDispositionFileName(res.headers.get('Content-Disposition')),
    };
    return result as T;
  }
  const body = await parseBody(res);
  if (!res.ok) throw toApiError(res.status, body);
  // 새 ACCESS·REFRESH 쿠키가 발급된 응답이면 인증 세대를 올립니다.
  if (path === '/api/auth/login' || path === '/api/auth/refresh') authGeneration += 1;
  return body as T;
}

/** CSRF 토큰이 메모리에 없으면 GET /api/auth/csrf 로 받아 옵니다 (동시 호출 공유). */
export function ensureCsrfToken(): Promise<string> {
  if (csrfToken) return Promise.resolve(csrfToken);
  if (!csrfPromise) {
    csrfPromise = send<{ csrf_token: string }>('GET', '/api/auth/csrf', {})
      .then((r) => {
        csrfToken = r.csrf_token;
        return r.csrf_token;
      })
      .finally(() => {
        csrfPromise = null;
      });
  }
  return csrfPromise;
}

/** POST /api/auth/refresh (single-flight: 동시 요청은 하나의 Promise 공유) */
export function refreshSession(): Promise<MeResponse> {
  if (!refreshPromise) {
    refreshPromise = send<MeResponse>('POST', '/api/auth/refresh', {})
      .then((me) => {
        refreshedHandler?.(me);
        return me;
      })
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

function notifySessionExpired(): void {
  csrfToken = null;
  sessionExpiredHandler?.();
}

export async function request<T>(method: Method, path: string, opts: RequestOptions = {}): Promise<T> {
  // 요청 시작 시점의 인증 세대. 응답 전에 다른 요청이 refresh 로 토큰을 회전했는지 판단합니다.
  const startGeneration = authGeneration;
  try {
    return await send<T>(method, path, opts);
  } catch (e) {
    if (!isApiError(e) || opts.noAuthRecovery || AUTH_ENTRY.has(path)) throw e;

    // 401 TOKEN_EXPIRED·AUTH_REQUIRED 는 모두 refresh 1회 → 원 요청 1회 재시도로 회복을 시도합니다(01_auth 9절).
    // - AUTH_REQUIRED: ACCESS 쿠키 Max-Age 가 서버 만료와 같아 만료 시 브라우저가 쿠키를 먼저 지우면
    //   서버는 TOKEN_EXPIRED 대신 AUTH_REQUIRED 를 돌려줍니다. REFRESH 가 유효하면 여기서 연장됩니다.
    //   로그아웃·비활성화·세션 폐기라면 refresh 도 401 이므로 아래 catch 에서 세션 만료 처리됩니다.
    // - 동시 요청 경합: 이 요청이 옛 ACCESS 로 나간 사이 다른 요청의 refresh 가 옛 ACCESS 를 폐기했다면
    //   진행 중인 refresh 를 기다리거나(이미 끝났으면) 새 refresh 없이 새 쿠키로 1회 재시도합니다.
    //   이미 회전된 REFRESH 로 다시 refresh 하지 않아야 재사용 감지(세션 전체 폐기)를 피합니다.
    if (e.status === 401 && (e.code === 'TOKEN_EXPIRED' || e.code === 'AUTH_REQUIRED')) {
      try {
        if (refreshPromise) await refreshPromise;
        else if (authGeneration === startGeneration) await refreshSession();
      } catch (refreshErr) {
        notifySessionExpired();
        throw refreshErr;
      }
      // refresh 후 CSRF 토큰이 메모리에 없으면 send 내부에서 GET /api/auth/csrf 로 받습니다.
      try {
        return await send<T>(method, path, opts);
      } catch (retryErr) {
        if (isApiError(retryErr) && retryErr.status === 401) notifySessionExpired();
        throw retryErr;
      }
    }

    if (e.status === 401) {
      // 그 밖의 401(SESSION_EXPIRED 등): 인증 상실로 보고 로그인 화면으로 보냅니다.
      notifySessionExpired();
      throw e;
    }

    if (e.status === 403 && (e.code === 'MENU_FORBIDDEN' || e.code === 'FUNCTION_FORBIDDEN')) {
      // 다른 관리자가 내 역할·권한을 바꿨을 수 있으므로 메뉴(me)를 다시 읽게 알립니다. 오류는 그대로 전달합니다.
      permissionDeniedHandler?.();
      throw e;
    }

    if (e.status === 403 && e.code === 'CSRF_INVALID' && method !== 'GET') {
      // 메모리의 CSRF 토큰이 다른 세션 것일 수 있으므로 다시 받아 1회만 재시도합니다.
      csrfToken = null;
      return await send<T>(method, path, opts);
    }
    throw e;
  }
}

export const api = {
  get: <T>(path: string, query?: Record<string, QueryValue>, opts: Omit<RequestOptions, 'query'> = {}) =>
    request<T>('GET', path, { ...opts, query }),
  post: <T>(path: string, body?: unknown) => request<T>('POST', path, { body }),
  put: <T>(path: string, body?: unknown) => request<T>('PUT', path, { body }),
  patch: <T>(path: string, body?: unknown) => request<T>('PATCH', path, { body }),
  delete: <T>(path: string) => request<T>('DELETE', path, {}),
  /** multipart 업로드(POST). CSRF·refresh·재시도 규칙은 request 와 같습니다. */
  upload: <T>(path: string, formData: FormData) => request<T>('POST', path, { formData }),
  /** 파일 다운로드(GET). 성공 시 Blob + 파일명, 실패 시 JSON 오류를 ApiError 로 throw. */
  download: (path: string, query?: Record<string, QueryValue>) =>
    request<DownloadResult>('GET', path, { query, responseType: 'blob' }),
};
