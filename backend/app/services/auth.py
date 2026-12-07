"""로그인 세션·토큰 발급·회전·폐기 (docs/01_auth.md 3·5절)."""

import secrets
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.constants import STATUS_ACTIVE
from app.core.db import begin_locking
from app.core.datetime_kst import now_kst
from app.core.errors import AppError
from app.core.security import new_token, token_hash, verify_password
from app.core.settings import get_settings
from app.models import AuthSession, AuthToken, User

ACCESS = "ACCESS"
REFRESH = "REFRESH"


@dataclass
class IssuedTokens:
    access: str
    refresh: str


def login_failed() -> AppError:
    return AppError(401, "LOGIN_FAILED", "아이디 또는 비밀번호가 올바르지 않습니다.")


def session_expired() -> AppError:
    return AppError(401, "SESSION_EXPIRED", "세션이 만료되었습니다. 다시 로그인하세요.", clear_auth_cookies=True)


def _issue_tokens(db: Session, session: AuthSession) -> IssuedTokens:
    s = get_settings()
    now = now_kst()
    access, refresh = new_token(), new_token()
    db.add_all(
        [
            AuthToken(
                session_id=session.id,
                token_type=ACCESS,
                token_hash=token_hash(access),
                issued_at=now,
                expires_at=now + timedelta(minutes=s.access_token_minutes),
            ),
            AuthToken(
                session_id=session.id,
                token_type=REFRESH,
                token_hash=token_hash(refresh),
                issued_at=now,
                expires_at=now + timedelta(minutes=s.refresh_idle_minutes),
            ),
        ]
    )
    return IssuedTokens(access=access, refresh=refresh)


def login(db: Session, login_id: str, password: str) -> tuple[User, IssuedTokens]:
    normalized = login_id.strip().lower()
    user = db.execute(select(User).where(User.login_id == normalized)).scalar_one_or_none()
    verified_hash = user.password_hash if user else None
    ok = verify_password(password, verified_hash)
    # 사용자 없음·비밀번호 불일치·비활성 계정은 같은 오류(계정 상태 비공개)
    if user is None or not ok or user.status != STATUS_ACTIVE:
        raise login_failed()
    # 비밀번호 변경(api/me.change_password)과 같은 사용자 행 잠금으로 직렬화한다.
    # 느린 비밀번호 검증은 잠금 밖에서 하고, 잠근 뒤 검증에 쓴 해시·상태가 그대로인지 다시 확인한다.
    begin_locking(db)  # 사용자 조회 스냅샷 종료(1020 방지)
    user = db.execute(
        select(User).where(User.id == user.id).with_for_update().execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if user is None or user.password_hash != verified_hash or user.status != STATUS_ACTIVE:
        db.rollback()
        raise login_failed()
    now = now_kst()
    session = AuthSession(
        user_id=user.id,
        csrf_token=secrets.token_urlsafe(32),
        created_at=now,
        last_refreshed_at=now,
    )
    db.add(session)
    db.flush()
    tokens = _issue_tokens(db, session)
    db.commit()
    return user, tokens


def revoke_session(db: Session, session: AuthSession, reason: str) -> None:
    now = now_kst()
    if session.revoked_at is None:
        session.revoked_at = now
        session.revoke_reason = reason
    db.execute(
        update(AuthToken)
        .where(AuthToken.session_id == session.id, AuthToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )


def revoke_user_sessions(db: Session, user_id: int, reason: str, except_session_id: int | None = None) -> None:
    """사용자의 유효한 세션을 모두 폐기한다(커밋은 호출자)."""
    stmt = select(AuthSession).where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
    if except_session_id is not None:
        stmt = stmt.where(AuthSession.id != except_session_id)
    for session in db.execute(stmt).scalars().all():
        revoke_session(db, session, reason)


def refresh(db: Session, refresh_token: str | None) -> tuple[User, IssuedTokens]:
    """refresh 회전. 한 트랜잭션에서 SELECT … FOR UPDATE 로 처리한다."""
    if not refresh_token:
        raise session_expired()
    now = now_kst()
    begin_locking(db)  # 잠금 읽기로 트랜잭션을 시작(스냅샷 1020 방지)
    token = db.execute(
        select(AuthToken)
        .where(AuthToken.token_hash == token_hash(refresh_token), AuthToken.token_type == REFRESH)
        .with_for_update()
    ).scalar_one_or_none()
    if token is None:
        db.rollback()
        raise session_expired()
    session = db.execute(select(AuthSession).where(AuthSession.id == token.session_id).with_for_update()).scalar_one()
    user = db.get(User, session.user_id)
    if token.expires_at <= now or token.revoked_at is not None or session.revoked_at is not None:
        db.rollback()
        raise session_expired()
    if user is None or user.status != STATUS_ACTIVE:
        if user is not None:
            revoke_user_sessions(db, user.id, "DEACTIVATED")
            db.commit()
        else:
            db.rollback()
        raise session_expired()
    if token.used_at is not None:
        # 이미 사용된 refresh token 재사용 → 로그인 묶음 전체 폐기
        revoke_session(db, session, "REUSE_DETECTED")
        db.commit()
        raise session_expired()

    token.used_at = now
    db.execute(
        update(AuthToken)
        .where(
            AuthToken.session_id == session.id,
            AuthToken.token_type == ACCESS,
            AuthToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    session.last_refreshed_at = now
    tokens = _issue_tokens(db, session)
    db.commit()
    return user, tokens
