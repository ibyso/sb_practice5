// SYNCBOX 결과 연동 대기 화면 (/dashboard, /stations, /my/requests, /admin/results, /admin/requests)
import { useAuth } from '../auth/useAuth';
import { Pending } from '../components/StatusViews';

export function PendingPage({ code }: { code: string }) {
  const { menus } = useAuth();
  const title = menus.find((m) => m.code === code)?.name ?? '';
  return (
    <section className="page">
      {title && <h1>{title}</h1>}
      <Pending />
    </section>
  );
}
