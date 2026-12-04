// 회원 가입·관리자 신규 등록 공통 폼 (01_auth 7절 입력 규칙)
// 실패 시 일반 입력값은 유지하고 비밀번호·확인란만 비웁니다.
import { useState, type FormEvent } from 'react';
import type { SignupRequest } from '../api/types';
import { checkPasswordLength, splitApiError, type FieldErrors } from '../utils/formErrors';
import { Field } from './Field';

const FIELDS = ['login_id', 'display_name', 'email', 'phone', 'password', 'password_confirm'];

export function MemberForm({
  submitLabel,
  onSubmit,
  onCancel,
}: {
  submitLabel: string;
  /** 성공하면 resolve, 실패하면 ApiError 를 throw */
  onSubmit: (body: SignupRequest) => Promise<void>;
  onCancel?: () => void;
}) {
  const [v, setV] = useState({ login_id: '', display_name: '', email: '', phone: '', password: '', password_confirm: '' });
  const [errors, setErrors] = useState<FieldErrors>({});
  const [general, setGeneral] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const set = (k: keyof typeof v) => (e: { target: { value: string } }) => setV((p) => ({ ...p, [k]: e.target.value }));

  function clearPasswords() {
    setV((p) => ({ ...p, password: '', password_confirm: '' }));
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setGeneral(null);
    // 클라이언트 검사: 필수값·비밀번호 길이·확인 일치 (값은 가공하지 않음)
    const fe: FieldErrors = {};
    if (!v.login_id.trim()) fe.login_id = '아이디를 입력하세요.';
    if (!v.display_name.trim()) fe.display_name = '표시 이름을 입력하세요.';
    if (!v.email.trim()) fe.email = '이메일을 입력하세요.';
    const pwErr = checkPasswordLength(v.password);
    if (pwErr) fe.password = pwErr;
    if (v.password !== v.password_confirm) fe.password_confirm = '비밀번호 확인이 일치하지 않습니다.';
    if (Object.keys(fe).length > 0) {
      setErrors(fe);
      clearPasswords();
      return;
    }
    setErrors({});
    setBusy(true);
    try {
      await onSubmit({
        login_id: v.login_id,
        display_name: v.display_name,
        email: v.email,
        phone: v.phone === '' ? null : v.phone,
        password: v.password,
        password_confirm: v.password_confirm,
      });
    } catch (err) {
      const { fields, general: g } = splitApiError(err, FIELDS);
      setErrors(fields);
      setGeneral(g);
      clearPasswords();
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate className="form">
      <Field
        label="아이디"
        required
        autoComplete="username"
        value={v.login_id}
        onChange={set('login_id')}
        error={errors.login_id}
        hint="영문 소문자로 시작, 영문 소문자·숫자·밑줄 4~20자"
        maxLength={20}
      />
      <Field label="표시 이름" required value={v.display_name} onChange={set('display_name')} error={errors.display_name} maxLength={50} />
      <Field label="이메일" required type="email" autoComplete="email" value={v.email} onChange={set('email')} error={errors.email} />
      <Field
        label="휴대전화"
        type="tel"
        autoComplete="tel"
        value={v.phone}
        onChange={set('phone')}
        error={errors.phone}
        hint="선택 입력, 숫자 10~11자리(하이픈 가능)"
      />
      <Field
        label="비밀번호"
        required
        type="password"
        autoComplete="new-password"
        value={v.password}
        onChange={set('password')}
        error={errors.password}
        hint="12~128자"
      />
      <Field
        label="비밀번호 확인"
        required
        type="password"
        autoComplete="new-password"
        value={v.password_confirm}
        onChange={set('password_confirm')}
        error={errors.password_confirm}
      />
      {general && (
        <p className="form-error" role="alert">
          {general}
        </p>
      )}
      <div className="form-actions">
        {onCancel && (
          <button type="button" className="btn" onClick={onCancel} disabled={busy}>
            취소
          </button>
        )}
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {busy ? '처리 중…' : submitLabel}
        </button>
      </div>
    </form>
  );
}
