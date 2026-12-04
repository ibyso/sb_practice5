"""관리자 회원 관리 (docs/03_members.md, D-033·D-036·D-057)."""

import json

import pytest
from sqlalchemy import select

from app.models import Delegation, PermissionChangeLog, User
from tests.conftest import PW, sql

M = "/api/admin/members"
DELEG = "/api/admin/delegations"
FN = "/api/admin/permissions/function"


@pytest.fixture
def users(make_user):
    """역할별 사용자 생성. 반환 {login_id: id}."""
    return {
        "sup_a": make_user("sup_a", role="SUPER_ADMIN"),
        "mid_a": make_user("mid_a", role="MID_ADMIN"),
        "mid_b": make_user("mid_b", role="MID_ADMIN"),
        "adm_a": make_user("adm_a", role="ADMIN"),
        "adm_b": make_user("adm_b", role="ADMIN"),
        "usr_a": make_user("usr_a", role="USER"),
    }


def code_of(r):
    return r.json().get("code")


def new_member(login_id="new_user", **kw):
    body = {
        "login_id": login_id,
        "display_name": "신규 회원",
        "email": f"{login_id}@example.com",
        "phone": "010-1234-5678",
        "password": PW,
        "password_confirm": PW,
    }
    body.update(kw)
    return body


# ---- 목록 ----
def test_list_search_filter_sort_page(login, users, clean_db):
    sql(clean_db, "UPDATE users SET display_name='특별 회원' WHERE id=:i", i=users["usr_a"])
    adm = login("adm_a")  # ADMIN 도 view 권한이 있으면 전체 회원 조회(D-036)
    r = adm.get(M)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 6 and body["page"] == 1 and body["size"] == 20
    # 기본 정렬 created_at desc (같은 초면 id desc)
    ids = [int(i["id"]) for i in body["items"]]
    assert ids == sorted(ids, reverse=True)
    item = next(i for i in body["items"] if i["login_id"] == "sup_a")
    assert set(item) == {"id", "login_id", "display_name", "email", "role_code", "role_name", "status",
                         "signup_source", "created_at"}
    assert isinstance(item["id"], str)
    # q: login_id 부분 일치
    r = adm.get(M, params={"q": "mid"})
    assert sorted(i["login_id"] for i in r.json()["items"]) == ["mid_a", "mid_b"]
    # q: display_name 부분 일치
    r = adm.get(M, params={"q": "특별"})
    assert [i["login_id"] for i in r.json()["items"]] == ["usr_a"]
    # q 의 LIKE 특수문자는 문자 그대로
    assert adm.get(M, params={"q": "%"}).json()["total"] == 0
    # role_code·status 필터
    r = adm.get(M, params={"role_code": "ADMIN"})
    assert sorted(i["login_id"] for i in r.json()["items"]) == ["adm_a", "adm_b"]
    sql(clean_db, "UPDATE users SET status='INACTIVE' WHERE id=:i", i=users["adm_b"])
    r = adm.get(M, params={"status": "INACTIVE"})
    assert [i["login_id"] for i in r.json()["items"]] == ["adm_b"]
    r = adm.get(M, params={"role_code": "ADMIN", "status": "ACTIVE"})
    assert [i["login_id"] for i in r.json()["items"]] == ["adm_a"]
    # 정렬
    r = adm.get(M, params={"sort": "login_id,asc"})
    logins = [i["login_id"] for i in r.json()["items"]]
    assert logins == sorted(logins)
    r = adm.get(M, params={"sort": "display_name,desc"})
    names = [i["display_name"] for i in r.json()["items"]]
    assert names == sorted(names, reverse=True)
    # 페이지
    r = adm.get(M, params={"sort": "login_id,asc", "page": 2, "size": 2})
    assert r.json()["total"] == 6 and r.json()["page"] == 2 and r.json()["size"] == 2
    assert [i["login_id"] for i in r.json()["items"]] == logins[2:4]


@pytest.mark.parametrize(
    "params",
    [
        {"sort": "password_hash,asc"},
        {"sort": "login_id,up"},
        {"sort": "login_id"},
        {"role_code": "GOD"},
        {"status": "DELETED"},
        {"size": 101},
        {"page": 0},
    ],
)
def test_list_invalid_params_400(login, users, params):
    r = login("adm_a").get(M, params=params)
    assert r.status_code == 400 and code_of(r) == "VALIDATION_ERROR"


def test_list_requires_view(login, users):
    r = login("usr_a").get(M)
    assert r.status_code == 403 and code_of(r) == "MENU_FORBIDDEN"


# ---- 상세 ----
def test_detail_and_404(login, users):
    sup = login("sup_a")
    r = sup.get(f"{M}/{users['usr_a']}")
    assert r.status_code == 200
    d = r.json()
    for k in ("id", "login_id", "display_name", "email", "phone", "role_code", "role_name", "status",
              "signup_source", "created_at", "created_by_login_id", "can_update", "can_change_status",
              "can_change_role", "assignable_roles"):
        assert k in d
    assert d["created_by_login_id"] is None
    r = sup.get(f"{M}/999999")
    assert r.status_code == 404 and code_of(r) == "NOT_FOUND"
    r = sup.get(f"{M}/999999/logs")
    assert r.status_code == 404 and code_of(r) == "NOT_FOUND"


# ---- 등록 ----
def test_create_by_admin_and_mid(login, users, db):
    for actor in ("adm_a", "mid_a"):
        c = login(actor)
        login_id = f"made_by_{actor}"
        r = c.post(M, json=new_member(login_id=f"  {login_id.upper()} ", email=f" {login_id.upper()}@Example.com "))
        assert r.status_code == 201, r.text
        d = r.json()
        assert d["login_id"] == login_id and d["email"] == f"{login_id}@example.com"
        assert d["phone"] == "01012345678"
        assert d["role_code"] == "USER" and d["signup_source"] == "ADMIN" and d["status"] == "ACTIVE"
        assert d["created_by_login_id"] == actor
        db.rollback()  # 테스트 세션의 이전 스냅샷 종료(REPEATABLE READ)
        u = db.execute(select(User).where(User.login_id == login_id)).scalar_one()
        assert u.created_by == users[actor]
        # 등록된 회원은 로그인 가능
        login(login_id)


@pytest.mark.parametrize(
    "override, code, field",
    [
        ({"login_id": "1abc"}, "VALIDATION_ERROR", "login_id"),
        ({"display_name": "   "}, "VALIDATION_ERROR", "display_name"),
        ({"email": "not-an-email"}, "VALIDATION_ERROR", "email"),
        ({"phone": "12-34"}, "VALIDATION_ERROR", "phone"),
        ({"password": "short", "password_confirm": "short"}, "VALIDATION_ERROR", "password"),
        ({"password_confirm": PW + "x"}, "PASSWORD_MISMATCH", "password_confirm"),
        ({"role_code": "SUPER_ADMIN"}, "VALIDATION_ERROR", None),  # 허용 필드 외
    ],
)
def test_create_validation_400(login, users, override, code, field):
    r = login("adm_a").post(M, json=new_member(**override))
    assert r.status_code == 400 and code_of(r) == code, r.text
    if field:
        assert r.json()["field"] == field


def test_create_duplicate_409(login, users):
    adm = login("adm_a")
    r = adm.post(M, json=new_member(login_id="usr_a", email="other@example.com"))
    assert r.status_code == 409 and code_of(r) == "DUPLICATE_LOGIN_ID"
    r = adm.post(M, json=new_member(login_id="other_one", email="USR_A@example.com"))
    assert r.status_code == 409 and code_of(r) == "DUPLICATE_EMAIL"


def test_create_requires_create_function(login, users):
    r = login("usr_a").post(M, json=new_member())
    assert r.status_code == 403


# ---- 수정 ----
def test_update_allowed_fields_and_duplicate_email(login, users):
    mid = login("mid_a")
    url = f"{M}/{users['adm_a']}"
    r = mid.patch(url, json={"display_name": " 새 이름 ", "phone": ""})
    assert r.status_code == 200
    assert r.json()["display_name"] == "새 이름" and r.json()["phone"] is None
    assert r.json()["can_update"] is True
    r = mid.patch(url, json={"display_name": "x", "role_code": "USER"})
    assert r.status_code == 400 and code_of(r) == "VALIDATION_ERROR"
    r = mid.patch(url, json={"password": PW})
    assert r.status_code == 400 and code_of(r) == "VALIDATION_ERROR"
    r = mid.patch(url, json={"email": "usr_a@example.com"})
    assert r.status_code == 409 and code_of(r) == "DUPLICATE_EMAIL"
    r = mid.patch(f"{M}/999999", json={"display_name": "x"})
    assert r.status_code == 404


# ---- 범위 ----
def test_scope_forbidden_same_or_higher(login, users):
    mid = login("mid_a")
    for target in ("mid_b", "sup_a", "mid_a"):  # 동급·상위·자기 자신
        tid = users[target]
        r = mid.patch(f"{M}/{tid}", json={"display_name": "x"})
        assert r.status_code == 403 and code_of(r) == "SCOPE_FORBIDDEN", target
        r = mid.put(f"{M}/{tid}/status", json={"status": "INACTIVE"})
        assert r.status_code == 403 and code_of(r) == "SCOPE_FORBIDDEN", target
        r = mid.put(f"{M}/{tid}/role", json={"role_code": "USER"})
        assert r.status_code == 403 and code_of(r) == "SCOPE_FORBIDDEN", target
    # 새 역할이 행위자와 동급·상위
    for role in ("MID_ADMIN", "SUPER_ADMIN"):
        r = mid.put(f"{M}/{users['adm_a']}/role", json={"role_code": role})
        assert r.status_code == 403 and code_of(r) == "SCOPE_FORBIDDEN", role
    r = mid.put(f"{M}/{users['adm_a']}/role", json={"role_code": "GOD"})
    assert r.status_code == 400 and code_of(r) == "VALIDATION_ERROR"
    # 하위 대상·하위 역할은 성공, 응답은 갱신된 MemberDetail
    r = mid.put(f"{M}/{users['adm_a']}/role", json={"role_code": "USER"})
    assert r.status_code == 200 and r.json()["role_code"] == "USER" and "assignable_roles" in r.json()
    r = mid.put(f"{M}/{users['usr_a']}/status", json={"status": "INACTIVE"})
    assert r.status_code == 200 and r.json()["status"] == "INACTIVE" and "can_update" in r.json()
    r = mid.put(f"{M}/{users['usr_a']}/status", json={"status": "DELETED"})
    assert r.status_code == 400
    # 상태·역할 변경은 범위 판정 전에 실패해도 데이터 미변경
    assert login("sup_a").get(f"{M}/{users['mid_b']}").json()["status"] == "ACTIVE"


def test_super_can_change_other_super_but_not_update_profile(login, users, make_user):
    sup_b = make_user("sup_b", role="SUPER_ADMIN")
    sup = login("sup_a")
    r = sup.patch(f"{M}/{sup_b}", json={"display_name": "x"})
    assert r.status_code == 403 and code_of(r) == "SCOPE_FORBIDDEN"
    assert sup.put(f"{M}/{sup_b}/status", json={"status": "INACTIVE"}).status_code == 200
    assert sup.put(f"{M}/{sup_b}/status", json={"status": "ACTIVE"}).status_code == 200
    r = sup.put(f"{M}/{sup_b}/role", json={"role_code": "MID_ADMIN"})
    assert r.status_code == 200 and r.json()["role_code"] == "MID_ADMIN"
    # SUPER 는 SUPER 역할 지정 가능
    r = sup.put(f"{M}/{sup_b}/role", json={"role_code": "SUPER_ADMIN"})
    assert r.status_code == 200 and r.json()["role_code"] == "SUPER_ADMIN"


# ---- 마지막 활성 최고관리자 ----
def test_last_super_admin_409(login, users, make_user):
    sup = login("sup_a")
    me = users["sup_a"]
    r = sup.put(f"{M}/{me}/status", json={"status": "INACTIVE"})
    assert r.status_code == 409 and code_of(r) == "LAST_SUPER_ADMIN"
    r = sup.put(f"{M}/{me}/role", json={"role_code": "MID_ADMIN"})
    assert r.status_code == 409 and code_of(r) == "LAST_SUPER_ADMIN"
    # 비활성 SUPER 는 인원에 포함되지 않음
    make_user("sup_off", role="SUPER_ADMIN", status="INACTIVE")
    r = sup.put(f"{M}/{me}/status", json={"status": "INACTIVE"})
    assert r.status_code == 409 and code_of(r) == "LAST_SUPER_ADMIN"
    # SUPER 2명이면 성공
    sup_b = make_user("sup_b", role="SUPER_ADMIN")
    r = sup.put(f"{M}/{sup_b}/role", json={"role_code": "MID_ADMIN"})
    assert r.status_code == 200
    sup.put(f"{M}/{sup_b}/role", json={"role_code": "SUPER_ADMIN"})
    r = sup.put(f"{M}/{me}/status", json={"status": "INACTIVE"})
    assert r.status_code == 200
    # 자기 자신을 비활성화하면 자기 세션도 폐기됨 → sup_b 는 이제 마지막
    sup_b_c = login("sup_b")
    r = sup_b_c.put(f"{M}/{sup_b}/status", json={"status": "INACTIVE"})
    assert r.status_code == 409 and code_of(r) == "LAST_SUPER_ADMIN"


# ---- 비활성화·재활성화와 세션 ----
def test_deactivate_revokes_sessions_and_reactivate(login, users, app):
    from fastapi.testclient import TestClient

    target = login("adm_a")
    target2 = login("adm_a")  # 다른 브라우저 세션
    assert target.get("/api/auth/me").status_code == 200
    mid = login("mid_a")
    assert mid.put(f"{M}/{users['adm_a']}/status", json={"status": "INACTIVE"}).status_code == 200
    assert target.get("/api/auth/me").status_code == 401
    assert target2.get("/api/auth/me").status_code == 401
    assert target.post("/api/auth/refresh").status_code == 401
    with TestClient(app) as c:
        r = c.post("/api/auth/login", json={"login_id": "adm_a", "password": PW})
        assert r.status_code == 401 and code_of(r) == "LOGIN_FAILED"
    # 다른 회원 세션은 영향 없음
    assert mid.get("/api/auth/me").status_code == 200
    assert mid.put(f"{M}/{users['adm_a']}/status", json={"status": "ACTIVE"}).status_code == 200
    assert login("adm_a").get("/api/auth/me").status_code == 200


# ---- 변경 기록 ----
def test_change_logs_four_actions_without_password(login, users):
    mid = login("mid_a")
    r = mid.post(M, json=new_member(login_id="log_target"))
    uid = r.json()["id"]
    assert mid.patch(f"{M}/{uid}", json={"display_name": "바뀐 이름"}).status_code == 200
    assert mid.patch(f"{M}/{uid}", json={"display_name": "바뀐 이름"}).status_code == 200  # 변경 없음 → 기록 없음
    assert mid.put(f"{M}/{uid}/status", json={"status": "INACTIVE"}).status_code == 200
    assert mid.put(f"{M}/{uid}/role", json={"role_code": "ADMIN"}).status_code == 200
    r = login("adm_b").get(f"{M}/{uid}/logs")
    assert r.status_code == 200
    page = r.json()
    assert page["total"] == 4
    items = page["items"]
    assert [i["action"] for i in items] == ["ROLE", "STATUS", "UPDATE", "CREATE"]
    assert all(i["actor_login_id"] == "mid_a" for i in items)
    for i in items:
        assert set(i) == {"action", "actor_login_id", "before_value", "after_value", "created_at"}
        for v in (i["before_value"], i["after_value"]):
            if v is not None:
                assert "password" not in v and "hash" not in v and PW not in v
                json.loads(v)
    create = items[3]
    assert create["before_value"] is None and json.loads(create["after_value"])["login_id"] == "log_target"
    assert json.loads(items[2]["before_value"]) == {"display_name": "신규 회원"}
    assert json.loads(items[2]["after_value"]) == {"display_name": "바뀐 이름"}
    assert json.loads(items[1]["after_value"]) == {"status": "INACTIVE"}
    assert json.loads(items[0]["before_value"]) == {"role_code": "USER"}
    assert json.loads(items[0]["after_value"]) == {"role_code": "ADMIN"}
    r = login("adm_b").get(f"{M}/{uid}/logs", params={"page": 2, "size": 3})
    assert [i["action"] for i in r.json()["items"]] == ["CREATE"]


def test_role_change_not_logged_in_permission_logs_except_undelegate(login, users, db):
    sup = login("sup_a")
    assert sup.put(f"{M}/{users['usr_a']}/role", json={"role_code": "ADMIN"}).status_code == 200
    assert db.execute(select(PermissionChangeLog)).scalars().all() == []


# ---- can_* / assignable_roles ----
ALL_ROLES = ["SUPER_ADMIN", "MID_ADMIN", "ADMIN", "USER"]


@pytest.mark.parametrize(
    "actor, target, expect",
    [
        ("sup_a", "mid_a", (True, True, True, ALL_ROLES)),
        ("sup_a", "usr_a", (True, True, True, ALL_ROLES)),
        ("sup_a", "sup_a", (False, True, True, ALL_ROLES)),
        ("mid_a", "adm_a", (True, True, True, ["ADMIN", "USER"])),
        ("mid_a", "usr_a", (True, True, True, ["ADMIN", "USER"])),
        ("mid_a", "mid_b", (False, False, False, [])),
        ("mid_a", "sup_a", (False, False, False, [])),
        ("adm_a", "usr_a", (False, False, False, [])),  # ADMIN 은 view·create 만
        ("adm_a", "adm_b", (False, False, False, [])),
    ],
)
def test_can_flags_match_actual(login, users, actor, target, expect):
    c = login(actor)
    d = c.get(f"{M}/{users[target]}").json()
    can_update, can_status, can_role, roles = expect
    assert (d["can_update"], d["can_change_status"], d["can_change_role"]) == (can_update, can_status, can_role)
    assert d["assignable_roles"] == roles
    # 실제 허용 여부와 일치(데이터를 바꾸지 않는 요청으로 확인: 같은 값 재지정)
    r = c.patch(f"{M}/{users[target]}", json={"display_name": d["display_name"]})
    assert (r.status_code == 200) == can_update
    r = c.put(f"{M}/{users[target]}/status", json={"status": d["status"]})
    assert (r.status_code == 200) == can_status
    r = c.put(f"{M}/{users[target]}/role", json={"role_code": d["role_code"]})
    assert (r.status_code == 200) == can_role
    for role in ALL_ROLES:
        if role == d["role_code"] or not can_role:
            continue
        # 허용 목록 밖 역할은 403
        if role not in roles:
            r = c.put(f"{M}/{users[target]}/role", json={"role_code": role})
            assert r.status_code == 403 and code_of(r) == "SCOPE_FORBIDDEN"


# ---- D-057 ----
def test_role_change_revokes_received_delegations(login, users, db):
    from app.services import permissions as perm

    sup = login("sup_a")
    d1 = sup.post(DELEG, json={"grantee_user_id": str(users["mid_a"]), "target_role_code": "USER",
                               "menu_code": "DASHBOARD", "function_code": "view"}).json()["id"]
    d2 = sup.post(DELEG, json={"grantee_user_id": str(users["mid_a"]), "target_role_code": "ADMIN",
                               "menu_code": "DASHBOARD", "function_code": None}).json()["id"]
    mid = login("mid_a")
    # MID 가 ADMIN 에게 재위임
    r = mid.post(DELEG, json={"grantee_user_id": str(users["adm_a"]), "target_role_code": "USER",
                              "menu_code": "DASHBOARD", "function_code": "view"})
    assert r.status_code == 201
    d3 = r.json()["id"]
    adm = login("adm_a")
    body_user = {"role_code": "USER", "menu_code": "DASHBOARD", "function_code": "view", "granted": True}
    assert adm.put(FN, json=body_user).status_code == 200

    # MID → ADMIN 역할 변경: 받은 위임 해제 + UNDELEGATE 기록
    assert sup.put(f"{M}/{users['mid_a']}/role", json={"role_code": "ADMIN"}).status_code == 200
    db.expire_all()
    for did in (d1, d2):
        d = db.get(Delegation, int(did))
        assert d.is_active is False and d.revoked_by == users["sup_a"] and d.revoked_at is not None
    logs = db.execute(select(PermissionChangeLog).where(PermissionChangeLog.action == "UNDELEGATE")).scalars().all()
    assert len(logs) == 2
    assert {lg.target_user_id for lg in logs} == {users["mid_a"]}
    assert {lg.actor_user_id for lg in logs} == {users["sup_a"]}
    # 그 MID 가 내준 ADMIN 위임은 행은 그대로지만 판정상 무효(D-058)
    d = db.get(Delegation, int(d3))
    assert d.is_active is True
    assert perm.effective_delegations(db, db.get(User, users["adm_a"])) == set()
    r = adm.put(FN, json=body_user)
    assert r.status_code == 403 and code_of(r) == "SCOPE_FORBIDDEN"

    # 역할을 되돌려도 위임은 복원되지 않음
    assert sup.put(f"{M}/{users['mid_a']}/role", json={"role_code": "MID_ADMIN"}).status_code == 200
    db.expire_all()
    assert perm.effective_delegations(db, db.get(User, users["mid_a"])) == set()
    assert perm.effective_delegations(db, db.get(User, users["adm_a"])) == set()
    r = adm.put(FN, json=body_user)
    assert r.status_code == 403 and code_of(r) == "SCOPE_FORBIDDEN"
    # 이미 해제된 위임에 대해 중복 기록 없음
    logs = db.execute(select(PermissionChangeLog).where(PermissionChangeLog.action == "UNDELEGATE")).scalars().all()
    assert len(logs) == 2


def test_role_change_same_role_keeps_delegations(login, users, db):
    sup = login("sup_a")
    did = sup.post(DELEG, json={"grantee_user_id": str(users["mid_a"]), "target_role_code": "USER",
                                "menu_code": "DASHBOARD", "function_code": "view"}).json()["id"]
    assert sup.put(f"{M}/{users['mid_a']}/role", json={"role_code": "MID_ADMIN"}).status_code == 200
    db.expire_all()
    assert db.get(Delegation, int(did)).is_active is True


# ---- 실행권 회수·CSRF ----
def test_function_revoked_and_csrf(login, users):
    sup, mid = login("sup_a"), login("mid_a")
    for fn in ("update", "status", "create"):
        r = sup.put(FN, json={"role_code": "MID_ADMIN", "menu_code": "ADMIN_MEMBERS", "function_code": fn,
                              "granted": False})
        assert r.status_code == 200
    target = users["usr_a"]
    r = mid.patch(f"{M}/{target}", json={"display_name": "x"})
    assert r.status_code == 403 and code_of(r) == "FUNCTION_FORBIDDEN"
    r = mid.put(f"{M}/{target}/status", json={"status": "INACTIVE"})
    assert r.status_code == 403 and code_of(r) == "FUNCTION_FORBIDDEN"
    r = mid.put(f"{M}/{target}/role", json={"role_code": "ADMIN"})
    assert r.status_code == 403 and code_of(r) == "FUNCTION_FORBIDDEN"
    r = mid.post(M, json=new_member())
    assert r.status_code == 403 and code_of(r) == "FUNCTION_FORBIDDEN"
    d = mid.get(f"{M}/{target}").json()
    assert (d["can_update"], d["can_change_status"], d["can_change_role"], d["assignable_roles"]) == (
        False, False, False, [])
    # CSRF 헤더 없음 → 403
    del sup.headers["X-CSRF-Token"]
    for method, url, body in (
        ("POST", M, new_member()),
        ("PATCH", f"{M}/{target}", {"display_name": "x"}),
        ("PUT", f"{M}/{target}/status", {"status": "INACTIVE"}),
        ("PUT", f"{M}/{target}/role", {"role_code": "ADMIN"}),
    ):
        r = sup.request(method, url, json=body)
        assert r.status_code == 403 and code_of(r) == "CSRF_INVALID", (method, url)


def test_no_delete_api(login, users):
    r = login("sup_a").delete(f"{M}/{users['usr_a']}")
    assert r.status_code == 405
