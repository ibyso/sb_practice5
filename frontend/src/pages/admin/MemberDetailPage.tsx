// 회원 상세 (/admin/members/:id): 정보 수정·상태 변경·역할 변경·변경 기록
// 버튼 표시는 서버가 준 can_* 와 메뉴 실행권(functions)을 함께 사용합니다. 최종 판정은 서버.
// 변경 응답은 갱신된 MemberDetail 이므로 그 값으로 화면을 갱신합니다(03_members 4절).
import { useState } from 'react';
import { Link, useLocation, useParams, useSearchParams } from 'react-router-dom';
import { isApiError } from '../../api/client';
import { membersApi } from '../../api/endpoints';
import type { MemberDetail } from '../../api/types';
import { useAuth, useCan } from '../../auth/useAuth';
import { ReadOnlyRow } from '../../components/Field';
import { Pagination } from '../../components/Pagination';
import { ProfileEditor } from '../../components/ProfileEditor';
import { Empty, ErrorState, Loading } from '../../components/StatusViews';
import { MEMBER_ACTION_LABEL, SOURCE_LABEL, STATUS_LABEL, label, roleName } from '../../utils/labels';
import { memberErrorText, needsMeReload, needsMemberReload } from '../../utils/memberErrors';
import { useAsync } from '../../utils/useAsync';
import { listPath } from './memberLinks';

const LOG_SIZE = 10;

export function MemberDetailPage() {
  const { id = '' } = useParams();
  // 다른 회원으로 이동하면 기록 페이지·입력 상태를 새로 시작합니다.
  return <MemberDetailView key={id} id={id} />;
}

function MemberDetailView({ id }: { id: string }) {
  const [params] = useSearchParams();
  const location = useLocation();
  const list = params.get('list');
  const createdNotice = (location.state as { message?: string } | null)?.message ?? null;

  const { user, reloadMe } = useAuth();
  const canUpdateFn = useCan('ADMIN_MEMBERS', 'update');
  const canStatusFn = useCan('ADMIN_MEMBERS', 'status');

  const detail = useAsync(() => membersApi.get(id), [id]);
  const [logPage, setLogPage] = useState(1);
  const logs = useAsync(() => membersApi.logs(id, { page: logPage, size: LOG_SIZE }), [id, logPage]);

  /** 변경 성공: 응답으로 갱신하고 변경 기록을 다시 조회. 본인 변경이면 me(메뉴·상태)도 다시 조회 */
  function applyUpdated(updated: MemberDetail) {
    detail.setData(updated);
    logs.reload();
    if (user && updated.id === user.id) {
      // 본인 비활성화면 세션이 폐기되어 401 → client.ts 가 세션 만료 처리 후 /login 으로 보냅니다.
      reloadMe().catch(() => undefined);
    }
  }

  /** 변경 실패: 권한·범위·대상 상태가 바뀌었을 수 있으면 최신 값으로 다시 조회 */
  function onFailure(e: unknown) {
    if (needsMemberReload(e)) detail.reload();
    if (needsMeReload(e)) reloadMe().catch(() => undefined);
  }

  const notFound = isApiError(detail.error) && detail.error.status === 404;

  return (
    <section className="page">
      <div className="page-head">
        <h1>회원 상세</h1>
        <Link to={listPath(list)} className="btn">
          목록으로
        </Link>
      </div>
      {createdNotice && (
        <p className="notice" role="status">
          {createdNotice}
        </p>
      )}

      {detail.loading && !detail.data ? (
        <Loading />
      ) : detail.error ? (
        notFound ? (
          <div className="state" role="alert">
            <strong>회원을 찾을 수 없습니다</strong>
            <p className="muted">삭제되었거나 주소가 잘못되었을 수 있습니다.</p>
            <Link to={listPath(list)} className="btn">
              목록으로
            </Link>
          </div>
        ) : (
          <ErrorState error={detail.error} onRetry={detail.reload} />
        )
      ) : detail.data ? (
        <>
          <div className="grid-2">
            <div className="card">
              <h2>계정</h2>
              <dl className="ro-list">
                <ReadOnlyRow label="회원 ID" value={detail.data.id} />
                <ReadOnlyRow label="로그인 아이디" value={detail.data.login_id} />
                <ReadOnlyRow label="역할" value={detail.data.role_name} />
                <ReadOnlyRow label="상태" value={label(STATUS_LABEL, detail.data.status)} />
                <ReadOnlyRow label="등록 경로" value={label(SOURCE_LABEL, detail.data.signup_source)} />
                <ReadOnlyRow label="등록자" value={detail.data.created_by_login_id ?? '-'} />
                <ReadOnlyRow label="가입일" value={detail.data.created_at} />
              </dl>
            </div>
            <div className="card">
              <h2>기본 정보</h2>
              <ProfileEditor
                value={detail.data}
                canEdit={detail.data.can_update && canUpdateFn}
                generalErrorText={memberErrorText}
                onSave={async (body) => {
                  try {
                    applyUpdated(await membersApi.update(id, body));
                  } catch (e) {
                    onFailure(e);
                    throw e;
                  }
                }}
              />
            </div>
          </div>
          <div className="grid-2">
            <StatusCard
              member={detail.data}
              isSelf={!!user && user.id === detail.data.id}
              enabled={detail.data.can_change_status && canStatusFn}
              onChanged={applyUpdated}
              onFailed={onFailure}
            />
            <RoleCard
              member={detail.data}
              isSelf={!!user && user.id === detail.data.id}
              enabled={detail.data.can_change_role && canUpdateFn}
              onChanged={applyUpdated}
              onFailed={onFailure}
            />
          </div>
        </>
      ) : null}

      {/* 회원을 불러온 경우에만 변경 기록을 표시합니다(없는 회원이면 기록도 없음). */}
      {detail.data && (
        <div className="card">
          <h2>변경 기록</h2>
          {logs.loading && !logs.data ? (
            <Loading />
          ) : logs.error ? (
            <ErrorState error={logs.error} onRetry={logs.reload} />
          ) : logs.data && logs.data.items.length === 0 ? (
            <Empty text={logPage > 1 ? '조건에 맞는 데이터가 없습니다' : '변경 기록이 없습니다'} />
          ) : logs.data ? (
            <>
              <div className="table-wrap" aria-busy={logs.loading}>
                <table className="table">
                  <thead>
                    <tr>
                      <th scope="col">일시</th>
                      <th scope="col">구분</th>
                      <th scope="col">작업자</th>
                      <th scope="col">변경 전</th>
                      <th scope="col">변경 후</th>
                    </tr>
                  </thead>
                  <tbody>
                    {logs.data.items.map((l, i) => (
                      <tr key={`${l.created_at}-${i}`}>
                        <td>{l.created_at}</td>
                        <td>{label(MEMBER_ACTION_LABEL, l.action)}</td>
                        <td>{l.actor_login_id}</td>
                        <td className="cell-code">{l.before_value ?? '-'}</td>
                        <td className="cell-code">{l.after_value ?? '-'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination page={logs.data.page} size={logs.data.size} total={logs.data.total} onChange={setLogPage} />
            </>
          ) : null}
        </div>
      )}
    </section>
  );
}

interface CardProps {
  member: MemberDetail;
  isSelf: boolean;
  enabled: boolean;
  onChanged: (m: MemberDetail) => void;
  onFailed: (e: unknown) => void;
}

function StatusCard({ member, isSelf, enabled, onChanged, onFailed }: CardProps) {
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const next = member.status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE';

  async function change() {
    const text =
      next === 'INACTIVE'
        ? isSelf
          ? '본인 계정을 비활성화합니다. 지금 로그인이 종료되고 다시 로그인할 수 없습니다. 계속할까요?'
          : `${member.login_id} 회원을 비활성화합니다. 이 회원의 모든 로그인이 종료됩니다. 계속할까요?`
        : `${member.login_id} 회원을 활성화합니다. 계속할까요?`;
    if (!window.confirm(text)) return;
    setBusy(true);
    setMsg(null);
    try {
      const updated = await membersApi.setStatus(member.id, next);
      onChanged(updated);
    } catch (e) {
      setMsg(memberErrorText(e));
      onFailed(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card">
      <h2>상태</h2>
      <p>
        현재 상태:{' '}
        <span className={`badge ${member.status === 'ACTIVE' ? 'badge-on' : 'badge-off'}`}>
          {label(STATUS_LABEL, member.status)}
        </span>
      </p>
      {enabled ? (
        <button type="button" className={`btn ${next === 'INACTIVE' ? 'btn-danger' : 'btn-primary'}`} disabled={busy} onClick={change}>
          {busy ? '처리 중…' : next === 'INACTIVE' ? '비활성화' : '활성화'}
        </button>
      ) : (
        <p className="muted">상태를 변경할 권한이 없습니다.</p>
      )}
      {msg && (
        <p className="form-error" role="alert">
          {msg}
        </p>
      )}
    </div>
  );
}

function RoleCard({ member, isSelf, enabled, onChanged, onFailed }: CardProps) {
  const [role, setRole] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  // 서버가 준 assignable_roles 만 선택지로 사용(현재 역할 제외)
  const options = member.assignable_roles.filter((r) => r !== member.role_code);

  async function change() {
    if (!role) return;
    const text = isSelf
      ? `본인 역할을 '${roleName(role)}'(으)로 변경합니다. 변경 후 사용할 수 있는 메뉴가 달라질 수 있습니다. 계속할까요?`
      : `${member.login_id} 회원의 역할을 '${roleName(role)}'(으)로 변경할까요?`;
    if (!window.confirm(text)) return;
    setBusy(true);
    setMsg(null);
    try {
      const updated = await membersApi.setRole(member.id, role);
      setRole('');
      onChanged(updated);
    } catch (e) {
      setMsg(memberErrorText(e));
      onFailed(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card">
      <h2>역할</h2>
      <p>현재 역할: {member.role_name}</p>
      {enabled && options.length > 0 ? (
        <div className="inline-form">
          <label htmlFor="role-select" className="sr-only">
            새 역할
          </label>
          <select id="role-select" value={role} onChange={(e) => setRole(e.target.value)}>
            <option value="">새 역할 선택</option>
            {options.map((r) => (
              <option key={r} value={r}>
                {roleName(r)}
              </option>
            ))}
          </select>
          <button type="button" className="btn btn-primary" disabled={busy || !role} onClick={change}>
            {busy ? '처리 중…' : '변경'}
          </button>
        </div>
      ) : (
        <p className="muted">역할을 변경할 권한이 없습니다.</p>
      )}
      {msg && (
        <p className="form-error" role="alert">
          {msg}
        </p>
      )}
    </div>
  );
}
