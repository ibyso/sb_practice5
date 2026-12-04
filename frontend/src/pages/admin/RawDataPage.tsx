// 별도 데이터 관리 (/admin/raw): 파일 탭(대여소·대여·반납) + 기간·헤더 필터 + 건수·페이지
// 탭·조회 조건·정렬·페이지는 쿼리스트링에 두어 뒤로 가기·목록 복귀 시 유지합니다(MemberListPage 방식).
// 일시 조건은 쿼리스트링에 API 형식(YYYY-MM-DD HH:mm:ss)으로 두고, 입력란(datetime-local)과 서로 변환합니다.
import { useState, type FormEvent } from 'react';
import { useSearchParams } from 'react-router-dom';
import { rawApi } from '../../api/endpoints';
import { isApiError, type QueryValue } from '../../api/client';
import type { RawEvent, RawFileKind, RawPage, RawStation } from '../../api/types';
import { Pagination } from '../../components/Pagination';
import { Empty, ErrorState, Loading } from '../../components/StatusViews';
import { toApiDateTime, toLocalInput } from '../../utils/datetime';
import { rawQueryErrorText } from '../../utils/rawErrors';
import { useAsync } from '../../utils/useAsync';

type TabKey = 'stations' | 'checkouts' | 'returns';
const TABS: { key: TabKey; label: string; kind: RawFileKind }[] = [
  { key: 'stations', label: '대여소', kind: 'STATIONS' },
  { key: 'checkouts', label: '대여', kind: 'CHECKOUTS' },
  { key: 'returns', label: '반납', kind: 'RETURNS' },
];
const PAGE_SIZE = 20;

/** 필터 입력 정의: key 는 API 쿼리 이름 */
interface FilterDef {
  key: string;
  label: string;
  type?: 'text' | 'int' | 'decimal' | 'datetime';
}

const STATION_FILTERS: FilterDef[] = [
  { key: 'date_from', label: '적재 일시 시작', type: 'datetime' },
  { key: 'date_to', label: '적재 일시 종료(미포함)', type: 'datetime' },
  { key: 'station_id', label: '대여소 ID(일치)' },
  { key: 'station_name', label: '대여소 이름(부분)' },
  { key: 'region_id', label: '지역 ID(일치)' },
  { key: 'region_name', label: '지역 이름(부분)' },
  { key: 'capacity_min', label: '거치대 수 최소', type: 'int' },
  { key: 'capacity_max', label: '거치대 수 최대', type: 'int' },
  { key: 'latitude_min', label: '위도 최소', type: 'decimal' },
  { key: 'latitude_max', label: '위도 최대', type: 'decimal' },
  { key: 'longitude_min', label: '경도 최소', type: 'decimal' },
  { key: 'longitude_max', label: '경도 최대', type: 'decimal' },
];

const EVENT_FILTERS: FilterDef[] = [
  { key: 'date_from', label: '일시 시작', type: 'datetime' },
  { key: 'date_to', label: '일시 종료(미포함)', type: 'datetime' },
  { key: 'event_id', label: '이벤트 ID(일치)' },
  { key: 'station_id', label: '대여소 ID(일치)' },
  { key: 'event_type', label: '이벤트 유형(일치)' },
];

const STATION_SORTS = [
  { value: 'station_id,asc', label: '대여소 ID ↑' },
  { value: 'station_id,desc', label: '대여소 ID ↓' },
  { value: 'station_name,asc', label: '대여소 이름 ↑' },
  { value: 'station_name,desc', label: '대여소 이름 ↓' },
  { value: 'region_name,asc', label: '지역 이름 ↑' },
  { value: 'region_name,desc', label: '지역 이름 ↓' },
  { value: 'capacity,asc', label: '거치대 수 ↑' },
  { value: 'capacity,desc', label: '거치대 수 ↓' },
];

const EVENT_SORTS = [
  { value: 'event_at,asc', label: '이벤트 일시 ↑' },
  { value: 'event_at,desc', label: '이벤트 일시 ↓' },
  { value: 'updated_at,asc', label: '갱신 일시 ↑' },
  { value: 'updated_at,desc', label: '갱신 일시 ↓' },
  { value: 'event_id,asc', label: '이벤트 ID ↑' },
  { value: 'event_id,desc', label: '이벤트 ID ↓' },
  { value: 'station_id,asc', label: '대여소 ID ↑' },
  { value: 'station_id,desc', label: '대여소 ID ↓' },
];

const DATE_FIELDS = [
  { value: 'event_at', label: '이벤트 일시(event_at)' },
  { value: 'updated_at', label: '갱신 일시(updated_at)' },
];

const INT_RE = /^-?\d+$/;
const DECIMAL_RE = /^-?\d+(\.\d+)?$/;

function toPositiveInt(v: string | null, fallback: number): number {
  if (v === null || !/^\d+$/.test(v)) return fallback;
  const n = Number(v);
  return n >= 1 ? n : fallback;
}

/** 탭별 화면 설정 */
function tabConfig(tab: TabKey) {
  const isStation = tab === 'stations';
  const defs = isStation ? STATION_FILTERS : EVENT_FILTERS;
  const sorts = isStation ? STATION_SORTS : EVENT_SORTS;
  // 서버 오류의 field 를 화면 이름으로 보여 주기 위한 표
  const labels: Record<string, string> = Object.fromEntries(defs.map((d) => [d.key, d.label]));
  labels.sort = '정렬';
  labels.page = '페이지';
  labels.size = '페이지 크기';
  if (!isStation) labels.date_field = '기간 기준';
  return { isStation, defs, sorts, labels };
}

export function RawDataPage() {
  const [params, setParams] = useSearchParams();
  const raw = params.get('tab');
  const tab: TabKey = TABS.some((t) => t.key === raw) ? (raw as TabKey) : 'stations';
  const files = useAsync(() => rawApi.files(), []);

  return (
    <section className="page">
      <h1>별도 데이터 관리</h1>
      <div className="tabs" role="tablist" aria-label="원본 파일">
        {TABS.map((t) => {
          const f = files.data?.find((x) => x.file_kind === t.kind);
          return (
            <button
              key={t.key}
              type="button"
              role="tab"
              id={`raw-tab-${t.key}`}
              aria-selected={tab === t.key}
              aria-controls={`raw-panel-${t.key}`}
              className={`tab${tab === t.key ? ' active' : ''}`}
              // 다른 탭으로 옮기면 그 탭의 기본 조건으로 시작합니다(탭마다 필터 항목이 다름).
              onClick={() => {
                if (t.key !== tab) setParams({ tab: t.key });
              }}
            >
              {t.label}
              {f && (
                <span className="tab-sub">
                  {f.file_name} · {f.row_count.toLocaleString('ko-KR')}행
                </span>
              )}
            </button>
          );
        })}
      </div>
      {files.error ? <ErrorState error={files.error} onRetry={files.reload} /> : null}
      <div role="tabpanel" id={`raw-panel-${tab}`} aria-labelledby={`raw-tab-${tab}`} className="tab-panel">
        <RawTable key={tab} tab={tab} params={params} setParams={setParams} />
      </div>
    </section>
  );
}

function RawTable({
  tab,
  params,
  setParams,
}: {
  tab: TabKey;
  params: URLSearchParams;
  setParams: (p: URLSearchParams) => void;
}) {
  const { isStation, defs, sorts, labels } = tabConfig(tab);

  // 쿼리스트링 → 적용된 조건(값은 고치지 않고 그대로 서버로 보냅니다)
  const applied: Record<string, string> = {};
  for (const d of defs) applied[d.key] = params.get(d.key) ?? '';
  const dateField = isStation ? '' : (params.get('date_field') ?? '');
  const sort = params.get('sort') ?? sorts[0].value;
  const page = toPositiveInt(params.get('page'), 1);
  const queryKey = params.toString();

  const result = useAsync<RawPage<RawStation> | RawPage<RawEvent>>(() => {
    const q: Record<string, QueryValue> = { ...applied, sort, page, size: PAGE_SIZE };
    if (!isStation) q.date_field = dateField;
    if (tab === 'stations') return rawApi.stations(q);
    if (tab === 'checkouts') return rawApi.checkouts(q);
    return rawApi.returns(q);
  }, [tab, queryKey]);

  /** 조건을 쿼리스트링에 반영(빈 값은 넣지 않음) */
  function apply(next: Record<string, string>) {
    const p = new URLSearchParams();
    p.set('tab', tab);
    for (const [k, v] of Object.entries(next)) if (v) p.set(k, v);
    setParams(p);
  }

  const current: Record<string, string> = { ...applied, date_field: dateField, sort: params.get('sort') ?? '' };
  const queryError = rawQueryErrorText(result.error, labels);
  const serverField = isApiError(result.error) && result.error.status === 400 ? result.error : null;

  return (
    <div className="stack">
      {/* 쿼리스트링이 바뀌면(뒤로 가기·목록 복귀 포함) 입력란도 그 값으로 다시 맞춥니다. */}
      <FilterForm
        key={queryKey}
        tab={tab}
        defs={defs}
        sorts={sorts}
        initial={applied}
        initialDateField={dateField || 'event_at'}
        initialSort={sort}
        serverFieldError={serverField?.field ? { field: serverField.field, message: serverField.message } : null}
        onSearch={(q) => apply({ ...q, page: '1' })}
        onReset={() => apply({})}
      />

      <div className="card">
        {result.loading && !result.data ? (
          <Loading />
        ) : queryError !== null ? (
          // 입력 오류(일시 형식·범위·정렬 등)는 다시 시도해도 같으므로 조건 확인·초기화를 안내합니다.
          <div className="state state-error" role="alert">
            <strong>조회 조건이 올바르지 않습니다</strong>
            <p className="muted">{queryError}</p>
            <button type="button" className="btn" onClick={() => apply({})}>
              조건 초기화
            </button>
          </div>
        ) : result.error ? (
          <ErrorState error={result.error} onRetry={result.reload} />
        ) : result.data && result.data.file === null ? (
          <Empty text="적재된 원본 데이터가 없습니다" />
        ) : result.data ? (
          <>
            <p className="muted file-info">
              파일 {result.data.file?.file_name} · 적재 {result.data.file?.loaded_at} · 전체{' '}
              {result.data.file?.row_count.toLocaleString('ko-KR')}행 · 조회 {result.data.total.toLocaleString('ko-KR')}건
            </p>
            {result.data.items.length === 0 ? (
              <Empty />
            ) : (
              <>
                <div className="table-wrap" aria-busy={result.loading}>
                  {isStation ? (
                    <StationTable rows={result.data.items as RawStation[]} />
                  ) : (
                    <EventTable rows={result.data.items as RawEvent[]} />
                  )}
                </div>
                <Pagination
                  page={result.data.page}
                  size={result.data.size}
                  total={result.data.total}
                  onChange={(p) => apply({ ...current, page: String(p) })}
                />
              </>
            )}
          </>
        ) : null}
      </div>
    </div>
  );
}

function FilterForm({
  tab,
  defs,
  sorts,
  initial,
  initialDateField,
  initialSort,
  serverFieldError,
  onSearch,
  onReset,
}: {
  tab: TabKey;
  defs: FilterDef[];
  sorts: { value: string; label: string }[];
  initial: Record<string, string>;
  initialDateField: string;
  initialSort: string;
  serverFieldError: { field: string; message: string } | null;
  onSearch: (q: Record<string, string>) => void;
  onReset: () => void;
}) {
  const isStation = tab === 'stations';
  // 입력 중 값(조회 버튼을 눌러야 반영). 일시는 datetime-local 형식으로 바꿔 넣습니다.
  const [draft, setDraft] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      defs.map((d) => {
        const v = initial[d.key] ?? '';
        return [d.key, d.type === 'datetime' && v ? (toLocalInput(v) ?? '') : v];
      }),
    ),
  );
  const [dateField, setDateField] = useState(initialDateField);
  const [sort, setSort] = useState(initialSort);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  // 주소의 값이 선택지에 없으면(직접 입력한 주소 등) 그 값을 그대로 보여 줍니다(조용히 바꾸지 않음).
  const sortOptions = sorts.some((o) => o.value === sort) ? sorts : [...sorts, { value: sort, label: `알 수 없는 정렬(${sort})` }];
  const dateOptions = DATE_FIELDS.some((o) => o.value === dateField)
    ? DATE_FIELDS
    : [...DATE_FIELDS, { value: dateField, label: `알 수 없는 기준(${dateField})` }];

  function submit(e: FormEvent) {
    e.preventDefault();
    const errs: Record<string, string> = {};
    const q: Record<string, string> = {};
    for (const d of defs) {
      const v = draft[d.key];
      if (v === '') continue;
      if (d.type === 'datetime') {
        try {
          q[d.key] = toApiDateTime(v) ?? '';
        } catch {
          errs[d.key] = '일시 형식이 올바르지 않습니다.';
        }
      } else if (d.type === 'int') {
        // 값을 고치지 않고 형식이 맞지 않으면 거부합니다.
        if (!INT_RE.test(v)) errs[d.key] = '정수로 입력하세요.';
        else q[d.key] = v;
      } else if (d.type === 'decimal') {
        if (!DECIMAL_RE.test(v)) errs[d.key] = '숫자로 입력하세요.';
        else q[d.key] = v;
      } else {
        q[d.key] = v;
      }
    }
    setFieldErrors(errs);
    if (Object.keys(errs).length > 0) return;
    if (!isStation && (q.date_from || q.date_to)) q.date_field = dateField;
    if (sort !== sorts[0].value) q.sort = sort;
    onSearch(q);
  }

  return (
    <form className="card filters" onSubmit={submit} noValidate>
      {!isStation && (
        <div className="field">
          <label htmlFor="raw-date-field">기간 기준</label>
          <select id="raw-date-field" value={dateField} onChange={(e) => setDateField(e.target.value)}>
            {dateOptions.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>
      )}
      {defs.map((d) => {
        const id = `raw-${tab}-${d.key}`;
        const err = fieldErrors[d.key] ?? (serverFieldError?.field === d.key ? serverFieldError.message : undefined);
        return (
          <div className="field" key={d.key}>
            <label htmlFor={id}>{d.label}</label>
            <input
              id={id}
              type={d.type === 'datetime' ? 'datetime-local' : 'text'}
              step={d.type === 'datetime' ? 1 : undefined}
              inputMode={d.type === 'int' ? 'numeric' : d.type === 'decimal' ? 'decimal' : undefined}
              value={draft[d.key]}
              aria-invalid={err ? true : undefined}
              aria-describedby={err ? `${id}-err` : undefined}
              onChange={(e) => setDraft((p) => ({ ...p, [d.key]: e.target.value }))}
            />
            {err && (
              <p id={`${id}-err`} className="field-error" role="alert">
                {err}
              </p>
            )}
          </div>
        );
      })}
      <div className="field">
        <label htmlFor={`raw-${tab}-sort`}>정렬</label>
        <select id={`raw-${tab}-sort`} value={sort} onChange={(e) => setSort(e.target.value)}>
          {sortOptions.map((s) => (
            <option key={s.value} value={s.value}>
              {s.label}
            </option>
          ))}
        </select>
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

function fmt(n: number | null): string {
  return n === null || n === undefined ? '-' : String(n);
}

function StationTable({ rows }: { rows: RawStation[] }) {
  return (
    <table className="table">
      <thead>
        <tr>
          <th scope="col">행</th>
          <th scope="col">대여소 ID</th>
          <th scope="col">대여소 이름</th>
          <th scope="col">지역 ID</th>
          <th scope="col">지역 이름</th>
          <th scope="col">거치대 수</th>
          <th scope="col">위도</th>
          <th scope="col">경도</th>
          <th scope="col">적재 일시</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.id}>
            <td>{r.source_row_no}</td>
            <td className="cell-code">{r.station_id}</td>
            <td>{r.station_name}</td>
            <td className="cell-code">{r.region_id}</td>
            <td>{r.region_name}</td>
            <td className="num">{r.capacity}</td>
            <td className="num">{fmt(r.latitude)}</td>
            <td className="num">{fmt(r.longitude)}</td>
            <td>{r.loaded_at}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function EventTable({ rows }: { rows: RawEvent[] }) {
  return (
    <table className="table">
      <thead>
        <tr>
          <th scope="col">행</th>
          <th scope="col">이벤트 ID</th>
          <th scope="col">대여소 ID</th>
          <th scope="col">이벤트 일시</th>
          <th scope="col">유형</th>
          <th scope="col">갱신 일시</th>
          <th scope="col">적재 일시</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.id}>
            <td>{r.source_row_no}</td>
            <td className="cell-code">{r.event_id}</td>
            <td className="cell-code">{r.station_id}</td>
            <td>{r.event_at}</td>
            <td>{r.event_type}</td>
            <td>{r.updated_at}</td>
            <td>{r.loaded_at}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
