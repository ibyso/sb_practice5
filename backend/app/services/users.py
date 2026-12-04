"""회원 생성·프로필 변환·중복 처리 공통 로직."""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.constants import STATUS_ACTIVE, USER
from app.core.datetime_kst import now_kst
from app.core.errors import AppError, field_error
from app.core.security import hash_password
from app.models import User
from app.schemas.auth import UserProfile


def to_profile(user: User) -> UserProfile:
    return UserProfile(
        id=user.id,
        login_id=user.login_id,
        display_name=user.display_name,
        email=user.email,
        phone=user.phone,
        role_code=user.role_code,
        role_name=user.role.name,
        status=user.status,
        signup_source=user.signup_source,
        created_at=user.created_at,
    )


def duplicate_login_id() -> AppError:
    return field_error(409, "DUPLICATE_LOGIN_ID", "이미 사용 중인 아이디입니다.", "login_id")


def duplicate_email() -> AppError:
    return field_error(409, "DUPLICATE_EMAIL", "이미 사용 중인 이메일입니다.", "email")


def password_mismatch(field: str) -> AppError:
    return field_error(400, "PASSWORD_MISMATCH", "비밀번호 확인이 일치하지 않습니다.", field)


def integrity_to_conflict(exc: IntegrityError) -> AppError:
    """UNIQUE 제약 위반을 409 로 변환한다."""
    text = str(exc.orig) if exc.orig is not None else str(exc)
    if "uq_users_login_id" in text:
        return duplicate_login_id()
    if "uq_users_email" in text:
        return duplicate_email()
    return AppError(409, "CONFLICT", "다른 데이터와 충돌합니다.")


def email_taken(db: Session, email: str, exclude_user_id: int | None = None) -> bool:
    stmt = select(User.id).where(User.email == email)
    if exclude_user_id is not None:
        stmt = stmt.where(User.id != exclude_user_id)
    return db.execute(stmt).first() is not None


def create_user(
    db: Session,
    *,
    login_id: str,
    display_name: str,
    email: str,
    phone: str | None,
    password: str,
    signup_source: str,
    role_code: str = USER,
    created_by: int | None = None,
) -> User:
    """회원을 추가하고 flush 한다(커밋은 호출자). 중복이면 409."""
    if db.execute(select(User.id).where(User.login_id == login_id)).first() is not None:
        raise duplicate_login_id()
    if email_taken(db, email):
        raise duplicate_email()
    now = now_kst()
    user = User(
        login_id=login_id,
        display_name=display_name,
        email=email,
        phone=phone,
        password_hash=hash_password(password),
        role_code=role_code,
        status=STATUS_ACTIVE,
        signup_source=signup_source,
        created_by=created_by,
        created_at=now,
        updated_at=now,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise integrity_to_conflict(exc) from None
    db.refresh(user)
    return user
