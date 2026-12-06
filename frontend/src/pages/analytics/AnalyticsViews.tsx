// 분석 화면 공통 표시 컴포넌트 (docs/06_results.md 9.1절)
import type { ResultInfo } from '../../api/types';
import { periodText } from '../../utils/resultFormat';

/** '기준 기간 … · 결과 업로드 … · 단위 건' */
export function ResultInfoLine({ result, extra }: { result: ResultInfo; extra?: string }) {
  return (
    <p className="muted file-info">
      기준 기간 {periodText(result.period_start, result.period_end)} · 결과 업로드 {result.uploaded_at} ({result.file_name})
      {extra ? ` · ${extra}` : ''} · 단위 건
    </p>
  );
}

/** 입력란 아래 오류 문구 */
export function FieldErrorText({ text }: { text: string | null | undefined }) {
  if (!text) return null;
  return (
    <p className="field-error" role="alert">
      {text}
    </p>
  );
}

