// 권한·메뉴 관리 (/admin/permissions)
// 탭: 역할별 권한 매트릭스 / 메뉴 설정(SUPER_ADMIN만 편집) / 위임 범위 / 변경 기록
import { useState, type FormEvent } from 'react';
import { useSearchParams } from 'react-router-dom';
import { isApiError } from '../../api/client';
import { permissionsApi } from '../../api/endpoints';
import type { AdminMenu, Delegation, DelegationCandidate, MatrixMenu } from '../../api/types';
import { useAuth, useCan } from '../../auth/useAuth';
import { splitApiError, type FieldErrors } from '../../utils/formErrors';
import { isPermissionDenied, permissionErrorText } from '../../utils/permissionErrors';
import { Pagination } from '../../components/Pagination';
import { Empty, ErrorState, Loading } from '../../components/StatusViews';
import {
  AREA_LABEL,
  FUNCTION_CODES,
  FUNCTION_LABEL,
  PERMISSION_ACTION_LABEL,
  ROLE_OPTIONS,
  label,
  roleName,
} from '../../utils/labels';
import { useAsync, type AsyncState } from '../../utils/useAsync';

const TABS = [
  { key: 'matrix', label: '역할별 권한' },
  { key: 'menus', label: '메뉴 설정' },
  { key: 'delegations', label: '위임 범위' },
  { key: 'logs', label: '변경 기록' },
] as const;
type TabKey = (typeof TABS)[number]['key'];

/** SUPER_ADMIN 은 항상 전체 허용이므로 매트릭스 편집 대상에서 제외 */
const EDITABLE_ROLES = ROLE_OPTIONS.filter((r) => r.code !== 'SUPER_ADMIN');

const errorText = permissionErrorText;

export function PermissionsPage() {
  const [params, setParams] = useSearchParams();
  const raw = params.get('tab');
  const tab: TabKey = TABS.some((t) => t.key === raw) ? (raw as TabKey) : 'matrix';

  return (
    <section className="page">
      <h1>권한·메뉴 관리</h1>
      <div className="tabs" role="tablist" aria-label="권한·메뉴 관리">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            id={`tab-${t.key}`}
            aria-selected={tab === t.key}
            aria-controls={`panel-${t.key}`}
            className={`tab${tab === t.key ? ' active' : ''}`}
            onClick={() => setParams({ tab: t.key })}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`} className="tab-panel">
        {tab === 'matrix' && <MatrixTab />}
        {tab === 'menus' && <MenusTab />}
        {tab === 'delegations' && <DelegationsTab />}
        {tab === 'logs' && <LogsTab />}
      </div>
    </section>
  );
}

// ---------------- 역할별 권한 매트릭스 ----------------
function MatrixTab() {
  const canUpdate = useCan('ADMIN_PERMISSIONS', 'update');
  const { user, reloadMe } = useAuth();
  const [role, setRole] = useState('USER');
  // 자기 역할은 서버도 거부(SCOPE_FORBIDDEN)하지만, 화면에서도 편집을 막습니다.
  const isOwnRole = user?.role_code === role;
  const isSuper = user?.role_code === 'SUPER_ADMIN';
  const matrix = useAsync(() => permissionsApi.matrix(role), [role]);
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  function replaceRow(row: MatrixMenu) {
    if (!matrix.data) return;
    matrix.setData({ ...matrix.data, menus: matrix.data.menus.map((m) => (m.code === row.code ? row : m)) });
  }

  async function toggle(key: string, call: () => Promise<MatrixMenu>) {
    setBusyKey(key);
    setMsg(null);
    try {
      const row = await call();
      // 응답은 바뀐 matrix 메뉴 행 하나(02_permissions 9절)
      replaceRow(row);
      setMsg({ ok: true, text: '변경했습니다. 다음 요청부터 적용됩니다.' });
      // 헤더 메뉴·버튼이 서버 상태와 맞도록 메뉴를 다시 받습니다(실패해도 무시).
      reloadMe().catch(() => undefined);
    } catch (e) {
      setMsg({ ok: false, text: errorText(e) });
      if (isPermissionDenied(e)) {
        // 위임 해제·권한 회수 등으로 편집 가능 범위가 바뀌었을 수 있으므로 me·matrix 를 다시 받습니다.
        reloadMe().catch(() => undefined);
        matrix.reload();
      }
    } finally {
      setBusyKey(null);
    }
  }

  return (
    <div className="card">
      <div className="inline-form">
        <label htmlFor="matrix-role">대상 역할</label>
        <select id="matrix-role" value={role} onChange={(e) => setRole(e.target.value)}>
          {EDITABLE_ROLES.map((r) => (
            <option key={r.code} value={r.code}>
              {r.name}
            </option>
          ))}
        </select>
      </div>
      <p className="muted">최고관리자는 모든 메뉴·기능이 허용되며 변경할 수 없습니다. 비활성 메뉴는 모든 역할에서 차단됩니다.</p>
      {isOwnRole ? (
        <p className="muted">자기 역할의 권한은 변경할 수 없습니다.</p>
      ) : !canUpdate ? (
        <p className="muted">권한 변경 기능이 없어 조회만 할 수 있습니다.</p>
      ) : (
        !isSuper &&
        matrix.data &&
        !matrix.data.menus.some(
          (m) => m.editable_menu_access || Object.values(m.editable_functions).some(Boolean),
        ) && <p className="muted">변경할 수 있는 항목이 없습니다. 최고관리자에게 위임받은 범위만 변경할 수 있습니다.</p>
      )}
      {msg && (
        <p className={msg.ok ? 'notice' : 'form-error'} role={msg.ok ? 'status' : 'alert'}>
          {msg.text}
        </p>
      )}
      {matrix.loading && !matrix.data ? (
        <Loading />
      ) : matrix.error ? (
        <ErrorState error={matrix.error} onRetry={matrix.reload} />
      ) : matrix.data && matrix.data.menus.length === 0 ? (
        <Empty />
      ) : matrix.data ? (
        <div className="table-wrap">
          <table className="table table-center">
            <thead>
              <tr>
                <th scope="col">메뉴</th>
                <th scope="col">영역</th>
                <th scope="col">메뉴 접근</th>
                {FUNCTION_CODES.map((f) => (
                  <th scope="col" key={f}>
                    {FUNCTION_LABEL[f]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {matrix.data.menus.map((m) => {
                const accessKey = `${m.code}:access`;
                return (
                  <tr key={m.code} className={m.is_active ? '' : 'row-inactive'}>
                    <th scope="row">
                      {m.name}
                      {!m.is_active && <span className="badge badge-off">비활성</span>}
                    </th>
                    <td>{label(AREA_LABEL, m.area)}</td>
                    <td>
                      <input
                        type="checkbox"
                        aria-label={`${m.name} 메뉴 접근`}
                        checked={m.menu_access}
                        disabled={!canUpdate || isOwnRole || !m.editable_menu_access || busyKey !== null}
                        onChange={(e) =>
                          void toggle(accessKey, () =>
                            permissionsApi.setMenuAccess({ role_code: role, menu_code: m.code, granted: e.target.checked }),
                          )
                        }
                      />
                    </td>
                    {FUNCTION_CODES.map((f) => {
                      if (!m.available_functions.includes(f)) return <td key={f} className="muted">-</td>;
                      return (
                        <td key={f}>
                          <input
                            type="checkbox"
                            aria-label={`${m.name} ${FUNCTION_LABEL[f]}`}
                            checked={!!m.functions[f]}
                            disabled={!canUpdate || isOwnRole || !m.editable_functions[f] || busyKey !== null}
                            onChange={(e) =>
                              void toggle(`${m.code}:${f}`, () =>
                                permissionsApi.setFunction({
                                  role_code: role,
                                  menu_code: m.code,
                                  function_code: f,
                                  granted: e.target.checked,
                                }),
                              )
                            }
                          />
                        </td>
                      );
                    })}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
}

// ---------------- 메뉴 설정 (SUPER_ADMIN만 편집) ----------------
function MenusTab() {
  const { user, reloadMe } = useAuth();
  const canUpdate = useCan('ADMIN_PERMISSIONS', 'update');
  const editable = user?.role_code === 'SUPER_ADMIN' && canUpdate;
  const menus = useAsync(() => permissionsApi.menus(), []);

  return (
    <div className="card">
      {!editable && <p className="muted">메뉴 설정은 최고관리자만 변경할 수 있습니다.</p>}
      {menus.loading && !menus.data ? (
        <Loading />
      ) : menus.error ? (
        <ErrorState error={menus.error} onRetry={menus.reload} />
      ) : menus.data && menus.data.length === 0 ? (
        <Empty />
      ) : menus.data ? (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th scope="col">코드</th>
                <th scope="col">경로</th>
                <th scope="col">영역</th>
                <th scope="col">이름</th>
                <th scope="col">순서</th>
                <th scope="col">활성</th>
                <th scope="col">사용 가능 기능</th>
                <th scope="col">수정 일시</th>
                {editable && <th scope="col">저장</th>}
              </tr>
            </thead>
            <tbody>
              {[...menus.data]
                .sort((a, b) => a.sort_order - b.sort_order)
                .map((m) => (
                  <MenuRow
                    key={m.code}
                    menu={m}
                    editable={editable}
                    onSaved={(updated) => {
                      if (menus.data) {
                        menus.setData(
                          menus.data.map((x) => (x.code === updated.code ? updated : x)),
                        );
                      }
                      reloadMe().catch(() => undefined);
                    }}
                  />
                ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
}

const MENU_FIELDS = ['name', 'sort_order', 'is_active'];

function FieldError({ id, text }: { id: string; text?: string }) {
  if (!text) return null;
  return (
    <p id={id} className="field-error" role="alert">
      {text}
    </p>
  );
}

function MenuRow({ menu, editable, onSaved }: { menu: AdminMenu; editable: boolean; onSaved: (m: AdminMenu) => void }) {
  const [name, setName] = useState(menu.name);
  const [order, setOrder] = useState(String(menu.sort_order));
  const [active, setActive] = useState(menu.is_active);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  // 필드별 오류(name·sort_order·is_active). 서버 400 의 field/errors 를 해당 입력란 아래에 표시합니다.
  const [fieldErrs, setFieldErrs] = useState<FieldErrors>({});
  const isPermMenu = menu.code === 'ADMIN_PERMISSIONS';
  // 사용 가능 기능·수정 일시 (읽기 전용)
  const extraCells = (
    <>
      <td>{menu.available_functions.map((f) => label(FUNCTION_LABEL, f)).join(", ") || "-"}</td>
      <td>{menu.updated_at}</td>
    </>
  );

  if (!editable) {
    return (
      <tr>
        <td className="cell-code">{menu.code}</td>
        <td className="cell-code">{menu.path}</td>
        <td>{label(AREA_LABEL, menu.area)}</td>
        <td>{menu.name}</td>
        <td>{menu.sort_order}</td>
        <td>{menu.is_active ? '사용' : '사용 안 함'}</td>
        {extraCells}
      </tr>
    );
  }

  async function save() {
    setMsg(null);
    // 값을 조용히 고치지 않고 거부합니다. 이름은 앞뒤 공백을 자르지 않고 그대로 보냅니다(02_permissions 10절).
    const errs: FieldErrors = {};
    if (name.length < 1 || name.length > 50) errs.name = '이름은 1~50자로 입력하세요.';
    else if (name.trim() === '') errs.name = '이름을 공백만으로 저장할 수 없습니다.';
    if (!/^\d+$/.test(order) || Number(order) > 9999) errs.sort_order = '순서는 0~9999 정수로 입력하세요.';
    if (isPermMenu && !active) errs.is_active = '권한·메뉴 관리 메뉴는 비활성화할 수 없습니다.';
    setFieldErrs(errs);
    if (Object.keys(errs).length > 0) return;
    const body: { name?: string; sort_order?: number; is_active?: boolean } = {};
    if (name !== menu.name) body.name = name;
    if (Number(order) !== menu.sort_order) body.sort_order = Number(order);
    if (active !== menu.is_active) body.is_active = active;
    if (Object.keys(body).length === 0) {
      setMsg({ ok: true, text: '변경된 내용이 없습니다.' });
      return;
    }
    setBusy(true);
    try {
      const updated = await permissionsApi.updateMenu(menu.code, body);
      onSaved(updated);
      setMsg({ ok: true, text: '저장했습니다.' });
    } catch (e) {
      const { fields, general } = splitApiError(e, MENU_FIELDS);
      setFieldErrs(fields);
      if (general !== null) setMsg({ ok: false, text: errorText(e) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <tr>
      <td className="cell-code">{menu.code}</td>
      <td className="cell-code">{menu.path}</td>
      <td>{label(AREA_LABEL, menu.area)}</td>
      <td>
        <input
          aria-label={`${menu.code} 이름`}
          value={name}
          maxLength={50}
          aria-invalid={!!fieldErrs.name}
          aria-describedby={fieldErrs.name ? `${menu.code}-name-err` : undefined}
          onChange={(e) => setName(e.target.value)}
        />
        <FieldError id={`${menu.code}-name-err`} text={fieldErrs.name} />
      </td>
      <td>
        <input
          aria-label={`${menu.code} 순서`}
          className="input-narrow"
          inputMode="numeric"
          value={order}
          aria-invalid={!!fieldErrs.sort_order}
          aria-describedby={fieldErrs.sort_order ? `${menu.code}-order-err` : undefined}
          onChange={(e) => setOrder(e.target.value)}
        />
        <FieldError id={`${menu.code}-order-err`} text={fieldErrs.sort_order} />
      </td>
      <td>
        <input
          type="checkbox"
          aria-label={`${menu.code} 활성`}
          checked={active}
          // 권한·메뉴 관리 메뉴는 비활성화할 수 없으므로(서버 400) 켜져 있을 때 잠급니다.
          disabled={isPermMenu && active}
          aria-invalid={!!fieldErrs.is_active}
          aria-describedby={fieldErrs.is_active ? `${menu.code}-active-err` : undefined}
          title={isPermMenu ? '권한·메뉴 관리 메뉴는 비활성화할 수 없습니다.' : undefined}
          onChange={(e) => setActive(e.target.checked)}
        />
        <FieldError id={`${menu.code}-active-err`} text={fieldErrs.is_active} />
      </td>
      {extraCells}
      <td>
        <button type="button" className="btn btn-primary btn-sm" disabled={busy} onClick={save}>
          저장
        </button>
        {msg && (
          <p className={msg.ok ? 'field-hint' : 'field-error'} role={msg.ok ? 'status' : 'alert'}>
            {msg.text}
          </p>
        )}
      </td>
    </tr>
  );
}

// ---------------- 위임 범위 ----------------
function DelegationsTab() {
  const { user } = useAuth();
  const canUpdate = useCan('ADMIN_PERMISSIONS', 'update');
  const [active, setActive] = useState('true');
  const [grantee, setGrantee] = useState('');
  // 응답은 배열(페이지 아님), granted_at 최신순 (02_permissions 9절)
  const list = useAsync(() => permissionsApi.delegations({ active, grantee_user_id: grantee }), [active, grantee]);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  // 위임은 SUPER_ADMIN(→MID/ADMIN)과 MID_ADMIN(→ADMIN)만 가능 (02_permissions 7절).
  // 등록 폼은 update 실행권이 있으면 표시하고, 받는 사람은 서버 candidates 로만 정합니다(그 외 역할은 빈 배열 → 안내 문구).
  const role = user?.role_code ?? '';
  const isSuper = role === 'SUPER_ADMIN';
  /** 해제는 위임을 만든 사람 또는 SUPER_ADMIN 만 가능(그 외는 서버 403 SCOPE_FORBIDDEN) */
  const canRevoke = (d: Delegation) => canUpdate && d.is_active && (isSuper || d.granted_by_login_id === user?.login_id);

  // 위임받을 수 있는 사람(02_permissions 9절). 등록 폼과 목록 필터에서 함께 씁니다.
  const candidates = useAsync(() => permissionsApi.delegationCandidates(), []);

  async function revoke(id: string) {
    if (!window.confirm('이 위임을 해제할까요?')) return;
    setMsg(null);
    try {
      await permissionsApi.deleteDelegation(id);
      setMsg({ ok: true, text: '위임을 해제했습니다.' });
      list.reload();
    } catch (e) {
      setMsg({ ok: false, text: errorText(e) });
      // 다른 사람이 먼저 해제했거나 범위가 바뀐 경우 최신 목록을 다시 받습니다.
      if (isPermissionDenied(e) || (isApiError(e) && e.status === 404)) list.reload();
    }
  }

  return (
    <div className="stack">
      {canUpdate && (
        <DelegationForm
          actorRole={role}
          candidates={candidates}
          onCreated={() => {
            setMsg({ ok: true, text: '위임을 등록했습니다.' });
            list.reload();
          }}
        />
      )}
      <div className="card">
        <div className="filters">
          <div className="field">
            <label htmlFor="dg-active">상태</label>
            <select id="dg-active" value={active} onChange={(e) => setActive(e.target.value)}>
              <option value="true">유효</option>
              <option value="false">해제됨</option>
              <option value="">전체</option>
            </select>
          </div>
          {/* 위임받은 사람 필터: 후보 목록이 있을 때만 표시(ADMIN 은 후보가 빈 배열) */}
          {candidates.data && candidates.data.length > 0 && (
            <div className="field">
              <label htmlFor="dg-grantee">위임받은 사람</label>
              <select id="dg-grantee" value={grantee} onChange={(e) => setGrantee(e.target.value)}>
                <option value="">전체</option>
                {candidates.data.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.display_name} ({c.login_id})
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>
        {msg && (
          <p className={msg.ok ? 'notice' : 'form-error'} role={msg.ok ? 'status' : 'alert'}>
            {msg.text}
          </p>
        )}
        {list.loading && !list.data ? (
          <Loading />
        ) : list.error ? (
          <ErrorState error={list.error} onRetry={list.reload} />
        ) : list.data && list.data.length === 0 ? (
          <Empty />
        ) : list.data ? (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">위임받은 사람</th>
                  <th scope="col">대상 역할</th>
                  <th scope="col">메뉴</th>
                  <th scope="col">기능</th>
                  <th scope="col">상태</th>
                  <th scope="col">위임자</th>
                  <th scope="col">위임 일시</th>
                  <th scope="col">해제 일시</th>
                  {canUpdate && <th scope="col">해제</th>}
                </tr>
              </thead>
              <tbody>
                {list.data.map((d) => (
                  <tr key={d.id}>
                    <td>
                      {d.grantee.display_name} ({d.grantee.login_id}, {roleName(d.grantee.role_code)})
                    </td>
                    <td>{roleName(d.target_role_code)}</td>
                    <td className="cell-code">{d.menu_code}</td>
                    <td>{d.function_code ? label(FUNCTION_LABEL, d.function_code) : '메뉴 접근권'}</td>
                    <td>
                      <span className={`badge ${d.is_active ? 'badge-on' : 'badge-off'}`}>{d.is_active ? '유효' : '해제'}</span>
                    </td>
                    <td>{d.granted_by_login_id}</td>
                    <td>{d.granted_at}</td>
                    <td>{d.revoked_at ?? '-'}</td>
                    {canUpdate && (
                      <td>
                        {canRevoke(d) && (
                          <button type="button" className="btn btn-danger btn-sm" onClick={() => void revoke(d.id)}>
                            해제
                          </button>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </div>
    </div>
  );
}

function DelegationForm({
  actorRole,
  candidates,
  onCreated,
}: {
  actorRole: string;
  /** GET /api/admin/delegations/candidates 결과 */
  candidates: AsyncState<DelegationCandidate[]>;
  onCreated: () => void;
}) {
  // 메뉴 목록과 메뉴별 사용 가능 기능은 GET /api/admin/menus(MenuAdmin.available_functions)에서 가져옵니다.
  const menuInfo = useAsync(() => permissionsApi.menus(), []);

  const [granteeId, setGranteeId] = useState('');
  const [targetRole, setTargetRole] = useState('');
  const [menuCode, setMenuCode] = useState('');
  const [fnCode, setFnCode] = useState(''); // '' = 메뉴 접근권(null)
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const grantee = candidates.data?.find((c) => c.id === granteeId);
  // 받는 사람의 하위 역할 (MID → ADMIN·USER, ADMIN → USER). MID_ADMIN 행위자는 USER 만 가능.
  const targetRoles =
    actorRole === 'MID_ADMIN'
      ? ['USER']
      : grantee
        ? grantee.role_code === 'MID_ADMIN'
          ? ['ADMIN', 'USER']
          : ['USER']
        : ['ADMIN', 'USER'];
  const menuList = menuInfo.data ?? [];
  const selectedMenu = menuList.find((m) => m.code === menuCode);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (!grantee) {
      setError('위임받을 사람을 선택하세요.');
      return;
    }
    if (!targetRole || !menuCode) {
      setError('대상 역할과 메뉴를 선택하세요.');
      return;
    }
    setBusy(true);
    try {
      await permissionsApi.createDelegation({
        grantee_user_id: grantee.id,
        target_role_code: targetRole,
        menu_code: menuCode,
        function_code: fnCode === '' ? null : fnCode,
      });
      setFnCode('');
      onCreated();
    } catch (err) {
      setError(isApiError(err) && err.code === 'CONFLICT' ? '이미 유효한 같은 위임이 있습니다.' : errorText(err));
    } finally {
      setBusy(false);
    }
  }

  // 받는 사람이 없으면(ADMIN 행위자이거나 대상 역할의 활성 사용자가 없음) 나머지 입력란 없이 안내만 표시합니다.
  if (candidates.data && candidates.data.length === 0) {
    return (
      <div className="card">
        <h2>위임 등록</h2>
        <p className="muted">위임할 수 있는 활성 사용자가 없습니다.</p>
      </div>
    );
  }

  return (
    <form className="card filters" onSubmit={submit} noValidate>
      <h2 className="full">위임 등록</h2>
      <div className="field">
        <label htmlFor="dl-grantee">위임받을 사람</label>
        {candidates.loading && !candidates.data ? (
          <Loading />
        ) : candidates.error ? (
          <ErrorState error={candidates.error} onRetry={candidates.reload} />
        ) : (
          <select
            id="dl-grantee"
            value={granteeId}
            onChange={(e) => {
              setGranteeId(e.target.value);
              setTargetRole('');
            }}
          >
            <option value="">선택</option>
            {(candidates.data ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.display_name} ({c.login_id}, {roleName(c.role_code)})
              </option>
            ))}
          </select>
        )}
      </div>
      <div className="field">
        <label htmlFor="dl-role">대상 역할</label>
        <select id="dl-role" value={targetRole} onChange={(e) => setTargetRole(e.target.value)}>
          <option value="">선택</option>
          {targetRoles.map((r) => (
            <option key={r} value={r}>
              {roleName(r)}
            </option>
          ))}
        </select>
      </div>
      <div className="field">
        <label htmlFor="dl-menu">메뉴</label>
        <select
          id="dl-menu"
          value={menuCode}
          onChange={(e) => {
            setMenuCode(e.target.value);
            setFnCode('');
          }}
        >
          <option value="">선택</option>
          {menuList.map((m) => (
            <option key={m.code} value={m.code}>
              {m.name}
            </option>
          ))}
        </select>
        {menuInfo.error ? <p className="field-error">메뉴 목록을 불러오지 못했습니다.</p> : null}
      </div>
      <div className="field">
        <label htmlFor="dl-fn">관리 범위</label>
        <select id="dl-fn" value={fnCode} onChange={(e) => setFnCode(e.target.value)}>
          <option value="">메뉴 접근권</option>
          {(selectedMenu?.available_functions ?? []).map((f) => (
            <option key={f} value={f}>
              {label(FUNCTION_LABEL, f)}
            </option>
          ))}
        </select>
      </div>
      {error && (
        <p className="form-error full" role="alert">
          {error}
        </p>
      )}
      <div className="filter-actions">
        <button type="submit" className="btn btn-primary" disabled={busy}>
          위임
        </button>
      </div>
    </form>
  );
}

// ---------------- 변경 기록 ----------------
function LogsTab() {
  const [role, setRole] = useState('');
  const [menu, setMenu] = useState('');
  const [page, setPage] = useState(1);
  const logs = useAsync(
    () => permissionsApi.logs({ role_code: role, menu_code: menu, page, size: 20 }),
    [role, menu, page],
  );
  const menuList = useAsync(() => permissionsApi.menus(), []);

  return (
    <div className="card">
      <div className="filters">
        <div className="field">
          <label htmlFor="lg-role">대상 역할</label>
          <select
            id="lg-role"
            value={role}
            onChange={(e) => {
              setRole(e.target.value);
              setPage(1);
            }}
          >
            <option value="">전체</option>
            {ROLE_OPTIONS.map((r) => (
              <option key={r.code} value={r.code}>
                {r.name}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="lg-menu">메뉴</label>
          <select
            id="lg-menu"
            value={menu}
            onChange={(e) => {
              setMenu(e.target.value);
              setPage(1);
            }}
          >
            <option value="">전체</option>
            {(menuList.data ?? []).map((m) => (
              <option key={m.code} value={m.code}>
                {m.name}
              </option>
            ))}
          </select>
        </div>
      </div>
      {logs.loading && !logs.data ? (
        <Loading />
      ) : logs.error ? (
        <ErrorState error={logs.error} onRetry={logs.reload} />
      ) : logs.data && logs.data.items.length === 0 ? (
        <Empty />
      ) : logs.data ? (
        <>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">일시</th>
                  <th scope="col">작업자</th>
                  <th scope="col">구분</th>
                  <th scope="col">대상 역할</th>
                  <th scope="col">대상 회원</th>
                  <th scope="col">메뉴</th>
                  <th scope="col">기능</th>
                  <th scope="col">변경 전</th>
                  <th scope="col">변경 후</th>
                </tr>
              </thead>
              <tbody>
                {logs.data.items.map((l) => (
                  <tr key={l.id}>
                    <td>{l.created_at}</td>
                    <td>{l.actor_login_id}</td>
                    <td>{label(PERMISSION_ACTION_LABEL, l.action)}</td>
                    <td>{l.target_role_code ? roleName(l.target_role_code) : '-'}</td>
                    <td>{l.target_user_login_id ?? '-'}</td>
                    <td className="cell-code">{l.menu_code ?? '-'}</td>
                    <td>{label(FUNCTION_LABEL, l.function_code)}</td>
                    <td className="cell-code">{l.before_value ?? '-'}</td>
                    <td className="cell-code">{l.after_value ?? '-'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination page={logs.data.page} size={logs.data.size} total={logs.data.total} onChange={setPage} />
        </>
      ) : null}
    </div>
  );
}
