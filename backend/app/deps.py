"""FastAPI 공통 의존성: DB 세션, 인증, CSRF, 메뉴·기능 권한 (docs/01_auth.md 3·4절, docs/02_permissions.md 6절)."""

import secrets
from collections.abc import Iterator
from dataclasses import dataclass

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import db as db_module
from app.core.constants import STATUS_ACTIVE, UNSAFE_METHODS
from app.core.cookies import ACCESS_COOKIE
from app.core.datetime_kst import now_kst
from app.core.errors import AppError
from app.core.security import token_hash
from app.core.settings import get_settings
from app.models import AuthSession, AuthToken, User
from app.services import auth as auth_service
from app.services import permissions as perm


@dataclass
class AuthContext:
    user: User
    session: AuthSession


def get_db() -> Iterator[Session]:
    session = db_module.new_session()
    try:
        yield session
    finally:
        session.close()


def auth_required() -> AppError:
    return AppError(401, "AUTH_REQUIRED", "로그인이 필요합니다.")


def get_current_user(request: Request, db: Session = Depends(get_db)) -> AuthContext:
    token = request.cookies.get(ACCESS_COOKIE)
    if not token:
        raise auth_required()
    row = db.execute(
        select(AuthToken, AuthSession)
        .join(AuthSession, AuthSession.id == AuthToken.session_id)
        .where(AuthToken.token_hash == token_hash(token), AuthToken.token_type == auth_service.ACCESS)
    ).first()
    if row is None:
        raise auth_required()
    access, session = row
    if access.revoked_at is not None or session.revoked_at is not None:
        raise auth_required()
    if access.expires_at <= now_kst():
        raise AppError(401, "TOKEN_EXPIRED", "로그인 토큰이 만료되었습니다.")
    user = db.get(User, session.user_id)
    if user is None:
        raise auth_required()
    if user.status != STATUS_ACTIVE:
        auth_service.revoke_user_sessions(db, user.id, "DEACTIVATED")
        db.commit()
        raise auth_required()
    request.state.user = user
    request.state.session = session
    return AuthContext(user=user, session=session)


def check_csrf(request: Request, ctx: AuthContext) -> None:
    header = request.headers.get("X-CSRF-Token")
    if not header or not secrets.compare_digest(header.encode("utf-8"), ctx.session.csrf_token.encode("utf-8")):
        raise AppError(403, "CSRF_INVALID", "보안 토큰이 올바르지 않습니다. 페이지를 새로 고친 뒤 다시 시도하세요.")


def require_csrf(request: Request, ctx: AuthContext = Depends(get_current_user)) -> AuthContext:
    """로그인 상태의 상태 변경 요청에 적용. 인증 판정 후 X-CSRF-Token 비교."""
    check_csrf(request, ctx)
    return ctx


def check_origin(request: Request) -> None:
    """signup·login·refresh: Origin 헤더가 있고 FRONTEND_ORIGIN 과 다르면 403."""
    origin = request.headers.get("origin")
    if origin is not None and origin != get_settings().frontend_origin:
        raise AppError(403, "ORIGIN_FORBIDDEN", "허용되지 않은 출처의 요청입니다.")


def menu_forbidden() -> AppError:
    return AppError(403, "MENU_FORBIDDEN", "이 메뉴에 접근할 권한이 없습니다.")


def function_forbidden() -> AppError:
    return AppError(403, "FUNCTION_FORBIDDEN", "이 기능을 실행할 권한이 없습니다.")


def require_menu(menu_code: str):
    def _dep(request: Request, ctx: AuthContext = Depends(get_current_user), db: Session = Depends(get_db)):
        if request.method in UNSAFE_METHODS:
            check_csrf(request, ctx)
        if not perm.can_access_menu(db, ctx.user, menu_code):
            raise menu_forbidden()
        return ctx

    return _dep


def require_permission(menu_code: str, function_code: str):
    def _dep(request: Request, ctx: AuthContext = Depends(get_current_user), db: Session = Depends(get_db)):
        if request.method in UNSAFE_METHODS:
            check_csrf(request, ctx)
        if not perm.can_access_menu(db, ctx.user, menu_code):
            raise menu_forbidden()
        if not perm.has_function(db, ctx.user, menu_code, function_code):
            raise function_forbidden()
        return ctx

    return _dep


def require_any_permission(pairs: list[tuple[str, str]]):
    """(메뉴, 기능) 중 하나라도 실행권이 있으면 통과, 하나도 없으면 403 MENU_FORBIDDEN (docs/06 6.1)."""

    def _dep(request: Request, ctx: AuthContext = Depends(get_current_user), db: Session = Depends(get_db)):
        if request.method in UNSAFE_METHODS:
            check_csrf(request, ctx)
        if not any(perm.has_function(db, ctx.user, menu, fn) for menu, fn in pairs):
            raise menu_forbidden()
        return ctx

    return _dep
