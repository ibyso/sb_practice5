// API 경로 모음 (docs/01~04). 모든 요청은 client.ts 래퍼를 통합니다.
import { api, type QueryValue } from './client';
import type {
  AdminMenu,
  Delegation,
  DelegationCandidate,
  MatrixMenu,
  MeResponse,
  MemberDetail,
  MemberLog,
  MemberSummary,
  Page,
  PermissionLog,
  PermissionMatrix,
  RawEvent,
  RawFile,
  RawPage,
  RawStation,
  SignupRequest,
  UserProfile,
} from './types';

type Query = Record<string, QueryValue>;

// ---- 01_auth ----
export const authApi = {
  signup: (body: SignupRequest) => api.post<UserProfile>('/api/auth/signup', body),
  login: (login_id: string, password: string) =>
    api.post<MeResponse>('/api/auth/login', { login_id, password }),
  logout: () => api.post<void>('/api/auth/logout'),
  /** 앱 시작 시 호출: 자동 refresh 없이 결과만 받습니다(AuthContext가 직접 처리). */
  meNoRecovery: () => api.get<MeResponse>('/api/auth/me', undefined, { noAuthRecovery: true }),
  me: () => api.get<MeResponse>('/api/auth/me'),
};

export const meApi = {
  get: () => api.get<UserProfile>('/api/me'),
  update: (body: { display_name: string; email: string; phone: string | null }) =>
    api.patch<UserProfile>('/api/me', body),
  changePassword: (body: { current_password: string; new_password: string; new_password_confirm: string }) =>
    api.put<void>('/api/me/password', body),
};

// ---- 03_members ----
export const membersApi = {
  list: (q: Query) => api.get<Page<MemberSummary>>('/api/admin/members', q),
  get: (id: string) => api.get<MemberDetail>(`/api/admin/members/${encodeURIComponent(id)}`),
  create: (body: SignupRequest) => api.post<MemberDetail>('/api/admin/members', body),
  update: (id: string, body: { display_name: string; email: string; phone: string | null }) =>
    api.patch<MemberDetail>(`/api/admin/members/${encodeURIComponent(id)}`, body),
  setStatus: (id: string, status: 'ACTIVE' | 'INACTIVE') =>
    api.put<MemberDetail>(`/api/admin/members/${encodeURIComponent(id)}/status`, { status }),
  setRole: (id: string, role_code: string) =>
    api.put<MemberDetail>(`/api/admin/members/${encodeURIComponent(id)}/role`, { role_code }),
  logs: (id: string, q: Query) =>
    api.get<Page<MemberLog>>(`/api/admin/members/${encodeURIComponent(id)}/logs`, q),
};

// ---- 02_permissions ----
export const permissionsApi = {
  matrix: (role_code: string) => api.get<PermissionMatrix>('/api/admin/permissions/matrix', { role_code }),
  setMenuAccess: (body: { role_code: string; menu_code: string; granted: boolean }) =>
    api.put<MatrixMenu>('/api/admin/permissions/menu-access', body),
  setFunction: (body: { role_code: string; menu_code: string; function_code: string; granted: boolean }) =>
    api.put<MatrixMenu>('/api/admin/permissions/function', body),
  menus: () => api.get<AdminMenu[]>('/api/admin/menus'),
  updateMenu: (code: string, body: { name?: string; sort_order?: number; is_active?: boolean }) =>
    api.patch<AdminMenu>(`/api/admin/menus/${encodeURIComponent(code)}`, body),
  delegations: (q: Query) => api.get<Delegation[]>('/api/admin/delegations', q),
  delegationCandidates: () => api.get<DelegationCandidate[]>('/api/admin/delegations/candidates'),
  createDelegation: (body: {
    grantee_user_id: string;
    target_role_code: string;
    menu_code: string;
    function_code: string | null;
  }) => api.post<Delegation>('/api/admin/delegations', body),
  deleteDelegation: (id: string) => api.delete<void>(`/api/admin/delegations/${encodeURIComponent(id)}`),
  logs: (q: Query) => api.get<Page<PermissionLog>>('/api/admin/permissions/logs', q),
};

// ---- 04_raw_data ----
export const rawApi = {
  files: () => api.get<RawFile[]>('/api/admin/raw/files'),
  stations: (q: Query) => api.get<RawPage<RawStation>>('/api/admin/raw/stations', q),
  checkouts: (q: Query) => api.get<RawPage<RawEvent>>('/api/admin/raw/checkouts', q),
  returns: (q: Query) => api.get<RawPage<RawEvent>>('/api/admin/raw/returns', q),
};

