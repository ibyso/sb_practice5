// 내 점검 요청 (/my/requests, docs/06_results.md 7.2·9.3절)
// - 상태 필터·페이지·선택한 요청(id)은 쿼리스트링에 둡니다. 행을 누르면 아래에 상세 패널(이력)을 엽니다.
import { useState, type FormEvent, type MouseEvent } from 'react';
import { useSearchParams } from 'react-router-dom';
import { requestsApi } from '../../api/endpoints';
import type { RequestSummary } from '../../api/types';
import { Pagination } from '../../components/Pagination';
import { Empty, ErrorState, Loading } from '../../components/StatusViews';
import { rawQueryErrorText } from '../../utils/rawErrors';
import { countText, periodText, signedText } from '../../utils/resultFormat';
import { useAsync } from '../../utils/useAsync';
import { REQUEST_LABELS, REQUEST_STATUS_OPTIONS, reasonSummary, statusText, textOrDash, toPositiveInt } from '../../utils/requests';
import { RequestLogsTable, RoRow, StatusBadge } from './RequestViews';

const PAGE_SIZE = 20;

export function MyRequestsPage() {
  const [params, setParams] = useSearchParams();
  const status = params.get('status') ?? '';
  const page = toPositiveInt(params.get('page'), 1);
  const selectedId = params.get('id');
  const queryKey = `status=${status}&page=${params.get('page') ?? ''}`;

  const list = useAsync(() => requestsApi.myList({ status, page, size: PAGE_SIZE }), [queryKey]);

  /** 조건을 쿼리스트링에 반영(빈 값은 넣지 않음) */
  function apply(next: Record<string, string>) {
    const p = new URLSearchParams();
    for (const [k, v] of Object.entries(next)) if (v) p.set(k, v);
    setParams(p);
  }

  function select(r: RequestSummary) {
    apply({ status, page: params.get('page') ?? '', id: selectedId === r.id ? '' : r.id });
  }

  const queryError = rawQueryErrorText(list.error, REQUEST_LABELS);

  return (
    <section className="page">
      <div className="page-head">
        <h1>내 점검 요청</h1>
      </div>
      <div className="card">
        <StatusFilter key={status} initial={status} onSearch={(s) => apply({ status: s })} />
      </div>
      <div className="card">
        {list.loading && !list.data ? (
          <Loading />
        ) : queryError !== null ? (
          <div className="state state-error" role="alert">
            <strong>조회 조건이 올바르지 않습니다</strong>
            <p className="muted">{queryError}</p>
            <button type="button" className="btn" onClick={() => apply({})}>
              조건 초기화
            </button>
          </div>
        ) : list.error ? (
          <ErrorState error={list.error} onRetry={list.reload} />
        ) : list.data ? (
          list.data.items.length === 0 ? (
            <Empty text="요청 내역이 없습니다" />
          ) : (
            <>
              <div className="table-wrap" aria-busy={list.loading}>
                <table className="table">
                  <thead>
                    <tr>
                      <th scope="col">대여소</th>
                      <th scope="col">기간</th>
                      <th scope="col">요청 사유</th>
                      <th scope="col">상태</th>
                      <th scope="col">요청 시각</th>
                      <th scope="col">처리 시각</th>
                    </tr>
                  </thead>
                  <tbody>
                    {list.data.items.map((r) => (
                      <tr
                        key={r.id}
                        className="row-click"
                        aria-selected={selectedId === r.id}
                        onClick={(e: MouseEvent<HTMLTableRowElement>) => {
                          if ((e.target as HTMLElement).closest('button')) return;
                          select(r);
                        }}
                      >
                        <td>
                          <button type="button" className="sort-btn" onClick={() => select(r)}>
                            {r.station_name}
                          </button>{' '}
                          <span className="cell-code">{r.station_id}</span>
                        </td>
                        <td>{periodText(r.period_start, r.period_end)}</td>
                        <td title={r.reason}>{reasonSummary(r.reason)}</td>
                        <td>
                          <StatusBadge status={r.status} />
                        </td>
                        <td>{r.requested_at}</td>
                        <td>{textOrDash(r.handled_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination
                page={list.data.page}
                size={list.data.size}
                total={list.data.total}
                onChange={(p) => apply({ status, page: String(p) })}
              />
            </>
          )
        ) : null}
      </div>
      {selectedId && <DetailPanel id={selectedId} onClose={() => apply({ status, page: params.get('page') ?? '' })} />}
    </section>
  );
}

function StatusFilter({ initial, onSearch }: { initial: string; onSearch: (status: string) => void }) {
  const [draft, setDraft] = useState(initial);
  // 주소의 값이 선택지에 없으면 그대로 보여 줍니다(조용히 바꾸지 않음, 서버가 400 으로 거부).
  const options = REQUEST_STATUS_OPTIONS.some((o) => o.value === draft)
    ? REQUEST_STATUS_OPTIONS
    : [...REQUEST_STATUS_OPTIONS, { value: draft, label: `알 수 없는 상태(${draft})` }];

  function submit(e: FormEvent) {
    e.preventDefault();
    onSearch(draft);
  }

  return (
    <form onSubmit={submit} noValidate>
      <div className="filters">
        <div className="field">
          <label htmlFor="my-req-status">상태</label>
          <select id="my-req-status" value={draft} onChange={(e) => setDraft(e.target.value)}>
            {options.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>
      </div>
      <div className="filter-actions">
        <button type="button" className="btn" onClick={() => onSearch('')}>
          초기화
        </button>
        <button type="submit" className="btn btn-primary">
          조회
        </button>
      </div>
    </form>
  );
}

function DetailPanel({ id, onClose }: { id: string; onClose: () => void }) {
  const detail = useAsync(() => requestsApi.myGet(id), [id]);
  const d = detail.data;
  return (
    <div className="card" aria-busy={detail.loading}>
      <div className="page-head">
        <h2>요청 상세</h2>
        <button type="button" className="btn btn-ghost" onClick={onClose}>
          닫기
        </button>
      </div>
      {detail.loading && !d ? (
        <Loading />
      ) : detail.error ? (
        <ErrorState error={detail.error} onRetry={detail.reload} />
      ) : d ? (
        <div className="stack">
          <dl className="ro-list">
            <RoRow label="대여소" value={`${d.station_name} (${d.station_id})`} />
            <RoRow label="권역" value={textOrDash(d.region_name)} />
            <RoRow label="기간" value={periodText(d.period_start, d.period_end)} />
            <RoRow label="요청 당시 순유출" value={`${signedText(d.net_outflow_count)}건`} />
            <RoRow label="요청 사유" value={d.reason} />
            <RoRow label="요청 시각" value={d.requested_at} />
            <RoRow label="상태" value={statusText(d.status)} />
            <RoRow label="처리 사유" value={textOrDash(d.handle_reason)} />
            <RoRow label="재배치 참고 수량" value={countText(d.relocation_qty)} />
            <RoRow label="처리 시각" value={textOrDash(d.handled_at)} />
          </dl>
          <h3>이력</h3>
          <RequestLogsTable logs={d.logs} />
        </div>
      ) : null}
    </div>
  );
}
