// API 계약(docs/00~04, docs/06) DTO 타입. 계약에 있는 필드만 정의합니다.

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

// ---- 06_results 3절: 전처리 결과 관리 ----
/** 업로드 상태 (docs/06 1.5절) */
export type UploadStatus = 'VALID' | 'INVALID' | 'APPLIED' | 'REPLACED' | 'STALE' | 'EXPIRED' | 'FAILED';

/** 미리보기·오류 목록 항목 UploadError */
export interface UploadError {
  row: number | null;
  column: string | null;
  code: string;
  message: string;
}

export interface UploadWarning {
  code: string;
  message: string;
}

/** 미리보기 앞 10행: 값은 모두 문자열 또는 null(빈 셀) */
export interface PreviewRow {
  row_no: number;
  period_start: string | null;
  period_end: string | null;
  region_id: string | null;
  region_name: string | null;
  station_id: string | null;
  station_name: string | null;
  hour_start: string | null;
  checkout_count: string | null;
  return_count: string | null;
  net_outflow_count: string | null;
  capacity: string | null;
}

/** 미리보기의 같은 범위 현재 활성 결과 */
export interface ActiveBrief {
  upload_id: string;
  file_name: string;
  uploaded_at: string;
  row_count: number;
}

export interface UploadPreview {
  upload_id: string;
  result_kind: string;
  output_pin: string;
  file_name: string;
  file_size: number;
  uploaded_at: string;
  expires_at: string;
  status: UploadStatus;
  period_start: string | null;
  period_end: string | null;
  row_count: number;
  preview_rows: PreviewRow[];
  error_count: number;
  errors: UploadError[];
  errors_truncated: boolean;
  warnings: UploadWarning[];
  active: ActiveBrief | null;
  can_apply: boolean;
}

/** GET /api/admin/results/current 항목, ApplyResult.active */
export interface ActiveResult {
  result_kind: string;
  output_pin: string;
  period_start: string;
  period_end: string;
  upload_id: string;
  file_name: string;
  uploaded_at: string;
  applied_at: string;
  applied_by_login_id: string | null;
  row_count: number;
}

export interface ApplyResult {
  result: 'APPLIED' | 'ALREADY_APPLIED';
  message: string;
  active: ActiveResult;
}

/** 분석 응답의 기준 결과 정보 (docs/06 5.1절) */
export interface ResultInfo {
  period_start: string;
  period_end: string;
  file_name: string;
  uploaded_at: string;
}

/** GET /api/admin/results/rows 항목 (수치는 number) */
export interface ResultRow {
  id: string;
  source_row_no: number;
  period_start: string;
  period_end: string;
  hour_start: string;
  station_id: string;
  station_name: string;
  region_id: string;
  region_name: string;
  capacity: number;
  checkout_count: number;
  return_count: number;
  net_outflow_count: number;
}

export interface ResultRowPage extends Page<ResultRow> {
  result: ResultInfo | null;
}

// ---- 06_results 6절: 분석 ----
export type HourCode = '07' | '08' | '09';

/** GET /api/results/periods 항목 (ResultInfo 와 같은 형식) */
export type PeriodOption = ResultInfo;

export interface RegionOption {
  region_id: string;
  region_name: string;
}

/** 대시보드·대여소 목록의 서버 확정 조건 */
export interface AnalyticsFilter {
  period_start: string;
  period_end: string;
  hour: string | null;
  region_id: string | null;
  station_id: string | null;
}

export interface CountTotals {
  checkout_count: number;
  return_count: number;
  net_outflow_count: number;
}

export interface DashboardKpi extends CountTotals {
  station_count: number;
  candidate_count: number;
}

export interface HourlyPoint extends CountTotals {
  hour_start: string;
}

export interface RankingItem extends CountTotals {
  rank: number;
  station_id: string;
  station_name: string;
  region_id: string;
  region_name: string;
  is_candidate: boolean;
}

export interface DashboardResponse {
  result: ResultInfo | null;
  filter: AnalyticsFilter | null;
  has_rows: boolean;
  kpi: DashboardKpi | null;
  hourly: HourlyPoint[];
  ranking: RankingItem[];
}

export interface CompareSide {
  hour_start: string;
  hour_end: string;
  value: number | null;
  period_start: string;
  uploaded_at: string;
}

export interface CompareResponse {
  result: ResultInfo | null;
  filter: { region_id: string | null; station_id: string | null };
  metric: 'net_outflow_count';
  unit: string;
  base: CompareSide | null;
  compare: CompareSide | null;
  diff: number | null;
}

export interface StationSummary extends CountTotals {
  station_id: string;
  station_name: string;
  region_id: string;
  region_name: string;
  capacity: number;
  is_candidate: boolean;
}

export interface StationPage extends Page<StationSummary> {
  result: ResultInfo | null;
  filter: AnalyticsFilter | null;
  threshold: number;
}

export interface StationInfo {
  station_id: string;
  station_name: string;
  region_id: string;
  region_name: string;
  capacity: number;
}

/** 대여소 상세의 내 요청 항목 (docs/06 6.5절) */
export interface StationMyRequest {
  id: string;
  status: RequestStatus;
  reason: string;
  requested_at: string;
  handled_at: string | null;
  handle_reason: string | null;
  relocation_qty: number | null;
  version: number;
}

export interface StationDetailResponse {
  result: ResultInfo | null;
  filter: { period_start: string; period_end: string; hour: string | null } | null;
  has_rows: boolean;
  station: StationInfo | null;
  totals: CountTotals | null;
  hourly: HourlyPoint[];
  is_candidate: boolean;
  candidate_reason: string | null;
  threshold: number;
  can_request: boolean;
  my_requests: StationMyRequest[];
}

// ---- 06_results 7절: 점검 요청 ----
export type RequestStatus = 'RECEIVED' | 'IN_REVIEW' | 'DONE' | 'ON_HOLD';

export interface RequestSummary {
  id: string;
  station_id: string;
  station_name: string;
  region_name: string;
  period_start: string;
  period_end: string;
  reason: string;
  status: RequestStatus;
  requested_at: string;
  handled_at: string | null;
  handle_reason: string | null;
  relocation_qty: number | null;
  version: number;
}

export interface RequestLog {
  action: string;
  from_status: RequestStatus | null;
  to_status: RequestStatus;
  reason: string | null;
  relocation_qty: number | null;
  /** 사용자를 찾지 못하면 서버가 null 을 줄 수 있습니다 */
  actor_display_name: string | null;
  created_at: string;
}

export interface RequestDetail extends RequestSummary {
  net_outflow_count: number;
  logs: RequestLog[];
}

export interface AdminRequestSummary extends RequestSummary {
  /** 사용자를 찾지 못하면 서버가 null 을 줄 수 있습니다 */
  requester_login_id: string | null;
  requester_display_name: string | null;
  handled_by_login_id: string | null;
}

export interface AdminRequestLog extends RequestLog {
  actor_login_id: string | null;
}

export interface AdminRequestDetail extends AdminRequestSummary {
  net_outflow_count: number;
  current_metrics: CountTotals | null;
  allowed_next: RequestStatus[];
  logs: AdminRequestLog[];
}

export interface RequestCreateBody {
  period_start: string;
  reason: string;
}

export interface RequestStatusChangeBody {
  status: RequestStatus;
  version: number;
  reason: string | null;
  relocation_qty: number | null;
}

/** 409 VERSION_CONFLICT·INVALID_TRANSITION 의 ApiError.current (docs/06 7.2 Q-18) */
export interface RequestConflictCurrent {
  status: RequestStatus;
  version: number;
  handled_by_login_id: string | null;
  handled_at: string | null;
}
