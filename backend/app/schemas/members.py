"""관리자 회원 관리 DTO (docs/03_members.md 3절)."""

from typing import Literal

from pydantic import BaseModel

from app.schemas.auth import UserProfile
from app.schemas.common import DisplayName, Email, IdStr, KstDateTime, LoginId, Password, Phone, StrictInput


class MemberSummary(BaseModel):
    id: IdStr
    login_id: str
    display_name: str
    email: str
    role_code: str
    role_name: str
    status: str
    signup_source: str
    created_at: KstDateTime


class MemberDetail(UserProfile):
    created_by_login_id: str | None
    can_update: bool
    can_change_status: bool
    can_change_role: bool
    assignable_roles: list[str]


class MemberCreate(StrictInput):
    login_id: LoginId
    display_name: DisplayName
    email: Email
    phone: Phone = None
    password: Password
    password_confirm: str


class MemberStatusUpdate(StrictInput):
    status: Literal["ACTIVE", "INACTIVE"]


class MemberRoleUpdate(StrictInput):
    role_code: str


class MemberLogOut(BaseModel):
    action: str
    actor_login_id: str | None
    before_value: str | None
    after_value: str | None
    created_at: KstDateTime
