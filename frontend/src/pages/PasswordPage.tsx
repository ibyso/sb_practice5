// 비밀번호 변경 (/me/password). 성공 시 204, 다른 세션은 서버가 폐기합니다.
import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { meApi } from '../api/endpoints';
import { Field } from '../components/Field';
import { checkPasswordLength, splitApiError, type FieldErrors } from '../utils/formErrors';

const FIELDS = ['current_password', 'new_password', 'new_password_confirm'];

export function PasswordPage() {
  const [v, setV] = useState({ current_password: '', new_password: '', new_password_confirm: '' });
  const [errors, setErrors] = useState<FieldErrors>({});
  const [general, setGeneral] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  const reset = () => setV({ current_password: '', new_password: '', new_password_confirm: '' });

  async function submit(e: FormEvent) {
    e.preventDefault();
    setDone(false);
    setGeneral(null);
    const fe: FieldErrors = {};
    if (v.current_password === '') fe.current_password = '현재 비밀번호를 입력하세요.';
    const pwErr = checkPasswordLength(v.new_password);
    if (pwErr) fe.new_password = pwErr;
    if (v.new_password !== v.new_password_confirm) fe.new_password_confirm = '새 비밀번호 확인이 일치하지 않습니다.';
    if (Object.keys(fe).length > 0) {
      setErrors(fe);
      return;
    }
    setErrors({});
    setBusy(true);
    try {
      await meApi.changePassword(v);
      setDone(true);
      reset();
    } catch (err) {
      const r = splitApiError(err, FIELDS);
      setErrors(r.fields);
      setGeneral(r.general);
      reset();
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="page">
      <h1>비밀번호 변경</h1>
      <div className="card card-narrow">
        {done && (
          <p className="notice" role="status">
            비밀번호가 변경되었습니다. 다른 기기의 로그인은 종료됩니다.
          </p>
        )}
        <form onSubmit={submit} noValidate className="form">
          <Field
            label="현재 비밀번호"
            required
            type="password"
            autoComplete="current-password"
            value={v.current_password}
            onChange={(e) => setV((p) => ({ ...p, current_password: e.target.value }))}
            error={errors.current_password}
          />
          <Field
            label="새 비밀번호"
            required
            type="password"
            autoComplete="new-password"
            value={v.new_password}
            onChange={(e) => setV((p) => ({ ...p, new_password: e.target.value }))}
            error={errors.new_password}
            hint="12~128자"
          />
          <Field
            label="새 비밀번호 확인"
            required
            type="password"
            autoComplete="new-password"
            value={v.new_password_confirm}
            onChange={(e) => setV((p) => ({ ...p, new_password_confirm: e.target.value }))}
            error={errors.new_password_confirm}
          />
          {general && (
            <p className="form-error" role="alert">
              {general}
            </p>
          )}
          <div className="form-actions">
            <Link to="/me" className="btn">
              내 정보로
            </Link>
            <button type="submit" className="btn btn-primary" disabled={busy}>
              {busy ? '변경 중…' : '변경'}
            </button>
          </div>
        </form>
      </div>
    </section>
  );
}
