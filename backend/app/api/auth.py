"""인증 API (docs/01_auth.md 5절)."""

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.core.cookies import REFRESH_COOKIE, clear_auth_cookies, set_auth_cookies
from app.deps import AuthContext, check_origin, get_current_user, get_db, require_csrf
from app.schemas.auth import CsrfResponse, LoginRequest, MeResponse, SignupRequest, UserProfile
from app.services import auth as auth_service
from app.services import permissions as perm
from app.services import users as user_service

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _me_response(db: Session, user) -> MeResponse:
    return MeResponse(user=user_service.to_profile(user), menus=perm.menus_for_user(db, user))


@router.post("/signup", status_code=status.HTTP_201_CREATED, response_model=UserProfile)
def signup(body: SignupRequest, request: Request, db: Session = Depends(get_db)):
    check_origin(request)
    if body.password != body.password_confirm:
        raise user_service.password_mismatch("password_confirm")
    user = user_service.create_user(
        db,
        login_id=body.login_id,
        display_name=body.display_name,
        email=body.email,
        phone=body.phone,
        password=body.password,
        signup_source="SELF",
    )
    db.commit()
    return user_service.to_profile(user)


@router.post("/login", response_model=MeResponse)
def login(body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    check_origin(request)
    user, tokens = auth_service.login(db, body.login_id, body.password)
    set_auth_cookies(response, tokens.access, tokens.refresh)
    return _me_response(db, user)


@router.post("/refresh", response_model=MeResponse)
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    check_origin(request)
    user, tokens = auth_service.refresh(db, request.cookies.get(REFRESH_COOKIE))
    set_auth_cookies(response, tokens.access, tokens.refresh)
    return _me_response(db, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(ctx: AuthContext = Depends(require_csrf), db: Session = Depends(get_db)):
    auth_service.revoke_session(db, ctx.session, "LOGOUT")
    db.commit()
    resp = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_auth_cookies(resp)
    return resp


@router.get("/me", response_model=MeResponse)
def me(ctx: AuthContext = Depends(get_current_user), db: Session = Depends(get_db)):
    return _me_response(db, ctx.user)


@router.get("/csrf", response_model=CsrfResponse)
def csrf(response: Response, ctx: AuthContext = Depends(get_current_user)):
    response.headers["Cache-Control"] = "no-store"
    return CsrfResponse(csrf_token=ctx.session.csrf_token)
