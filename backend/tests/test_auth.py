"""인증·세션·CSRF·내 정보 (docs/01_auth.md)."""

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models import AuthSession, AuthToken, User
from tests.conftest import PW, sql

SIGNUP = {
    "login_id": "  Alice_01 ",
    "display_name": " 앨리스 ",
    "email": " Alice@Example.COM ",
    "phone": "010-1234 5678",
    "password": "  pass word 1234  ",
    "password_confirm": "  pass word 1234  ",
}


def test_signup_success_and_normalization(client, db):
    r = client.post("/api/auth/signup", json=SIGNUP)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["login_id"] == "alice_01"
    assert body["display_name"] == "앨리스"
    assert body["email"] == "alice@example.com"
    assert body["phone"] == "01012345678"
    assert body["role_code"] == "USER" and body["role_name"] == "사용자"
    assert body["signup_source"] == "SELF" and body["status"] == "ACTIVE"
    assert isinstance(body["id"], str)
    assert len(body["created_at"]) == 19 and body["created_at"][10] == " "
    assert "password" not in r.text and "hash" not in r.text
    # 비밀번호는 공백까지 가공하지 않는다
    assert client.post("/api/auth/login", json={"login_id": "alice_01", "password": "  pass word 1234  "}).status_code == 200
    r = client.post("/api/auth/login", json={"login_id": "alice_01", "password": "pass word 1234"})
    assert r.status_code == 401


def test_signup_duplicates(client):
    assert client.post("/api/auth/signup", json=SIGNUP).status_code == 201
    r = client.post("/api/auth/signup", json={**SIGNUP, "email": "other@example.com"})
    assert r.status_code == 409 and r.json()["code"] == "DUPLICATE_LOGIN_ID" and r.json()["field"] == "login_id"
    r = client.post("/api/auth/signup", json={**SIGNUP, "login_id": "bob_01", "email": "ALICE@example.com"})
    assert r.status_code == 409 and r.json()["code"] == "DUPLICATE_EMAIL" and r.json()["field"] == "email"


def test_signup_password_mismatch_and_format(client):
    r = client.post("/api/auth/signup", json={**SIGNUP, "password_confirm": "  pass word 1234"})
    assert r.status_code == 400
    assert r.json()["code"] == "PASSWORD_MISMATCH" and r.json()["field"] == "password_confirm"
    r = client.post("/api/auth/signup", json={**SIGNUP, "login_id": "ab"})
    assert r.status_code == 400 and r.json()["code"] == "VALIDATION_ERROR" and r.json()["field"] == "login_id"
    r = client.post("/api/auth/signup", json={**SIGNUP, "password": "x" * 129, "password_confirm": "x" * 129})
    assert r.status_code == 400 and r.json()["errors"][0]["code"] == "TOO_LONG"


def test_signup_origin_check(client):
    r = client.post("/api/auth/signup", json=SIGNUP, headers={"Origin": "http://evil.example"})
    assert r.status_code == 403 and r.json()["code"] == "ORIGIN_FORBIDDEN"
    r = client.post("/api/auth/signup", json=SIGNUP, headers={"Origin": "http://localhost:5173"})
    assert r.status_code == 201


def test_login_failure_same_message(client, make_user):
    make_user("active_u")
    make_user("inactive_u", status="INACTIVE")
    cases = [("nobody_x", PW), ("active_u", PW + "x"), ("inactive_u", PW)]
    bodies = []
    for login_id, pw in cases:
        r = client.post("/api/auth/login", json={"login_id": login_id, "password": pw})
        assert r.status_code == 401
        bodies.append(r.json())
    assert all(b["code"] == "LOGIN_FAILED" for b in bodies)
    assert len({b["message"] for b in bodies}) == 1


def test_login_sets_cookies_and_me(client, make_user):
    make_user("user_a")
    r = client.post("/api/auth/login", json={"login_id": " USER_A ", "password": PW})
    assert r.status_code == 200
    cookies = r.headers.get_list("set-cookie")
    access = next(c for c in cookies if c.startswith("session_token="))
    refresh = next(c for c in cookies if c.startswith("refresh_token="))
    # 만료 수치는 설정값에서 계산한다(기본 ACCESS 480분=28800초, REFRESH 1440분=86400초, .env 값이 있으면 그 값)
    s = get_settings()
    assert "HttpOnly" in access and "Path=/api" in access and "SameSite=lax" in access
    assert f"Max-Age={s.access_token_minutes * 60}" in access
    assert "HttpOnly" in refresh and "Path=/api/auth" in refresh and "SameSite=strict" in refresh
    assert f"Max-Age={s.refresh_idle_minutes * 60}" in refresh
    body = r.json()
    assert body["user"]["login_id"] == "user_a"
    assert [m["code"] for m in body["menus"]] == ["DASHBOARD", "STATIONS", "MY_REQUESTS"]
    assert body["menus"][1]["functions"] == ["view", "create"]
    assert "token" not in r.text.lower().replace("csrf", "")
    r = client.get("/api/auth/me")
    assert r.status_code == 200 and r.json()["user"]["login_id"] == "user_a"
    r = client.get("/api/auth/csrf")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"


def test_protected_401_codes(client, make_user, engine):
    make_user("user_a")
    assert client.get("/api/me").json()["code"] == "AUTH_REQUIRED"
    client.post("/api/auth/login", json={"login_id": "user_a", "password": PW})
    assert client.get("/api/me").status_code == 200
    sql(engine, "UPDATE auth_tokens SET expires_at = NOW() - INTERVAL 1 MINUTE WHERE token_type='ACCESS'")
    r = client.get("/api/me")
    assert r.status_code == 401 and r.json()["code"] == "TOKEN_EXPIRED"
    # 잘못된 토큰
    c2 = TestClient(client.app)
    c2.cookies.set("session_token", "garbage", path="/api")
    assert c2.get("/api/me").json()["code"] == "AUTH_REQUIRED"


def test_refresh_rotation_and_reuse(client, make_user, db, engine):
    make_user("user_a")
    client.post("/api/auth/login", json={"login_id": "user_a", "password": PW})
    old_refresh = client.cookies.get("refresh_token")
    old_access = client.cookies.get("session_token")
    r = client.post("/api/auth/refresh")
    assert r.status_code == 200, r.text
    assert r.json()["user"]["login_id"] == "user_a"
    new_refresh = client.cookies.get("refresh_token")
    assert new_refresh != old_refresh and client.cookies.get("session_token") != old_access
    assert client.get("/api/me").status_code == 200
    # 이전 access 는 폐기됨
    c_old = TestClient(client.app)
    c_old.cookies.set("session_token", old_access, path="/api")
    assert c_old.get("/api/me").status_code == 401
    # 사용된 refresh 재사용 → 세션 전체 폐기
    c_reuse = TestClient(client.app)
    c_reuse.cookies.set("refresh_token", old_refresh, path="/api/auth")
    r = c_reuse.post("/api/auth/refresh")
    assert r.status_code == 401 and r.json()["code"] == "SESSION_EXPIRED"
    assert any(c.startswith("refresh_token=") and "Max-Age=0" in c for c in r.headers.get_list("set-cookie"))
    session = db.execute(select(AuthSession)).scalar_one()
    assert session.revoked_at is not None and session.revoke_reason == "REUSE_DETECTED"
    # 정상 사용자 쪽 토큰도 더 이상 사용 불가
    assert client.get("/api/me").status_code == 401
    assert client.post("/api/auth/refresh").status_code == 401


def test_refresh_expired(client, make_user, engine):
    make_user("user_a")
    client.post("/api/auth/login", json={"login_id": "user_a", "password": PW})
    sql(engine, "UPDATE auth_tokens SET expires_at = NOW() - INTERVAL 1 SECOND WHERE token_type='REFRESH'")
    r = client.post("/api/auth/refresh")
    assert r.status_code == 401 and r.json()["code"] == "SESSION_EXPIRED"
    # 쿠키 없음
    c2 = TestClient(client.app)
    assert c2.post("/api/auth/refresh").json()["code"] == "SESSION_EXPIRED"


def test_logout(login, make_user, db):
    make_user("user_a")
    c = login("user_a")
    r = c.post("/api/auth/logout")
    assert r.status_code == 204
    assert any(x.startswith("session_token=") and "Max-Age=0" in x for x in r.headers.get_list("set-cookie"))
    s = db.execute(select(AuthSession)).scalar_one()
    assert s.revoke_reason == "LOGOUT"
    # 쿠키를 지워도 원 토큰으로 접근 불가 (쿠키 삭제가 반영돼 401)
    assert c.get("/api/me").status_code == 401


def test_logout_token_reuse_is_401(app, make_user):
    make_user("user_a")
    c = TestClient(app)
    c.post("/api/auth/login", json={"login_id": "user_a", "password": PW})
    access = c.cookies.get("session_token")
    csrf = c.get("/api/auth/csrf").json()["csrf_token"]
    assert c.post("/api/auth/logout", headers={"X-CSRF-Token": csrf}).status_code == 204
    c2 = TestClient(app)
    c2.cookies.set("session_token", access, path="/api")
    assert c2.get("/api/me").status_code == 401


def test_csrf(login, make_user, db):
    make_user("user_a")
    c1 = login("user_a")
    c2 = login("user_a")  # 같은 사용자의 다른 세션
    assert c1.csrf != c2.csrf
    # 정상 토큰 → 성공
    r = c1.patch("/api/me", json={"display_name": "새 이름"})
    assert r.status_code == 200 and r.json()["display_name"] == "새 이름"
    # 헤더 없음 → 403
    c1.headers.pop("X-CSRF-Token")
    r = c1.patch("/api/me", json={"display_name": "바뀌면 안 됨"})
    assert r.status_code == 403 and r.json()["code"] == "CSRF_INVALID"
    # 다른 세션 토큰 → 403, DB 값 유지
    r = c1.patch("/api/me", json={"display_name": "바뀌면 안 됨"}, headers={"X-CSRF-Token": c2.csrf})
    assert r.status_code == 403 and r.json()["code"] == "CSRF_INVALID"
    db.expire_all()
    assert db.execute(select(User.display_name).where(User.login_id == "user_a")).scalar_one() == "새 이름"


def test_me_update(login, make_user, db):
    make_user("user_a")
    make_user("user_b", email="taken@example.com")
    c = login("user_a")
    r = c.patch("/api/me", json={"display_name": "A", "role_code": "SUPER_ADMIN"})
    assert r.status_code == 400 and r.json()["field"] == "role_code"
    r = c.patch("/api/me", json={"email": " TAKEN@example.com "})
    assert r.status_code == 409 and r.json()["code"] == "DUPLICATE_EMAIL"
    r = c.patch("/api/me", json={"email": "New@Example.com", "phone": "010-9999-8888"})
    assert r.status_code == 200
    assert r.json()["email"] == "new@example.com" and r.json()["phone"] == "01099998888"
    r = c.patch("/api/me", json={"phone": ""})
    assert r.status_code == 200 and r.json()["phone"] is None
    r = c.patch("/api/me", json={"phone": "010-1"})
    assert r.status_code == 400 and r.json()["errors"][0]["code"] == "INVALID_FORMAT"
    r = c.get("/api/me")
    assert r.json()["email"] == "new@example.com" and r.json()["role_code"] == "USER"


def test_password_change(login, make_user, app):
    make_user("user_a")
    other = login("user_a")
    c = login("user_a")
    new_pw = " new password 99 "
    r = c.put("/api/me/password",
              json={"current_password": "wrong password!", "new_password": new_pw, "new_password_confirm": new_pw})
    assert r.status_code == 400 and r.json()["code"] == "CURRENT_PASSWORD_INVALID"
    assert r.json()["field"] == "current_password"
    r = c.put("/api/me/password",
              json={"current_password": PW, "new_password": new_pw, "new_password_confirm": new_pw + "x"})
    assert r.status_code == 400 and r.json()["code"] == "PASSWORD_MISMATCH"
    r = c.put("/api/me/password", json={"current_password": PW, "new_password": new_pw, "new_password_confirm": new_pw})
    assert r.status_code == 204
    assert c.get("/api/me").status_code == 200  # 현재 세션 유지
    assert other.get("/api/me").status_code == 401  # 다른 세션 폐기
    t = TestClient(app)
    assert t.post("/api/auth/login", json={"login_id": "user_a", "password": PW}).status_code == 401
    assert t.post("/api/auth/login", json={"login_id": "user_a", "password": new_pw}).status_code == 200


def test_inactive_user_session_401(login, make_user, engine, db):
    make_user("user_a")
    c = login("user_a")
    sql(engine, "UPDATE users SET status='INACTIVE' WHERE login_id='user_a'")
    r = c.get("/api/auth/me")
    assert r.status_code == 401 and r.json()["code"] == "AUTH_REQUIRED"
    s = db.execute(select(AuthSession)).scalar_one()
    assert s.revoke_reason == "DEACTIVATED"


def test_tokens_stored_as_hash(client, make_user, db):
    make_user("user_a")
    client.post("/api/auth/login", json={"login_id": "user_a", "password": PW})
    hashes = set(db.execute(select(AuthToken.token_hash)).scalars())
    assert client.cookies.get("session_token") not in hashes
    assert all(len(h) == 64 for h in hashes)


def test_seed_admin(db):
    from app.cli import seed_admin

    assert seed_admin(db, "root_admin", "root@example.com", "seed password 1") is True
    u = db.execute(select(User).where(User.login_id == "root_admin")).scalar_one()
    assert u.role_code == "SUPER_ADMIN" and u.signup_source == "SEED" and u.display_name == "최고관리자"
    old_hash = u.password_hash
    assert seed_admin(db, "root_admin", "x@example.com", "another password") is False
    db.expire_all()
    assert db.execute(select(User.password_hash).where(User.login_id == "root_admin")).scalar_one() == old_hash


# ---------------------------------------------------------------------------
# 2.2 보완 테스트
# ---------------------------------------------------------------------------
import hashlib  # noqa: E402
import logging  # noqa: E402

from app.core.settings import get_settings  # noqa: E402


def test_signup_format_errors(client):
    cases = [
        ({"login_id": "1abc"}, "login_id", "INVALID_FORMAT"),
        ({"login_id": "abc-def"}, "login_id", "INVALID_FORMAT"),
        ({"login_id": "a" * 21}, "login_id", "INVALID_FORMAT"),
        ({"display_name": "   "}, "display_name", "REQUIRED"),
        ({"display_name": "가" * 51}, "display_name", "TOO_LONG"),
        ({"email": "not-an-email"}, "email", "INVALID_FORMAT"),
        ({"email": "a" * 250 + "@ex.com"}, "email", "INVALID_FORMAT"),
        ({"phone": "010-12"}, "phone", "INVALID_FORMAT"),
        ({"phone": "010-abcd-5678"}, "phone", "INVALID_FORMAT"),
        ({"password": "short pw", "password_confirm": "short pw"}, "password", "TOO_SHORT"),
    ]
    for patch, field, code in cases:
        r = client.post("/api/auth/signup", json={**SIGNUP, **patch})
        assert r.status_code == 400, (patch, r.text)
        body = r.json()
        assert body["code"] == "VALIDATION_ERROR" and body["field"] == field, (patch, body)
        assert body["errors"][0]["code"] == code, (patch, body)
    # 허용 외 필드
    r = client.post("/api/auth/signup", json={**SIGNUP, "role_code": "SUPER_ADMIN"})
    assert r.status_code == 400 and r.json()["field"] == "role_code"
    # 어느 것도 저장되지 않음
    r = client.post("/api/auth/signup", json=SIGNUP)
    assert r.status_code == 201


def test_signup_phone_blank_is_null(client):
    r = client.post("/api/auth/signup", json={**SIGNUP, "phone": " - "})
    assert r.status_code == 201 and r.json()["phone"] is None
    r = client.post("/api/auth/signup", json={**SIGNUP, "login_id": "bob_01", "email": "bob@example.com", "phone": None})
    assert r.status_code == 201 and r.json()["phone"] is None
    payload = {k: v for k, v in SIGNUP.items() if k != "phone"}
    r = client.post("/api/auth/signup", json={**payload, "login_id": "carol_01", "email": "carol@example.com"})
    assert r.status_code == 201 and r.json()["phone"] is None


def test_signup_duplicate_login_id_case_insensitive(client):
    assert client.post("/api/auth/signup", json=SIGNUP).status_code == 201
    r = client.post("/api/auth/signup", json={**SIGNUP, "login_id": "ALICE_01", "email": "x@example.com"})
    assert r.status_code == 409 and r.json()["code"] == "DUPLICATE_LOGIN_ID"


def test_signup_password_not_trimmed_12_chars(client):
    # 앞뒤 공백 포함 12자(공백 제거 시 8자) → 그대로 통과해야 한다
    pw = "  abcdefgh  "
    assert len(pw) == 12
    r = client.post("/api/auth/signup", json={**SIGNUP, "password": pw, "password_confirm": pw})
    assert r.status_code == 201, r.text
    assert client.post("/api/auth/login", json={"login_id": "alice_01", "password": pw}).status_code == 200
    assert client.post("/api/auth/login", json={"login_id": "alice_01", "password": pw.strip()}).status_code == 401
    # 11자는 거부
    r = client.post(
        "/api/auth/signup",
        json={**SIGNUP, "login_id": "bob_01", "email": "b@example.com", "password": " abcdefgh  ", "password_confirm": " abcdefgh  "},
    )
    assert r.status_code == 400 and r.json()["errors"][0]["code"] == "TOO_SHORT"


def test_login_failure_identical_response(client, make_user):
    make_user("active_u")
    make_user("inactive_u", status="INACTIVE")
    bodies = []
    for login_id, pw in [("nobody_x", PW), ("active_u", "wrong password!!"), ("inactive_u", PW)]:
        r = client.post("/api/auth/login", json={"login_id": login_id, "password": pw})
        assert r.status_code == 401
        assert not r.headers.get_list("set-cookie")
        bodies.append(r.json())
    assert bodies[0] == bodies[1] == bodies[2]
    assert bodies[0]["message"] == "아이디 또는 비밀번호가 올바르지 않습니다."


def test_cookie_attributes_full(client, make_user):
    s = get_settings()
    make_user("user_a")
    for r in (
        client.post("/api/auth/login", json={"login_id": "user_a", "password": PW}),
        client.post("/api/auth/refresh"),
    ):
        assert r.status_code == 200
        cookies = r.headers.get_list("set-cookie")
        access = next(c for c in cookies if c.startswith("session_token="))
        refresh = next(c for c in cookies if c.startswith("refresh_token="))
        for c, path, same, age in (
            (access, "/api", "lax", s.access_token_minutes * 60),
            (refresh, "/api/auth", "strict", s.refresh_idle_minutes * 60),
        ):
            parts = [p.strip() for p in c.split(";")]
            assert f"Path={path}" in parts and f"SameSite={same}" in parts and "HttpOnly" in parts
            assert f"Max-Age={age}" in parts
            assert not any(p.lower().startswith("domain=") for p in parts)
            assert ("Secure" in parts) == s.cookie_secure
        # 토큰은 본문에 없다
        assert client.cookies.get("session_token") not in r.text
        assert client.cookies.get("refresh_token") not in r.text


def test_logout_cookie_deletion_attributes(login, make_user):
    make_user("user_a")
    c = login("user_a")
    r = c.post("/api/auth/logout")
    assert r.status_code == 204
    cookies = r.headers.get_list("set-cookie")
    access = next(x for x in cookies if x.startswith("session_token="))
    refresh = next(x for x in cookies if x.startswith("refresh_token="))
    assert "Max-Age=0" in access and "Path=/api" in [p.strip() for p in access.split(";")]
    assert "Max-Age=0" in refresh and "Path=/api/auth" in [p.strip() for p in refresh.split(";")]


def test_logout_requires_csrf(login, make_user, db):
    make_user("user_a")
    c = login("user_a")
    c.headers.pop("X-CSRF-Token")
    r = c.post("/api/auth/logout")
    assert r.status_code == 403 and r.json()["code"] == "CSRF_INVALID"
    assert db.execute(select(AuthSession.revoked_at)).scalar_one() is None
    assert c.get("/api/me").status_code == 200


def test_unauthenticated_mutation_is_401_before_csrf(client):
    # 인증 판정이 CSRF 보다 먼저
    r = client.patch("/api/me", json={"display_name": "x"})
    assert r.status_code == 401 and r.json()["code"] == "AUTH_REQUIRED"
    r = client.post("/api/auth/logout")
    assert r.status_code == 401 and r.json()["code"] == "AUTH_REQUIRED"


def test_refresh_rotation_db_state_and_csrf_unchanged(login, make_user, db):
    make_user("user_a")
    c = login("user_a")
    csrf_before = c.csrf
    old_refresh_hash = hashlib.sha256(c.cookies.get("refresh_token").encode()).hexdigest()
    sess_before = db.execute(select(AuthSession)).scalar_one()
    sess_id, refreshed_before = sess_before.id, sess_before.last_refreshed_at
    db.rollback()  # REPEATABLE READ 스냅샷을 끝내고 이후 변경을 새로 읽는다
    # 회전은 CSRF 헤더 없이 동작
    c.headers.pop("X-CSRF-Token")
    r = c.post("/api/auth/refresh")
    assert r.status_code == 200
    assert r.json()["menus"]
    old = db.execute(select(AuthToken).where(AuthToken.token_hash == old_refresh_hash)).scalar_one()
    assert old.used_at is not None
    accesses = db.execute(select(AuthToken).where(AuthToken.token_type == "ACCESS")).scalars().all()
    assert len(accesses) == 2 and sum(1 for t in accesses if t.revoked_at is None) == 1
    sess = db.execute(select(AuthSession)).scalar_one()
    assert sess.id == sess_id and sess.revoked_at is None
    assert sess.last_refreshed_at >= refreshed_before
    # CSRF 토큰은 refresh 로 바뀌지 않음
    assert c.get("/api/auth/csrf").json()["csrf_token"] == csrf_before


def test_token_expired_then_refresh_recovers(client, make_user, engine):
    make_user("user_a")
    client.post("/api/auth/login", json={"login_id": "user_a", "password": PW})
    sql(engine, "UPDATE auth_tokens SET expires_at = NOW() - INTERVAL 1 MINUTE WHERE token_type='ACCESS'")
    assert client.get("/api/auth/me").json()["code"] == "TOKEN_EXPIRED"
    assert client.post("/api/auth/refresh").status_code == 200
    assert client.get("/api/auth/me").status_code == 200


def test_refresh_expired_clears_cookies(client, make_user, engine):
    make_user("user_a")
    client.post("/api/auth/login", json={"login_id": "user_a", "password": PW})
    sql(engine, "UPDATE auth_tokens SET expires_at = NOW() - INTERVAL 1 SECOND WHERE token_type='REFRESH'")
    r = client.post("/api/auth/refresh")
    assert r.status_code == 401 and r.json()["code"] == "SESSION_EXPIRED"
    cookies = r.headers.get_list("set-cookie")
    assert any(x.startswith("session_token=") and "Max-Age=0" in x for x in cookies)
    assert any(x.startswith("refresh_token=") and "Max-Age=0" in x for x in cookies)


def test_refresh_after_logout_and_inactive_is_session_expired(login, make_user, engine, app):
    make_user("user_a")
    c = login("user_a")
    refresh = c.cookies.get("refresh_token")
    assert c.post("/api/auth/logout").status_code == 204
    t = TestClient(app)
    t.cookies.set("refresh_token", refresh, path="/api/auth")
    assert t.post("/api/auth/refresh").json()["code"] == "SESSION_EXPIRED"
    # 비활성 사용자
    c2 = login("user_a")
    sql(engine, "UPDATE users SET status='INACTIVE' WHERE login_id='user_a'")
    r = c2.post("/api/auth/refresh")
    assert r.status_code == 401 and r.json()["code"] == "SESSION_EXPIRED"


def test_origin_forbidden_login_refresh(client, make_user):
    make_user("user_a")
    bad = {"Origin": "http://evil.example"}
    r = client.post("/api/auth/login", json={"login_id": "user_a", "password": PW}, headers=bad)
    assert r.status_code == 403 and r.json()["code"] == "ORIGIN_FORBIDDEN"
    assert not r.headers.get_list("set-cookie")
    good = {"Origin": get_settings().frontend_origin}
    assert client.post("/api/auth/login", json={"login_id": "user_a", "password": PW}, headers=good).status_code == 200
    r = client.post("/api/auth/refresh", headers=bad)
    assert r.status_code == 403 and r.json()["code"] == "ORIGIN_FORBIDDEN"
    assert client.post("/api/auth/refresh", headers=good).status_code == 200


def test_csrf_on_password_change(login, make_user, db):
    make_user("user_a")
    c1 = login("user_a")
    c2 = login("user_a")
    old_hash = db.execute(select(User.password_hash)).scalar_one()
    new_pw = "brand new password"
    body = {"current_password": PW, "new_password": new_pw, "new_password_confirm": new_pw}
    r = c1.put("/api/me/password", json=body, headers={"X-CSRF-Token": c2.csrf})
    assert r.status_code == 403 and r.json()["code"] == "CSRF_INVALID"
    db.rollback()
    assert db.execute(select(User.password_hash)).scalar_one() == old_hash


def test_me_get_and_update_extra(login, make_user):
    make_user("user_a")
    c = login("user_a")
    r = c.get("/api/me")
    assert r.status_code == 200
    assert set(r.json()) == {
        "id", "login_id", "display_name", "email", "phone", "role_code", "role_name", "status", "signup_source", "created_at"
    }
    r = c.patch("/api/me", json={"display_name": None})
    assert r.status_code == 400 and r.json()["field"] == "display_name"
    r = c.patch("/api/me", json={"phone": "010-1111-2222"})
    assert r.json()["phone"] == "01011112222"
    r = c.patch("/api/me", json={"phone": None})
    assert r.status_code == 200 and r.json()["phone"] is None
    # 보내지 않은 필드는 유지
    r = c.patch("/api/me", json={"display_name": "  새 이름 "})
    assert r.json()["display_name"] == "새 이름" and r.json()["email"] == "user_a@example.com"


def test_menus_user_default_sorted(client, make_user, db):
    from app.models import Menu

    make_user("user_a")
    r = client.post("/api/auth/login", json={"login_id": "user_a", "password": PW})
    menus = r.json()["menus"]
    codes = [m["code"] for m in menus]
    assert codes == ["DASHBOARD", "STATIONS", "MY_REQUESTS"]
    orders = [m["sort_order"] for m in menus]
    assert orders == sorted(orders)
    db_orders = dict(db.execute(select(Menu.code, Menu.sort_order)).all())
    assert orders == [db_orders[c] for c in codes]
    assert set(menus[0]) == {"code", "name", "path", "area", "sort_order", "functions"}
    assert client.get("/api/auth/me").json()["menus"] == menus


def test_tokens_hash_is_sha256_of_cookie(client, make_user, db):
    make_user("user_a")
    client.post("/api/auth/login", json={"login_id": "user_a", "password": PW})
    hashes = set(db.execute(select(AuthToken.token_hash)).scalars())
    for name in ("session_token", "refresh_token"):
        raw = client.cookies.get(name)
        assert len(raw) >= 43
        assert hashlib.sha256(raw.encode()).hexdigest() in hashes
        assert raw not in hashes
    sess = db.execute(select(AuthSession)).scalar_one()
    assert len(sess.csrf_token) >= 43


def test_cmd_seed_admin_idempotent_no_password_output(db, monkeypatch, capsys):
    from app.cli import main

    pw = "seed secret password 1"
    monkeypatch.setenv("SEED_ADMIN_LOGIN_ID", "Root_Admin")
    monkeypatch.setenv("SEED_ADMIN_EMAIL", "Root@Example.com")
    monkeypatch.setenv("SEED_ADMIN_PASSWORD", pw)
    assert main(["seed-admin"]) == 0
    u = db.execute(select(User).where(User.login_id == "root_admin")).scalar_one()
    assert u.role_code == "SUPER_ADMIN" and u.email == "root@example.com"
    old_hash = u.password_hash
    monkeypatch.setenv("SEED_ADMIN_PASSWORD", "different password 2")
    db.rollback()
    assert main(["seed-admin"]) == 0
    assert db.execute(select(User.password_hash).where(User.login_id == "root_admin")).scalar_one() == old_hash
    assert db.execute(select(User).where(User.login_id == "root_admin")).scalar_one().email == "root@example.com"
    out = capsys.readouterr()
    assert pw not in out.out + out.err and "different password 2" not in out.out + out.err
    assert "이미 존재" in out.out


def test_no_password_in_responses_or_logs(client, make_user, caplog):
    caplog.set_level(logging.DEBUG)
    secret = "Sup3r secret pw!!"
    texts = []
    r = client.post("/api/auth/signup", json={**SIGNUP, "password": secret, "password_confirm": secret})
    texts.append(r.text)
    r = client.post("/api/auth/signup", json={**SIGNUP, "password": secret, "password_confirm": secret + "x"})
    texts.append(r.text)
    r = client.post("/api/auth/signup", json={**SIGNUP, "login_id": "bob_01", "password": secret * 10, "password_confirm": secret * 10})
    assert r.status_code == 400
    texts.append(r.text)
    texts.append(client.post("/api/auth/login", json={"login_id": "alice_01", "password": secret}).text)
    texts.append(client.post("/api/auth/login", json={"login_id": "alice_01", "password": secret + "x"}).text)
    csrf = client.get("/api/auth/csrf").json()["csrf_token"]
    new_pw = "Another secret pw 2"
    r = client.put(
        "/api/me/password",
        json={"current_password": secret + "zz", "new_password": new_pw, "new_password_confirm": new_pw},
        headers={"X-CSRF-Token": csrf},
    )
    assert r.status_code == 400
    texts.append(r.text)
    joined = "\n".join(texts) + "\n" + caplog.text
    assert secret not in joined and new_pw not in joined
    assert "$argon2" not in joined


def test_500_log_hides_sql_parameters(client, monkeypatch, caplog):
    """처리되지 않은 DB 오류(500)의 로그·응답에 SQL 파라미터가 남지 않는다(hide_parameters)."""
    from sqlalchemy import text

    from app.services import users as user_service

    marker = "SQL_PARAM_MARKER_7f3a9c"

    def _broken_email_taken(db, email, exclude_user_id=None):
        db.execute(text("SELECT id FROM no_such_table_x WHERE email = :p"), {"p": marker})
        return False

    monkeypatch.setattr(user_service, "email_taken", _broken_email_taken)
    caplog.set_level(logging.DEBUG)
    r = client.post("/api/auth/signup", json=SIGNUP)
    assert r.status_code == 500 and r.json()["code"] == "INTERNAL_ERROR" and r.json()["trace_id"]
    assert "no_such_table_x" in caplog.text  # 오류 상세는 로그에 남는다
    assert marker not in caplog.text and marker not in r.text


# ---------------------------------------------------------------------------
# 9.2 로그인·비밀번호 변경 경합 (독립 QA 3번)
# ---------------------------------------------------------------------------
import threading  # noqa: E402
import time  # noqa: E402


def _login_status(app, login_id: str, password: str) -> tuple[int, dict, TestClient]:
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"login_id": login_id, "password": password})
    return r.status_code, r.json(), c


def test_race_password_changed_during_login_verification(login, make_user, app, monkeypatch):
    """로그인이 예전 비밀번호를 검증한 직후, 저장 전에 비밀번호 변경이 커밋되면
    예전 비밀번호로 검증된 세션이 발급·잔존하면 안 된다."""
    from app.services import auth as auth_service

    make_user("user_a")
    changer = login("user_a")  # 비밀번호를 바꿀 기존 세션
    new_pw = "race new password 1"
    change_result: dict = {}
    original_verify = auth_service.verify_password
    fired = threading.Event()

    def _change_password():
        r = changer.put(
            "/api/me/password",
            json={"current_password": PW, "new_password": new_pw, "new_password_confirm": new_pw},
        )
        change_result["status"] = r.status_code

    def _verify_then_change(password, password_hash):
        ok = original_verify(password, password_hash)
        if not fired.is_set():
            fired.set()
            # 로그인의 비밀번호 검증과 세션 저장 사이에 비밀번호 변경을 끝까지 커밋시킨다
            t = threading.Thread(target=_change_password)
            t.start()
            t.join(timeout=30)
            assert not t.is_alive(), "비밀번호 변경이 로그인 검증 단계에서 막혀 끝나지 않았습니다."
        return ok

    monkeypatch.setattr(auth_service, "verify_password", _verify_then_change)
    status, body, c = _login_status(app, "user_a", PW)
    monkeypatch.setattr(auth_service, "verify_password", original_verify)

    assert change_result.get("status") == 204
    # 잠근 뒤 재확인에서 해시가 바뀐 것을 보고 기존과 같은 401 LOGIN_FAILED (세션 미발급)
    assert status == 401 and body["code"] == "LOGIN_FAILED", body
    assert body["message"] == "아이디 또는 비밀번호가 올바르지 않습니다."
    assert not c.cookies.get("session_token")
    # 새 비밀번호 로그인은 정상, 예전 비밀번호 로그인은 실패
    assert _login_status(app, "user_a", PW)[0] == 401
    assert _login_status(app, "user_a", new_pw)[0] == 200
    assert changer.get("/api/me").status_code == 200  # 변경한 세션은 유지


def test_race_login_during_password_change(login, make_user, app, monkeypatch):
    """비밀번호 변경이 진행 중(새 해시 계산 후 커밋 전)에 예전 비밀번호 로그인이 들어와도
    그 로그인 세션이 변경 커밋 뒤에 살아남으면 안 된다."""
    from app.api import me as me_api

    make_user("user_a")
    changer = login("user_a")
    new_pw = "race new password 2"
    login_result: dict = {}
    original_hash = me_api.hash_password
    threads: list[threading.Thread] = []

    def _login_old():
        login_result["value"] = _login_status(app, "user_a", PW)

    def _hash_then_wait(password):
        hashed = original_hash(password)
        # 변경 트랜잭션이 커밋되기 전에 예전 비밀번호 로그인을 시작시키고 진행할 시간을 준다
        t = threading.Thread(target=_login_old)
        threads.append(t)
        t.start()
        t.join(timeout=2.0)
        return hashed

    monkeypatch.setattr(me_api, "hash_password", _hash_then_wait)
    r = changer.put(
        "/api/me/password", json={"current_password": PW, "new_password": new_pw, "new_password_confirm": new_pw}
    )
    monkeypatch.setattr(me_api, "hash_password", original_hash)
    assert r.status_code == 204
    for t in threads:
        t.join(timeout=30)
        assert not t.is_alive()
    status, body, c = login_result["value"]
    # 로그인은 변경 커밋까지 사용자 행 잠금에서 기다린 뒤 바뀐 해시를 보고 401 (세션 미발급)
    assert status == 401 and body["code"] == "LOGIN_FAILED", body
    assert not c.cookies.get("session_token")
    assert changer.get("/api/me").status_code == 200
    assert _login_status(app, "user_a", new_pw)[0] == 200
