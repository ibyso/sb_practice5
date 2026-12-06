// 대시보드 (/dashboard, docs/06_results.md 6.1~6.3·9.3절)
// - 조회 조건(period_start·hour·region_id·station_id)과 비교 시간대는 쿼리스트링에 둡니다.
// - KPI·차트는 같은 dashboard 응답으로 함께 로딩/빈/오류를 표시하고, 실패를 0·빈 목록으로 표시하지 않습니다.
import { useState, type FormEvent } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { analyticsApi } from '../../api/endpoints';
import type { DashboardResponse, PeriodOption } from '../../api/types';
import { Empty, ErrorState, Loading } from '../../components/StatusViews';
import { HOUR_OPTIONS } from '../../utils/labels';
import { countText, hourText, periodText, signedText } from '../../utils/resultFormat';
import { useAsync, type AsyncState } from '../../utils/useAsync';
import {
  ANALYTICS_LABELS,
  COLOR_CHECKOUT,
  COLOR_NET_NEG,
  COLOR_NET_POS,
  COLOR_RETURN,
  hourStartLabel,
  hourStartsOf,
  queryFieldError,
  stationDetailPath,
  withUnknown,
} from '../../utils/analytics';
import { FieldErrorText, ResultInfoLine } from './AnalyticsViews';

const TOP = 10;
const FILTER_KEYS = ['period_start', 'hour', 'region_id', 'station_id'] as const;

export function DashboardPage() {
  const periods = useAsync(() => analyticsApi.periods(), []);
  return (
    <section className="page">
      <div className="page-head">
        <h1>대시보드</h1>
      </div>
      {periods.loading && !periods.data ? (
        <Loading />
      ) : periods.error ? (
        <ErrorState error={periods.error} onRetry={periods.reload} />
      ) : periods.data && periods.data.length === 0 ? (
        <Empty text="반영된 결과가 없습니다" />
      ) : periods.data ? (
        <DashboardBody periods={periods.data} />
      ) : null}
    </section>
  );
}

function DashboardBody({ periods }: { periods: PeriodOption[] }) {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  // period_start 쿼리가 없으면 첫 항목(가장 최근 기간)
  const periodStart = params.get('period_start') || periods[0].period_start;
  const hour = params.get('hour') ?? '';
  const regionId = params.get('region_id') ?? '';
  const stationId = params.get('station_id') ?? '';

  const dash = useAsync(
    () =>
      analyticsApi.dashboard({ period_start: periodStart, hour, region_id: regionId, station_id: stationId, top: TOP }),
    [periodStart, hour, regionId, stationId],
  );
  const regions = useAsync(() => analyticsApi.regions(periodStart), [periodStart]);

  /** 조건 하나를 바꿔 쿼리스트링 갱신. 기간이 바뀌면 비교 시간대 선택은 새 기간 기본값으로 돌립니다. */
  function update(key: (typeof FILTER_KEYS)[number], value: string) {
    setParams((prev) => {
      const p = new URLSearchParams(prev);
      if (value) p.set(key, value);
      else p.delete(key);
      if (key === 'period_start') {
        p.delete('base_hour_start');
        p.delete('compare_hour_start');
      }
      return p;
    });
  }

  const fe = queryFieldError(dash.error);
  const errFor = (k: string) => (fe && fe.field === k ? fe.message : null);
  // 필터 옆에 표시할 수 없는 400(알 수 없는 필드)은 영역 안에 문구로 표시합니다.
  const generalQueryError =
    fe && !(FILTER_KEYS as readonly string[]).includes(fe.field ?? '')
      ? `${fe.field ? `[${ANALYTICS_LABELS[fe.field] ?? fe.field}] ` : ''}${fe.message}`
      : null;

  const periodOptions = withUnknown(
    periods.map((p) => ({ value: p.period_start, label: periodText(p.period_start, p.period_end) })),
    periodStart,
    (v) => `알 수 없는 기간(${v})`,
  );
  const hourOptions = withUnknown(HOUR_OPTIONS, hour, (v) => `알 수 없는 시간대(${v})`);
  const regionOptions = withUnknown(
    (regions.data ?? []).map((r) => ({ value: r.region_id, label: r.region_name })),
    regionId,
    (v) => v,
  );

  /** 대여소 상세로 이동(조건 유지). '목록으로'는 같은 조건의 대여소 목록으로 복귀합니다. */
  function openStation(id: string) {
    const from = new URLSearchParams();
    from.set('period_start', periodStart);
    if (hour) from.set('hour', hour);
    if (regionId) from.set('region_id', regionId);
    navigate(stationDetailPath(id, { period_start: periodStart, hour: hour || null, from: from.toString() }));
  }

  return (
    <>
      <div className="card">
        <div className="filters">
          <div className="field">
            <label htmlFor="dash-period">기준 기간</label>
            <select id="dash-period" value={periodStart} onChange={(e) => update('period_start', e.target.value)}>
              {periodOptions.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
            <FieldErrorText text={errFor('period_start')} />
          </div>
          <div className="field">
            <label htmlFor="dash-hour">시간대</label>
            <select id="dash-hour" value={hour} onChange={(e) => update('hour', e.target.value)}>
              {hourOptions.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
            <FieldErrorText text={errFor('hour')} />
          </div>
          <div className="field">
            <label htmlFor="dash-region">권역</label>
            <select id="dash-region" value={regionId} onChange={(e) => update('region_id', e.target.value)}>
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
          <StationIdFilter key={stationId} initial={stationId} error={errFor('station_id')} onApply={(v) => update('station_id', v)} />
        </div>
      </div>

      <DashboardArea
        state={dash}
        generalQueryError={generalQueryError}
        hasFieldError={!!fe && !generalQueryError}
        onOpenStation={openStation}
      />

      <CompareCard periods={periods} periodStart={periodStart} regionId={regionId} stationId={stationId} />
    </>
  );
}

/** 대여소 ID 입력(입력 중에는 조회하지 않고 '적용'·Enter 로 반영) */
function StationIdFilter({
  initial,
  error,
  onApply,
}: {
  initial: string;
  error: string | null;
  onApply: (v: string) => void;
}) {
  const [draft, setDraft] = useState(initial);
  function submit(e: FormEvent) {
    e.preventDefault();
    onApply(draft);
  }
  return (
    <form className="field" onSubmit={submit} noValidate>
      <label htmlFor="dash-station">대여소 ID</label>
      <div className="inline-form">
        <input id="dash-station" value={draft} onChange={(e) => setDraft(e.target.value)} />
        <button type="submit" className="btn btn-sm">
          적용
        </button>
      </div>
      <FieldErrorText text={error} />
    </form>
  );
}

function DashboardArea({
  state,
  generalQueryError,
  hasFieldError,
  onOpenStation,
}: {
  state: AsyncState<DashboardResponse>;
  generalQueryError: string | null;
  hasFieldError: boolean;
  onOpenStation: (id: string) => void;
}) {
  if (state.loading && !state.data) return <div className="card"><Loading /></div>;
  if (generalQueryError || hasFieldError) {
    return (
      <div className="card">
        <div className="state state-error" role="alert">
          <strong>조회 조건이 올바르지 않습니다</strong>
          <p className="muted">{generalQueryError ?? '표시된 조건을 확인하세요.'}</p>
        </div>
      </div>
    );
  }
  if (state.error) return <div className="card"><ErrorState error={state.error} onRetry={state.reload} /></div>;
  const d = state.data;
  if (!d) return null;
  if (d.result === null) return <div className="card"><Empty text="반영된 결과가 없습니다" /></div>;
  if (!d.has_rows || !d.kpi) {
    return (
      <div className="card">
        <ResultInfoLine result={d.result} />
        <Empty />
      </div>
    );
  }

  const kpi = d.kpi;
  const hourly = d.hourly.map((h) => ({ ...h, label: hourText(h.hour_start) }));
  const ranking = d.ranking.map((r) => ({ ...r, label: `${r.station_name} (${r.station_id})` }));

  return (
    <div aria-busy={state.loading}>
      <div className="card">
        <ResultInfoLine result={d.result} />
        <div className="kpi-grid">
          <div className="kpi-card">
            <span className="kpi-label">출근 시간 순유출</span>
            <strong className="kpi-value">{signedText(kpi.net_outflow_count)}건</strong>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">출근 시간 대여 건수</span>
            <strong className="kpi-value">{countText(kpi.checkout_count)}건</strong>
          </div>
        </div>
        <p className="muted">
          반납 {countText(kpi.return_count)}건 · 대여소 {countText(kpi.station_count)}곳 · 점검 후보{' '}
          {countText(kpi.candidate_count)}곳
        </p>
      </div>

      <div className="grid-2">
        <div className="card">
          <h2>시간대별 대여·반납</h2>
          <div className="chart-box">
            <ResponsiveContainer width="100%" height={300}>
              <BarChart data={hourly} margin={{ top: 8, right: 16, bottom: 8, left: 8 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="label" />
                <YAxis allowDecimals={false} />
                <Tooltip formatter={(v) => `${countText(Number(v))}건`} />
                <Legend />
                <Bar dataKey="checkout_count" name="대여" fill={COLOR_CHECKOUT} />
                <Bar dataKey="return_count" name="반납" fill={COLOR_RETURN} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="card">
          <h2>대여소별 순유출 순위 (상위 {TOP})</h2>
          <div className="chart-box">
            <ResponsiveContainer width="100%" height={Math.max(160, ranking.length * 32 + 40)}>
              <BarChart data={ranking} layout="vertical" margin={{ top: 8, right: 24, bottom: 8, left: 8 }}>
                <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                <XAxis type="number" allowDecimals={false} />
                <YAxis type="category" dataKey="label" width={180} interval={0} tick={{ fontSize: 12 }} />
                <Tooltip formatter={(v) => `${signedText(Number(v))}건`} />
                <Bar
                  dataKey="net_outflow_count"
                  name="순유출"
                  cursor="pointer"
                  onClick={(_, index) => {
                    const item = ranking[index];
                    if (item) onOpenStation(item.station_id);
                  }}
                >
                  {ranking.map((r) => (
                    <Cell key={r.station_id} fill={r.net_outflow_count >= 0 ? COLOR_NET_POS : COLOR_NET_NEG} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <p className="chart-legend muted">
            <span className="legend-swatch" style={{ background: COLOR_NET_POS }} /> 순유출 양수(대여 &gt; 반납)
            <span className="legend-swatch" style={{ background: COLOR_NET_NEG }} /> 순유출 음수
            · 막대를 누르면 대여소 상세로 이동합니다.
          </p>
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- 기간 비교 카드 (6.3)
function CompareCard({
  periods,
  periodStart,
  regionId,
  stationId,
}: {
  periods: PeriodOption[];
  periodStart: string;
  regionId: string;
  stationId: string;
}) {
  const [params, setParams] = useSearchParams();
  // 선택지: 모든 활성 기간의 시간대(다른 기간끼리 비교 허용, Q-15)
  const allHours = periods.flatMap(hourStartsOf);
  const current = periods.find((p) => p.period_start === periodStart);
  const currentHours = current ? hourStartsOf(current) : [];
  // 기본값: 선택 기간의 첫째·둘째 시간대(07 vs 08). 기간을 알 수 없으면 서버 기본값에 맡깁니다.
  const base = params.get('base_hour_start') || currentHours[0] || '';
  const cmp = params.get('compare_hour_start') || currentHours[1] || '';

  const state = useAsync(
    () =>
      analyticsApi.compare({
        base_hour_start: base,
        compare_hour_start: cmp,
        region_id: regionId,
        station_id: stationId,
      }),
    [base, cmp, regionId, stationId],
  );

  function update(key: 'base_hour_start' | 'compare_hour_start', value: string) {
    setParams((prev) => {
      const p = new URLSearchParams(prev);
      if (value) p.set(key, value);
      else p.delete(key);
      return p;
    });
  }

  const options = allHours.map((h) => ({ value: h, label: hourStartLabel(h) }));
  const baseOptions = withUnknown(options, base, (v) => `알 수 없는 시각(${v})`);
  const cmpOptions = withUnknown(options, cmp, (v) => `알 수 없는 시각(${v})`);

  const fe = queryFieldError(state.error);
  const errFor = (k: string) => (fe && fe.field === k ? fe.message : null);
  const otherQueryError = fe && fe.field !== 'base_hour_start' && fe.field !== 'compare_hour_start';

  const d = state.data;

  return (
    <div className="card">
      <h2>기간 비교 (순유출)</h2>
      <div className="filters">
        <div className="field">
          <label htmlFor="cmp-base">기준 시간대</label>
          <select id="cmp-base" value={base} onChange={(e) => update('base_hour_start', e.target.value)}>
            {!base && <option value="">기본값</option>}
            {baseOptions.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
          <FieldErrorText text={errFor('base_hour_start')} />
        </div>
        <div className="field">
          <label htmlFor="cmp-compare">비교 시간대</label>
          <select id="cmp-compare" value={cmp} onChange={(e) => update('compare_hour_start', e.target.value)}>
            {!cmp && <option value="">기본값</option>}
            {cmpOptions.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
          <FieldErrorText text={errFor('compare_hour_start')} />
        </div>
      </div>
      {(regionId || stationId) && (
        <p className="muted">
          적용 조건: {regionId ? `권역 ${regionId}` : ''}
          {regionId && stationId ? ' · ' : ''}
          {stationId ? `대여소 ID ${stationId}` : ''}
        </p>
      )}
      {state.loading && !d ? (
        <Loading />
      ) : fe ? (
        otherQueryError ? (
          <div className="state state-error" role="alert">
            <strong>조회 조건이 올바르지 않습니다</strong>
            <p className="muted">
              {fe.field ? `[${ANALYTICS_LABELS[fe.field] ?? fe.field}] ` : ''}
              {fe.message}
            </p>
          </div>
        ) : null
      ) : state.error ? (
        <ErrorState error={state.error} onRetry={state.reload} />
      ) : d && (d.result === null || !d.base || !d.compare) ? (
        <Empty text="반영된 결과가 없습니다" />
      ) : d && d.base && d.compare ? (
        <div className="kpi-grid kpi-grid-3" aria-busy={state.loading}>
          <div className="kpi-card">
            <span className="kpi-label">기준 {hourStartLabel(d.base.hour_start)}</span>
            <strong className="kpi-value">{d.base.value === null ? '데이터 없음' : `${signedText(d.base.value)}${d.unit}`}</strong>
            <span className="muted">결과 업로드 {d.base.uploaded_at}</span>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">비교 {hourStartLabel(d.compare.hour_start)}</span>
            <strong className="kpi-value">
              {d.compare.value === null ? '데이터 없음' : `${signedText(d.compare.value)}${d.unit}`}
            </strong>
            <span className="muted">결과 업로드 {d.compare.uploaded_at}</span>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">차이 (비교 − 기준)</span>
            <strong className="kpi-value">{d.diff === null ? '계산할 수 없음' : `${signedText(d.diff)}${d.unit}`}</strong>
          </div>
        </div>
      ) : null}
    </div>
  );
}
