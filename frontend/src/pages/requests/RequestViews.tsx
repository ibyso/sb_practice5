// 점검 요청 화면(내 요청·관리자 요청) 공통 표시 (docs/06_results.md 7·9절)
import type { AdminRequestLog, RequestLog, RequestStatus } from '../../api/types';
import { Empty } from '../../components/StatusViews';
import { countText } from '../../utils/resultFormat';
import { ACTION_LABEL, statusText, textOrDash, userText } from '../../utils/requests';

/** 상태 배지 */
export function StatusBadge({ status }: { status: RequestStatus | string }) {
  const cls = status === 'DONE' ? 'badge badge-off' : status === 'ON_HOLD' ? 'badge badge-warn' : 'badge badge-on';
  return <span className={cls}>{statusText(status)}</span>;
}

/** 처리 이력 표(오래된 순). admin 이면 처리자 login_id 도 함께 표시 */
export function RequestLogsTable({ logs, admin = false }: { logs: (RequestLog | AdminRequestLog)[]; admin?: boolean }) {
  if (logs.length === 0) return <Empty text="이력이 없습니다" />;
  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr>
            <th scope="col">시각</th>
            <th scope="col">작업</th>
            <th scope="col">상태</th>
            <th scope="col">사유</th>
            <th scope="col">재배치 참고 수량</th>
            <th scope="col">처리자</th>
          </tr>
        </thead>
        <tbody>
          {logs.map((l, i) => (
            <tr key={`${l.created_at}-${i}`}>
              <td>{l.created_at}</td>
              <td>{ACTION_LABEL[l.action] ?? l.action}</td>
              <td>
                {l.from_status ? `${statusText(l.from_status)} → ` : ''}
                {statusText(l.to_status)}
              </td>
              <td className="cell-wrap">{textOrDash(l.reason)}</td>
              <td className="num">{l.relocation_qty === null ? '-' : countText(l.relocation_qty)}</td>
              <td>
                {admin && 'actor_login_id' in l
                  ? userText(l.actor_display_name, l.actor_login_id)
                  : textOrDash(l.actor_display_name)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** 읽기 전용 항목 한 줄 */
export function RoRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="ro-row">
      <dt>{label}</dt>
      <dd className="cell-wrap">{value}</dd>
    </div>
  );
}

