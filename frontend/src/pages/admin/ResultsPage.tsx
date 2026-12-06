// 전처리 결과 관리 (/admin/results, docs/06_results.md 3·4·9.3절)
// - 현재 결과 카드(view), 업로드 폼·미리보기·반영(apply), 오류 행 CSV(download), 결과 행 표(view)
// - 버튼은 메뉴 실행권(functions)에 따라 숨기고, 최종 판정은 서버가 합니다.
// - 미리보기 업로드 ID 와 결과 행 조회 조건은 쿼리스트링에 두어 새로 고침·뒤로 가기에도 유지합니다.
import { useRef, useState, type FormEvent } from 'react';
import { useSearchParams } from 'react-router-dom';
import { isApiError, type QueryValue } from '../../api/client';
import { analyticsApi, OUTPUT_PIN, RESULT_KIND, resultsApi } from '../../api/endpoints';
import type { ActiveResult, ResultRow, UploadError, UploadPreview } from '../../api/types';
import { useCan } from '../../auth/useAuth';
import { Pagination } from '../../components/Pagination';
import { Empty, ErrorState, Loading } from '../../components/StatusViews';
import { saveBlob } from '../../utils/download';
import { HOUR_OPTIONS, UPLOAD_STATUS_LABEL } from '../../utils/labels';
import { permissionErrorText } from '../../utils/permissionErrors';
import { rawQueryErrorText } from '../../utils/rawErrors';
import { countText, fileSizeText, hourText, periodText, signedText } from '../../utils/resultFormat';
import { useAsync, type AsyncState } from '../../utils/useAsync';

const MENU = 'ADMIN_RESULTS';
const PAGE_SIZE = 20;
/** 오류 '더 보기' 한 번에 가져오는 건수(미리보기 응답의 앞 100건과 같은 단위) */
const ERROR_PAGE_SIZE = 100;
/** 업로드당 저장되는 오류 상한 (docs/06 1.2절) */
const ERROR_STORE_LIMIT = 10000;

/** 파일 유형/읽기 오류 (docs/06 2.2절 3~6) */
const FILE_READ_CODES = new Set(['FILE_TYPE_NOT_ALLOWED', 'FILE_TOO_LARGE', 'FILE_EMPTY', 'FILE_UNREADABLE', 'SHEET_NOT_FOUND']);
/** 파일 내용 오류 (docs/06 2.2절 7~9) */
const FILE_CONTENT_CODES = new Set(['HEADER_INVALID', 'NO_DATA_ROWS', 'TOO_MANY_ROWS']);
/** 반영 실패 후 현재 결과를 다시 읽어야 하는 오류 (docs/06 9.3절) */
const APPLY_RECHECK_CODES = new Set(['UPLOAD_STALE', 'UPLOAD_STATE', 'UPLOAD_EXPIRED', 'CONFLICT', 'UPLOAD_INVALID']);

/** 결과 행 조회 조건(쿼리스트링 이름 = API 쿼리 이름) */
const ROW_FILTER_KEYS = ['period_start', 'hour', 'region_id', 'station_id', 'station_name'] as const;
type RowFilterKey = (typeof ROW_FILTER_KEYS)[number];
const ROW_LABELS: Record<string, string> = {
  period_start: '기준 기간',
  hour: '시간대',
  region_id: '권역',
  station_id: '대여소 ID',
  station_name: '대여소 이름',
  region_name: '권역 이름',
  sort: '정렬',
  page: '페이지',
  size: '페이지 크기',
};
const ROW_SORTS: { value: string; label: string }[] = [
  { value: 'station_id,asc', label: '대여소 ID ↑' },
  { value: 'station_id,desc', label: '대여소 ID ↓' },
  { value: 'station_name,asc', label: '대여소 이름 ↑' },
  { value: 'station_name,desc', label: '대여소 이름 ↓' },
  { value: 'region_name,asc', label: '권역 ↑' },
  { value: 'region_name,desc', label: '권역 ↓' },
  { value: 'hour_start,asc', label: '시간대 ↑' },
  { value: 'hour_start,desc', label: '시간대 ↓' },
  { value: 'checkout_count,desc', label: '대여 ↓' },
  { value: 'checkout_count,asc', label: '대여 ↑' },
  { value: 'return_count,desc', label: '반납 ↓' },
  { value: 'return_count,asc', label: '반납 ↑' },
  { value: 'net_outflow_count,desc', label: '순유출 ↓' },
  { value: 'net_outflow_count,asc', label: '순유출 ↑' },
  { value: 'capacity,desc', label: '거치 용량 ↓' },
  { value: 'capacity,asc', label: '거치 용량 ↑' },
];
const DEFAULT_SORT = ROW_SORTS[0].value;

function toPositiveInt(v: string | null, fallback: number): number {
  if (v === null || !/^\d+$/.test(v)) return fallback;
  const n = Number(v);
  return n >= 1 ? n : fallback;
}

export function ResultsPage() {
  const canView = useCan(MENU, 'view');
  const canApply = useCan(MENU, 'apply');
  const canDownload = useCan(MENU, 'download');
  const [params, setParams] = useSearchParams();
  // 반영 성공·실패 뒤 현재 결과와 결과 행 표를 다시 읽기 위한 값
  const [refreshKey, setRefreshKey] = useState(0);
  // 현재 결과(GET /current)는 view 실행권이 있을 때만 조회합니다.
  const current = useAsync<ActiveResult[] | null>(
    () => (canView ? resultsApi.current() : Promise.resolve(null)),
    [refreshKey, canView],
  );

  const uploadId = params.get('upload');

  /** 미리보기 업로드 ID 를 쿼리스트링에 둡니다(다른 조건은 유지). null 이면 미리보기 닫기 */
  function setUploadParam(id: string | null) {
    setParams((prev) => {
      const p = new URLSearchParams(prev);
      if (id) p.set('upload', id);
      else p.delete('upload');
      return p;
    });
  }

  return (
    <section className="page">
      <div className="page-head">
        <h1>전처리 결과 관리</h1>
      </div>

      {canView && <CurrentResults state={current} />}

      {canApply && (
        <UploadSection
          uploadId={uploadId}
          canDownload={canDownload}
          onUploaded={setUploadParam}
          onClose={() => setUploadParam(null)}
          onApplyDone={() => setRefreshKey((k) => k + 1)}
        />
      )}

      {canView && (
        <ResultRows
          params={params}
          setParams={setParams}
          periods={current.data ?? []}
          refreshKey={refreshKey}
        />
      )}
    </section>
  );
}

// ---------------------------------------------------------------- 현재 결과
function CurrentResults({ state }: { state: AsyncState<ActiveResult[] | null> }) {
  return (
    <div className="card">
      <h2>현재 결과</h2>
      {state.loading && !state.data ? (
        <Loading />
      ) : state.error ? (
        <ErrorState error={state.error} onRetry={state.reload} />
      ) : state.data && state.data.length === 0 ? (
        <Empty text="반영된 결과가 없습니다" />
      ) : state.data ? (
        <div className="table-wrap" aria-busy={state.loading}>
          <table className="table">
            <thead>
              <tr>
                <th scope="col">기준 기간</th>
                <th scope="col">파일명</th>
                <th scope="col">업로드 시각</th>
                <th scope="col">반영 시각</th>
                <th scope="col">반영자</th>
                <th scope="col">행 수</th>
              </tr>
            </thead>
            <tbody>
              {state.data.map((a) => (
                <tr key={`${a.period_start}-${a.upload_id}`}>
                  <td>{periodText(a.period_start, a.period_end)}</td>
                  <td>{a.file_name}</td>
                  <td>{a.uploaded_at}</td>
                  <td>{a.applied_at}</td>
                  <td>{a.applied_by_login_id ?? '-'}</td>
                  <td className="num">{countText(a.row_count)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
}

// ---------------------------------------------------------------- 업로드·미리보기·반영
interface UploadFormError {
  /** 화면 상단 요약 문구 */
  title: string;
  message: string;
  /** HEADER_INVALID 등의 상세 목록 */
  list: { field: string; message: string }[];
  /** 필드별 오류(result_kind·output_pin·file) */
  fields: Record<string, string>;
}

function uploadErrorOf(e: unknown): UploadFormError {
  if (!isApiError(e)) return { title: '업로드하지 못했습니다', message: '요청을 처리하지 못했습니다.', list: [], fields: {} };
  if (e.status === 400 && FILE_READ_CODES.has(e.code)) {
    return { title: '파일 유형/읽기 오류: 다시 선택하세요', message: e.message, list: [], fields: {} };
  }
  if (e.status === 400 && FILE_CONTENT_CODES.has(e.code)) {
    return {
      title: '파일 내용 오류',
      message: e.message,
      list: (e.errors ?? []).map((x) => ({ field: x.field, message: x.message })),
      fields: {},
    };
  }
  if (e.status === 400 && e.code === 'VALIDATION_ERROR') {
    const fields: Record<string, string> = {};
    for (const x of e.errors ?? []) if (!fields[x.field]) fields[x.field] = x.message;
    if (e.field && !fields[e.field]) fields[e.field] = e.message;
    return { title: '입력값을 확인하세요', message: e.message, list: [], fields };
  }
  return { title: '업로드하지 못했습니다', message: permissionErrorText(e), list: [], fields: {} };
}

function UploadSection({
  uploadId,
  canDownload,
  onUploaded,
  onClose,
  onApplyDone,
}: {
  uploadId: string | null;
  canDownload: boolean;
  onUploaded: (id: string) => void;
  onClose: () => void;
  onApplyDone: () => void;
}) {
  // 방금 업로드한 응답(POST 의 preview_rows 를 그대로 보여 주기 위해 보관). 새로 고침 시에는 GET 으로 복원합니다.
  const freshRef = useRef<UploadPreview | null>(null);
  const [previewTick, setPreviewTick] = useState(0);
  // 반영 결과 문구. 반영 뒤 미리보기를 다시 읽어도 남도록 이 단계에서 보관합니다.
  const [applyMsg, setApplyMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const preview = useAsync<UploadPreview | null>(() => {
    if (!uploadId) return Promise.resolve(null);
    const fresh = freshRef.current;
    if (fresh && fresh.upload_id === uploadId) return Promise.resolve(fresh);
    return resultsApi.getUpload(uploadId);
  }, [uploadId, previewTick]);

  /** 반영 시도 뒤 서버의 현재 업로드 상태로 다시 읽습니다. */
  function reloadPreview() {
    freshRef.current = null;
    setPreviewTick((t) => t + 1);
  }

  return (
    <>
      <UploadForm
        onUploaded={(p) => {
          freshRef.current = p;
          setApplyMsg(null);
          // 같은 ID 가 다시 올 일은 없지만, 같으면 직접 다시 읽게 합니다.
          if (p.upload_id === uploadId) setPreviewTick((t) => t + 1);
          onUploaded(p.upload_id);
        }}
      />
      {uploadId && (
        <div className="card">
          <div className="page-head">
            <h2>미리보기 (업로드 {uploadId})</h2>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => {
                setApplyMsg(null);
                onClose();
              }}
            >
              닫기
            </button>
          </div>
          {applyMsg && (
            <p className={applyMsg.ok ? 'notice' : 'form-error'} role={applyMsg.ok ? 'status' : 'alert'}>
              {applyMsg.text}
            </p>
          )}
          {preview.loading && (!preview.data || preview.data.upload_id !== uploadId) ? (
            <Loading />
          ) : preview.error ? (
            <ErrorState error={preview.error} onRetry={preview.reload} />
          ) : preview.data ? (
            <PreviewView
              // 다시 읽은 응답마다 새로 그려 오류 '더 보기' 상태 등을 초기화합니다.
              key={`${preview.data.upload_id}-${previewTick}`}
              preview={preview.data}
              canDownload={canDownload}
              onApplyDone={(m) => {
                setApplyMsg(m);
                onApplyDone();
                reloadPreview();
              }}
            />
          ) : null}
        </div>
      )}
    </>
  );
}

function UploadForm({ onUploaded }: { onUploaded: (p: UploadPreview) => void }) {
  const [resultKind, setResultKind] = useState(RESULT_KIND);
  const [outputPin, setOutputPin] = useState(OUTPUT_PIN);
  const [file, setFile] = useState<File | null>(null);
  // 파일 입력란을 비울 때 key 를 바꿔 다시 그립니다.
  const [fileKey, setFileKey] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<UploadFormError | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (!file) {
      setError({ title: '입력값을 확인하세요', message: '파일을 선택하세요.', list: [], fields: { file: '파일을 선택하세요.' } });
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const p = await resultsApi.upload({ result_kind: resultKind, output_pin: outputPin, file });
      onUploaded(p);
      setFile(null);
      setFileKey((k) => k + 1);
    } catch (err) {
      const fe = uploadErrorOf(err);
      setError(fe);
      // 파일 유형/읽기 오류는 다른 파일을 다시 선택하게 입력란을 비웁니다.
      if (isApiError(err) && FILE_READ_CODES.has(err.code)) {
        setFile(null);
        setFileKey((k) => k + 1);
      }
    } finally {
      setBusy(false);
    }
  }

  const fieldErr = (k: string) => error?.fields[k];

  return (
    <form className="card" onSubmit={submit} noValidate>
      <h2>결과 업로드</h2>
      <p className="muted">
        SYNCBOX 결과 xlsx(result 시트)를 올리면 먼저 검증 결과를 보여 줍니다. 기준 기간은 파일 내용에서 정해집니다.
      </p>
      <div className="filters">
        <div className="field">
          <label htmlFor="res-kind">결과 종류</label>
          <select
            id="res-kind"
            value={resultKind}
            onChange={(e) => setResultKind(e.target.value)}
            aria-invalid={fieldErr('result_kind') ? true : undefined}
          >
            <option value={RESULT_KIND}>{RESULT_KIND}</option>
          </select>
          {fieldErr('result_kind') && (
            <p className="field-error" role="alert">
              {fieldErr('result_kind')}
            </p>
          )}
        </div>
        <div className="field">
          <label htmlFor="res-pin">출력 Pin</label>
          <select
            id="res-pin"
            value={outputPin}
            onChange={(e) => setOutputPin(e.target.value)}
            aria-invalid={fieldErr('output_pin') ? true : undefined}
          >
            <option value={OUTPUT_PIN}>{OUTPUT_PIN}</option>
          </select>
          {fieldErr('output_pin') && (
            <p className="field-error" role="alert">
              {fieldErr('output_pin')}
            </p>
          )}
        </div>
        <div className="field">
          <label htmlFor="res-file">파일(.xlsx, 10MB 이하)</label>
          <input
            key={fileKey}
            id="res-file"
            type="file"
            accept=".xlsx"
            disabled={busy}
            aria-invalid={fieldErr('file') ? true : undefined}
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
          {fieldErr('file') && (
            <p className="field-error" role="alert">
              {fieldErr('file')}
            </p>
          )}
        </div>
      </div>
      {error && Object.keys(error.fields).length === 0 && (
        <div className="form-error" role="alert">
          <strong>{error.title}</strong>
          <p>{error.message}</p>
          {error.list.length > 0 && (
            <ul>
              {error.list.map((x, i) => (
                <li key={`${x.field}-${i}`}>
                  {x.field ? `[${x.field}] ` : ''}
                  {x.message}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      <div className="form-actions">
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {busy ? '업로드 중…' : '미리보기'}
        </button>
      </div>
    </form>
  );
}

function PreviewView({
  preview,
  canDownload,
  onApplyDone,
}: {
  preview: UploadPreview;
  canDownload: boolean;
  /** 반영 시도로 서버 상태가 바뀌었을 수 있을 때(성공·409·400 UPLOAD_INVALID) 결과 문구와 함께 호출 */
  onApplyDone: (msg: { ok: boolean; text: string }) => void;
}) {
  const [applying, setApplying] = useState(false);
  // 서버 상태가 바뀌지 않은 실패(권한·네트워크 등) 문구
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [csvBusy, setCsvBusy] = useState(false);
  const [csvError, setCsvError] = useState<string | null>(null);

  async function apply() {
    if (applying || !preview.can_apply) return;
    const lines = [`업로드 ${preview.upload_id} (${preview.file_name})를 반영할까요?`];
    lines.push(`기준 기간 ${periodText(preview.period_start, preview.period_end)} · ${countText(preview.row_count)}행`);
    for (const w of preview.warnings) lines.push(`- ${w.message}`);
    if (!window.confirm(lines.join('\n'))) return;
    setApplying(true);
    setMsg(null);
    try {
      const r = await resultsApi.apply(preview.upload_id);
      const text =
        r.result === 'ALREADY_APPLIED' ? '이미 반영됨 — 파일 정보만 바뀌었습니다' : '반영했습니다';
      onApplyDone({
        ok: true,
        text: `${text} (기준 기간 ${periodText(r.active.period_start, r.active.period_end)} · ${countText(r.active.row_count)}행)`,
      });
    } catch (err) {
      if (isApiError(err) && APPLY_RECHECK_CODES.has(err.code)) {
        let text = err.message;
        if (err.code === 'UPLOAD_INVALID' && (err.row !== undefined || err.field)) {
          const where = [err.row !== undefined && err.row !== null ? `${String(err.row)}행` : null, err.field ?? null]
            .filter(Boolean)
            .join(' · ');
          if (where) text += ` (${where})`;
        }
        // 실패한 반영은 현재 결과를 바꾸지 않습니다(docs/06 2.6절). 현재 결과·업로드 상태를 다시 읽어 보여 줍니다.
        onApplyDone({ ok: false, text: `${text} 현재 반영된 결과는 그대로 유지됩니다.` });
        return;
      }
      setMsg({ ok: false, text: permissionErrorText(err) });
    } finally {
      setApplying(false);
    }
  }

  async function downloadCsv() {
    if (csvBusy) return;
    setCsvBusy(true);
    setCsvError(null);
    try {
      const r = await resultsApi.errorsCsv(preview.upload_id);
      saveBlob(r.blob, r.fileName ?? `station_hourly_errors_${preview.upload_id}.csv`);
    } catch (err) {
      setCsvError(isApiError(err) ? permissionErrorText(err) : '파일을 받지 못했습니다.');
    } finally {
      setCsvBusy(false);
    }
  }

  const fileGone = preview.preview_rows.length === 0 && preview.row_count > 0;

  return (
    <div className="stack">
      {msg && (
        <p className={msg.ok ? 'notice' : 'form-error'} role={msg.ok ? 'status' : 'alert'}>
          {msg.text}
        </p>
      )}
      <dl className="ro-list">
        <Row label="파일" value={`${preview.file_name} (${fileSizeText(preview.file_size)})`} />
        <Row label="상태" value={UPLOAD_STATUS_LABEL[preview.status] ?? preview.status} />
        <Row label="기준 기간" value={preview.period_start ? periodText(preview.period_start, preview.period_end) : '확정하지 못함'} />
        <Row label="전체 행 수" value={`${countText(preview.row_count)}행`} />
        <Row label="오류 수" value={`${countText(preview.error_count)}건`} />
        <Row label="업로드 시각" value={preview.uploaded_at} />
        <Row label="만료 시각" value={`${preview.expires_at} (이후에는 반영할 수 없습니다)`} />
        <Row
          label="같은 기간 현재 결과"
          value={
            preview.active
              ? `${preview.active.file_name} · 업로드 ${preview.active.uploaded_at} · ${countText(preview.active.row_count)}행`
              : '없음'
          }
        />
      </dl>

      {preview.warnings.length > 0 && (
        <div className="notice" role="status">
          <strong>경고</strong>
          <ul>
            {preview.warnings.map((w) => (
              <li key={w.code}>
                {w.message} <span className="muted">({w.code})</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="form-actions">
        <button type="button" className="btn btn-primary" disabled={!preview.can_apply || applying} onClick={apply}>
          {applying ? '반영 중…' : '반영'}
        </button>
        {!preview.can_apply && <span className="muted">반영할 수 없는 업로드입니다(상태·만료 확인).</span>}
      </div>

      <h3>앞쪽 데이터 행 (최대 10행)</h3>
      {preview.preview_rows.length === 0 ? (
        <Empty text={fileGone ? '저장 파일이 정리되어 미리보기 행을 표시할 수 없습니다' : '표시할 행이 없습니다'} />
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th scope="col">행</th>
                <th scope="col">period_start</th>
                <th scope="col">period_end</th>
                <th scope="col">region_id</th>
                <th scope="col">region_name</th>
                <th scope="col">station_id</th>
                <th scope="col">station_name</th>
                <th scope="col">hour_start</th>
                <th scope="col">checkout_count</th>
                <th scope="col">return_count</th>
                <th scope="col">net_outflow_count</th>
                <th scope="col">capacity</th>
              </tr>
            </thead>
            <tbody>
              {preview.preview_rows.map((r) => (
                <tr key={r.row_no}>
                  <td>{r.row_no}</td>
                  <Cell v={r.period_start} />
                  <Cell v={r.period_end} />
                  <Cell v={r.region_id} code />
                  <Cell v={r.region_name} />
                  <Cell v={r.station_id} code />
                  <Cell v={r.station_name} />
                  <Cell v={r.hour_start} />
                  <Cell v={r.checkout_count} num />
                  <Cell v={r.return_count} num />
                  <Cell v={r.net_outflow_count} num />
                  <Cell v={r.capacity} num />
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="page-head">
        <h3>검증 오류 {countText(preview.error_count)}건</h3>
        {canDownload && preview.error_count >= 1 && (
          <button type="button" className="btn btn-sm" disabled={csvBusy} onClick={downloadCsv}>
            {csvBusy ? '받는 중…' : '오류 행 CSV 다운로드'}
          </button>
        )}
      </div>
      {csvError && (
        <p className="form-error" role="alert">
          {csvError}
        </p>
      )}
      {preview.error_count === 0 ? (
        <p className="muted">오류가 없습니다.</p>
      ) : (
        <ErrorList preview={preview} />
      )}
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

/** 미리보기 셀: null(빈 셀)은 '(빈 셀)'로 구분해 표시합니다. */
function Cell({ v, num, code }: { v: string | null; num?: boolean; code?: boolean }) {
  const cls = [num ? 'num' : '', code ? 'cell-code' : ''].filter(Boolean).join(' ') || undefined;
  return <td className={cls}>{v === null ? <span className="muted">(빈 셀)</span> : v}</td>;
}

/** 오류 표: 미리보기의 앞 100건 + '더 보기'(GET /errors 페이지 조회) */
function ErrorList({ preview }: { preview: UploadPreview }) {
  const [items, setItems] = useState<UploadError[]>(preview.errors);
  // 저장된 오류 건수(서버 /errors 의 total). 첫 조회 전에는 응답 값으로 추정합니다.
  const [stored, setStored] = useState(Math.min(preview.error_count, ERROR_STORE_LIMIT));
  const [nextPage, setNextPage] = useState(2);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function more() {
    if (loading) return;
    setLoading(true);
    setError(null);
    try {
      // 앞 100건이 1페이지(size 100)와 같으므로 2페이지부터 이어 받습니다.
      const r = await resultsApi.errors(preview.upload_id, { page: nextPage, size: ERROR_PAGE_SIZE });
      setItems((prev) => [...prev, ...r.items]);
      setStored(r.total);
      setNextPage((p) => p + 1);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }

  const hasMore = items.length < stored;

  return (
    <div className="stack">
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th scope="col">행</th>
              <th scope="col">열</th>
              <th scope="col">코드</th>
              <th scope="col">사유</th>
            </tr>
          </thead>
          <tbody>
            {items.map((e, i) => (
              <tr key={i}>
                <td className="num">{e.row ?? '-'}</td>
                <td className="cell-code">{e.column ?? '-'}</td>
                <td className="cell-code">{e.code}</td>
                <td>{e.message}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="muted">
        표시 {countText(items.length)}건 / 전체 {countText(preview.error_count)}건
        {preview.errors_truncated && ` (저장 상한 ${countText(ERROR_STORE_LIMIT)}건까지만 조회할 수 있습니다)`}
      </p>
      {error ? <ErrorState error={error} onRetry={more} /> : null}
      {hasMore && !error && (
        <div className="form-actions">
          <button type="button" className="btn" disabled={loading} onClick={more}>
            {loading ? '불러오는 중…' : '더 보기'}
          </button>
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- 결과 행 표
function ResultRows({
  params,
  setParams,
  periods,
  refreshKey,
}: {
  params: URLSearchParams;
  setParams: (p: URLSearchParams) => void;
  periods: ActiveResult[];
  refreshKey: number;
}) {
  const applied = {} as Record<RowFilterKey, string>;
  for (const k of ROW_FILTER_KEYS) applied[k] = params.get(k) ?? '';
  const sort = params.get('sort') ?? DEFAULT_SORT;
  const page = toPositiveInt(params.get('page'), 1);
  const rowQueryKey = [...ROW_FILTER_KEYS, 'sort', 'page'].map((k) => `${k}=${params.get(k) ?? ''}`).join('&');

  const rows = useAsync(() => {
    const q: Record<string, QueryValue> = { ...applied, sort, page, size: PAGE_SIZE };
    return resultsApi.rows(q);
  }, [rowQueryKey, refreshKey]);

  /** 결과 행 조건을 쿼리스트링에 반영(미리보기 업로드 ID 는 유지, 빈 값은 넣지 않음) */
  function apply(next: Record<string, string>) {
    const p = new URLSearchParams();
    const upload = params.get('upload');
    if (upload) p.set('upload', upload);
    for (const [k, v] of Object.entries(next)) if (v) p.set(k, v);
    setParams(p);
  }

  const queryError = rawQueryErrorText(rows.error, ROW_LABELS);
  const serverField = isApiError(rows.error) && rows.error.status === 400 ? rows.error : null;
  const currentQuery: Record<string, string> = { ...applied, sort: params.get('sort') ?? '' };

  return (
    <div className="card">
      <h2>결과 행</h2>
      <RowFilterForm
        key={rowQueryKey}
        initial={applied}
        initialSort={sort}
        periods={periods}
        serverFieldError={serverField?.field ? { field: serverField.field, message: serverField.message } : null}
        onSearch={(q) => apply({ ...q, page: '1' })}
        onReset={() => apply({})}
      />
      {rows.loading && !rows.data ? (
        <Loading />
      ) : queryError !== null ? (
        <div className="state state-error" role="alert">
          <strong>조회 조건이 올바르지 않습니다</strong>
          <p className="muted">{queryError}</p>
          <button type="button" className="btn" onClick={() => apply({})}>
            조건 초기화
          </button>
        </div>
      ) : rows.error ? (
        <ErrorState error={rows.error} onRetry={rows.reload} />
      ) : rows.data && rows.data.result === null ? (
        <Empty text="반영된 결과가 없습니다" />
      ) : rows.data ? (
        <>
          <p className="muted file-info">
            기준 기간 {periodText(rows.data.result?.period_start, rows.data.result?.period_end)} · 결과 업로드{' '}
            {rows.data.result?.uploaded_at} ({rows.data.result?.file_name}) · 조회 {countText(rows.data.total)}건 · 단위 건
          </p>
          {rows.data.items.length === 0 ? (
            <Empty />
          ) : (
            <>
              <div className="table-wrap" aria-busy={rows.loading}>
                <RowTable rows={rows.data.items} />
              </div>
              <Pagination
                page={rows.data.page}
                size={rows.data.size}
                total={rows.data.total}
                onChange={(p) => apply({ ...currentQuery, page: String(p) })}
              />
            </>
          )}
        </>
      ) : null}
    </div>
  );
}

function RowFilterForm({
  initial,
  initialSort,
  periods,
  serverFieldError,
  onSearch,
  onReset,
}: {
  initial: Record<RowFilterKey, string>;
  initialSort: string;
  periods: ActiveResult[];
  serverFieldError: { field: string; message: string } | null;
  onSearch: (q: Record<string, string>) => void;
  onReset: () => void;
}) {
  const [draft, setDraft] = useState<Record<RowFilterKey, string>>(initial);
  const [sort, setSort] = useState(initialSort);
  // 권역 선택지는 선택한 기간(없으면 최근 기간) 기준으로 받습니다.
  const regions = useAsync(() => analyticsApi.regions(draft.period_start || null), [draft.period_start]);

  // 주소의 값이 선택지에 없으면(직접 입력한 주소 등) 그 값을 그대로 보여 줍니다(조용히 바꾸지 않음).
  const periodOptions = periods.map((p) => ({ value: p.period_start, label: periodText(p.period_start, p.period_end) }));
  if (draft.period_start && !periodOptions.some((o) => o.value === draft.period_start)) {
    periodOptions.push({ value: draft.period_start, label: `알 수 없는 기간(${draft.period_start})` });
  }
  const hourOptions = HOUR_OPTIONS.some((o) => o.value === draft.hour)
    ? HOUR_OPTIONS
    : [...HOUR_OPTIONS, { value: draft.hour, label: `알 수 없는 시간대(${draft.hour})` }];
  const regionOptions = (regions.data ?? []).map((r) => ({ value: r.region_id, label: r.region_name }));
  if (draft.region_id && !regionOptions.some((o) => o.value === draft.region_id)) {
    regionOptions.push({ value: draft.region_id, label: draft.region_id });
  }
  const sortOptions = ROW_SORTS.some((o) => o.value === sort)
    ? ROW_SORTS
    : [...ROW_SORTS, { value: sort, label: `알 수 없는 정렬(${sort})` }];

  function submit(e: FormEvent) {
    e.preventDefault();
    const q: Record<string, string> = {};
    for (const k of ROW_FILTER_KEYS) if (draft[k] !== '') q[k] = draft[k];
    if (sort !== DEFAULT_SORT) q.sort = sort;
    onSearch(q);
  }

  const errFor = (k: string) => (serverFieldError?.field === k ? serverFieldError.message : undefined);
  const set = (k: RowFilterKey, v: string) => setDraft((p) => ({ ...p, [k]: v }));

  return (
    <form className="filters" onSubmit={submit} noValidate>
      <div className="field">
        <label htmlFor="rows-period">기준 기간</label>
        <select id="rows-period" value={draft.period_start} onChange={(e) => set('period_start', e.target.value)}>
          <option value="">최근 기간</option>
          {periodOptions.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
        {errFor('period_start') && (
          <p className="field-error" role="alert">
            {errFor('period_start')}
          </p>
        )}
      </div>
      <div className="field">
        <label htmlFor="rows-hour">시간대</label>
        <select id="rows-hour" value={draft.hour} onChange={(e) => set('hour', e.target.value)}>
          {hourOptions.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
        {errFor('hour') && (
          <p className="field-error" role="alert">
            {errFor('hour')}
          </p>
        )}
      </div>
      <div className="field">
        <label htmlFor="rows-region">권역</label>
        <select id="rows-region" value={draft.region_id} onChange={(e) => set('region_id', e.target.value)}>
          <option value="">전체</option>
          {regionOptions.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
        {regions.error ? <p className="field-hint">권역 목록을 불러오지 못했습니다.</p> : null}
      </div>
      <div className="field">
        <label htmlFor="rows-station-id">대여소 ID(일치)</label>
        <input id="rows-station-id" value={draft.station_id} onChange={(e) => set('station_id', e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="rows-station-name">대여소 이름(부분)</label>
        <input id="rows-station-name" value={draft.station_name} onChange={(e) => set('station_name', e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="rows-sort">정렬</label>
        <select id="rows-sort" value={sort} onChange={(e) => setSort(e.target.value)}>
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

function RowTable({ rows }: { rows: ResultRow[] }) {
  return (
    <table className="table">
      <thead>
        <tr>
          <th scope="col">권역</th>
          <th scope="col">대여소 ID</th>
          <th scope="col">대여소 이름</th>
          <th scope="col">시간대</th>
          <th scope="col">대여</th>
          <th scope="col">반납</th>
          <th scope="col">순유출</th>
          <th scope="col">거치 용량</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.id}>
            <td>{r.region_name}</td>
            <td className="cell-code">{r.station_id}</td>
            <td>{r.station_name}</td>
            <td>{hourText(r.hour_start)}</td>
            <td className="num">{countText(r.checkout_count)}</td>
            <td className="num">{countText(r.return_count)}</td>
            <td className="num">{signedText(r.net_outflow_count)}</td>
            <td className="num">{countText(r.capacity)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
