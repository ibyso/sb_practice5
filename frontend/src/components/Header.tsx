// 공통 헤더: 로고 + 서비스 이름 / 메뉴(MeResponse.menus, area별·sort_order 순) / 사용자 이름·내 정보·로그아웃
import { useState } from 'react';
import { Link, NavLink } from 'react-router-dom';
import { logoImage } from '../assets';
import { useAuth } from '../auth/useAuth';
import { AREA_LABEL } from '../utils/labels';
import type { MenuItem } from '../api/types';

export const SERVICE_NAME = '공공자전거 재배치 점검';

export function Brand() {
  return (
    <Link to="/" className="brand">
      <img src={logoImage} alt="EDU" className="brand-logo" />
      <span className="brand-name">{SERVICE_NAME}</span>
    </Link>
  );
}

function groupMenus(menus: MenuItem[]): { area: string; items: MenuItem[] }[] {
  const order: string[] = [];
  const map = new Map<string, MenuItem[]>();
  const sorted = [...menus].sort((a, b) => a.sort_order - b.sort_order);
  for (const m of sorted) {
    if (!map.has(m.area)) {
      map.set(m.area, []);
      order.push(m.area);
    }
    map.get(m.area)!.push(m);
  }
  return order.map((area) => ({ area, items: map.get(area)! }));
}

export function Header() {
  const { user, menus, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const groups = groupMenus(menus);

  return (
    <header className="app-header">
      <div className="header-bar">
        <Brand />
        <button
          type="button"
          className="btn btn-ghost menu-toggle"
          aria-expanded={open}
          aria-controls="main-nav"
          onClick={() => setOpen((o) => !o)}
        >
          메뉴
        </button>
        <div className="header-user">
          <span className="user-name" title={user?.login_id}>
            {user?.display_name}
          </span>
          <Link to="/me" className="btn btn-ghost">
            내 정보
          </Link>
          <button type="button" className="btn btn-ghost" onClick={() => void logout()}>
            로그아웃
          </button>
        </div>
      </div>
      <nav id="main-nav" className={`main-nav${open ? ' open' : ''}`} aria-label="주 메뉴">
        {groups.map((g) => (
          <div key={g.area} className="nav-group">
            <span className="nav-area">{AREA_LABEL[g.area] ?? g.area}</span>
            <ul>
              {g.items.map((m) => (
                <li key={m.code}>
                  <NavLink to={m.path} onClick={() => setOpen(false)}>
                    {m.name}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>
    </header>
  );
}
