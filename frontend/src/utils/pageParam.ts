// 화면 주소(URL) 쿼리의 페이지 번호 해석 (D-075)
// 표준 10진 표기(ASCII 숫자, 앞자리 0 없음, 1 이상)만 그 값을 쓰고, 그 밖은 fallback.
// '05'를 5로 바꾸는 등 값을 조용히 고치지 않는다.
const PAGE_RE = /^[1-9][0-9]*$/;

/** 주소 쿼리 값이 1 이상 표준 10진 정수면 그 값, 아니면 fallback(안전 정수 범위를 넘는 값도 fallback) */
export function toPositiveInt(v: string | null, fallback: number): number {
  if (v === null || !PAGE_RE.test(v)) return fallback;
  const n = Number(v);
  return Number.isSafeInteger(n) ? n : fallback;
}
