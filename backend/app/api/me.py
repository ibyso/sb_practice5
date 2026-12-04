"""내 정보 API (docs/01_auth.md 5절). 경로에 회원 ID 를 받지 않는다."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.datetime_kst import now_kst
from app.core.errors import field_error, validation_error
from app.core.security import hash_password, verify_password
from app.deps import AuthContext, get_current_user, get_db, require_csrf
from app.schemas.auth import MeUpdateRequest, PasswordChangeRequest, UserProfile
from app.services import auth as auth_service
from app.services import users as user_service

router = APIRouter(prefix="/api/me", tags=["me"])


@router.get("", response_model=UserProfile)
def get_me(ctx: AuthContext = Depends(get_current_user)):
    return user_service.to_profile(ctx.user)


def apply_profile_update(db: Session, user, body: MeUpdateRequest) -> dict[str, tuple]:
    """display_name·email·phone 중 보낸 필드만 반영. 변경 내역 {필드: (이전, 이후)} 반환."""
    fields = body.model_fields_set
    for name in ("display_name", "email"):
        if name in fields and getattr(body, name) is None:
            raise validation_error(name, "REQUIRED", "필수 입력 항목입니다.")
    changes: dict[str, tuple] = {}
    for name in ("display_name", "email", "phone"):
        if name in fields:
            new = getattr(body, name)
            old = getattr(user, name)
            if new != old:
                changes[name] = (old, new)
    if "email" in changes and user_service.email_taken(db, changes["email"][1], exclude_user_id=user.id):
        raise user_service.duplicate_email()
    for name, (_old, new) in changes.items():
        setattr(user, name, new)
    if changes:
        user.updated_at = now_kst()
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            raise user_service.integrity_to_conflict(exc) from None
    return changes


@router.patch("", response_model=UserProfile)
def update_me(body: MeUpdateRequest, ctx: AuthContext = Depends(require_csrf), db: Session = Depends(get_db)):
    user = ctx.user
    apply_profile_update(db, user, body)
    db.commit()
    db.refresh(user)
    return user_service.to_profile(user)


@router.put("/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    body: PasswordChangeRequest, ctx: AuthContext = Depends(require_csrf), db: Session = Depends(get_db)
):
    user = ctx.user
    if body.new_password != body.new_password_confirm:
        raise user_service.password_mismatch("new_password_confirm")
    if not verify_password(body.current_password, user.password_hash):
        raise field_error(400, "CURRENT_PASSWORD_INVALID", "현재 비밀번호가 올바르지 않습니다.", "current_password")
    user.password_hash = hash_password(body.new_password)
    user.updated_at = now_kst()
    # 현재 세션을 제외한 이 사용자의 세션 폐기
    auth_service.revoke_user_sessions(db, user.id, "PASSWORD_CHANGED", except_session_id=ctx.session.id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
