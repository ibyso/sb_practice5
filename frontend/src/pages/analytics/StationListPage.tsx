// 대여소 목록 (/stations, docs/06_results.md 6.4·9.3절)
// - 조회 조건·정렬·페이지는 쿼리스트링에 둡니다. 행을 누르면 현재 쿼리스트링을 from 으로 보존해 상세로 이동합니다.
import { useState, type FormEvent, type MouseEvent } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { analyticsApi } from '../../api/endpoints';
import type { PeriodOption, StationSummary } from '../../api/types';
import { Pagination } from '../../components/Pagination';
import { Empty, ErrorState, Loading } from '../../components/StatusViews';
import { HOUR_OPTIONS } from '../../utils/labels';
import { rawQueryErrorText } from '../../utils/rawErrors';
import { countText, periodText, signedText } from '../../utils/resultFormat';
import { useAsync } from '../../utils/useAsync';
import { ANALYTICS_LABELS, queryFieldError, stationDetailPath, withUnknown } from '../../utils/analytics';
import { FieldErrorText, ResultInfoLine } from './AnalyticsViews';

const PAGE_SIZE = 20;
const FILTER_KEYS = ['period_start', 'hour', 'region_id', 'station_name', 'station_id', 'candidate_only'] as const;
type FilterKey = (typeof FILTER_KEYS)[number];
const DEFAULT_SORT = 'net_outflow_count,desc';

/** 정렬 가능한 열(서버 허용 필드, docs/06 6.4절)과 처음 누를 때의 방향 */
const SORTABLE: Record<string, 'asc' | 'desc'> = {
  station_id: 'asc',
  station_name: 'asc',
  region_name: 'asc',
  capacity: 'desc',
  checkout_count: 'desc',
  return_count: 'desc',
  net_outflow_count: 'desc',
};

function toPositiveInt(v: string | null, fallback: number): number {
  if (v === null || !/^\d+$/.test(v)) return fallback;
  const n = Number(v);
  return n >= 1 ? n : fallback;
}

export function StationListPage() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const periods = useAsync(() => analyticsApi.periods(), []);

  const applied = {} as Record<FilterKey, string>;
  for (const k of FILTER_KEYS) applied[k] = params.get(k) ?? '';
  const sort = params.get('sort') || DEFAULT_SORT;
  const page = toPositiveInt(params.get('page'), 1);
  const queryKey = [...FILTER_KEYS, 'sort', 'page'].map((k) => `${k}=${params.get(k) ?? ''}`).join('&');

  const list = useAsync(
    () => analyticsApi.stations({ ...applied, sort, page, size: PAGE_SIZE }),
    [queryKey],
  );

  /** 조건을 쿼리스트링에 반영(빈 값은 넣지 않음) */
  function apply(next: Record<string, string>) {
    const p = new URLSearchParams();
    for (const [k, v] of Object.entries(next)) if (v) p.set(k, v);
    setParams(p);
  }
  const currentQuery = (): Record<string, string> => ({ ...applied, sort: params.get('sort') ?? '' });

  function changeSort(field: string) {
    const [curField, curDir] = sort.split(',');
    const dir = curField === field ? (curDir === 'asc' ? 'desc' : 'asc') : SORTABLE[field];
    const next = `${field},${dir}`;
    apply({ ...applied, sort: next === DEFAULT_SORT ? '' : next, page: '1' });
  }

  function openDetail(s: StationSummary) {
    navigate(detailPath(s));
  }
  function detailPath(s: StationSummary): string {
    return stationDetailPath(s.station_id, {
      period_start: list.data?.filter?.period_start ?? (applied.period_start || null),
      hour: list.data?.filter?.hour ?? (applied.hour || null),
      from: params.toString(),
    });
  }

  const queryError = rawQueryErrorText(list.error, ANALYTICS_LABELS);
  const fe = queryFieldError(list.error);
  const threshold = list.data?.threshold ?? 10;

  return (
    <section className="page">
      <div className="page-head">
        <h1>대여소 목록</h1>
      </div>
      <div className="card">
        <FilterForm
          key={queryKey}
          initial={applied}
          periods={periods.data ?? []}
          periodsFailed={!!periods.error}
          serverFieldError={fe}
          threshold={threshold}
          onSearch={(q) => apply({ ...q, sort: params.get('sort') ?? '', page: '1' })}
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
        ) : list.data && list.data.result === null ? (
          <Empty text="반영된 결과가 없습니다" />
        ) : list.data && list.data.result ? (
          <>
            <ResultInfoLine
              result={list.data.result}
              extra={`시간대 ${list.data.filter?.hour ? `${list.data.filter.hour}시` : '전체'} · 조회 ${countText(list.data.total)}곳`}
            />
            {list.data.items.length === 0 ? (
              <Empty />
            ) : (
              <>
                <div className="table-wrap" aria-busy={list.loading}>
                  <table className="table">
                    <thead>
                      <tr>
                        <SortTh field="station_id" label="대여소 ID" sort={sort} onSort={changeSort} />
                        <SortTh field="station_name" label="이름" sort={sort} onSort={changeSort} />
                        <SortTh field="region_name" label="권역" sort={sort} onSort={changeSort} />
                        <SortTh field="capacity" label="거치 용량" sort={sort} onSort={changeSort} />
                        <SortTh field="checkout_count" label="대여" sort={sort} onSort={changeSort} />
                        <SortTh field="return_count" label="반납" sort={sort} onSort={changeSort} />
                        <SortTh field="net_outflow_count" label="순유출" sort={sort} onSort={changeSort} />
                        <th scope="col">점검 후보</th>
                      </tr>
                    </thead>
                    <tbody>
                      {list.data.items.map((s) => (
                        <tr
                          key={s.station_id}
                          className="row-click"
                          onClick={(e: MouseEvent<HTMLTableRowElement>) => {
                            // 링크를 직접 누른 경우에는 링크가 이동을 처리합니다.
                            if ((e.target as HTMLElement).closest('a')) return;
                            openDetail(s);
                          }}
                        >
                          <td className="cell-code">{s.station_id}</td>
                          <td>
                            <Link to={detailPath(s)}>{s.station_name}</Link>
                          </td>
                          <td>{s.region_name}</td>
                          <td className="num">{countText(s.capacity)}</td>
                          <td className="num">{countText(s.checkout_count)}</td>
                          <td className="num">{countText(s.return_count)}</td>
                          <td className="num">{signedText(s.net_outflow_count)}</td>
                          <td>{s.is_candidate ? <span className="badge badge-warn">점검 후보</span> : '-'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <Pagination
                  page={list.data.page}
                  size={list.data.size}
                  total={list.data.total}
                  onChange={(p) => apply({ ...currentQuery(), page: String(p) })}
                />
              </>
            )}
          </>
        ) : null}
      </div>
    </section>
  );
}

function SortTh({
  field,
  label,
  sort,
  onSort,
}: {
  field: string;
  label: string;
  sort: string;
  onSort: (field: string) => void;
}) {
  const [curField, curDir] = sort.split(',');
  const active = curField === field;
  const mark = active ? (curDir === 'asc' ? ' ↑' : ' ↓') : '';
  return (
    <th scope="col" aria-sort={active ? (curDir === 'asc' ? 'ascending' : 'descending') : undefined}>
      <button type="button" className="sort-btn" onClick={() => onSort(field)}>
        {label}
        {mark}
      </button>
    </th>
  );
}

function FilterForm({
  initial,
  periods,
  periodsFailed,
  serverFieldError,
  threshold,
  onSearch,
  onReset,
}: {
  initial: Record<FilterKey, string>;
  periods: PeriodOption[];
  periodsFailed: boolean;
  serverFieldError: { field: string | null; message: string } | null;
  threshold: number;
  onSearch: (q: Record<string, string>) => void;
  onReset: () => void;
}) {
  const [draft, setDraft] = useState<Record<FilterKey, string>>(initial);
  const regions = useAsync(() => analyticsApi.regions(draft.period_start || null), [draft.period_start]);

  const periodOptions = withUnknown(
    periods.map((p) => ({ value: p.period_start, label: periodText(p.period_start, p.period_end) })),
    draft.period_start,
    (v) => `알 수 없는 기간(${v})`,
  );
  const hourOptions = withUnknown(HOUR_OPTIONS, draft.hour, (v) => `알 수 없는 시간대(${v})`);
  const regionOptions = withUnknown(
    (regions.data ?? []).map((r) => ({ value: r.region_id, label: r.region_name })),
    draft.region_id,
    (v) => v,
  );

  function submit(e: FormEvent) {
    e.preventDefault();
    const q: Record<string, string> = {};
    for (const k of FILTER_KEYS) if (draft[k] !== '') q[k] = draft[k];
    onSearch(q);
  }

  const errFor = (k: string) => (serverFieldError?.field === k ? serverFieldError.message : null);
  const set = (k: FilterKey, v: string) => setDraft((p) => ({ ...p, [k]: v }));
  // 주소의 candidate_only 가 true/false 외 값이면 그대로 보내 서버가 거부하게 둡니다(조용히 바꾸지 않음).
  const candidateUnknown = draft.candidate_only !== '' && draft.candidate_only !== 'true' && draft.candidate_only !== 'false';

  return (
    <form onSubmit={submit} noValidate>
      <div className="filters">
        <div className="field">
          <label htmlFor="st-period">기준 기간</label>
          <select id="st-period" value={draft.period_start} onChange={(e) => set('period_start', e.target.value)}>
            <option value="">최근 기간</option>
            {periodOptions.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
          {periodsFailed ? <p className="field-hint">기간 목록을 불러오지 못했습니다.</p> : null}
          <FieldErrorText text={errFor('period_start')} />
        </div>
        <div className="field">
          <label htmlFor="st-hour">시간대</label>
          <select id="st-hour" value={draft.hour} onChange={(e) => set('hour', e.target.value)}>
            {hourOptions.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
          <FieldErrorText text={errFor('hour')} />
        </div>
        <div className="field">
          <label htmlFor="st-region">권역</label>
          <select id="st-region" value={draft.region_id} onChange={(e) => set('region_id', e.target.value)}>
            <option value="">전체</option>
            {regionOptions.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
          {regions.error ? <p className="field-hint">권역 목록을 불러오지 못했습니다.</p> : null}
          <FieldErrorText text={errFor('region_id')} />
        </div>
        <div className="field">
          <label htmlFor="st-name">대여소 이름(부분)</label>
          <input id="st-name" value={draft.station_name} onChange={(e) => set('station_name', e.target.value)} />
          <FieldErrorText text={errFor('station_name')} />
        </div>
        <div className="field">
          <label htmlFor="st-id">대여소 ID(일치)</label>
          <input id="st-id" value={draft.station_id} onChange={(e) => set('station_id', e.target.value)} />
          <FieldErrorText text={errFor('station_id')} />
        </div>
        <div className="field">
          <label htmlFor="st-candidate">
            <input
              id="st-candidate"
              type="checkbox"
              checked={draft.candidate_only === 'true'}
              onChange={(e) => set('candidate_only', e.target.checked ? 'true' : '')}
            />{' '}
            재배치 점검 후보만 보기
          </label>
          <p className="field-hint">기준: 선택 기간 순유출 합계 +{threshold}건 이상</p>
          {candidateUnknown && <p className="field-hint">주소의 값: {draft.candidate_only}</p>}
          <FieldErrorText text={errFor('candidate_only')} />
        </div>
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
