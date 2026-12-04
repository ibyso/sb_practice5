// 내 정보 (/me). 아이디·역할·상태·가입일·등록 경로는 읽기 전용.
import { Link } from 'react-router-dom';
import { meApi } from '../api/endpoints';
import { useAuth } from '../auth/useAuth';
import { ReadOnlyRow } from '../components/Field';
import { ProfileEditor } from '../components/ProfileEditor';
import { ErrorState, Loading } from '../components/StatusViews';
import { SOURCE_LABEL, STATUS_LABEL, label } from '../utils/labels';
import { useAsync } from '../utils/useAsync';

export function MePage() {
  const { updateUser } = useAuth();
  const { data, error, loading, reload, setData } = useAsync(() => meApi.get(), []);

  return (
    <section className="page">
      <h1>내 정보</h1>
      {loading && !data ? (
        <Loading />
      ) : error ? (
        <ErrorState error={error} onRetry={reload} />
      ) : data ? (
        <div className="grid-2">
          <div className="card">
            <h2>계정</h2>
            <dl className="ro-list">
              <ReadOnlyRow label="로그인 아이디" value={data.login_id} />
              <ReadOnlyRow label="역할" value={data.role_name} />
              <ReadOnlyRow label="상태" value={label(STATUS_LABEL, data.status)} />
              <ReadOnlyRow label="가입일" value={data.created_at} />
              <ReadOnlyRow label="등록 경로" value={label(SOURCE_LABEL, data.signup_source)} />
            </dl>
            <div className="form-actions">
              <Link to="/me/password" className="btn">
                비밀번호 변경
              </Link>
            </div>
          </div>
          <div className="card">
            <h2>기본 정보</h2>
            <ProfileEditor
              value={data}
              canEdit
              onSave={async (body) => {
                const updated = await meApi.update(body);
                setData(updated);
                updateUser(updated);
              }}
            />
          </div>
        </div>
      ) : null}
    </section>
  );
}
