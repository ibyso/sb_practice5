// 표시 이름·이메일·휴대전화 수정 (내 정보·회원 상세 공통)
// 저장 후 서버 응답으로 갱신, 취소 시 이전 값 복원
import { useState, type FormEvent } from 'react';
import { splitApiError, type FieldErrors } from '../utils/formErrors';
import { Field, ReadOnlyRow } from './Field';

export interface EditableProfile {
  display_name: string;
  email: string;
  phone: string | null;
}

const FIELDS = ['display_name', 'email', 'phone'];

export function ProfileEditor({
  value,
  canEdit,
  onSave,
  generalErrorText,
}: {
  value: EditableProfile;
  canEdit: boolean;
  /** PATCH 호출. 실패 시 ApiError throw */
  onSave: (body: EditableProfile) => Promise<void>;
  /** 필드에 붙지 않는 오류(403·409 CONFLICT 등) 문구. 없으면 서버 메시지를 그대로 표시 */
  generalErrorText?: (e: unknown) => string;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState({ display_name: '', email: '', phone: '' });
  const [errors, setErrors] = useState<FieldErrors>({});
  const [general, setGeneral] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);

  function startEdit() {
    setDraft({ display_name: value.display_name, email: value.email, phone: value.phone ?? '' });
    setErrors({});
    setGeneral(null);
    setSaved(false);
    setEditing(true);
  }

  function cancel() {
    // 이전 값(value)으로 복원: 편집 중 값은 버립니다.
    setEditing(false);
    setErrors({});
    setGeneral(null);
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    const fe: FieldErrors = {};
    if (!draft.display_name.trim()) fe.display_name = '표시 이름을 입력하세요.';
    if (!draft.email.trim()) fe.email = '이메일을 입력하세요.';
    if (Object.keys(fe).length > 0) {
      setErrors(fe);
      return;
    }
    setBusy(true);
    setErrors({});
    setGeneral(null);
    try {
      await onSave({ display_name: draft.display_name, email: draft.email, phone: draft.phone === '' ? null : draft.phone });
      setEditing(false);
      setSaved(true);
    } catch (err) {
      const r = splitApiError(err, FIELDS);
      setErrors(r.fields);
      setGeneral(r.general !== null && generalErrorText ? generalErrorText(err) : r.general);
    } finally {
      setBusy(false);
    }
  }

  if (!editing) {
    return (
      <div>
        <dl className="ro-list">
          <ReadOnlyRow label="표시 이름" value={value.display_name} />
          <ReadOnlyRow label="이메일" value={value.email} />
          <ReadOnlyRow label="휴대전화" value={value.phone ?? '-'} />
        </dl>
        {saved && (
          <p className="notice" role="status">
            저장되었습니다.
          </p>
        )}
        {canEdit && (
          <div className="form-actions">
            <button type="button" className="btn btn-primary" onClick={startEdit}>
              수정
            </button>
          </div>
        )}
      </div>
    );
  }

  return (
    <form onSubmit={submit} noValidate className="form">
      <Field
        label="표시 이름"
        required
        maxLength={50}
        value={draft.display_name}
        onChange={(e) => setDraft((p) => ({ ...p, display_name: e.target.value }))}
        error={errors.display_name}
      />
      <Field
        label="이메일"
        required
        type="email"
        value={draft.email}
        onChange={(e) => setDraft((p) => ({ ...p, email: e.target.value }))}
        error={errors.email}
      />
      <Field
        label="휴대전화"
        type="tel"
        value={draft.phone}
        onChange={(e) => setDraft((p) => ({ ...p, phone: e.target.value }))}
        error={errors.phone}
        hint="비우면 삭제됩니다. 숫자 10~11자리(하이픈 가능)"
      />
      {general && (
        <p className="form-error" role="alert">
          {general}
        </p>
      )}
      <div className="form-actions">
        <button type="button" className="btn" onClick={cancel} disabled={busy}>
          취소
        </button>
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {busy ? '저장 중…' : '저장'}
        </button>
      </div>
    </form>
  );
}
