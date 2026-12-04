"""메뉴 설정 API (docs/02_permissions.md 7·8절). 메뉴 설정 변경은 SUPER_ADMIN 만."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import MENU_ADMIN_PERMISSIONS
from app.core.db import begin_locking
from app.core.datetime_kst import now_kst
from app.core.errors import AppError, not_found, validation_error
from app.deps import AuthContext, get_db, require_permission
from app.models import Menu, PermissionChangeLog
from app.schemas.common import json_summary
from app.schemas.permissions import MenuOut, MenuUpdate
from app.services import permissions as perm

router = APIRouter(prefix="/api/admin/menus", tags=["admin-menus"])


def _menu_out(m: Menu, mf: dict[str, list[str]]) -> MenuOut:
    return MenuOut(
        code=m.code,
        name=m.name,
        path=m.path,
        area=m.area,
        sort_order=m.sort_order,
        is_active=bool(m.is_active),
        available_functions=mf.get(m.code, []),
        updated_at=m.updated_at,
    )


@router.get("", response_model=list[MenuOut])
def list_menus(
    _ctx: AuthContext = Depends(require_permission(MENU_ADMIN_PERMISSIONS, "view")), db: Session = Depends(get_db)
):
    mf = perm.menu_functions_map(db)
    menus = db.execute(select(Menu).order_by(Menu.sort_order, Menu.code)).scalars().all()
    return [_menu_out(m, mf) for m in menus]


@router.patch("/{code}", response_model=MenuOut)
def update_menu(
    code: str,
    body: MenuUpdate,
    ctx: AuthContext = Depends(require_permission(MENU_ADMIN_PERMISSIONS, "update")),
    db: Session = Depends(get_db),
):
    actor = ctx.user
    if not perm.is_super(actor):
        raise AppError(403, "FORBIDDEN", "메뉴 설정은 최고관리자만 변경할 수 있습니다.")
    if body.name is not None and body.name.strip() == "":
        raise validation_error("name", "REQUIRED", "메뉴 이름을 입력하세요.")
    fields = body.model_fields_set
    for name in ("name", "sort_order", "is_active"):
        if name in fields and getattr(body, name) is None:
            raise validation_error(name, "REQUIRED", "필수 입력 항목입니다.")
    begin_locking(db)
    menu = db.execute(select(Menu).where(Menu.code == code).with_for_update()).scalar_one_or_none()
    if menu is None:
        raise not_found("메뉴를 찾을 수 없습니다.")
    if body.is_active is False and code == MENU_ADMIN_PERMISSIONS:
        raise validation_error("is_active", "NOT_ALLOWED", "권한·메뉴 관리 메뉴는 비활성화할 수 없습니다.")
    before, after = {}, {}
    for name in ("name", "sort_order", "is_active"):
        if name in fields:
            new = getattr(body, name)
            old = getattr(menu, name)
            if name == "is_active":
                old = bool(old)
            if new != old:
                before[name], after[name] = old, new
                setattr(menu, name, new)
    if after:
        menu.updated_by = actor.id
        menu.updated_at = now_kst()
        db.add(
            PermissionChangeLog(
                actor_user_id=actor.id,
                action="MENU_UPDATE",
                menu_code=code,
                before_value=json_summary(before, 200),
                after_value=json_summary(after, 200),
                created_at=menu.updated_at,
            )
        )
    db.commit()
    return _menu_out(menu, perm.menu_functions_map(db))
