// API 계약(docs/00~04) DTO 타입. 계약에 있는 필드만 정의합니다.

export type RoleCode = 'SUPER_ADMIN' | 'MID_ADMIN' | 'ADMIN' | 'USER';
export type UserStatus = 'ACTIVE' | 'INACTIVE';
export type SignupSource = 'SELF' | 'ADMIN' | 'SEED';
export type FunctionCode = 'view' | 'create' | 'update' | 'status' | 'download' | 'apply';

/** 00_common 4절 필드 오류 항목 */
export interface FieldErrorItem {
  field: string;
  code: string;
  message: string;
}

/** 00_common 5절 페이지 응답 */
export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  size: number;
}

/** 02_permissions 5절 */
export interface MenuItem {
  code: string;
  name: string;
  path: string;
  area: string;
  sort_order: number;
  functions: string[];
}

/** 01_auth 6절 */
export interface UserProfile {
  id: string;
  login_id: string;
  display_name: string;
  email: string;
  phone: string | null;
  role_code: RoleCode;
  role_name: string;
  status: UserStatus;
  signup_source: SignupSource;
  created_at: string;
}

export interface MeResponse {
  user: UserProfile;
  menus: MenuItem[];
}

export interface SignupRequest {
  login_id: string;
  display_name: string;
  email: string;
  phone?: string | null;
  password: string;
  password_confirm: string;
}

// ---- 03_members ----
export interface MemberSummary {
  id: string;
  login_id: string;
  display_name: string;
  email: string;
  role_code: RoleCode;
  role_name: string;
  status: UserStatus;
  signup_source: SignupSource;
  created_at: string;
}

export interface MemberDetail extends UserProfile {
  created_by_login_id: string | null;
  can_update: boolean;
  can_change_status: boolean;
  can_change_role: boolean;
  assignable_roles: string[];
}

export interface MemberLog {
  action: string;
  actor_login_id: string;
  before_value: string | null;
  after_value: string | null;
  created_at: string;
}

// ---- 02_permissions ----
export interface MatrixMenu {
  code: string;
  name: string;
  area: string;
  is_active: boolean;
  available_functions: string[];
  menu_access: boolean;
  functions: Record<string, boolean>;
  editable_menu_access: boolean;
  editable_functions: Record<string, boolean>;
}

export interface PermissionMatrix {
  role_code: string;
  menus: MatrixMenu[];
}

/** GET /api/admin/menus 항목 = MenuAdmin (02_permissions 9절) */
export interface AdminMenu {
  code: string;
  name: string;
  path: string;
  area: string;
  sort_order: number;
  is_active: boolean;
  available_functions: string[];
  updated_at: string;
}

/** GET /api/admin/delegations/candidates 항목 (02_permissions 9절) */
export interface DelegationCandidate {
  id: string;
  login_id: string;
  display_name: string;
  role_code: string;
}

export interface Delegation {
  id: string;
  grantee: { id: string; login_id: string; display_name: string; role_code: string };
  target_role_code: string;
  menu_code: string;
  function_code: string | null;
  is_active: boolean;
  granted_by_login_id: string;
  granted_at: string;
  revoked_at: string | null;
}

export interface PermissionLog {
  id: string;
  actor_login_id: string;
  action: string;
  target_role_code: string | null;
  target_user_login_id: string | null;
  menu_code: string | null;
  function_code: string | null;
  before_value: string | null;
  after_value: string | null;
  created_at: string;
}

// ---- 04_raw_data ----
export type RawFileKind = 'STATIONS' | 'CHECKOUTS' | 'RETURNS';

export interface RawFile {
  id: string;
  file_kind: RawFileKind;
  file_name: string;
  row_count: number;
  loaded_at: string;
}

export interface RawStation {
  id: string;
  source_row_no: number;
  loaded_at: string;
  station_id: string;
  station_name: string;
  region_id: string;
  region_name: string;
  capacity: number;
  latitude: number | null;
  longitude: number | null;
}

export interface RawEvent {
  id: string;
  source_row_no: number;
  loaded_at: string;
  event_id: string;
  station_id: string;
  event_at: string;
  event_type: string;
  updated_at: string;
}

export interface RawPage<T> extends Page<T> {
  file: { file_name: string; loaded_at: string; row_count: number } | null;
}
