// 신규 회원 등록 (/admin/members/new). 역할은 서버가 USER 로 지정합니다.
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { membersApi } from '../../api/endpoints';
import { MemberForm } from '../../components/MemberForm';
import { listPath, withList } from './memberLinks';

export function MemberNewPage() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const list = params.get('list');

  return (
    <section className="page">
      <div className="page-head">
        <h1>신규 회원 등록</h1>
        <Link to={listPath(list)} className="btn">
          목록으로
        </Link>
      </div>
      <div className="card card-narrow">
        <p className="muted">등록된 회원의 역할은 '사용자'로 지정됩니다.</p>
        <MemberForm
          submitLabel="등록"
          onCancel={() => navigate(listPath(list))}
          onSubmit={async (body) => {
            const created = await membersApi.create(body);
            navigate(withList(`/admin/members/${encodeURIComponent(created.id)}`, list), {
              replace: true,
              state: { message: '회원을 등록했습니다.' },
            });
          }}
        />
      </div>
    </section>
  );
}
