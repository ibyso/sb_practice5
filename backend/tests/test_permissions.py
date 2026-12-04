"""역할·메뉴·권한·위임 (docs/02_permissions.md 6~9절)."""

import re

import pytest
from sqlalchemy import select

from app.models import Delegation, PermissionChangeLog
from tests.conftest import sql

MA = "/api/admin/permissions/menu-access"
FN = "/api/admin/permissions/function"
MATRIX = "/api/admin/permissions/matrix"
DELEG = "/api/admin/delegations"
MENUS = "/api/admin/menus"
LOGS = "/api/admin/permissions/logs"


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


def delegate(c, grantee_id, target_role, menu, function=None):
    return c.post(
        DELEG,
        json={"grantee_user_id": str(grantee_id), "target_role_code": target_role, "menu_code": menu,
              "function_code": function},
    )


def me_menus(c):
    return {m["code"]: m["functions"] for m in c.get("/api/auth/me").json()["menus"]}


# ---- 6절: 판정 순서·기능/메뉴 회수·다음 요청부터 적용 ----
def test_revoke_update_only_view_ok_update_function_forbidden(login, users):
    sup, adm = login("sup_a"), login("adm_a")  # adm 은 회수 전에 로그인
    assert adm.put(MA, json={"role_code": "USER", "menu_code": "DASHBOARD", "granted": True}).status_code == 403
    r = sup.put(FN, json={"role_code": "ADMIN", "menu_code": "ADMIN_PERMISSIONS", "function_code": "update",
                          "granted": False})
    assert r.status_code == 200
    assert r.json()["functions"] == {"view": True, "update": False}
    # 다음 요청부터: 조회 200, 수정 403 FUNCTION_FORBIDDEN
    assert adm.get(MATRIX, params={"role_code": "USER"}).status_code == 200
    r = adm.put(MA, json={"role_code": "USER", "menu_code": "DASHBOARD", "granted": True})
    assert r.status_code == 403 and code_of(r) == "FUNCTION_FORBIDDEN"
    assert me_menus(adm)["ADMIN_PERMISSIONS"] == ["view"]


def test_revoke_menu_access_blocks_view_and_hides_menu(login, users):
    sup, adm = login("sup_a"), login("adm_a")
    assert adm.get("/api/admin/raw/files").status_code == 200
    assert "ADMIN_RAW" in me_menus(adm)
    r = sup.put(MA, json={"role_code": "ADMIN", "menu_code": "ADMIN_RAW", "granted": False})
    assert r.status_code == 200 and r.json()["menu_access"] is False
    r = adm.get("/api/admin/raw/files")
    assert r.status_code == 403 and code_of(r) == "MENU_FORBIDDEN"
    assert "ADMIN_RAW" not in me_menus(adm)
    # 다시 부여하면 다음 요청부터 허용
    assert sup.put(MA, json={"role_code": "ADMIN", "menu_code": "ADMIN_RAW", "granted": True}).status_code == 200
    assert adm.get("/api/admin/raw/files").status_code == 200


def test_menu_access_checked_before_function(login, users):
    """메뉴 접근권이 없으면 기능 실행권이 있어도 MENU_FORBIDDEN."""
    sup, adm = login("sup_a"), login("adm_a")
    sup.put(MA, json={"role_code": "ADMIN", "menu_code": "ADMIN_PERMISSIONS", "granted": False})
    r = adm.put(MA, json={"role_code": "USER", "menu_code": "DASHBOARD", "granted": True})
    assert r.status_code == 403 and code_of(r) == "MENU_FORBIDDEN"
    r = adm.get(MATRIX, params={"role_code": "USER"})
    assert r.status_code == 403 and code_of(r) == "MENU_FORBIDDEN"


def test_user_has_no_admin_menu(login, users):
    usr = login("usr_a")
    r = usr.get(MATRIX, params={"role_code": "USER"})
    assert r.status_code == 403 and code_of(r) == "MENU_FORBIDDEN"
    r = usr.get("/api/admin/members")
    assert r.status_code == 403 and code_of(r) == "MENU_FORBIDDEN"


def test_inactive_menu_blocks_super_and_admin_permissions_cannot_be_disabled(login, users):
    sup, adm = login("sup_a"), login("adm_a")
    assert sup.get("/api/admin/raw/files").status_code == 200
    r = sup.patch(f"{MENUS}/ADMIN_RAW", json={"is_active": False})
    assert r.status_code == 200 and r.json()["is_active"] is False
    for c in (sup, adm):
        r = c.get("/api/admin/raw/files")
        assert r.status_code == 403 and code_of(r) == "MENU_FORBIDDEN"
        assert "ADMIN_RAW" not in me_menus(c)
    # 메뉴 목록 API 에는 비활성 메뉴도 포함
    menus = {m["code"]: m for m in sup.get(MENUS).json()}
    assert menus["ADMIN_RAW"]["is_active"] is False
    # ADMIN_PERMISSIONS 비활성화 불가
    r = sup.patch(f"{MENUS}/ADMIN_PERMISSIONS", json={"is_active": False})
    assert r.status_code == 400 and code_of(r) == "VALIDATION_ERROR" and r.json()["field"] == "is_active"
    assert sup.get(MENUS).json()  # 여전히 접근 가능


def test_super_menus_all_active_with_all_functions(login, users):
    sup = login("sup_a")
    menus = sup.get("/api/auth/me").json()["menus"]
    assert [m["code"] for m in menus] == [
        "DASHBOARD", "STATIONS", "MY_REQUESTS", "ADMIN_MEMBERS", "ADMIN_PERMISSIONS", "ADMIN_RESULTS", "ADMIN_RAW",
        "ADMIN_REQUESTS",
    ]
    fm = {m["code"]: m["functions"] for m in menus}
    assert fm["ADMIN_MEMBERS"] == ["view", "create", "update", "status"]
    assert fm["ADMIN_RESULTS"] == ["view", "download", "apply"]


def test_admin_me_menus_match_initial_grants(login, users):
    fm = me_menus(login("adm_a"))
    assert fm == {
        "DASHBOARD": ["view"], "STATIONS": ["view", "create"], "MY_REQUESTS": ["view"],
        "ADMIN_MEMBERS": ["view", "create"], "ADMIN_PERMISSIONS": ["view", "update"], "ADMIN_RESULTS": ["view"],
        "ADMIN_RAW": ["view"], "ADMIN_REQUESTS": ["view", "update"],
    }


def test_csrf_required_for_permission_changes(login, users, db):
    sup = login("sup_a")
    sup.headers.pop("X-CSRF-Token")
    body = {"role_code": "USER", "menu_code": "DASHBOARD", "granted": False}
    for r in (
        sup.put(MA, json=body),
        sup.put(FN, json={**body, "function_code": "view"}),
        sup.patch(f"{MENUS}/DASHBOARD", json={"name": "x"}),
        delegate(sup, users["mid_a"], "ADMIN", "DASHBOARD"),
        sup.delete(f"{DELEG}/1"),
    ):
        assert r.status_code == 403 and code_of(r) == "CSRF_INVALID"
    assert db.execute(select(PermissionChangeLog)).first() is None
    # 인증 없음은 CSRF 보다 먼저 401
    from fastapi.testclient import TestClient

    with TestClient(sup.app) as anon:
        r = anon.put(MA, json=body)
        assert r.status_code == 401


# ---- 7절: 변경 범위 ----
@pytest.mark.parametrize(
    "actor,role",
    [
        ("sup_a", "SUPER_ADMIN"),
        ("mid_a", "MID_ADMIN"), ("mid_a", "SUPER_ADMIN"),
        ("adm_a", "ADMIN"), ("adm_a", "MID_ADMIN"), ("adm_a", "SUPER_ADMIN"),
    ],
)
def test_self_same_upper_role_scope_forbidden(login, users, actor, role):
    c = login(actor)
    r = c.put(MA, json={"role_code": role, "menu_code": "DASHBOARD", "granted": False})
    assert r.status_code == 403 and code_of(r) == "SCOPE_FORBIDDEN"
    r = c.put(FN, json={"role_code": role, "menu_code": "DASHBOARD", "function_code": "view", "granted": False})
    assert r.status_code == 403 and code_of(r) == "SCOPE_FORBIDDEN"


def test_super_can_change_lower_roles(login, users):
    sup = login("sup_a")
    for role in ("MID_ADMIN", "ADMIN", "USER"):
        r = sup.put(FN, json={"role_code": role, "menu_code": "DASHBOARD", "function_code": "view", "granted": False})
        assert r.status_code == 200 and r.json()["functions"]["view"] is False


def test_mid_without_delegation_forbidden_then_in_scope_ok(login, users, db):
    sup, mid = login("sup_a"), login("mid_a")
    body = {"role_code": "ADMIN", "menu_code": "ADMIN_RAW", "function_code": "view", "granted": False}
    r = mid.put(FN, json=body)
    assert r.status_code == 403 and code_of(r) == "SCOPE_FORBIDDEN"
    assert delegate(sup, users["mid_a"], "ADMIN", "ADMIN_RAW", "view").status_code == 201
    r = mid.put(FN, json=body)
    assert r.status_code == 200 and r.json()["functions"]["view"] is False
    # 같은 메뉴의 다른 기능·메뉴 접근권(function NULL)·다른 역할은 범위 밖
    r = mid.put(MA, json={"role_code": "ADMIN", "menu_code": "ADMIN_RAW", "granted": False})
    assert r.status_code == 403 and code_of(r) == "SCOPE_FORBIDDEN"
    r = mid.put(FN, json={**body, "role_code": "USER"})
    assert r.status_code == 403 and code_of(r) == "SCOPE_FORBIDDEN"
    # function NULL 위임 → 메뉴 접근권 변경 가능
    assert delegate(sup, users["mid_a"], "ADMIN", "ADMIN_RAW").status_code == 201
    r = mid.put(MA, json={"role_code": "ADMIN", "menu_code": "ADMIN_RAW", "granted": False})
    assert r.status_code == 200 and r.json()["menu_access"] is False


def test_out_of_scope_change_not_saved(login, users, db):
    mid = login("mid_a")
    mid.put(MA, json={"role_code": "USER", "menu_code": "DASHBOARD", "granted": False})
    assert sql(db.get_bind(), "SELECT COUNT(*) FROM role_menu_access WHERE role_code='USER' AND menu_code='DASHBOARD'"
               ).scalar_one() == 1
    assert db.execute(select(PermissionChangeLog)).first() is None


def test_function_not_in_menu_is_400(login, users):
    sup = login("sup_a")
    r = sup.put(FN, json={"role_code": "USER", "menu_code": "DASHBOARD", "function_code": "apply", "granted": True})
    assert r.status_code == 400 and r.json()["field"] == "function_code"
    r = delegate(sup, users["mid_a"], "ADMIN", "DASHBOARD", "apply")
    assert r.status_code == 400 and r.json()["field"] == "function_code"


def test_menu_patch_super_only(login, users, db):
    sup, mid, adm = login("sup_a"), login("mid_a"), login("adm_a")
    for c in (mid, adm):
        r = c.patch(f"{MENUS}/DASHBOARD", json={"name": "바꿈"})
        assert r.status_code == 403
    r = sup.patch(f"{MENUS}/DASHBOARD", json={"name": "홈", "sort_order": 5})
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"code", "name", "path", "area", "sort_order", "is_active", "available_functions",
                         "updated_at"}
    assert body["name"] == "홈" and body["sort_order"] == 5 and body["available_functions"] == ["view"]
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", body["updated_at"])  # 00_common 3절 형식
    log = db.execute(select(PermissionChangeLog)).scalar_one()
    assert log.action == "MENU_UPDATE" and log.menu_code == "DASHBOARD"
    for bad in ({"name": ""}, {"name": "x" * 51}, {"sort_order": -1}, {"sort_order": 10000}):
        assert sup.patch(f"{MENUS}/DASHBOARD", json=bad).status_code == 400


def test_menus_list_shape(login, users):
    adm = login("adm_a")
    r = adm.get(MENUS)
    assert r.status_code == 200 and isinstance(r.json(), list)
    orders = [m["sort_order"] for m in r.json()]
    assert orders == sorted(orders) and len(orders) == 8


# ---- 위임 ----
def test_mid_redelegation_rules(login, users):
    sup, mid = login("sup_a"), login("mid_a")
    # 자신에게 위임이 없으면 403
    r = delegate(mid, users["adm_a"], "USER", "DASHBOARD", "view")
    assert r.status_code == 403 and code_of(r) == "SCOPE_FORBIDDEN"
    assert delegate(sup, users["mid_a"], "USER", "DASHBOARD", "view").status_code == 201
    assert delegate(sup, users["mid_a"], "ADMIN", "DASHBOARD", "view").status_code == 201
    r = delegate(mid, users["adm_a"], "USER", "DASHBOARD", "view")
    assert r.status_code == 201 and r.json()["grantee"]["login_id"] == "adm_a"
    # 범위 밖: 다른 기능, target ADMIN, MID 에게, USER 에게
    for args in (
        (users["adm_b"], "USER", "DASHBOARD", None),
        (users["adm_b"], "USER", "STATIONS", "view"),
        (users["mid_b"], "USER", "DASHBOARD", "view"),
        (users["usr_a"], "USER", "DASHBOARD", "view"),
    ):
        r = delegate(mid, *args)
        assert r.status_code == 403 and code_of(r) == "SCOPE_FORBIDDEN", args
    # ADMIN 은 target 이 자기 역할 이상이면 받을 수 없음
    r = delegate(sup, users["adm_a"], "ADMIN", "DASHBOARD", "view")
    assert r.status_code == 403 and code_of(r) == "SCOPE_FORBIDDEN"
    # 재위임받은 ADMIN 은 USER 권한 변경 가능
    adm = login("adm_a")
    r = adm.put(FN, json={"role_code": "USER", "menu_code": "DASHBOARD", "function_code": "view", "granted": False})
    assert r.status_code == 200


def test_admin_cannot_delegate(login, users):
    adm = login("adm_a")
    r = delegate(adm, users["adm_b"], "USER", "DASHBOARD", "view")
    assert r.status_code == 403 and code_of(r) == "SCOPE_FORBIDDEN"


def test_duplicate_delegation_409(login, users):
    sup = login("sup_a")
    assert delegate(sup, users["mid_a"], "ADMIN", "DASHBOARD").status_code == 201
    r = delegate(sup, users["mid_a"], "ADMIN", "DASHBOARD")
    assert r.status_code == 409 and code_of(r) == "CONFLICT"
    # function 이 다르면 별개
    assert delegate(sup, users["mid_a"], "ADMIN", "DASHBOARD", "view").status_code == 201


def test_revoke_delegation_then_change_forbidden(login, users, db):
    sup, mid = login("sup_a"), login("mid_a")
    d_id = delegate(sup, users["mid_a"], "ADMIN", "DASHBOARD", "view").json()["id"]
    body = {"role_code": "ADMIN", "menu_code": "DASHBOARD", "function_code": "view", "granted": False}
    assert mid.put(FN, json=body).status_code == 200
    # 만든 사람(SUPER)이 아닌 MID 는 해제 불가
    r = mid.delete(f"{DELEG}/{d_id}")
    assert r.status_code == 403 and code_of(r) == "SCOPE_FORBIDDEN"
    assert sup.delete(f"{DELEG}/{d_id}").status_code == 204
    r = mid.put(FN, json={**body, "granted": True})
    assert r.status_code == 403 and code_of(r) == "SCOPE_FORBIDDEN"
    d = db.get(Delegation, int(d_id))
    assert d is not None and d.is_active is False and d.revoked_by == users["sup_a"] and d.revoked_at is not None
    # 해제 후 같은 위임 재생성 가능(유효 1건 규칙)
    assert delegate(sup, users["mid_a"], "ADMIN", "DASHBOARD", "view").status_code == 201


def test_redelegation_revoke_by_creator_mid(login, users):
    sup, mid = login("sup_a"), login("mid_a")
    delegate(sup, users["mid_a"], "USER", "DASHBOARD", "view")
    d_id = delegate(mid, users["adm_a"], "USER", "DASHBOARD", "view").json()["id"]
    r = login("mid_b").delete(f"{DELEG}/{d_id}")
    assert r.status_code == 403
    assert mid.delete(f"{DELEG}/{d_id}").status_code == 204


def test_grantee_inactive_or_role_change_invalidates_delegation(login, users, db):
    sup = login("sup_a")
    eng = db.get_bind()
    delegate(sup, users["mid_a"], "ADMIN", "DASHBOARD", "view")
    delegate(sup, users["adm_a"], "USER", "DASHBOARD", "view")
    mid, adm = login("mid_a"), login("adm_a")
    body_admin = {"role_code": "ADMIN", "menu_code": "DASHBOARD", "function_code": "view", "granted": False}
    body_user = {**body_admin, "role_code": "USER"}
    assert mid.get(MATRIX, params={"role_code": "ADMIN"}).json()["menus"][0]["editable_functions"]["view"] is True
    # MID → ADMIN 으로 역할 변경: target ADMIN 위임은 무효
    sql(eng, "UPDATE users SET role_code='ADMIN' WHERE id=:i", i=users["mid_a"])
    r = mid.put(FN, json=body_admin)
    assert r.status_code == 403 and code_of(r) == "SCOPE_FORBIDDEN"
    # ADMIN → USER 로 역할 변경: 위임 무효(메뉴 접근권 자체도 없음)
    from app.models import User
    from app.services import permissions as perm

    sql(eng, "UPDATE users SET role_code='USER' WHERE id=:i", i=users["adm_a"])
    assert perm.effective_delegations(db, db.get(User, users["adm_a"])) == set()
    assert adm.put(FN, json=body_user).status_code == 403
    sql(eng, "UPDATE users SET role_code='ADMIN' WHERE id=:i", i=users["adm_a"])
    # 직접 SQL 원복은 판정 시점 기준으로 다시 유효(행이 해제되지 않았으므로)
    assert adm.put(FN, json=body_user).status_code == 200
    # D-057: 회원 관리 API 로 역할을 바꾸면 받은 위임이 해제되어, 원복해도 복원되지 않음
    assert sup.put(f"/api/admin/members/{users['adm_a']}/role", json={"role_code": "USER"}).status_code == 200
    assert sup.put(f"/api/admin/members/{users['adm_a']}/role", json={"role_code": "ADMIN"}).status_code == 200
    r = adm.put(FN, json=body_user)
    assert r.status_code == 403 and code_of(r) == "SCOPE_FORBIDDEN"
    # 비활성 grantee: 판정에서 무효
    sql(eng, "UPDATE users SET status='INACTIVE' WHERE id=:i", i=users["adm_a"])
    db.expire_all()
    grantee = db.get(User, users["adm_a"])
    assert perm.effective_delegations(db, grantee) == set()
    # 비활성 사용자에게는 위임 불가
    r = delegate(sup, users["adm_a"], "USER", "STATIONS", "view")
    assert r.status_code == 403 and code_of(r) == "SCOPE_FORBIDDEN"
    # candidates 에서도 제외
    assert "adm_a" not in [u["login_id"] for u in sup.get(f"{DELEG}/candidates").json()]


def test_delegation_list_and_active_filter(login, users):
    sup = login("sup_a")
    a = delegate(sup, users["mid_a"], "ADMIN", "DASHBOARD").json()
    b = delegate(sup, users["adm_a"], "USER", "STATIONS", "create").json()
    assert set(a) == {"id", "grantee", "target_role_code", "menu_code", "function_code", "is_active",
                      "granted_by_login_id", "granted_at", "revoked_at"}
    assert isinstance(a["id"], str) and a["function_code"] is None and a["granted_by_login_id"] == "sup_a"
    sup.delete(f"{DELEG}/{a['id']}")
    all_ = sup.get(DELEG).json()
    assert isinstance(all_, list) and [d["id"] for d in all_] == [b["id"], a["id"]]
    assert [d["id"] for d in sup.get(DELEG, params={"active": "true"}).json()] == [b["id"]]
    assert [d["id"] for d in sup.get(DELEG, params={"active": "false"}).json()] == [a["id"]]
    assert [d["id"] for d in sup.get(DELEG, params={"grantee_user_id": users["adm_a"]}).json()] == [b["id"]]


def test_candidates_by_role(login, users, make_user):
    make_user("adm_off", role="ADMIN", status="INACTIVE")
    assert [u["login_id"] for u in login("sup_a").get(f"{DELEG}/candidates").json()] == [
        "adm_a", "adm_b", "mid_a", "mid_b"
    ]
    r = login("mid_a").get(f"{DELEG}/candidates").json()
    assert [u["login_id"] for u in r] == ["adm_a", "adm_b"]
    assert set(r[0]) == {"id", "login_id", "display_name", "role_code"}
    assert login("adm_a").get(f"{DELEG}/candidates").json() == []


# ---- 변경 기록 ----
def test_change_logs_created_and_latest_first(login, users, db):
    sup = login("sup_a")
    sup.put(MA, json={"role_code": "USER", "menu_code": "DASHBOARD", "granted": False})
    sup.put(MA, json={"role_code": "USER", "menu_code": "DASHBOARD", "granted": True})
    sup.put(FN, json={"role_code": "USER", "menu_code": "STATIONS", "function_code": "create", "granted": False})
    sup.put(FN, json={"role_code": "USER", "menu_code": "STATIONS", "function_code": "create", "granted": True})
    d_id = delegate(sup, users["mid_a"], "ADMIN", "DASHBOARD").json()["id"]
    sup.delete(f"{DELEG}/{d_id}")
    sup.patch(f"{MENUS}/DASHBOARD", json={"sort_order": 11})
    # 변화 없는 요청은 기록하지 않음
    sup.put(MA, json={"role_code": "USER", "menu_code": "DASHBOARD", "granted": True})
    r = sup.get(LOGS, params={"size": 100})
    assert r.status_code == 200
    page = r.json()
    assert set(page) == {"items", "total", "page", "size"} and page["total"] == 7
    actions = [i["action"] for i in page["items"]]
    assert actions == ["MENU_UPDATE", "UNDELEGATE", "DELEGATE", "GRANT_FUNCTION", "REVOKE_FUNCTION", "GRANT_MENU",
                       "REVOKE_MENU"]
    assert page["items"][1]["target_user_login_id"] == "mid_a"
    assert page["items"][0]["actor_login_id"] == "sup_a"
    # 필터·페이지
    r = sup.get(LOGS, params={"menu_code": "STATIONS"}).json()
    assert r["total"] == 2 and [i["action"] for i in r["items"]] == ["GRANT_FUNCTION", "REVOKE_FUNCTION"]
    r = sup.get(LOGS, params={"page": 2, "size": 3}).json()
    assert r["page"] == 2 and r["size"] == 3 and len(r["items"]) == 3


# ---- matrix editable_* ----
def _row(c, role, menu):
    rows = c.get(MATRIX, params={"role_code": role}).json()["menus"]
    return next(m for m in rows if m["code"] == menu)


def test_matrix_shape_and_editable_super(login, users):
    sup = login("sup_a")
    r = sup.get(MATRIX, params={"role_code": "ADMIN"})
    assert r.status_code == 200 and r.json()["role_code"] == "ADMIN"
    row = _row(sup, "ADMIN", "ADMIN_MEMBERS")
    assert row["available_functions"] == ["view", "create", "update", "status"]
    assert row["menu_access"] is True
    assert row["functions"] == {"view": True, "create": True, "update": False, "status": False}
    assert row["editable_menu_access"] is True and all(row["editable_functions"].values())
    srow = _row(sup, "SUPER_ADMIN", "ADMIN_MEMBERS")
    assert srow["menu_access"] is True and all(srow["functions"].values())
    assert srow["editable_menu_access"] is False and not any(srow["editable_functions"].values())
    assert sup.get(MATRIX, params={"role_code": "NOPE"}).status_code == 400


def test_matrix_editable_matches_actual_for_mid(login, users):
    sup, mid = login("sup_a"), login("mid_a")
    delegate(sup, users["mid_a"], "USER", "STATIONS", "create")
    delegate(sup, users["mid_a"], "USER", "MY_REQUESTS")
    for role in ("SUPER_ADMIN", "MID_ADMIN", "ADMIN", "USER"):
        for row in mid.get(MATRIX, params={"role_code": role}).json()["menus"]:
            expect_ma = role == "USER" and row["code"] == "MY_REQUESTS"
            assert row["editable_menu_access"] is expect_ma, (role, row["code"])
            for f, editable in row["editable_functions"].items():
                assert editable is (role == "USER" and row["code"] == "STATIONS" and f == "create"), (role, f)
    # editable 값이 실제 변경 결과와 일치
    ok = mid.put(FN, json={"role_code": "USER", "menu_code": "STATIONS", "function_code": "create", "granted": False})
    assert ok.status_code == 200 and ok.json()["editable_functions"]["create"] is True
    ng = mid.put(FN, json={"role_code": "USER", "menu_code": "STATIONS", "function_code": "view", "granted": False})
    assert ng.status_code == 403
    ok = mid.put(MA, json={"role_code": "USER", "menu_code": "MY_REQUESTS", "granted": False})
    assert ok.status_code == 200 and ok.json()["editable_menu_access"] is True


def test_matrix_editable_false_without_update_function(login, users):
    sup, mid = login("sup_a"), login("mid_a")
    delegate(sup, users["mid_a"], "USER", "STATIONS", "create")
    assert _row(mid, "USER", "STATIONS")["editable_functions"]["create"] is True
    sup.put(FN, json={"role_code": "MID_ADMIN", "menu_code": "ADMIN_PERMISSIONS", "function_code": "update",
                      "granted": False})
    assert _row(mid, "USER", "STATIONS")["editable_functions"]["create"] is False


def test_require_permission_wired_on_members_and_raw(login, users):
    """회원·원본 라우터에 require_permission 이 연결되어 있는지(기능 회수 시 403)."""
    sup, adm = login("sup_a"), login("adm_a")
    assert adm.get("/api/admin/members").status_code == 200
    sup.put(FN, json={"role_code": "ADMIN", "menu_code": "ADMIN_MEMBERS", "function_code": "view", "granted": False})
    r = adm.get("/api/admin/members")
    assert r.status_code == 403 and code_of(r) == "FUNCTION_FORBIDDEN"
    sup.put(FN, json={"role_code": "ADMIN", "menu_code": "ADMIN_RAW", "function_code": "view", "granted": False})
    r = adm.get("/api/admin/raw/stations")
    assert r.status_code == 403 and code_of(r) == "FUNCTION_FORBIDDEN"


# ---- D-058: 재위임 연쇄 판정 (02 10절) ----
@pytest.fixture
def chain(login, users):
    """SUPER→mid_a (USER, DASHBOARD, view), mid_a→adm_a 재위임, SUPER→adm_b 직접 위임."""
    sup, mid = login("sup_a"), login("mid_a")
    mid_d = delegate(sup, users["mid_a"], "USER", "DASHBOARD", "view").json()["id"]
    assert delegate(mid, users["adm_a"], "USER", "DASHBOARD", "view").status_code == 201
    assert delegate(sup, users["adm_b"], "USER", "DASHBOARD", "view").status_code == 201
    adm, adm_b = login("adm_a"), login("adm_b")
    assert adm.put(FN, json=CHAIN_BODY).status_code == 200
    return {"sup": sup, "mid": mid, "adm": adm, "adm_b": adm_b, "mid_d": mid_d}


CHAIN_BODY = {"role_code": "USER", "menu_code": "DASHBOARD", "function_code": "view", "granted": False}


def _assert_chain_broken(ch):
    r = ch["adm"].put(FN, json={**CHAIN_BODY, "granted": True})
    assert r.status_code == 403 and code_of(r) == "SCOPE_FORBIDDEN"
    assert _row(ch["adm"], "USER", "DASHBOARD")["editable_functions"]["view"] is False
    # SUPER 가 직접 준 위임은 영향 없음
    assert ch["adm_b"].put(FN, json={**CHAIN_BODY, "granted": True}).status_code == 200
    assert _row(ch["adm_b"], "USER", "DASHBOARD")["editable_functions"]["view"] is True


def test_d058_super_revokes_mid_delegation_breaks_redelegation(chain):
    assert chain["sup"].delete(f"{DELEG}/{chain['mid_d']}").status_code == 204
    _assert_chain_broken(chain)


def test_d058_mid_inactive_breaks_redelegation(chain, users, db):
    sql(db.get_bind(), "UPDATE users SET status='INACTIVE' WHERE id=:i", i=users["mid_a"])
    _assert_chain_broken(chain)


def test_d058_mid_role_change_breaks_redelegation(chain, users, db):
    sql(db.get_bind(), "UPDATE users SET role_code='ADMIN' WHERE id=:i", i=users["mid_a"])
    _assert_chain_broken(chain)


def test_delegations_active_param_strict(login, users):
    sup = login("sup_a")
    for bad in ("1", "yes", "True", "on"):
        r = sup.get(DELEG, params={"active": bad})
        assert r.status_code == 400 and code_of(r) == "VALIDATION_ERROR" and r.json()["field"] == "active"
