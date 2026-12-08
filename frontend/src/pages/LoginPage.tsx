// 로그인 (/login). 실패는 공통 문구로만 안내합니다.
import { useState, type FormEvent } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { isApiError } from '../api/client';
import { bikeImage } from '../assets';
import { useAuth } from '../auth/useAuth';
import { Brand } from '../components/Header';

const LOGIN_FAILED_MESSAGE = '아이디 또는 비밀번호가 올바르지 않습니다.';

export function LoginPage() {
  const { login, sessionNotice } = useAuth();
  const location = useLocation();
  // 가입 완료 안내는 router state, 세션 만료 안내는 Context(sessionNotice)로 전달됩니다.
  const notice = (location.state as { message?: string } | null)?.message ?? sessionNotice;
  const [loginId, setLoginId] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (!loginId.trim() || password === '') {
      setError('아이디와 비밀번호를 입력하세요.');
      return;
    }
    setBusy(true);
    try {
      // 성공하면 GuestOnly 가 기억한 경로 또는 / 로 이동시킵니다.
      await login(loginId, password);
    } catch (err) {
      setPassword('');
      if (isApiError(err) && err.status === 401) setError(LOGIN_FAILED_MESSAGE);
      else if (isApiError(err)) setError(err.message);
      else setError('로그인하지 못했습니다.');
      setBusy(false);
    }
  }

  return (
    <div className="auth-page">
      <div
        className={`auth-visual${bikeImage ? '' : ' auth-visual-placeholder'}`}
        style={bikeImage ? { backgroundImage: `url(${bikeImage})` } : undefined}
        role="img"
        aria-label="공공자전거 사진"
      />
      <div className="auth-panel">
        <Brand />
        <h1>로그인</h1>
        {notice && (
          <p className="notice" role="status">
            {notice}
          </p>
        )}
        <form onSubmit={onSubmit} noValidate className="form">
          <div className="field">
            <label htmlFor="login_id">아이디</label>
            <input
              id="login_id"
              autoComplete="username"
              value={loginId}
              onChange={(e) => setLoginId(e.target.value)}
              autoFocus
            />
          </div>
          <div className="field">
            <label htmlFor="password">비밀번호</label>
            <input
              id="password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          {error && (
            <p className="form-error" role="alert">
              {error}
            </p>
          )}
          <button type="submit" className="btn btn-primary btn-block" disabled={busy}>
            {busy ? '로그인 중…' : '로그인'}
          </button>
        </form>
        <p className="auth-switch">
          계정이 없으신가요? <Link to="/signup">회원 가입</Link>
        </p>
      </div>
    </div>
  );
}
