// 분석 화면(대시보드·대여소 목록·상세) 공통 도우미 (docs/06_results.md 5·6·9절)
import { isApiError } from '../api/client';
import type { PeriodOption } from '../api/types';
import { hourText } from './resultFormat';

/** 차트 계열 색 (docs/06 9.1절) */
export const COLOR_CHECKOUT = '#007A76';
export const COLOR_RETURN = '#E07A1F';
export const COLOR_NET_POS = '#C0392B';
export const COLOR_NET_NEG = '#2E6DA4';

/** 서버 field 이름 → 화면 표시 이름 */
export const ANALYTICS_LABELS: Record<string, string> = {
  period_start: '기준 기간',
  hour: '시간대',
  region_id: '권역',
  station_id: '대여소 ID',
  station_name: '대여소 이름',
  candidate_only: '재배치 점검 후보만 보기',
  sort: '정렬',
  page: '페이지',
  size: '페이지 크기',
  top: '순위 개수',
  base_hour_start: '기준 시간대',
  compare_hour_start: '비교 시간대',
};

/** 400 조회 조건 오류면 {field, message}, 아니면 null */
export function queryFieldError(e: unknown): { field: string | null; message: string } | null {
  if (!isApiError(e) || e.status !== 400) return null;
  const field = e.field ?? e.errors?.find((x) => x.field)?.field ?? null;
  const detail = field ? e.errors?.find((x) => x.field === field)?.message : undefined;
  return { field, message: detail ?? e.message };
}

const TS_RE = /^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2}):(\d{2})$/;

/** 'YYYY-MM-DD HH:mm:ss' + h 시간. 형식이 다르면 null */
export function addHours(ts: string, h: number): string | null {
  const m = TS_RE.exec(ts);
  if (!m) return null;
  // 시간대 변환 없이 벽시계 값만 더하기 위해 UTC 로 계산합니다.
  const d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +m[6]) + h * 3600_000);
  const p = (n: number) => String(n).padStart(2, '0');
  return `${d.getUTCFullYear()}-${p(d.getUTCMonth() + 1)}-${p(d.getUTCDate())} ${p(d.getUTCHours())}:${p(d.getUTCMinutes())}:${p(d.getUTCSeconds())}`;
}

/** 기간의 1시간 단위 시작 시각 목록([period_start, period_end)) */
export function hourStartsOf(p: PeriodOption): string[] {
  const out: string[] = [];
  for (let i = 0; i < 24; i += 1) {
    const t = addHours(p.period_start, i);
    if (!t || t >= p.period_end) break;
    out.push(t);
  }
  return out;
}

/** 시간대 시작 시각 표시: '2026-06-01 07시' */
export function hourStartLabel(ts: string): string {
  return TS_RE.test(ts) ? `${ts.slice(0, 10)} ${hourText(ts)}` : ts;
}

/** 주소의 값이 선택지에 없으면 그 값을 그대로 선택지에 덧붙입니다(조용히 바꾸지 않음). */
export function withUnknown(
  options: { value: string; label: string }[],
  value: string,
  label: (v: string) => string,
): { value: string; label: string }[] {
  if (!value || options.some((o) => o.value === value)) return options;
  return [...options, { value, label: label(value) }];
}

/** 대여소 상세 주소. from 은 목록 화면의 쿼리스트링(복귀 시 복원) */
export function stationDetailPath(
  stationId: string,
  q: { period_start?: string | null; hour?: string | null; from?: string | null },
): string {
  const p = new URLSearchParams();
  if (q.period_start) p.set('period_start', q.period_start);
  if (q.hour) p.set('hour', q.hour);
  if (q.from) p.set('from', q.from);
  const s = p.toString();
  return `/stations/${encodeURIComponent(stationId)}${s ? `?${s}` : ''}`;
}
