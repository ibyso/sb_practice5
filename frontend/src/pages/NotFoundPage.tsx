import { Link } from 'react-router-dom';

export function NotFoundPage() {
  return (
    <section className="page">
      <div className="state" role="alert">
        <strong>페이지를 찾을 수 없습니다</strong>
        <Link to="/" className="btn">
          처음으로
        </Link>
      </div>
    </section>
  );
}
