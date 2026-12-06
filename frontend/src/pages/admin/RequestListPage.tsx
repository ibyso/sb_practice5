// 조치 요청 관리 목록 (/admin/requests, docs/06_results.md 7.2·9.3절)
// - 조회 조건·페이지는 쿼리스트링에 둡니다. 일시는 API 형식(YYYY-MM-DD HH:mm:ss)으로 두고 입력란과 서로 변환합니다.
// - 행을 누르면 현재 쿼리스트링을 from 으로 보존해 상세로 이동합니다('목록으로'에서 복원).
import { useState, type FormEvent, type MouseEvent } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { adminRequestsApi } from '../../api/endpoints';
import type { AdminRequestSummary } from '../../api/types';
import { Pagination } from '../../components/Pagination';
import { Empty, ErrorState, Loading } from '../../components/StatusViews';
import { queryFieldError } from '../../utils/analytics';
import { toApiDateTime, toLocalInput } from '../../utils/datetime';
import { rawQueryErrorText } from '../../utils/rawErrors';
import { periodText } from '../../utils/resultFormat';
import { useAsync } from '../../utils/useAsync';
import { REQUEST_LABELS, REQUEST_STATUS_OPTIONS, textOrDash, toPositiveInt, userText } from '../../utils/requests';
import { StatusBadge } from '../requests/RequestViews';

const PAGE_SIZE = 20;
const FILTER_KEYS = ['status', 'station_id', 'station_name', 'requester', 'requested_from', 'requested_to'] as const;
type FilterKey = (typeof FILTER_KEYS)[number];
const DATETIME_KEYS: FilterKey[] = ['requested_from', 'requested_to'];

/** 요청 상세 주소. from 은 목록 쿼리스트링(복귀 시 복원) */
function adminRequestDetailPath(id: string, from: string): string {
  return `/admin/requests/${encodeURIComponent(id)}${from ? `?${new URLSearchParams({ from }).toString()}` : ''}`;
}

export function RequestListPage() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();

  const applied = {} as Record<FilterKey, string>;
  for (const k of FILTER_KEYS) applied[k] = params.get(k) ?? '';
  const page = toPositiveInt(params.get('page'), 1);
  const queryKey = [...FILTER_KEYS, 'page'].map((k) => `${k}=${params.get(k) ?? ''}`).join('&');

  const list = useAsync(() => adminRequestsApi.list({ ...applied, page, size: PAGE_SIZE }), [queryKey]);

  /** 조건을 쿼리스트링에 반영(빈 값은 넣지 않음) */
  function apply(next: Record<string, string>) {
    const p = new URLSearchParams();
    for (const [k, v] of Object.entries(next)) if (v) p.set(k, v);
    setParams(p);
  }

  const detailPath = (r: AdminRequestSummary) => adminRequestDetailPath(r.id, params.toString());
  const queryError = rawQueryErrorText(list.error, REQUEST_LABELS);
  const fe = queryFieldError(list.error);

  return (
    <section className="page">
      <div className="page-head">
        <h1>조치 요청 관리</h1>
      </div>
      <div className="card">
        <FilterForm
          key={queryKey}
          initial={applied}
          serverFieldError={fe}
          onSearch={(q) => apply({ ...q, page: '1' })}
          onReset={() => apply({})}
        />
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
            <Empty />
          ) : (
            <>
              <div className="table-wrap" aria-busy={list.loading}>
                <table className="table">
                  <thead>
                    <tr>
                      <th scope="col">요청 ID</th>
                      <th scope="col">대여소</th>
                      <th scope="col">기간</th>
                      <th scope="col">요청자</th>
                      <th scope="col">상태</th>
                      <th scope="col">요청 시각</th>
                      <th scope="col">처리자</th>
                      <th scope="col">처리 시각</th>
                    </tr>
                  </thead>
                  <tbody>
                    {list.data.items.map((r) => (
                      <tr
                        key={r.id}
                        className="row-click"
                        onClick={(e: MouseEvent<HTMLTableRowElement>) => {
                          // 링크를 직접 누른 경우에는 링크가 이동을 처리합니다.
                          if ((e.target as HTMLElement).closest('a')) return;
                          navigate(detailPath(r));
                        }}
                      >
                        <td className="cell-code">
                          <Link to={detailPath(r)}>{r.id}</Link>
                        </td>
                        <td>
                          {r.station_name} <span className="cell-code">{r.station_id}</span>
                        </td>
                        <td>{periodText(r.period_start, r.period_end)}</td>
                        <td>{userText(r.requester_display_name, r.requester_login_id)}</td>
                        <td>
                          <StatusBadge status={r.status} />
                        </td>
                        <td>{r.requested_at}</td>
                        <td>{textOrDash(r.handled_by_login_id)}</td>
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
                onChange={(p) => apply({ ...applied, page: String(p) })}
              />
            </>
          )
        ) : null}
      </div>
    </section>
  );
}

function FilterForm({
  initial,
  serverFieldError,
  onSearch,
  onReset,
}: {
  initial: Record<FilterKey, string>;
  serverFieldError: { field: string | null; message: string } | null;
  onSearch: (q: Record<string, string>) => void;
  onReset: () => void;
}) {
  // 입력 중 값(조회 버튼을 눌러야 반영). 일시는 datetime-local 형식으로 바꿔 넣고,
  // 바꿀 수 없는 주소 값은 원문을 그대로 두어 서버가 400 으로 사유를 알려 주게 합니다.
  const [draft, setDraft] = useState<Record<FilterKey, string>>(() => {
    const d = { ...initial };
    for (const k of DATETIME_KEYS) if (d[k]) d[k] = toLocalInput(d[k]) ?? d[k];
    return d;
  });
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  const statusOptions = REQUEST_STATUS_OPTIONS.some((o) => o.value === draft.status)
    ? REQUEST_STATUS_OPTIONS
    : [...REQUEST_STATUS_OPTIONS, { value: draft.status, label: `알 수 없는 상태(${draft.status})` }];

  function submit(e: FormEvent) {
    e.preventDefault();
    const errs: Record<string, string> = {};
    const q: Record<string, string> = {};
    for (const k of FILTER_KEYS) {
      const v = draft[k];
      if (v === '') continue;
      if (DATETIME_KEYS.includes(k)) {
        try {
          q[k] = toApiDateTime(v) ?? '';
        } catch {
          // 값을 고치지 않고 거부합니다.
          errs[k] = '일시 형식이 올바르지 않습니다.';
        }
      } else {
        q[k] = v;
      }
    }
    setFieldErrors(errs);
    if (Object.keys(errs).length > 0) return;
    onSearch(q);
  }

  const errFor = (k: string) => fieldErrors[k] ?? (serverFieldError?.field === k ? serverFieldError.message : null);
  const set = (k: FilterKey, v: string) => setDraft((p) => ({ ...p, [k]: v }));

  const textField = (k: FilterKey, label: string, type: 'text' | 'datetime-local' = 'text') => {
    const id = `adm-req-${k}`;
    const err = errFor(k);
    return (
      <div className="field">
        <label htmlFor={id}>{label}</label>
        <input
          id={id}
          type={type}
          step={type === 'datetime-local' ? 1 : undefined}
          value={draft[k]}
          aria-invalid={err ? true : undefined}
          aria-describedby={err ? `${id}-err` : undefined}
          onChange={(e) => set(k, e.target.value)}
        />
        {err && (
          <p id={`${id}-err`} className="field-error" role="alert">
            {err}
          </p>
        )}
      </div>
    );
  };

  const statusErr = errFor('status');
  return (
    <form onSubmit={submit} noValidate>
      <div className="filters">
        <div className="field">
          <label htmlFor="adm-req-status">상태</label>
          <select
            id="adm-req-status"
            value={draft.status}
            aria-invalid={statusErr ? true : undefined}
            onChange={(e) => set('status', e.target.value)}
          >
            {statusOptions.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
          {statusErr && (
            <p className="field-error" role="alert">
              {statusErr}
            </p>
          )}
        </div>
        {textField('station_id', '대여소 ID(일치)')}
        {textField('station_name', '대여소 이름(부분)')}
        {textField('requester', '요청자(아이디·이름 부분)')}
        {textField('requested_from', '요청 시작 일시', 'datetime-local')}
        {textField('requested_to', '요청 종료 일시(미만)', 'datetime-local')}
      </div>
      <div className="filter-actions">
        <button type="button" className="btn" onClick={onReset}>
          초기화
        </button>
        <button type="submit" className="btn btn-primary">
          조회
        </button>
      </div>
    </form>
  );
}
