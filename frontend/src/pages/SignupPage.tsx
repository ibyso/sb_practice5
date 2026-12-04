// 회원 가입 (/signup). 성공 → /login 으로 이동 + '가입이 완료되었습니다' 안내
import { Link, useNavigate } from 'react-router-dom';
import { authApi } from '../api/endpoints';
import { Brand } from '../components/Header';
import { MemberForm } from '../components/MemberForm';

export function SignupPage() {
  const navigate = useNavigate();
  return (
    <div className="auth-page auth-page-single">
      <div className="auth-panel">
        <Brand />
        <h1>회원 가입</h1>
        <MemberForm
          submitLabel="가입하기"
          onSubmit={async (body) => {
            await authApi.signup(body);
            navigate('/login', { replace: true, state: { message: '가입이 완료되었습니다. 로그인하세요.' } });
          }}
        />
        <p className="auth-switch">
          이미 계정이 있으신가요? <Link to="/login">로그인</Link>
        </p>
      </div>
    </div>
  );
}
