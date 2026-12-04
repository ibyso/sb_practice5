"""권한·메뉴·위임 DTO (docs/02_permissions.md 8절)."""

from typing import Annotated

from pydantic import BaseModel, Field, StrictBool, StrictInt, StringConstraints

from app.schemas.common import IdStr, KstDateTime, StrictInput


class MatrixMenu(BaseModel):
    code: str
    name: str
    area: str
    is_active: bool
    available_functions: list[str]
    menu_access: bool
    functions: dict[str, bool]
    editable_menu_access: bool
    editable_functions: dict[str, bool]


class MatrixResponse(BaseModel):
    role_code: str
    menus: list[MatrixMenu]


class MenuAccessUpdate(StrictInput):
    role_code: str
    menu_code: str
    granted: StrictBool


class FunctionGrantUpdate(StrictInput):
    role_code: str
    menu_code: str
    function_code: str
    granted: StrictBool


class MenuOut(BaseModel):
    code: str
    name: str
    path: str
    area: str
    sort_order: int
    is_active: bool
    available_functions: list[str]
    updated_at: KstDateTime


class MenuUpdate(StrictInput):
    name: Annotated[str, StringConstraints(min_length=1, max_length=50)] | None = None
    sort_order: Annotated[StrictInt, Field(ge=0, le=9999)] | None = None
    is_active: StrictBool | None = None


class GranteeOut(BaseModel):
    id: IdStr
    login_id: str
    display_name: str
    role_code: str


class DelegationOut(BaseModel):
    id: IdStr
    grantee: GranteeOut
    target_role_code: str
    menu_code: str
    function_code: str | None
    is_active: bool
    granted_by_login_id: str | None
    granted_at: KstDateTime
    revoked_at: KstDateTime | None


class DelegationCreate(StrictInput):
    grantee_user_id: Annotated[str, StringConstraints(pattern=r"^\d{1,19}$")] | StrictInt
    target_role_code: str
    menu_code: str
    function_code: str | None = None


class PermissionLogOut(BaseModel):
    id: IdStr
    actor_login_id: str | None
    action: str
    target_role_code: str | None
    target_user_login_id: str | None
    menu_code: str | None
    function_code: str | None
    before_value: str | None
    after_value: str | None
    created_at: KstDateTime
