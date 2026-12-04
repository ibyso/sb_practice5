"""인증 쿠키 설정·삭제 (docs/01_auth.md 2절)."""

from starlette.responses import Response

from app.core.settings import get_settings

ACCESS_COOKIE = "session_token"
REFRESH_COOKIE = "refresh_token"
ACCESS_PATH = "/api"
REFRESH_PATH = "/api/auth"


def set_auth_cookies(response: Response, access_token: str, refresh_token: str) -> None:
    s = get_settings()
    response.set_cookie(
        ACCESS_COOKIE,
        access_token,
        max_age=s.access_token_minutes * 60,
        path=ACCESS_PATH,
        secure=s.cookie_secure,
        httponly=True,
        samesite="lax",
    )
    response.set_cookie(
        REFRESH_COOKIE,
        refresh_token,
        max_age=s.refresh_idle_minutes * 60,
        path=REFRESH_PATH,
        secure=s.cookie_secure,
        httponly=True,
        samesite="strict",
    )


def clear_auth_cookies(response: Response) -> None:
    s = get_settings()
    response.delete_cookie(ACCESS_COOKIE, path=ACCESS_PATH, secure=s.cookie_secure, httponly=True, samesite="lax")
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_PATH, secure=s.cookie_secure, httponly=True, samesite="strict")
