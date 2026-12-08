"""권한 매트릭스·위임·권한 변경 기록 API (docs/02_permissions.md 7·8절)."""

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.api.paging import IntParam, PageParams, page_params
from app.core.constants import (
    ADMIN,
    MENU_ADMIN_PERMISSIONS,
    STATUS_ACTIVE,
    MID_ADMIN,
    ROLE_CODES,
    ROLE_RANK,
    SUPER_ADMIN,
    USER,
)
from app.core.db import begin_locking
from app.core.datetime_kst import now_kst
from app.core.errors import AppError, not_found, validation_error
from app.deps import AuthContext, get_db, require_permission
from app.models import (
    Delegation,
    Menu,
    MenuFunction,
    PermissionChangeLog,
    RoleFunctionGrant,
    RoleMenuAccess,
    User,
)
from app.schemas.common import Page
from app.schemas.permissions import (
    DelegationCreate,
    DelegationOut,
    FunctionGrantUpdate,
    GranteeOut,
    MatrixMenu,
    MatrixResponse,
    MenuAccessUpdate,
    PermissionLogOut,
)
from app.services import permissions as perm

router = APIRouter(prefix="/api/admin", tags=["admin-permissions"])

VIEW = require_permission(MENU_ADMIN_PERMISSIONS, "view")
UPDATE = require_permission(MENU_ADMIN_PERMISSIONS, "update")


def scope_forbidden(message: str = "변경할 수 있는 범위를 벗어났습니다.") -> AppError:
    return AppError(403, "SCOPE_FORBIDDEN", message)


def _check_role(role_code: str, field: str = "role_code") -> None:
    if role_code not in ROLE_CODES:
        raise validation_error(field, "INVALID_VALUE", "존재하지 않는 역할입니다.")


def _get_menu(db: Session, menu_code: str, field: str = "menu_code") -> Menu:
    menu = db.get(Menu, menu_code)
    if menu is None:
        raise validation_error(field, "INVALID_VALUE", "존재하지 않는 메뉴입니다.")
    return menu


def _check_menu_function(db: Session, menu_code: str, function_code: str, field: str = "function_code") -> None:
    if db.get(MenuFunction, (menu_code, function_code)) is None:
        raise validation_error(field, "INVALID_VALUE", "이 메뉴에서 사용할 수 없는 기능입니다.")


# ---- 매트릭스 ----
def _matrix_rows(db: Session, actor: User, role_code: str, only_menu: str | None = None) -> list[MatrixMenu]:
    stmt = select(Menu).order_by(Menu.sort_order, Menu.code)
    if only_menu is not None:
        stmt = stmt.where(Menu.code == only_menu)
    menus = db.execute(stmt).scalars().all()
    mf = perm.menu_functions_map(db)
    role_is_super = role_code == SUPER_ADMIN
    access = set(db.execute(select(RoleMenuAccess.menu_code).where(RoleMenuAccess.role_code == role_code)).scalars())
    grants = {
        (m, f)
        for m, f in db.execute(
            select(RoleFunctionGrant.menu_code, RoleFunctionGrant.function_code).where(
                RoleFunctionGrant.role_code == role_code
            )
        ).all()
    }
    actor_can_update = perm.has_function(db, actor, MENU_ADMIN_PERMISSIONS, "update")
    delegations = perm.effective_delegations(db, actor)
    rows = []
    for m in menus:
        funcs = mf.get(m.code, [])
        rows.append(
            MatrixMenu(
                code=m.code,
                name=m.name,
                area=m.area,
                is_active=bool(m.is_active),
                available_functions=funcs,
                menu_access=role_is_super or m.code in access,
                functions={f: role_is_super or (m.code, f) in grants for f in funcs},
                editable_menu_access=actor_can_update
                and perm.can_change_role_permission(actor, role_code, m.code, None, delegations),
                editable_functions={
                    f: actor_can_update and perm.can_change_role_permission(actor, role_code, m.code, f, delegations)
                    for f in funcs
                },
            )
        )
    return rows


@router.get("/permissions/matrix", response_model=MatrixResponse)
def get_matrix(role_code: str = Query(...), ctx: AuthContext = Depends(VIEW), db: Session = Depends(get_db)):
    _check_role(role_code)
    return MatrixResponse(role_code=role_code, menus=_matrix_rows(db, ctx.user, role_code))


def _log(db: Session, actor: User, action: str, **kwargs) -> None:
    db.add(PermissionChangeLog(actor_user_id=actor.id, action=action, created_at=now_kst(), **kwargs))


def _is_duplicate_key(exc: IntegrityError) -> bool:
    args = getattr(getattr(exc, "orig", None), "args", None) or ()
    return bool(args) and args[0] == 1062


def _commit_change(db: Session) -> None:
    """권한 부여·회수 커밋. 같은 부여가 동시에 들어와 PK 중복(1062)이 나면 409 CONFLICT 로 바꾼다.
    롤백하므로 실패한 요청의 변경 기록(permission_change_logs)은 남지 않는다. 그 밖의 무결성 오류는 그대로 올린다."""
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _is_duplicate_key(exc):
            raise AppError(409, "CONFLICT", "다른 변경과 동시에 처리되었습니다. 잠시 후 다시 시도하세요.") from None
        raise


def _delete_row(db: Session, current, model, **pk) -> bool:
    """회수 대상 행을 PK 로 직접 DELETE 하고 실제로 지웠는지 돌려준다 (D-072).
    스냅샷 격리가 꺼진 서버에서 같은 회수가 동시에 들어오면 나중 요청의 DELETE 는 0행이 된다.
    그때는 변경 기록을 남기지 않도록 호출부에서 rowcount 로 판단한다(응답은 200 그대로)."""
    db.expunge(current)
    stmt = delete(model).where(*(getattr(model, k) == v for k, v in pk.items()))
    result = db.execute(stmt.execution_options(synchronize_session=False))
    return result.rowcount > 0


@router.put("/permissions/menu-access", response_model=MatrixMenu)
def put_menu_access(body: MenuAccessUpdate, ctx: AuthContext = Depends(UPDATE), db: Session = Depends(get_db)):
    actor = ctx.user
    _check_role(body.role_code)
    _get_menu(db, body.menu_code)
    if not perm.can_change_role_permission(
        actor, body.role_code, body.menu_code, None, perm.effective_delegations(db, actor)
    ):
        raise scope_forbidden()
    current = db.get(RoleMenuAccess, (body.role_code, body.menu_code))
    if body.granted and current is None:
        db.add(RoleMenuAccess(role_code=body.role_code, menu_code=body.menu_code, granted_by=actor.id, granted_at=now_kst()))
        _log(db, actor, "GRANT_MENU", target_role_code=body.role_code, menu_code=body.menu_code,
             before_value="false", after_value="true")
    elif not body.granted and current is not None and _delete_row(
        db, current, RoleMenuAccess, role_code=body.role_code, menu_code=body.menu_code
    ):
        _log(db, actor, "REVOKE_MENU", target_role_code=body.role_code, menu_code=body.menu_code,
             before_value="true", after_value="false")
    _commit_change(db)
    return _matrix_rows(db, actor, body.role_code, only_menu=body.menu_code)[0]


@router.put("/permissions/function", response_model=MatrixMenu)
def put_function(body: FunctionGrantUpdate, ctx: AuthContext = Depends(UPDATE), db: Session = Depends(get_db)):
    actor = ctx.user
    _check_role(body.role_code)
    _get_menu(db, body.menu_code)
    _check_menu_function(db, body.menu_code, body.function_code)
    if not perm.can_change_role_permission(
        actor, body.role_code, body.menu_code, body.function_code, perm.effective_delegations(db, actor)
    ):
        raise scope_forbidden()
    key = (body.role_code, body.menu_code, body.function_code)
    current = db.get(RoleFunctionGrant, key)
    common = dict(target_role_code=body.role_code, menu_code=body.menu_code, function_code=body.function_code)
    if body.granted and current is None:
        db.add(RoleFunctionGrant(role_code=body.role_code, menu_code=body.menu_code,
                                 function_code=body.function_code, granted_by=actor.id, granted_at=now_kst()))
        _log(db, actor, "GRANT_FUNCTION", before_value="false", after_value="true", **common)
    elif not body.granted and current is not None and _delete_row(
        db, current, RoleFunctionGrant, role_code=body.role_code, menu_code=body.menu_code,
        function_code=body.function_code,
    ):
        _log(db, actor, "REVOKE_FUNCTION", before_value="true", after_value="false", **common)
    _commit_change(db)
    return _matrix_rows(db, actor, body.role_code, only_menu=body.menu_code)[0]


# ---- 위임 ----
def _delegation_out(db: Session, d: Delegation) -> DelegationOut:
    grantee = db.get(User, d.grantee_user_id)
    granter = db.get(User, d.granted_by)
    return DelegationOut(
        id=d.id,
        grantee=GranteeOut(
            id=grantee.id, login_id=grantee.login_id, display_name=grantee.display_name, role_code=grantee.role_code
        ),
        target_role_code=d.target_role_code,
        menu_code=d.menu_code,
        function_code=d.function_code,
        is_active=bool(d.is_active),
        granted_by_login_id=granter.login_id if granter else None,
        granted_at=d.granted_at,
        revoked_at=d.revoked_at,
    )


@router.get("/delegations", response_model=list[DelegationOut])
def list_delegations(
    grantee_user_id: IntParam | None = Query(None),
    active: str | None = Query(None),
    _ctx: AuthContext = Depends(VIEW),
    db: Session = Depends(get_db),
):
    # active 는 'true' | 'false' 만 허용(02 9절). 그 외 값은 조용히 해석하지 않고 400.
    if active is not None and active not in ("true", "false"):
        raise validation_error("active", "INVALID_VALUE", "active 는 true 또는 false 만 사용할 수 있습니다.")
    stmt = select(Delegation).order_by(Delegation.granted_at.desc(), Delegation.id.desc())
    if grantee_user_id is not None:
        stmt = stmt.where(Delegation.grantee_user_id == grantee_user_id)
    if active is not None:
        stmt = stmt.where(Delegation.is_active.is_(active == "true"))
    return [_delegation_out(db, d) for d in db.execute(stmt).scalars().all()]


@router.get("/delegations/candidates", response_model=list[GranteeOut])
def delegation_candidates(ctx: AuthContext = Depends(VIEW), db: Session = Depends(get_db)):
    """현재 사용자가 위임할 수 있는 활성 사용자 (02_permissions 9절)."""
    actor = ctx.user
    if actor.role_code == SUPER_ADMIN:
        roles = [MID_ADMIN, ADMIN]
    elif actor.role_code == MID_ADMIN:
        roles = [ADMIN]
    else:
        return []
    users = db.execute(
        select(User).where(User.role_code.in_(roles), User.status == STATUS_ACTIVE).order_by(User.login_id)
    ).scalars()
    return [GranteeOut(id=u.id, login_id=u.login_id, display_name=u.display_name, role_code=u.role_code) for u in users]


@router.post("/delegations", status_code=status.HTTP_201_CREATED, response_model=DelegationOut)
def create_delegation(body: DelegationCreate, ctx: AuthContext = Depends(UPDATE), db: Session = Depends(get_db)):
    actor = ctx.user
    grantee_id = int(body.grantee_user_id)
    _check_role(body.target_role_code, "target_role_code")
    _get_menu(db, body.menu_code)
    if body.function_code is not None:
        _check_menu_function(db, body.menu_code, body.function_code)
    # 같은 받는 사람에 대한 동시 위임을 직렬화(유효한 동일 위임 1건 보장)
    begin_locking(db)  # 인증·메뉴 확인용 SELECT 스냅샷 종료(1020 방지)
    grantee = db.execute(select(User).where(User.id == grantee_id).with_for_update()).scalar_one_or_none()
    if grantee is None:
        raise validation_error("grantee_user_id", "INVALID_VALUE", "존재하지 않는 회원입니다.")

    # 범위 판정 (7절 위임 표)
    if not perm.grantee_eligible(grantee):
        raise scope_forbidden("위임은 활성 상태의 중간관리자·일반 관리자에게만 할 수 있습니다.")
    target_rank = ROLE_RANK[body.target_role_code]
    if body.target_role_code == SUPER_ADMIN or target_rank <= ROLE_RANK[grantee.role_code]:
        raise scope_forbidden("받는 사람의 하위 역할만 위임할 수 있습니다.")
    if actor.role_code == SUPER_ADMIN:
        pass
    elif actor.role_code == MID_ADMIN:
        own = perm.effective_delegations(db, actor)
        if not (
            grantee.role_code == "ADMIN"
            and body.target_role_code == USER
            and (USER, body.menu_code, body.function_code) in own
        ):
            raise scope_forbidden("자신이 위임받은 범위 안에서만 일반 관리자에게 위임할 수 있습니다.")
    else:
        raise scope_forbidden("위임할 권한이 없습니다.")

    stmt = select(Delegation.id).where(
        Delegation.grantee_user_id == grantee.id,
        Delegation.target_role_code == body.target_role_code,
        Delegation.menu_code == body.menu_code,
        Delegation.is_active.is_(True),
    )
    stmt = stmt.where(
        Delegation.function_code.is_(None)
        if body.function_code is None
        else Delegation.function_code == body.function_code
    )
    if db.execute(stmt).first() is not None:
        raise AppError(409, "CONFLICT", "이미 유효한 같은 위임이 있습니다.")

    now = now_kst()
    d = Delegation(
        grantee_user_id=grantee.id,
        target_role_code=body.target_role_code,
        menu_code=body.menu_code,
        function_code=body.function_code,
        is_active=True,
        granted_by=actor.id,
        granted_at=now,
    )
    db.add(d)
    _log(db, actor, "DELEGATE", target_role_code=body.target_role_code, target_user_id=grantee.id,
         menu_code=body.menu_code, function_code=body.function_code, before_value=None, after_value="active")
    db.commit()
    return _delegation_out(db, d)


@router.delete("/delegations/{delegation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_delegation(delegation_id: IntParam, ctx: AuthContext = Depends(UPDATE), db: Session = Depends(get_db)):
    actor = ctx.user
    begin_locking(db)
    d = db.execute(select(Delegation).where(Delegation.id == delegation_id).with_for_update()).scalar_one_or_none()
    if d is None:
        raise not_found("위임을 찾을 수 없습니다.")
    if actor.role_code != SUPER_ADMIN and d.granted_by != actor.id:
        raise scope_forbidden("위임을 만든 사람 또는 최고관리자만 해제할 수 있습니다.")
    if d.is_active:
        d.is_active = False
        d.revoked_by = actor.id
        d.revoked_at = now_kst()
        _log(db, actor, "UNDELEGATE", target_role_code=d.target_role_code, target_user_id=d.grantee_user_id,
             menu_code=d.menu_code, function_code=d.function_code, before_value="active", after_value="inactive")
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---- 권한 변경 기록 ----
@router.get("/permissions/logs", response_model=Page[PermissionLogOut])
def list_logs(
    role_code: str | None = Query(None),
    menu_code: str | None = Query(None),
    pp: PageParams = Depends(page_params),
    _ctx: AuthContext = Depends(VIEW),
    db: Session = Depends(get_db),
):
    actor = aliased(User)
    target = aliased(User)
    base = (
        select(PermissionChangeLog, actor.login_id, target.login_id)
        .outerjoin(actor, actor.id == PermissionChangeLog.actor_user_id)
        .outerjoin(target, target.id == PermissionChangeLog.target_user_id)
    )
    conds = []
    if role_code:
        conds.append(PermissionChangeLog.target_role_code == role_code)
    if menu_code:
        conds.append(PermissionChangeLog.menu_code == menu_code)
    if conds:
        base = base.where(*conds)
    total = db.execute(
        select(func.count()).select_from(PermissionChangeLog).where(*conds)
    ).scalar_one()
    rows = db.execute(
        base.order_by(PermissionChangeLog.created_at.desc(), PermissionChangeLog.id.desc())
        .offset(pp.offset)
        .limit(pp.size)
    ).all()
    items = [
        PermissionLogOut(
            id=log.id,
            actor_login_id=actor_login,
            action=log.action,
            target_role_code=log.target_role_code,
            target_user_login_id=target_login,
            menu_code=log.menu_code,
            function_code=log.function_code,
            before_value=log.before_value,
            after_value=log.after_value,
            created_at=log.created_at,
        )
        for log, actor_login, target_login in rows
    ]
    return Page[PermissionLogOut](items=items, total=total, page=pp.page, size=pp.size)
