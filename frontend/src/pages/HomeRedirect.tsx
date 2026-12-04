// / : menus 의 첫 메뉴(sort_order 순)로 이동, 메뉴가 없으면 /me
import { Navigate } from 'react-router-dom';
import { useAuth } from '../auth/useAuth';

export function HomeRedirect() {
  const { menus } = useAuth();
  const first = [...menus].sort((a, b) => a.sort_order - b.sort_order)[0];
  return <Navigate to={first ? first.path : '/me'} replace />;
}
