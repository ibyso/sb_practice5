"""메뉴 접근권·기능 실행권·위임 판정 (docs/02_permissions.md). 매 요청 DB 조회, 캐시 없음."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import ADMIN, FUNCTION_ORDER, MID_ADMIN, ROLE_RANK, STATUS_ACTIVE, SUPER_ADMIN, USER
from app.core.datetime_kst import now_kst
from app.models import Delegation, Menu, MenuFunction, PermissionChangeLog, RoleFunctionGrant, RoleMenuAccess, User
from app.schemas.auth import MenuItem


def is_super(user: User) -> bool:
    return user.role_code == SUPER_ADMIN


def sort_functions(codes) -> list[str]:
    order = {c: i for i, c in enumerate(FUNCTION_ORDER)}
    return sorted(set(codes), key=lambda c: (order.get(c, 99), c))


def menu_functions_map(db: Session) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for menu_code, function_code in db.execute(select(MenuFunction.menu_code, MenuFunction.function_code)).all():
        result.setdefault(menu_code, []).append(function_code)
    return {k: sort_functions(v) for k, v in result.items()}


def is_menu_active(db: Session, menu_code: str) -> bool:
    menu = db.get(Menu, menu_code)
    return menu is not None and bool(menu.is_active)


def can_access_menu(db: Session, user: User, menu_code: str) -> bool:
    """메뉴 활성 + (SUPER 가 아니면) role_menu_access 존재."""
    if not is_menu_active(db, menu_code):
        return False
    if is_super(user):
        return True
    return db.get(RoleMenuAccess, (user.role_code, menu_code)) is not None


def has_function(db: Session, user: User, menu_code: str, function_code: str) -> bool:
    """메뉴 접근권 + 기능 실행권 (SUPER 는 menu_functions 에 있는 기능 전부)."""
    if not can_access_menu(db, user, menu_code):
        return False
    if is_super(user):
        return db.get(MenuFunction, (menu_code, function_code)) is not None
    return db.get(RoleFunctionGrant, (user.role_code, menu_code, function_code)) is not None


def menus_for_user(db: Session, user: User) -> list[MenuItem]:
    """MeResponse.menus: 접근 가능하고 활성인 메뉴만, sort_order 순."""
    menus = db.execute(select(Menu).where(Menu.is_active.is_(True)).order_by(Menu.sort_order, Menu.code)).scalars()
    mf = menu_functions_map(db)
    if is_super(user):
        allowed = None
        grants: dict[str, list[str]] = mf
    else:
        allowed = set(
            db.execute(select(RoleMenuAccess.menu_code).where(RoleMenuAccess.role_code == user.role_code)).scalars()
        )
        grants = {}
        for menu_code, fn in db.execute(
            select(RoleFunctionGrant.menu_code, RoleFunctionGrant.function_code).where(
                RoleFunctionGrant.role_code == user.role_code
            )
        ).all():
            grants.setdefault(menu_code, []).append(fn)
    items = []
    for m in menus:
        if allowed is not None and m.code not in allowed:
            continue
        items.append(
            MenuItem(
                code=m.code,
                name=m.name,
                path=m.path,
                area=m.area,
                sort_order=m.sort_order,
                functions=sort_functions(grants.get(m.code, [])),
            )
        )
    return items


# ---- 위임 ----
DelegationKey = tuple[str, str, str | None]  # (target_role_code, menu_code, function_code|None)


def grantee_eligible(user: User) -> bool:
    """위임을 받을 수 있는(그리고 위임이 유효한) 사용자: 활성 MID_ADMIN/ADMIN."""
    return user.status == STATUS_ACTIVE and user.role_code in (MID_ADMIN, ADMIN)


def is_delegation_effective(delegation: Delegation, grantee: User) -> bool:
    """판정 시 유효성: is_active + 받는 사람의 현재 역할·상태 + 대상 역할이 받는 사람보다 하위."""
    return (
        bool(delegation.is_active)
        and grantee_eligible(grantee)
        and ROLE_RANK.get(delegation.target_role_code, 0) > ROLE_RANK[grantee.role_code]
    )


def _granter_backs(db: Session, d: Delegation, _depth: int) -> bool:
    """재위임 연쇄(D-058, 02 10절): 위임한 사람이 SUPER 면 조건 없음.
    MID 가 만든 위임은 위임자가 활성·MID_ADMIN 이고 같은 (USER, 메뉴, 기능) 위임을 유효하게 가질 때만 유효.
    위임자의 역할은 판정 시점의 현재 역할로 본다."""
    granter = db.get(User, d.granted_by)
    if granter is None:
        return False
    if is_super(granter):
        return True
    if granter.role_code != MID_ADMIN or granter.status != STATUS_ACTIVE or _depth >= 1:
        return False
    return (USER, d.menu_code, d.function_code) in effective_delegations(db, granter, _depth=_depth + 1)


def effective_delegations(db: Session, user: User, _depth: int = 0) -> set[DelegationKey]:
    """판정 시점에 유효한 위임 키 집합. 모든 위임 판정(변경 범위·재위임·matrix editable_*)이 이 함수를 쓴다."""
    if not grantee_eligible(user):
        return set()
    rows = db.execute(
        select(Delegation).where(Delegation.grantee_user_id == user.id, Delegation.is_active.is_(True))
    ).scalars()
    return {
        (d.target_role_code, d.menu_code, d.function_code)
        for d in rows
        if is_delegation_effective(d, user) and _granter_backs(db, d, _depth)
    }


def can_change_role_permission(
    actor: User, target_role_code: str, menu_code: str, function_code: str | None, delegations: set[DelegationKey]
) -> bool:
    """권한 변경 범위(7절). function_code=None 은 메뉴 접근권 변경."""
    if target_role_code == SUPER_ADMIN or target_role_code not in ROLE_RANK:
        return False
    if ROLE_RANK[target_role_code] <= ROLE_RANK[actor.role_code]:
        return False
    if is_super(actor):
        return True
    return (target_role_code, menu_code, function_code) in delegations


def revoke_received_delegations(db: Session, grantee_user_id: int, actor: User) -> int:
    """역할 변경 시 위임 해제(D-057, 02 10절): 그 사용자가 받은 활성 위임을 모두 해제하고 UNDELEGATE 를 기록한다.
    커밋은 호출자(같은 트랜잭션). 해제 건수 반환. 그 사용자가 내준 하위 위임은 D-058 판정에서 자동 무효."""
    rows = (
        db.execute(
            select(Delegation)
            .where(Delegation.grantee_user_id == grantee_user_id, Delegation.is_active.is_(True))
            .order_by(Delegation.id)
            .with_for_update()
        )
        .scalars()
        .all()
    )
    now = now_kst()
    for d in rows:
        d.is_active = False
        d.revoked_by = actor.id
        d.revoked_at = now
        db.add(
            PermissionChangeLog(
                actor_user_id=actor.id,
                action="UNDELEGATE",
                target_role_code=d.target_role_code,
                target_user_id=d.grantee_user_id,
                menu_code=d.menu_code,
                function_code=d.function_code,
                before_value="active",
                after_value="inactive",
                created_at=now,
            )
        )
    return len(rows)
