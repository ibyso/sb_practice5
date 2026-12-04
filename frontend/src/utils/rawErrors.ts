// 별도 데이터 관리 화면의 조회 조건 오류 문구 (docs/04_raw_data.md 3절, docs/00_common.md 3·4·5절)
// 서버 메시지를 버리지 않고, 어느 조건이 왜 잘못됐는지 사용자가 알 수 있게 필드 이름과 할 일을 덧붙입니다.
import { isApiError } from '../api/client';

/** 서버 field 이름 → 화면 표시 이름 (모르는 필드는 원래 이름 그대로) */
export type FieldLabels = Record<string, string>;

function fieldName(labels: FieldLabels, field: string | undefined): string | null {
  if (!field) return null;
  return labels[field] ?? field;
}

/** 400 조회 조건 오류 문구. 400 이 아니면 null */
export function rawQueryErrorText(e: unknown, labels: FieldLabels): string | null {
  if (!isApiError(e) || e.status !== 400) return null;
  const name = fieldName(labels, e.field);
  const prefix = name ? `[${name}] ` : '';
  switch (e.code) {
    case 'INVALID_RANGE':
      // 일시는 시작 <= 값 < 종료 이므로 시작 = 종료도 거부됩니다(00_common 3절).
      if (e.field === 'date_to') return `${prefix}${e.message} 시작 일시는 종료 일시보다 앞서야 합니다.`;
      return `${prefix}${e.message} 최솟값을 최댓값 이하로 입력하세요.`;
    case 'INVALID_DATETIME':
      return `${prefix}${e.message}`;
    case 'VALIDATION_ERROR': {
      if (e.field === 'sort') return `[정렬] ${e.message}`;
      // 필드별 상세 문구가 있으면 함께 보여 줍니다.
      const detail = e.errors?.find((x) => x.field === e.field)?.message;
      return `${prefix}${e.message}${detail && detail !== e.message ? ` (${detail})` : ''}`;
    }
    default:
      return `${prefix}${e.message}`;
  }
}
