// 목록 페이지 이동 (00_common 5절 페이지 형식)
export function Pagination({
  page,
  size,
  total,
  onChange,
}: {
  page: number;
  size: number;
  total: number;
  onChange: (page: number) => void;
}) {
  const last = Math.max(1, Math.ceil(total / size));
  return (
    <nav className="pagination" aria-label="페이지 이동">
      <span className="muted">총 {total.toLocaleString('ko-KR')}건</span>
      <div className="pagination-buttons">
        <button type="button" className="btn btn-ghost" disabled={page <= 1} onClick={() => onChange(1)}>
          처음
        </button>
        <button type="button" className="btn btn-ghost" disabled={page <= 1} onClick={() => onChange(page - 1)}>
          이전
        </button>
        <span aria-current="page">
          {page} / {last}
        </span>
        <button type="button" className="btn btn-ghost" disabled={page >= last} onClick={() => onChange(page + 1)}>
          다음
        </button>
        <button type="button" className="btn btn-ghost" disabled={page >= last} onClick={() => onChange(last)}>
          마지막
        </button>
      </div>
    </nav>
  );
}
