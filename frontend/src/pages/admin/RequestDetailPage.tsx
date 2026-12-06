// 조치 요청 상세 (/admin/requests/:id, docs/06_results.md 7.1·7.2·9.3절)
// - from 쿼리는 목록 화면의 쿼리스트링('목록으로'에서 복원).
// - ADMIN_REQUESTS.update 가 있으면 상태 변경 폼을 보입니다. 다음 상태는 서버가 준 allowed_next 만 고를 수 있습니다.
// - 409(VERSION_CONFLICT·INVALID_TRANSITION)는 메시지를 보이고 current 로 상태를 바로 갱신한 뒤 재조회합니다. 입력한 사유는 유지합니다.
import { useState, type FormEvent } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { isApiError } from '../../api/client';
import { adminRequestsApi } from '../../api/endpoints';
import type { AdminRequestDetail, RequestConflictCurrent, RequestStatus } from '../../api/types';
import { useCan } from '../../auth/useAuth';
import { ErrorState, Loading } from '../../components/StatusViews';
import { permissionErrorText } from '../../utils/permissionErrors';
import { countText, periodText, signedText } from '../../utils/resultFormat';
import { useAsync } from '../../utils/useAsync';
import { statusText, textOrDash, userText } from '../../utils/requests';
import { RequestLogsTable, RoRow, StatusBadge } from '../requests/RequestViews';

const MENU = 'ADMIN_REQUESTS';
const REASON_MAX = 500;
const QTY_MAX = 999;
/** 처리 사유가 필수인 다음 상태 (docs/06 7.1절) */
const REASON_REQUIRED: RequestStatus[] = ['DONE', 'ON_HOLD'];
const STATUSES: RequestStatus[] = ['RECEIVED', 'IN_REVIEW', 'DONE', 'ON_HOLD'];

/** 409 응답의 current 가 계약 형식이면 그 값, 아니면 null */
function parseCurrent(v: Record<string, unknown> | null | undefined): RequestConflictCurrent | null {
  if (!v) return null;
  if (typeof v.status !== 'string' || !STATUSES.includes(v.status as RequestStatus)) return null;
  if (typeof v.version !== 'number') return null;
  return {
    status: v.status as RequestStatus,
    version: v.version,
    handled_by_login_id: typeof v.handled_by_login_id === 'string' ? v.handled_by_login_id : null,
    handled_at: typeof v.handled_at === 'string' ? v.handled_at : null,
  };
}

export function RequestDetailPage() {
  const { id = '' } = useParams();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const canUpdate = useCan(MENU, 'update');
  const from = params.get('from');
  const [notice, setNotice] = useState<string | null>(null);

  const detail = useAsync(() => adminRequestsApi.get(id), [id]);
  const d = detail.data;

  function backToList() {
    navigate(from ? `/admin/requests?${from}` : '/admin/requests');
  }

  return (
    <section className="page">
      <div className="page-head">
        <h1>조치 요청 상세</h1>
        <button type="button" className="btn" onClick={backToList}>
          목록으로
        </button>
      </div>
      {detail.loading && !d ? (
        <Loading />
      ) : detail.error && !d ? (
        <ErrorState error={detail.error} onRetry={detail.reload} />
      ) : d ? (
        <div className="stack" aria-busy={detail.loading}>
          {detail.error ? <ErrorState error={detail.error} onRetry={detail.reload} /> : null}
          <RequestBody d={d} />

          {notice && (
            <p className="notice" role="status">
              {notice}
            </p>
          )}

          {canUpdate && (
            <div className="card">
              <h2>상태 변경</h2>
              {d.status === 'DONE' ? (
                <p className="muted">완료된 요청입니다.</p>
              ) : (
                <StatusForm
                  d={d}
                  onSaved={(next) => {
                    setNotice(`상태를 '${statusText(next.status)}'(으)로 변경했습니다.`);
                    detail.setData(next);
                  }}
                  onConflict={(current) => {
                    setNotice(null);
                    // current 로 화면 상태를 먼저 갱신하고, 다음 상태 목록(allowed_next)·이력을 위해 재조회합니다.
                    if (current) {
                      detail.setData({
                        ...d,
                        status: current.status,
                        version: current.version,
                        handled_by_login_id: current.handled_by_login_id,
                        handled_at: current.handled_at,
                        // 재조회 전까지는 다음 상태를 고를 수 없게 비웁니다.
                        allowed_next: [],
                      });
                    }
                    detail.reload();
                  }}
                />
              )}
            </div>
          )}

          <div className="card">
            <h2>이력</h2>
            <RequestLogsTable logs={d.logs} admin />
          </div>
        </div>
      ) : null}
    </section>
  );
}

function RequestBody({ d }: { d: AdminRequestDetail }) {
  const m = d.current_metrics;
  return (
    <>
      <div className="card">
        <h2>요청 정보</h2>
        <dl className="ro-list">
          <RoRow label="요청 ID" value={d.id} />
          <RoRow label="대여소" value={`${d.station_name} (${d.station_id})`} />
          <RoRow label="권역" value={textOrDash(d.region_name)} />
          <RoRow label="기간" value={periodText(d.period_start, d.period_end)} />
          <RoRow label="요청자" value={userText(d.requester_display_name, d.requester_login_id)} />
          <RoRow label="요청 시각" value={d.requested_at} />
          <RoRow label="요청 사유" value={d.reason} />
        </dl>
      </div>

      <div className="card">
        <h2>순유출 값</h2>
        <div className="kpi-grid">
          <div className="kpi-card">
            <span className="kpi-label">요청 당시 순유출(기간 전체)</span>
            <strong className="kpi-value">{signedText(d.net_outflow_count)}건</strong>
          </div>
          {m ? (
            <>
              <div className="kpi-card">
                <span className="kpi-label">현재 결과 대여</span>
                <strong className="kpi-value">{countText(m.checkout_count)}건</strong>
              </div>
              <div className="kpi-card">
                <span className="kpi-label">현재 결과 반납</span>
                <strong className="kpi-value">{countText(m.return_count)}건</strong>
              </div>
              <div className="kpi-card">
                <span className="kpi-label">현재 결과 순유출</span>
                <strong className="kpi-value">{signedText(m.net_outflow_count)}건</strong>
              </div>
            </>
          ) : null}
        </div>
        {!m && <p className="muted">현재 반영된 결과에 이 대여소·기간 값이 없습니다.</p>}
      </div>

      <div className="card">
        <h2>처리 결과</h2>
        <dl className="ro-list">
          <div className="ro-row">
            <dt>상태</dt>
            <dd>
              <StatusBadge status={d.status} />
            </dd>
          </div>
          <RoRow label="처리 사유" value={textOrDash(d.handle_reason)} />
          <RoRow label="재배치 참고 수량" value={countText(d.relocation_qty)} />
          <RoRow label="처리자" value={textOrDash(d.handled_by_login_id)} />
          <RoRow label="처리 시각" value={textOrDash(d.handled_at)} />
        </dl>
      </div>
    </>
  );
}

type FieldKey = 'status' | 'reason' | 'relocation_qty';

function StatusForm({
  d,
  onSaved,
  onConflict,
}: {
  d: AdminRequestDetail;
  onSaved: (next: AdminRequestDetail) => void;
  onConflict: (current: RequestConflictCurrent | null) => void;
}) {
  const [draftStatus, setDraftStatus] = useState('');
  const [reason, setReason] = useState('');
  const [qty, setQty] = useState('');
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Partial<Record<FieldKey, string>>>({});
  const [general, setGeneral] = useState<string | null>(null);

  // 재조회로 allowed_next 가 바뀌면 고를 수 없게 된 값은 선택하지 않은 것으로 봅니다.
  const nextStatus = (d.allowed_next as string[]).includes(draftStatus) ? (draftStatus as RequestStatus) : '';
  const reasonRequired = nextStatus !== '' && REASON_REQUIRED.includes(nextStatus);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    setGeneral(null);
    const errs: Partial<Record<FieldKey, string>> = {};
    if (nextStatus === '') errs.status = '변경할 상태를 선택하세요.';
    if (reasonRequired && reason.trim() === '') errs.reason = '완료·보류로 변경할 때는 처리 사유를 입력하세요.';
    if (reason.length > REASON_MAX) errs.reason = `처리 사유는 ${REASON_MAX}자 이하로 입력하세요.`;
    // 재배치 참고 수량: 0~999 정수만 허용. 범위 밖·형식 오류는 값을 고치지 않고 거부합니다.
    let relocationQty: number | null = null;
    if (qty !== '') {
      if (!/^\d+$/.test(qty) || Number(qty) > QTY_MAX) {
        errs.relocation_qty = `재배치 참고 수량은 0~${QTY_MAX} 사이의 정수로 입력하세요.`;
      } else {
        relocationQty = Number(qty);
      }
    }
    setErrors(errs);
    if (Object.keys(errs).length > 0 || nextStatus === '') return;

    setBusy(true);
    try {
      const next = await adminRequestsApi.changeStatus(d.id, {
        status: nextStatus,
        version: d.version,
        // 입력하지 않은 사유는 null(선택 항목)
        reason: reason === '' ? null : reason,
        relocation_qty: relocationQty,
      });
      setDraftStatus('');
      setReason('');
      setQty('');
      onSaved(next);
    } catch (err) {
      // 실패 시 입력한 값은 그대로 둡니다.
      if (isApiError(err) && err.status === 409) {
        setGeneral(`${err.message} 최신 상태로 다시 불러왔습니다. 입력한 사유는 유지됩니다.`);
        onConflict(parseCurrent(err.current));
      } else if (isApiError(err) && err.status === 400) {
        const fieldErrs: Partial<Record<FieldKey, string>> = {};
        const items = err.errors ?? (err.field ? [{ field: err.field, message: err.message }] : []);
        for (const it of items) {
          const key = (['status', 'reason', 'relocation_qty'] as FieldKey[]).find(
            (k) => it.field === k || it.field?.endsWith(`.${k}`),
          );
          if (key && !fieldErrs[key]) fieldErrs[key] = it.message;
        }
        setErrors(fieldErrs);
        if (Object.keys(fieldErrs).length === 0) setGeneral(err.message);
      } else {
        setGeneral(permissionErrorText(err));
      }
    } finally {
      setBusy(false);
    }
  }

  const errText = (k: FieldKey) =>
    errors[k] ? (
      <p id={`req-st-${k}-err`} className="field-error" role="alert">
        {errors[k]}
      </p>
    ) : null;

  return (
    <form className="form" onSubmit={submit} noValidate>
      <p className="muted">
        현재 상태: {statusText(d.status)} · 버전 {d.version}
      </p>
      <div className="field">
        <label htmlFor="req-st-status">
          다음 상태 <span className="req">*</span>
        </label>
        <select
          id="req-st-status"
          value={nextStatus}
          disabled={busy || d.allowed_next.length === 0}
          aria-invalid={errors.status ? true : undefined}
          aria-describedby={errors.status ? 'req-st-status-err' : undefined}
          onChange={(e) => setDraftStatus(e.target.value)}
        >
          <option value="">선택하세요</option>
          {d.allowed_next.map((s) => (
            <option key={s} value={s}>
              {statusText(s)}
            </option>
          ))}
        </select>
        {d.allowed_next.length === 0 && <p className="field-hint">지금은 변경할 수 있는 상태가 없습니다.</p>}
        {errText('status')}
      </div>
      <div className="field">
        <label htmlFor="req-st-reason">
          처리 사유 {reasonRequired ? <span className="req">*</span> : <span className="muted">(선택)</span>}
        </label>
        <textarea
          id="req-st-reason"
          rows={4}
          value={reason}
          disabled={busy}
          aria-invalid={errors.reason ? true : undefined}
          aria-describedby={errors.reason ? 'req-st-reason-err' : undefined}
          onChange={(e) => setReason(e.target.value)}
        />
        <p className={reason.length > REASON_MAX ? 'field-error' : 'field-hint'}>
          {reason.length} / {REASON_MAX}자 · 완료·보류로 변경할 때는 필수
        </p>
        {errText('reason')}
      </div>
      <div className="field">
        <label htmlFor="req-st-qty">
          재배치 참고 수량 <span className="muted">(선택, 0~{QTY_MAX})</span>
        </label>
        <input
          id="req-st-qty"
          className="input-narrow"
          inputMode="numeric"
          value={qty}
          disabled={busy}
          aria-invalid={errors.relocation_qty ? true : undefined}
          aria-describedby={errors.relocation_qty ? 'req-st-relocation_qty-err' : undefined}
          onChange={(e) => setQty(e.target.value)}
        />
        <p className="field-hint">비워 두면 기존 값({countText(d.relocation_qty)})을 유지합니다.</p>
        {errText('relocation_qty')}
      </div>
      {general && (
        <p className="form-error" role="alert">
          {general}
        </p>
      )}
      <div className="form-actions">
        <button type="submit" className="btn btn-primary" disabled={busy || d.allowed_next.length === 0}>
          {busy ? '저장 중…' : '저장'}
        </button>
      </div>
    </form>
  );
}
