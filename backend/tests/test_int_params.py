"""쿼리·경로 정수 파라미터 엄격 검증 (D-072·D-074, docs/00_common.md 6절).

표준 10진 표기 `^(0|[1-9][0-9]*)$`(ASCII 숫자, 19자리 이내, BIGINT 최대값 이하)만 허용한다.
'1.0'·' 2 '·'+2'·'2_0'·'02' 처럼 조용히 정수로 바뀌던 값은 400 VALIDATION_ERROR(해당 field)로 거부한다.
"""

import pytest

from tests.conftest import sql

M = "/api/admin/members"
DELEG = "/api/admin/delegations"

# 조용히 변환되던 값 + 형식 위반 값
LAX = ["1.0", " 2 ", "+2", "2_0", "02", "007", "-1", "", "1e3", "0x10", "١", "9223372036854775808",
       "1" * 20]


@pytest.fixture
def sup(make_user, login):
    make_user("sup_a", role="SUPER_ADMIN")
    return login("sup_a")


def _assert_400(r, field):
    assert r.status_code == 400, (r.status_code, r.text)
    body = r.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert body["field"] == field
    assert any(e["field"] == field and e["code"] == "INVALID_FORMAT" for e in body["errors"])


# ---- 쿼리 ----

@pytest.mark.parametrize("value", LAX)
@pytest.mark.parametrize("name", ["page", "size"])
def test_page_size_lax_400(sup, name, value):
    _assert_400(sup.get(M, params={name: value}), name)


@pytest.mark.parametrize("value", LAX)
def test_top_lax_400(sup, value):
    _assert_400(sup.get("/api/dashboard", params={"top": value}), "top")


@pytest.mark.parametrize("value", LAX)
@pytest.mark.parametrize("name", ["capacity_min", "capacity_max"])
def test_capacity_lax_400(sup, name, value):
    _assert_400(sup.get("/api/admin/raw/stations", params={name: value}), name)


@pytest.mark.parametrize("value", LAX)
def test_grantee_user_id_lax_400(sup, value):
    _assert_400(sup.get(DELEG, params={"grantee_user_id": value}), "grantee_user_id")


def test_page_size_valid_unchanged(sup, make_user):
    for i in range(3):
        make_user(f"usr_{i}")
    r = sup.get(M, params={"page": "1", "size": "100"})
    assert r.status_code == 200
    assert r.json()["page"] == 1 and r.json()["size"] == 100 and r.json()["total"] == 4
    r = sup.get(M, params={"page": "2", "size": "2"})
    assert r.status_code == 200 and r.json()["page"] == 2 and len(r.json()["items"]) == 2
    # 기본값
    r = sup.get(M)
    assert r.status_code == 200 and r.json()["page"] == 1 and r.json()["size"] == 20


@pytest.mark.parametrize("params,field", [
    ({"page": "0"}, "page"),
    ({"size": "0"}, "size"),
    ({"size": "101"}, "size"),
])
def test_range_errors_unchanged(sup, params, field):
    # 범위 위반은 기존과 같은 400 VALIDATION_ERROR / INVALID_FORMAT / field
    _assert_400(sup.get(M, params=params), field)


def test_top_range_unchanged(sup):
    _assert_400(sup.get("/api/dashboard", params={"top": "0"}), "top")
    _assert_400(sup.get("/api/dashboard", params={"top": "51"}), "top")


def test_grantee_user_id_valid(sup, make_user):
    uid = make_user("adm_x", role="ADMIN")
    r = sup.get(DELEG, params={"grantee_user_id": str(uid)})
    assert r.status_code == 200 and r.json() == []
    r = sup.get(DELEG, params={"grantee_user_id": "0"})
    assert r.status_code == 200 and r.json() == []


# ---- 경로 ----

@pytest.mark.parametrize("value", ["1.0", "+2", "2_0", "02", "007", "-1", "1e3", "9223372036854775808", "1" * 20])
def test_member_id_path_lax_400(sup, value):
    _assert_400(sup.get(f"{M}/{value}"), "member_id")
    _assert_400(sup.get(f"{M}/{value}/logs"), "member_id")
    _assert_400(sup.patch(f"{M}/{value}", json={"display_name": "이름"}), "member_id")
    _assert_400(sup.put(f"{M}/{value}/status", json={"status": "ACTIVE"}), "member_id")
    _assert_400(sup.put(f"{M}/{value}/role", json={"role_code": "ADMIN"}), "member_id")


def test_member_id_path_space_400(sup):
    _assert_400(sup.get(f"{M}/%202%20"), "member_id")


def test_member_id_path_valid_and_404(sup, make_user):
    uid = make_user("usr_x")
    r = sup.get(f"{M}/{uid}")
    assert r.status_code == 200 and r.json()["login_id"] == "usr_x"
    assert sup.get(f"{M}/0{uid}").status_code == 400
    r = sup.get(f"{M}/9223372036854775807")
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


@pytest.mark.parametrize("value", ["1.0", "+2", "2_0", "02", "-1", "9223372036854775808"])
def test_other_path_ids_lax_400(sup, value):
    _assert_400(sup.delete(f"{DELEG}/{value}"), "delegation_id")
    _assert_400(sup.get(f"/api/admin/results/uploads/{value}"), "upload_id")
    _assert_400(sup.get(f"/api/admin/results/uploads/{value}/errors"), "upload_id")
    _assert_400(sup.post(f"/api/admin/results/uploads/{value}/apply"), "upload_id")
    _assert_400(sup.get(f"/api/admin/results/uploads/{value}/errors.csv"), "upload_id")
    _assert_400(sup.get(f"/api/my/requests/{value}"), "req_id")
    _assert_400(sup.get(f"/api/admin/requests/{value}"), "req_id")
    r = sup.put(f"/api/admin/requests/{value}/status", json={"status": "IN_PROGRESS", "version": 1})
    assert r.status_code == 400 and any(e["field"] == "req_id" for e in r.json()["errors"])


def test_other_path_ids_not_found_404(sup):
    assert sup.delete(f"{DELEG}/999999").status_code == 404
    assert sup.get("/api/admin/results/uploads/999999").status_code == 404
    assert sup.get("/api/my/requests/999999").status_code == 404
    assert sup.get("/api/admin/requests/999999").status_code == 404


def test_format_check_after_auth(client, make_user, login):
    # 인증·권한 검사가 형식 검사보다 먼저인 기존 순서 유지
    assert client.get(f"{M}/02").status_code == 401
    make_user("usr_y")
    u = login("usr_y")
    assert u.get(f"{M}/02").status_code == 403
