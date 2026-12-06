// 전처리 결과·분석 화면 공통 표시 형식 (docs/06 9.1절)

/** 건수 표시(천 단위 구분). null 이면 '-' */
export function countText(n: number | null | undefined): string {
  return n === null || n === undefined ? '-' : n.toLocaleString('ko-KR');
}

/** 순유출 등 부호 표시: +12, −3, 0 (음수 기호는 U+2212) */
export function signedText(n: number | null | undefined): string {
  if (n === null || n === undefined) return '-';
  if (n > 0) return `+${n.toLocaleString('ko-KR')}`;
  if (n < 0) return `−${Math.abs(n).toLocaleString('ko-KR')}`;
  return '0';
}

/**
 * 기준 기간 표시: '2026-06-01 07:00~10:00' (같은 날짜면 종료는 시각만).
 * 형식이 예상과 다르면 원문을 그대로 이어 붙입니다(값을 고치지 않음).
 */
export function periodText(start: string | null | undefined, end: string | null | undefined): string {
  if (!start || !end) return '-';
  const re = /^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}):\d{2}$/;
  const s = re.exec(start);
  const e = re.exec(end);
  if (!s || !e) return `${start} ~ ${end}`;
  return s[1] === e[1] ? `${s[1]} ${s[2]}~${e[2]}` : `${s[1]} ${s[2]}~${e[1]} ${e[2]}`;
}

/** 'YYYY-MM-DD HH:mm:ss' 의 시각 부분 'HH시' (형식이 다르면 원문) */
export function hourText(hourStart: string): string {
  const m = /^\d{4}-\d{2}-\d{2} (\d{2}):\d{2}:\d{2}$/.exec(hourStart);
  return m ? `${m[1]}시` : hourStart;
}

/** 파일 크기 표시 */
export function fileSizeText(bytes: number): string {
  if (bytes < 1024) return `${bytes}B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)}KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)}MB`;
}
