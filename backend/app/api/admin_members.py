"""관리자 회원 관리 API (docs/03_members.md)."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.me import apply_profile_update
from app.api.paging import IntParam, PageParams, escape_like, page_params, parse_sort
from app.core.constants import (
    MENU_ADMIN_MEMBERS,
    ROLE_CODES,
    ROLE_RANK,
    STATUS_ACTIVE,
    STATUS_INACTIVE,
    SUPER_ADMIN,
    USER,
)
from app.core.db import begin_locking
from app.core.datetime_kst import now_kst
from app.core.errors import AppError, not_found, validation_error
from app.deps import AuthContext, get_db, require_permission
from app.models import MemberChangeLog, User
from app.schemas.auth import MeUpdateRequest
from app.schemas.common import Page, json_summary
from app.schemas.members import (
    MemberCreate,
    MemberDetail,
    MemberLogOut,
    MemberRoleUpdate,
    MemberStatusUpdate,
    MemberSummary,
)
from app.services import auth as auth_service
from app.services import permissions as perm
from app.services import users as user_service

router = APIRouter(prefix="/api/admin/members", tags=["admin-members"])

VIEW = require_permission(MENU_ADMIN_MEMBERS, "view")
CREATE = require_permission(MENU_ADMIN_MEMBERS, "create")
UPDATE = require_permission(MENU_ADMIN_MEMBERS, "update")
STATUS = require_permission(MENU_ADMIN_MEMBERS, "status")

SORT_FIELDS = {"created_at": User.created_at, "login_id": User.login_id, "display_name": User.display_name}
LOG_LIMIT = 500


def scope_forbidden() -> AppError:
    return AppError(403, "SCOPE_FORBIDDEN", "이 회원을 변경할 권한 범위가 아닙니다.")


def last_super_admin() -> AppError:
    return AppError(409, "LAST_SUPER_ADMIN", "마지막 활성 최고관리자는 비활성화하거나 역할을 바꿀 수 없습니다.")


def _is_lower(actor: User, target_role_code: str) -> bool:
    return ROLE_RANK[target_role_code] > ROLE_RANK[actor.role_code]


def _can_status_or_role(actor: User, target: User) -> bool:
    # SUPER_ADMIN 은 다른 SUPER_ADMIN(자기 자신 포함)도 상태·역할 변경 가능
    return perm.is_super(actor) or _is_lower(actor, target.role_code)


def _assignable_roles(actor: User) -> list[str]:
    if perm.is_super(actor):
        return list(ROLE_CODES)
    return [r for r in ROLE_CODES if _is_lower(actor, r)]


def _detail(db: Session, actor: User, target: User) -> MemberDetail:
    creator = db.get(User, target.created_by) if target.created_by else None
    can_update = perm.has_function(db, actor, MENU_ADMIN_MEMBERS, "update") and _is_lower(actor, target.role_code)
    can_status = perm.has_function(db, actor, MENU_ADMIN_MEMBERS, "status") and _can_status_or_role(actor, target)
    can_role = perm.has_function(db, actor, MENU_ADMIN_MEMBERS, "update") and _can_status_or_role(actor, target)
    profile = user_service.to_profile(target)
    return MemberDetail(
        **profile.model_dump(mode="python"),
        created_by_login_id=creator.login_id if creator else None,
        can_update=can_update,
        can_change_status=can_status,
        can_change_role=can_role,
        assignable_roles=_assignable_roles(actor) if can_role else [],
    )


def _get_target(db: Session, member_id: int, lock: bool = False) -> User:
    stmt = select(User).where(User.id == member_id)
    if lock:
        stmt = stmt.with_for_update()
    user = db.execute(stmt).scalar_one_or_none()
    if user is None:
        raise not_found("회원을 찾을 수 없습니다.")
    return user


def _log(db: Session, actor: User, target: User, action: str, before: dict | None, after: dict | None) -> None:
    db.add(
        MemberChangeLog(
            target_user_id=target.id,
            actor_user_id=actor.id,
            action=action,
            before_value=json_summary(before, LOG_LIMIT) if before is not None else None,
            after_value=json_summary(after, LOG_LIMIT) if after is not None else None,
            created_at=now_kst(),
        )
    )


def _lock_active_supers(db: Session) -> None:
    """상태·역할 변경은 대상 행보다 활성 SUPER_ADMIN 행을 먼저 잠근다.
    (대상 → SUPER 집합 순서로 잠그면 두 SUPER 가 서로를 동시에 비활성화할 때 교착이 생길 수 있어 순서를 고정)"""
    db.execute(
        select(User.id)
        .where(User.role_code == SUPER_ADMIN, User.status == STATUS_ACTIVE)
        .order_by(User.id)
        .with_for_update()
    ).all()


def _ensure_not_last_super(db: Session, target: User) -> None:
    """활성 SUPER_ADMIN 을 잃게 되는 변경 전에 직렬화 후 인원 확인."""
    if target.role_code != SUPER_ADMIN or target.status != STATUS_ACTIVE:
        return
    ids = (
        db.execute(
            select(User.id)
            .where(User.role_code == SUPER_ADMIN, User.status == STATUS_ACTIVE)
            .with_for_update()
        )
        .scalars()
        .all()
    )
    if len(ids) <= 1:
        raise last_super_admin()


@router.get("", response_model=Page[MemberSummary])
def list_members(
    q: str | None = Query(None),
    role_code: str | None = Query(None),
    status_: str | None = Query(None, alias="status"),
    sort: str | None = Query(None),
    pp: PageParams = Depends(page_params),
    _ctx: AuthContext = Depends(VIEW),
    db: Session = Depends(get_db),
):
    sort_field, sort_dir = parse_sort(sort, set(SORT_FIELDS), ("created_at", "desc"))
    if role_code is not None and role_code not in ROLE_CODES:
        raise validation_error("role_code", "INVALID_VALUE", "존재하지 않는 역할입니다.")
    if status_ is not None and status_ not in (STATUS_ACTIVE, STATUS_INACTIVE):
        raise validation_error("status", "INVALID_VALUE", "상태 값이 올바르지 않습니다.")
    conds = []
    if q:
        like = "%" + escape_like(q) + "%"
        conds.append(or_(User.login_id.like(like, escape="\\"), User.display_name.like(like, escape="\\")))
    if role_code:
        conds.append(User.role_code == role_code)
    if status_:
        conds.append(User.status == status_)
    total = db.execute(select(func.count()).select_from(User).where(*conds)).scalar_one()
    col = SORT_FIELDS[sort_field]
    order = [col.asc() if sort_dir == "asc" else col.desc(), User.id.asc() if sort_dir == "asc" else User.id.desc()]
    users = db.execute(select(User).where(*conds).order_by(*order).offset(pp.offset).limit(pp.size)).scalars().all()
    items = [
        MemberSummary(
            id=u.id,
            login_id=u.login_id,
            display_name=u.display_name,
            email=u.email,
            role_code=u.role_code,
            role_name=u.role.name,
            status=u.status,
            signup_source=u.signup_source,
            created_at=u.created_at,
        )
        for u in users
    ]
    return Page[MemberSummary](items=items, total=total, page=pp.page, size=pp.size)


@router.get("/{member_id}", response_model=MemberDetail)
def get_member(member_id: IntParam, ctx: AuthContext = Depends(VIEW), db: Session = Depends(get_db)):
    return _detail(db, ctx.user, _get_target(db, member_id))


@router.post("", status_code=status.HTTP_201_CREATED, response_model=MemberDetail)
def create_member(body: MemberCreate, ctx: AuthContext = Depends(CREATE), db: Session = Depends(get_db)):
    actor = ctx.user
    if body.password != body.password_confirm:
        raise user_service.password_mismatch("password_confirm")
    user = user_service.create_user(
        db,
        login_id=body.login_id,
        display_name=body.display_name,
        email=body.email,
        phone=body.phone,
        password=body.password,
        signup_source="ADMIN",
        role_code=USER,
        created_by=actor.id,
    )
    _log(
        db,
        actor,
        user,
        "CREATE",
        None,
        {
            "login_id": user.login_id,
            "display_name": user.display_name,
            "email": user.email,
            "phone": user.phone,
            "role_code": user.role_code,
            "status": user.status,
        },
    )
    db.commit()
    return _detail(db, actor, user)


@router.patch("/{member_id}", response_model=MemberDetail)
def update_member(
    member_id: IntParam, body: MeUpdateRequest, ctx: AuthContext = Depends(UPDATE), db: Session = Depends(get_db)
):
    actor = ctx.user
    begin_locking(db)
    target = _get_target(db, member_id, lock=True)
    if not _is_lower(actor, target.role_code):
        raise scope_forbidden()
    changes = apply_profile_update(db, target, body)
    if changes:
        _log(
            db,
            actor,
            target,
            "UPDATE",
            {k: v[0] for k, v in changes.items()},
            {k: v[1] for k, v in changes.items()},
        )
    db.commit()
    db.refresh(target)
    return _detail(db, actor, target)


@router.put("/{member_id}/status", response_model=MemberDetail)
def change_status(
    member_id: IntParam, body: MemberStatusUpdate, ctx: AuthContext = Depends(STATUS), db: Session = Depends(get_db)
):
    actor = ctx.user
    begin_locking(db)  # 인증용 SELECT 스냅샷 종료(1020 방지)
    _lock_active_supers(db)
    target = _get_target(db, member_id, lock=True)
    if not _can_status_or_role(actor, target):
        raise scope_forbidden()
    if body.status != target.status:
        if body.status == STATUS_INACTIVE:
            _ensure_not_last_super(db, target)
        before = target.status
        target.status = body.status
        target.updated_at = now_kst()
        if body.status == STATUS_INACTIVE:
            auth_service.revoke_user_sessions(db, target.id, "DEACTIVATED")
        _log(db, actor, target, "STATUS", {"status": before}, {"status": body.status})
    db.commit()
    db.refresh(target)
    return _detail(db, actor, target)


@router.put("/{member_id}/role", response_model=MemberDetail)
def change_role(
    member_id: IntParam, body: MemberRoleUpdate, ctx: AuthContext = Depends(UPDATE), db: Session = Depends(get_db)
):
    actor = ctx.user
    if body.role_code not in ROLE_CODES:
        raise validation_error("role_code", "INVALID_VALUE", "존재하지 않는 역할입니다.")
    begin_locking(db)  # 인증용 SELECT 스냅샷 종료(1020 방지)
    _lock_active_supers(db)
    target = _get_target(db, member_id, lock=True)
    if not _can_status_or_role(actor, target):
        raise scope_forbidden()
    if not perm.is_super(actor) and not _is_lower(actor, body.role_code):
        raise scope_forbidden()
    if body.role_code != target.role_code:
        if body.role_code != SUPER_ADMIN:
            _ensure_not_last_super(db, target)
        before = target.role_code
        target.role_code = body.role_code
        target.updated_at = now_kst()
        _log(db, actor, target, "ROLE", {"role_code": before}, {"role_code": body.role_code})
        # D-057: 받은 위임 전부 해제(같은 트랜잭션, 역할을 되돌려도 복원 안 함)
        perm.revoke_received_delegations(db, target.id, actor)
    db.commit()
    db.expire(target)
    target = db.get(User, member_id)
    return _detail(db, actor, target)


@router.get("/{member_id}/logs", response_model=Page[MemberLogOut])
def member_logs(
    member_id: IntParam,
    pp: PageParams = Depends(page_params),
    _ctx: AuthContext = Depends(VIEW),
    db: Session = Depends(get_db),
):
    _get_target(db, member_id)
    total = db.execute(
        select(func.count()).select_from(MemberChangeLog).where(MemberChangeLog.target_user_id == member_id)
    ).scalar_one()
    rows = db.execute(
        select(MemberChangeLog, User.login_id)
        .outerjoin(User, User.id == MemberChangeLog.actor_user_id)
        .where(MemberChangeLog.target_user_id == member_id)
        .order_by(MemberChangeLog.created_at.desc(), MemberChangeLog.id.desc())
        .offset(pp.offset)
        .limit(pp.size)
    ).all()
    items = [
        MemberLogOut(
            action=log.action,
            actor_login_id=login,
            before_value=log.before_value,
            after_value=log.after_value,
            created_at=log.created_at,
        )
        for log, login in rows
    ]
    return Page[MemberLogOut](items=items, total=total, page=pp.page, size=pp.size)

