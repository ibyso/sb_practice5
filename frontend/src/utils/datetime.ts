// 일시 형식 변환 (docs/00_common.md 3절: API는 YYYY-MM-DD HH:mm:ss 만 허용)

const LOCAL_RE = /^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})(?::(\d{2}))?$/;

/**
 * datetime-local 입력값(YYYY-MM-DDTHH:mm 또는 YYYY-MM-DDTHH:mm:ss)을 API 형식으로 바꿉니다.
 * 빈 값이면 null. 형식이 맞지 않으면 값을 고치지 않고 오류를 throw 합니다.
 */
export function toApiDateTime(local: string): string | null {
  if (local === '') return null;
  const m = LOCAL_RE.exec(local);
  if (!m) throw new Error('일시 형식이 올바르지 않습니다.');
  return `${m[1]} ${m[2]}:${m[3] ?? '00'}`;
}

const API_RE = /^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2})$/;

/**
 * API 형식(YYYY-MM-DD HH:mm:ss)을 datetime-local 입력값(YYYY-MM-DDTHH:mm:ss)으로 바꿉니다.
 * 형식이 맞지 않으면 null(입력란에 넣을 수 없음 — 값은 그대로 서버로 보내 서버가 400 으로 사유를 알려 줍니다).
 */
export function toLocalInput(api: string): string | null {
  const m = API_RE.exec(api);
  return m ? `${m[1]}T${m[2]}` : null;
}
