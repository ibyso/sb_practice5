// 점검 요청 화면(내 요청·관리자 요청) 공통 상수·표시 도우미 (docs/06_results.md 7·9절)
import type { RequestStatus } from '../api/types';
import { REQUEST_STATUS_LABEL } from './labels';

/** 상태 필터 선택지(value '' 는 전체) */
export const REQUEST_STATUS_OPTIONS: { value: string; label: string }[] = [
  { value: '', label: '전체' },
  { value: 'RECEIVED', label: REQUEST_STATUS_LABEL.RECEIVED },
  { value: 'IN_REVIEW', label: REQUEST_STATUS_LABEL.IN_REVIEW },
  { value: 'ON_HOLD', label: REQUEST_STATUS_LABEL.ON_HOLD },
  { value: 'DONE', label: REQUEST_STATUS_LABEL.DONE },
];

/** 서버 field 이름 → 화면 표시 이름 */
export const REQUEST_LABELS: Record<string, string> = {
  status: '상태',
  station_id: '대여소 ID',
  station_name: '대여소 이름',
  region_id: '권역',
  requester: '요청자',
  requested_from: '요청 시작 일시',
  requested_to: '요청 종료 일시',
  sort: '정렬',
  page: '페이지',
  size: '페이지 크기',
};

/** 이력 작업 표시 */
export const ACTION_LABEL: Record<string, string> = { CREATE: '등록', STATUS: '상태 변경' };

/** 상태 표시(모르는 값은 원문) */
export function statusText(s: RequestStatus | string | null | undefined): string {
  if (!s) return '-';
  return REQUEST_STATUS_LABEL[s] ?? s;
}

/** null·빈 문자열은 '-' */
export function textOrDash(v: string | null | undefined): string {
  return v === null || v === undefined || v === '' ? '-' : v;
}

/** 사용자 표시: '이름 (login_id)'. 둘 다 없으면 '-' (사용자를 찾지 못한 경우 서버가 null 을 줌) */
export function userText(displayName: string | null | undefined, loginId?: string | null): string {
  if (displayName && loginId) return `${displayName} (${loginId})`;
  return displayName || loginId || '-';
}

/** 요청 사유 요약(목록용). 전문은 상세에서 보여 줍니다. */
export function reasonSummary(reason: string, max = 40): string {
  const oneLine = reason.replace(/\s+/g, ' ');
  return oneLine.length > max ? `${oneLine.slice(0, max)}…` : oneLine;
}

/** 1 이상의 정수가 아니면 fallback */
export function toPositiveInt(v: string | null, fallback: number): number {
  if (v === null || !/^\d+$/.test(v)) return fallback;
  const n = Number(v);
  return n >= 1 ? n : fallback;
}
