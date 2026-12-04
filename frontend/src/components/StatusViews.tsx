// 공통 상태 표시: 로딩 / 빈 결과 / 오류(다시 시도) / 접근 권한 없음
import { isApiError } from '../api/client';

export function Loading({ text = '불러오는 중입니다…' }: { text?: string }) {
  return (
    <div className="state state-loading" role="status" aria-live="polite">
      <span className="spinner" aria-hidden="true" />
      <span>{text}</span>
    </div>
  );
}

export function Empty({ text = '조건에 맞는 데이터가 없습니다' }: { text?: string }) {
  return (
    <div className="state state-empty" role="status">
      {text}
    </div>
  );
}

export function Forbidden() {
  return (
    <div className="state state-forbidden" role="alert">
      <strong>접근 권한이 없습니다</strong>
      <p className="muted">이 화면을 사용할 권한이 없습니다. 필요하면 관리자에게 문의하세요.</p>
    </div>
  );
}

/** 403 권한 오류면 접근 권한 없음 화면, 그 외에는 오류 + 다시 시도 버튼 */
export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  if (isApiError(error) && error.status === 403 && error.code !== 'CSRF_INVALID') {
    return <Forbidden />;
  }
  const detail = isApiError(error) ? error.message : null;
  return (
    <div className="state state-error" role="alert">
      <strong>데이터를 불러오지 못했습니다</strong>
      {detail && <p className="muted">{detail}</p>}
      {onRetry && (
        <button type="button" className="btn" onClick={onRetry}>
          다시 시도
        </button>
      )}
    </div>
  );
}

export function Pending() {
  return (
    <div className="state state-pending" role="status">
      <strong>준비 중 — SYNCBOX 결과 연동 대기</strong>
      <p className="muted">전처리 결과가 연동되면 이 화면이 제공됩니다.</p>
    </div>
  );
}
