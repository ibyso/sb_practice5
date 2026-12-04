import { isApiError } from '../api/client';

export type FieldErrors = Record<string, string>;

/**
 * ApiError → 필드별 오류 문구. errors[]를 우선 사용하고, 없으면 field + message 를 사용합니다.
 * 반환값 general 은 특정 필드에 붙지 않은 오류 문구입니다.
 */
export function splitApiError(e: unknown, knownFields: string[]): { fields: FieldErrors; general: string | null } {
  if (!isApiError(e)) return { fields: {}, general: '요청을 처리하지 못했습니다.' };
  const fields: FieldErrors = {};
  if (e.errors && e.errors.length > 0) {
    for (const item of e.errors) {
      if (knownFields.includes(item.field) && !fields[item.field]) fields[item.field] = item.message;
    }
  } else if (e.field && knownFields.includes(e.field)) {
    fields[e.field] = e.message;
  }
  const general = Object.keys(fields).length > 0 ? null : e.message;
  return { fields, general };
}

/** 비밀번호 클라이언트 검사(가공 없음, 12~128자) */
export function checkPasswordLength(pw: string): string | null {
  if (pw.length < 12) return '비밀번호는 12자 이상이어야 합니다.';
  if (pw.length > 128) return '비밀번호는 128자 이하여야 합니다.';
  return null;
}
