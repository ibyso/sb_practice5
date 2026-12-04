"""인증·내 정보 DTO (docs/01_auth.md 6절, docs/02_permissions.md 5절)."""

from pydantic import BaseModel

from app.schemas.common import DisplayName, Email, IdStr, KstDateTime, LoginId, Password, Phone, StrictInput


class SignupRequest(StrictInput):
    login_id: LoginId
    display_name: DisplayName
    email: Email
    phone: Phone = None
    password: Password
    password_confirm: str


class LoginRequest(StrictInput):
    login_id: str
    password: str


class UserProfile(BaseModel):
    id: IdStr
    login_id: str
    display_name: str
    email: str
    phone: str | None
    role_code: str
    role_name: str
    status: str
    signup_source: str
    created_at: KstDateTime


class MenuItem(BaseModel):
    code: str
    name: str
    path: str
    area: str
    sort_order: int
    functions: list[str]


class MeResponse(BaseModel):
    user: UserProfile
    menus: list[MenuItem]


class CsrfResponse(BaseModel):
    csrf_token: str


class MeUpdateRequest(StrictInput):
    """수정 요청. 보낸 필드만 반영. phone 의 null/"" 은 삭제."""

    display_name: DisplayName | None = None
    email: Email | None = None
    phone: Phone = None


class PasswordChangeRequest(StrictInput):
    current_password: str
    new_password: Password
    new_password_confirm: str
