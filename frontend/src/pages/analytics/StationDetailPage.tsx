// 대여소 상세 (/stations/:stationId, docs/06_results.md 6.5·7.2·9.3절)
// - 조회 조건(period_start·hour)과 목록 복귀용 from(목록 쿼리스트링)은 쿼리스트링에 둡니다.
// - 점검 요청 폼은 STATIONS.create 실행권이 있고 서버가 can_request 를 준 때만 보입니다.
import { useState, type FormEvent } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { isApiError } from '../../api/client';
import { analyticsApi, requestsApi } from '../../api/endpoints';
import type { StationDetailResponse, StationMyRequest } from '../../api/types';
import { useCan } from '../../auth/useAuth';
import { Empty, ErrorState, Loading } from '../../components/StatusViews';
import { REQUEST_STATUS_LABEL } from '../../utils/labels';
import { permissionErrorText } from '../../utils/permissionErrors';
import { countText, hourText, periodText, signedText } from '../../utils/resultFormat';
import { useAsync } from '../../utils/useAsync';
import { ANALYTICS_LABELS, queryFieldError } from '../../utils/analytics';
import { ResultInfoLine } from './AnalyticsViews';

const MENU = 'STATIONS';
const REASON_MAX = 500;

export function StationDetailPage() {
  const { stationId = '' } = useParams();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const canCreate = useCan(MENU, 'create');
  const periodStart = params.get('period_start') ?? '';
  const hour = params.get('hour') ?? '';
  const from = params.get('from');
  // 등록 성공 문구(재조회 뒤에도 남도록 상위에 보관)
  const [created, setCreated] = useState<string | null>(null);

  const detail = useAsync(
    () => analyticsApi.station(stationId, { period_start: periodStart, hour }),
    [stationId, periodStart, hour],
  );

  function backToList() {
    navigate(from ? `/stations?${from}` : '/stations');
  }

  const fe = queryFieldError(detail.error);
  const d = detail.data;

  return (
    <section className="page">
      <div className="page-head">
        <h1>대여소 상세</h1>
        <button type="button" className="btn" onClick={backToList}>
          목록으로
        </button>
      </div>
      {detail.loading && !d ? (
        <Loading />
      ) : fe ? (
        <div className="state state-error" role="alert">
          <strong>조회 조건이 올바르지 않습니다</strong>
          <p className="muted">
            {fe.field ? `[${ANALYTICS_LABELS[fe.field] ?? fe.field}] ` : ''}
            {fe.message}
          </p>
        </div>
      ) : detail.error ? (
        <ErrorState error={detail.error} onRetry={detail.reload} />
      ) : d && d.result === null ? (
        <Empty text="반영된 결과가 없습니다" />
      ) : d && d.result ? (
        <div className="stack" aria-busy={detail.loading}>
          <div className="card">
            <ResultInfoLine
              result={d.result}
              extra={`시간대 ${d.filter?.hour ? `${d.filter.hour}시` : '전체'}`}
            />
            {!d.has_rows || !d.station || !d.totals ? (
              <>
                <p>
                  대여소 ID <span className="cell-code">{stationId}</span>
                </p>
                <Empty text="선택한 조건에 데이터가 없습니다" />
              </>
            ) : (
              <StationBody d={d} />
            )}
          </div>

          {created && (
            <p className="notice" role="status">
              {created}
            </p>
          )}

          {canCreate && d.has_rows && (
            <div className="card">
              <h2>재배치 점검 요청</h2>
              {d.can_request && d.filter ? (
                <RequestForm
                  stationId={stationId}
                  periodStart={d.filter.period_start}
                  onCreated={() => {
                    setCreated('재배치 점검 요청을 등록했습니다.');
                    detail.reload();
                  }}
                />
              ) : (
                <p className="muted">이 기간에 처리 중인 요청이 있어 새 요청을 등록할 수 없습니다.</p>
              )}
            </div>
          )}

          <div className="card">
            <h2>내 요청</h2>
            <MyRequests items={d.my_requests} />
          </div>
        </div>
      ) : null}
    </section>
  );
}

function StationBody({ d }: { d: StationDetailResponse }) {
  const s = d.station!;
  const t = d.totals!;
  return (
    <div className="stack">
      <dl className="ro-list">
        <Row label="대여소 이름" value={s.station_name} />
        <Row label="대여소 ID" value={s.station_id} />
        <Row label="권역" value={s.region_name} />
        <Row label="거치 용량" value={countText(s.capacity)} />
        <Row label="선택 기간" value={d.filter ? periodText(d.filter.period_start, d.filter.period_end) : '-'} />
        <Row label="시간대" value={d.filter?.hour ? `${d.filter.hour}시` : '전체'} />
      </dl>

      {d.is_candidate ? (
        <div className="candidate-box" role="status">
          <strong>재배치 점검 후보</strong>
          <p>{d.candidate_reason}</p>
        </div>
      ) : (
        <p className="muted">점검 기준(순유출 합계 +{d.threshold}건 이상)에 해당하지 않습니다.</p>
      )}

      <h3>합계</h3>
      <div className="kpi-grid kpi-grid-3">
        <div className="kpi-card">
          <span className="kpi-label">대여</span>
          <strong className="kpi-value">{countText(t.checkout_count)}건</strong>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">반납</span>
          <strong className="kpi-value">{countText(t.return_count)}건</strong>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">순유출</span>
          <strong className="kpi-value">{signedText(t.net_outflow_count)}건</strong>
        </div>
      </div>

      <h3>시간대별</h3>
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th scope="col">시간대</th>
              <th scope="col">대여</th>
              <th scope="col">반납</th>
              <th scope="col">순유출</th>
            </tr>
          </thead>
          <tbody>
            {d.hourly.map((h) => (
              <tr key={h.hour_start}>
                <td>{hourText(h.hour_start)}</td>
                <td className="num">{countText(h.checkout_count)}</td>
                <td className="num">{countText(h.return_count)}</td>
                <td className="num">{signedText(h.net_outflow_count)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function RequestForm({
  stationId,
  periodStart,
  onCreated,
}: {
  stationId: string;
  periodStart: string;
  onCreated: () => void;
}) {
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [reasonError, setReasonError] = useState<string | null>(null);
  const [general, setGeneral] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    setGeneral(null);
    // 클라이언트 검사(가공 없음): 공백만이면 필수 오류, 500자 초과면 거부
    if (reason.trim() === '') {
      setReasonError('요청 사유를 입력하세요.');
      return;
    }
    if (reason.length > REASON_MAX) {
      setReasonError(`요청 사유는 ${REASON_MAX}자 이하로 입력하세요.`);
      return;
    }
    setReasonError(null);
    setBusy(true);
    try {
      await requestsApi.create(stationId, { period_start: periodStart, reason });
      setReason('');
      onCreated();
    } catch (err) {
      // 실패 시 입력한 사유는 그대로 둡니다.
      if (isApiError(err) && err.status === 409 && err.code === 'DUPLICATE_REQUEST') {
        setGeneral('이미 처리 중인 요청이 있습니다');
      } else if (isApiError(err) && err.status === 400) {
        const reasonMsg =
          err.errors?.find((x) => x.field === 'reason' || x.field.endsWith('.reason'))?.message ??
          (err.field === 'reason' ? err.message : null);
        if (reasonMsg) setReasonError(reasonMsg);
        else setGeneral(err.message);
      } else {
        setGeneral(permissionErrorText(err));
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="form" onSubmit={submit} noValidate>
      <div className="field">
        <label htmlFor="req-reason">
          요청 사유 <span className="req">*</span>
        </label>
        <textarea
          id="req-reason"
          rows={4}
          value={reason}
          disabled={busy}
          aria-invalid={reasonError ? true : undefined}
          onChange={(e) => setReason(e.target.value)}
        />
        <p className={reason.length > REASON_MAX ? 'field-error' : 'field-hint'}>
          {reason.length} / {REASON_MAX}자
        </p>
        {reasonError && (
          <p className="field-error" role="alert">
            {reasonError}
          </p>
        )}
      </div>
      {general && (
        <p className="form-error" role="alert">
          {general}
        </p>
      )}
      <div className="form-actions">
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {busy ? '등록 중…' : '재배치 점검 요청'}
        </button>
      </div>
    </form>
  );
}

function MyRequests({ items }: { items: StationMyRequest[] }) {
  if (items.length === 0) return <Empty text="이 대여소·기간에 등록한 요청이 없습니다" />;
  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr>
            <th scope="col">상태</th>
            <th scope="col">요청 사유</th>
            <th scope="col">요청 시각</th>
            <th scope="col">처리 사유</th>
            <th scope="col">처리 시각</th>
            <th scope="col">재배치 참고 수량</th>
          </tr>
        </thead>
        <tbody>
          {items.map((r) => (
            <tr key={r.id}>
              <td>{REQUEST_STATUS_LABEL[r.status] ?? r.status}</td>
              <td className="cell-wrap">{r.reason}</td>
              <td>{r.requested_at}</td>
              <td className="cell-wrap">{r.handle_reason ?? '-'}</td>
              <td>{r.handled_at ?? '-'}</td>
              <td className="num">{r.relocation_qty === null ? '-' : countText(r.relocation_qty)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="ro-row">
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}
