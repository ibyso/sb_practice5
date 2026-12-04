// 회원 목록 (/admin/members). 검색 조건은 쿼리스트링에 두어 상세 → 목록 복귀 시 유지합니다.
import { useState, type FormEvent } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { isApiError } from '../../api/client';
import { membersApi } from '../../api/endpoints';
import { useCan } from '../../auth/useAuth';
import { Pagination } from '../../components/Pagination';
import { Empty, ErrorState, Loading } from '../../components/StatusViews';
import { ROLE_OPTIONS, SOURCE_LABEL, STATUS_LABEL, label } from '../../utils/labels';
import { useAsync } from '../../utils/useAsync';
import { withList } from './memberLinks';

const PAGE_SIZE = 20;
const DEFAULT_SORT = 'created_at,desc';
const SORT_OPTIONS = [
  { value: 'created_at,desc', label: '가입일 최신순' },
  { value: 'created_at,asc', label: '가입일 오래된순' },
  { value: 'login_id,asc', label: '아이디순' },
  { value: 'display_name,asc', label: '이름순' },
];

interface Filters {
  q: string;
  role: string;
  status: string;
  sort: string;
}

function toPositiveInt(v: string | null, fallback: number): number {
  if (v === null || !/^\d+$/.test(v)) return fallback;
  const n = Number(v);
  return n >= 1 ? n : fallback;
}

export function MemberListPage() {
  const navigate = useNavigate();
  const canCreate = useCan('ADMIN_MEMBERS', 'create');
  const [params, setParams] = useSearchParams();
  const q = params.get('q') ?? '';
  const role = params.get('role_code') ?? '';
  const status = params.get('status') ?? '';
  const sort = params.get('sort') ?? DEFAULT_SORT;
  const page = toPositiveInt(params.get('page'), 1);

  const { data, error, loading, reload } = useAsync(
    () => membersApi.list({ q, role_code: role, status, sort, page, size: PAGE_SIZE }),
    [q, role, status, sort, page],
  );

  function apply(next: Record<string, string>) {
    const p = new URLSearchParams();
    for (const [k, v] of Object.entries(next)) if (v) p.set(k, v);
    setParams(p);
  }

  const listQuery = params.toString();
  const detailLink = (id: string) => withList(`/admin/members/${encodeURIComponent(id)}`, listQuery || null);

  return (
    <section className="page">
      <div className="page-head">
        <h1>회원 관리</h1>
        {canCreate && (
          <button type="button" className="btn btn-primary" onClick={() => navigate(withList('/admin/members/new', listQuery || null))}>
            신규 등록
          </button>
        )}
      </div>

      {/* 쿼리스트링이 바뀌면(뒤로 가기·목록 복귀 포함) 입력란도 그 값으로 다시 맞춥니다. */}
      <FilterForm
        key={listQuery}
        initial={{ q, role, status, sort }}
        onSearch={(f) => apply({ q: f.q.trim(), role_code: f.role, status: f.status, sort: f.sort, page: '1' })}
        onReset={() => apply({})}
      />

      {loading && !data ? (
        <Loading />
      ) : error ? (
        isApiError(error) && error.status === 400 ? (
          // 잘못된 조건(허용되지 않는 정렬 등): 다시 시도해도 같으므로 조건 초기화를 안내합니다.
          <div className="state state-error" role="alert">
            <strong>검색 조건이 올바르지 않습니다</strong>
            <p className="muted">{error.message}</p>
            <button type="button" className="btn" onClick={() => apply({})}>
              조건 초기화
            </button>
          </div>
        ) : (
          <ErrorState error={error} onRetry={reload} />
        )
      ) : data && data.items.length === 0 ? (
        <Empty />
      ) : data ? (
        <>
          <p className="muted">총 {data.total.toLocaleString('ko-KR')}명</p>
          <div className="table-wrap" aria-busy={loading}>
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">아이디</th>
                  <th scope="col">표시 이름</th>
                  <th scope="col">이메일</th>
                  <th scope="col">역할</th>
                  <th scope="col">상태</th>
                  <th scope="col">등록 경로</th>
                  <th scope="col">가입일</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((m) => (
                  <tr key={m.id}>
                    <td>
                      <Link to={detailLink(m.id)}>{m.login_id}</Link>
                    </td>
                    <td>{m.display_name}</td>
                    <td>{m.email}</td>
                    <td>{m.role_name}</td>
                    <td>
                      <span className={`badge ${m.status === 'ACTIVE' ? 'badge-on' : 'badge-off'}`}>
                        {label(STATUS_LABEL, m.status)}
                      </span>
                    </td>
                    <td>{label(SOURCE_LABEL, m.signup_source)}</td>
                    <td>{m.created_at}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination
            page={data.page}
            size={data.size}
            total={data.total}
            onChange={(p) => apply({ q, role_code: role, status, sort, page: String(p) })}
          />
        </>
      ) : null}
    </section>
  );
}

function FilterForm({ initial, onSearch, onReset }: { initial: Filters; onSearch: (f: Filters) => void; onReset: () => void }) {
  // 입력 중 값(검색 버튼을 눌러야 반영)
  const [draft, setDraft] = useState<Filters>(initial);
  // URL 의 정렬 값이 선택지에 없으면(직접 입력한 주소 등) 그 값을 그대로 보여 줍니다(조용히 바꾸지 않음).
  const sortOptions = SORT_OPTIONS.some((o) => o.value === draft.sort)
    ? SORT_OPTIONS
    : [...SORT_OPTIONS, { value: draft.sort, label: `알 수 없는 정렬(${draft.sort})` }];

  function submit(e: FormEvent) {
    e.preventDefault();
    onSearch(draft);
  }

  return (
    <form className="filters card" onSubmit={submit}>
      <div className="field">
        <label htmlFor="m-q">아이디·이름</label>
        <input id="m-q" value={draft.q} onChange={(e) => setDraft((d) => ({ ...d, q: e.target.value }))} />
      </div>
      <div className="field">
        <label htmlFor="m-role">역할</label>
        <select id="m-role" value={draft.role} onChange={(e) => setDraft((d) => ({ ...d, role: e.target.value }))}>
          <option value="">전체</option>
          {ROLE_OPTIONS.map((r) => (
            <option key={r.code} value={r.code}>
              {r.name}
            </option>
          ))}
        </select>
      </div>
      <div className="field">
        <label htmlFor="m-status">상태</label>
        <select id="m-status" value={draft.status} onChange={(e) => setDraft((d) => ({ ...d, status: e.target.value }))}>
          <option value="">전체</option>
          <option value="ACTIVE">활성</option>
          <option value="INACTIVE">비활성</option>
        </select>
      </div>
      <div className="field">
        <label htmlFor="m-sort">정렬</label>
        <select id="m-sort" value={draft.sort} onChange={(e) => setDraft((d) => ({ ...d, sort: e.target.value }))}>
          {sortOptions.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
      </div>
      <div className="filter-actions">
        <button type="button" className="btn" onClick={onReset}>
          초기화
        </button>
        <button type="submit" className="btn btn-primary">
          검색
        </button>
      </div>
    </form>
  );
}
