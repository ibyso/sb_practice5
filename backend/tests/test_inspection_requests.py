"""점검 요청 (docs/06_results.md 7절, 10.1절 25~31). 실제 결과 파일을 반영한 뒤 확인한다."""

from __future__ import annotations

import threading

import pytest

from app.core.settings import get_settings
from tests.conftest import sql
from tests.test_results_upload import DATA_DIR, apply, load_raw, preview_ok, xlsx

P = "2026-06-01 07:00:00"
ST = "01167"
CREATE = f"/api/stations/{ST}/requests"
MY = "/api/my/requests"
ADMIN = "/api/admin/requests"


@pytest.fixture(autouse=True)
def upload_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path / "uploads"))


@pytest.fixture
def users(make_user):
    return {
        "mid": make_user("mid_q", role="MID_ADMIN"),
        "adm": make_user("adm_q", role="ADMIN"),
        "usr": make_user("usr_q", role="USER"),
        "usr2": make_user("usr_q2", role="USER"),
    }


@pytest.fixture
def applied(users, login, clean_db):
    spec = next(s for s in load_raw.SPECS if s.kind == "STATIONS")
    assert load_raw.load_file(clean_db, spec, DATA_DIR / "master.csv", replace=False).status == "LOADED"
    m = login("mid_q")
    p = preview_ok(m, xlsx())
    assert apply(m, p["upload_id"]).status_code == 200
    return m


def code_of(r):
    body = r.json()
    return body["errors"][0]["code"] if body.get("errors") else body["code"]


def create(c, reason="재배치 필요", period=P, path=CREATE):
    return c.post(path, json={"period_start": period, "reason": reason})


def put_status(c, rid, status, version, reason=None, qty=None):
    return c.put(f"{ADMIN}/{rid}/status",
                 json={"status": status, "version": version, "reason": reason, "relocation_qty": qty})


# ---------------------------------------------------------------- 25 등록
def test_create_request(applied, login, engine):
    u = login("usr_q")
    r = create(u, "  출근 시간 자전거 부족  ")
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["status"] == "RECEIVED" and d["version"] == 1 and isinstance(d["id"], str)
    assert d["reason"] == "  출근 시간 자전거 부족  "  # 가공 없이 저장
    assert d["station_name"] == "마곡수명산파크3단지 교차로" and d["region_name"] == "강서구"
    assert d["period_start"] == P and d["period_end"] == "2026-06-01 10:00:00"
    assert d["net_outflow_count"] == 52 and d["handled_at"] is None
    assert [(lg["action"], lg["from_status"], lg["to_status"]) for lg in d["logs"]] == [("CREATE", None, "RECEIVED")]
    assert "actor_login_id" not in d["logs"][0]
    row = sql(engine, "SELECT open_key, region_id FROM inspection_requests WHERE id=:i", i=int(d["id"])).one()
    assert row.open_key == 1 and row.region_id == "강서구"

    r = create(u, "   ", path="/api/stations/01184/requests")
    assert r.status_code == 400 and code_of(r) == "REQUIRED" and r.json()["field"] == "reason"
    r = create(u, "가" * 501, path="/api/stations/01184/requests")
    assert r.status_code == 400 and code_of(r) == "TOO_LONG"
    assert create(u, "가" * 500, path="/api/stations/01184/requests").status_code == 201
    r = create(u, period="2026-06-02 07:00:00", path="/api/stations/02611/requests")
    assert r.status_code == 400 and code_of(r) == "PERIOD_NOT_FOUND"
    r = create(u, period="2026-06-01", path="/api/stations/02611/requests")
    assert r.status_code == 400 and r.json()["code"] == "INVALID_DATETIME"
    r = create(u, path="/api/stations/99999/requests")
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"
    r = u.post("/api/stations/02611/requests", json={"period_start": P, "reason": "x", "status": "DONE"})
    assert r.status_code == 400 and code_of(r) == "NOT_ALLOWED"
    r = u.post("/api/stations/02611/requests", json={"period_start": P})
    assert r.status_code == 400 and code_of(r) == "REQUIRED"
    # CSRF 없음 403
    u.headers.pop("X-CSRF-Token")
    assert create(u, path="/api/stations/02611/requests").json()["code"] == "CSRF_INVALID"

    # 상세에 내 요청 표시, 미종결이면 can_request false
    u2 = login("usr_q")
    det = u2.get(f"/api/stations/{ST}").json()
    assert det["can_request"] is False and det["my_requests"][0]["id"] == d["id"]


# ---------------------------------------------------------------- 26 중복
def test_duplicate_rules(applied, login):
    u, u2, m = login("usr_q"), login("usr_q2"), login("mid_q")
    rid = create(u).json()["id"]
    r = create(u)
    assert r.status_code == 409 and r.json()["code"] == "DUPLICATE_REQUEST" and "field" not in r.json()
    assert create(u2).status_code == 201  # 다른 사용자
    assert create(u, path="/api/stations/01184/requests").status_code == 201  # 다른 대여소
    # 보류도 미종결
    assert put_status(m, rid, "IN_REVIEW", 1).status_code == 200
    assert put_status(m, rid, "ON_HOLD", 2, "확인 중").status_code == 200
    assert create(u).status_code == 409
    assert put_status(m, rid, "IN_REVIEW", 3).status_code == 200
    assert put_status(m, rid, "DONE", 4, "재배치 완료", 5).status_code == 200
    # DONE 후 재등록 201
    assert create(u).status_code == 201
    assert login("usr_q").get(f"/api/stations/{ST}").json()["can_request"] is False


# ---------------------------------------------------------------- 27 내 요청
def test_my_requests(applied, login, engine):
    u, u2 = login("usr_q"), login("usr_q2")
    a = create(u).json()["id"]
    b = create(u, path="/api/stations/01184/requests").json()["id"]
    other = create(u2).json()["id"]
    page = u.get(MY).json()
    assert page["total"] == 2 and [i["id"] for i in page["items"]] == [b, a]  # requested_at desc, id desc
    assert u.get(MY, params={"status": "DONE"}).json()["total"] == 0
    assert u.get(MY, params={"status": "RECEIVED"}).json()["total"] == 2
    assert u.get(MY, params={"status": "BAD"}).status_code == 400
    assert u.get(MY, params={"sort": "station_id,asc"}).status_code == 400
    assert u.get(f"{MY}/{a}").json()["id"] == a
    r = u.get(f"{MY}/{other}")
    assert r.status_code == 403 and r.json()["code"] == "FORBIDDEN"
    assert u.get(f"{MY}/999999").status_code == 404
    sql(engine, "DELETE FROM role_function_grants WHERE role_code='USER' AND menu_code='MY_REQUESTS'")
    assert u.get(MY).status_code == 403


# ---------------------------------------------------------------- 28·29 관리자 상태 변경
def test_admin_transitions(applied, login):
    u, m = login("usr_q"), login("mid_q")
    rid = create(u).json()["id"]
    det = m.get(f"{ADMIN}/{rid}").json()
    assert det["allowed_next"] == ["IN_REVIEW"] and det["requester_login_id"] == "usr_q"
    assert det["current_metrics"] == {"checkout_count": 61, "return_count": 9, "net_outflow_count": 52}
    # 접수 → 완료/보류/접수 불가(Q-8)
    for st, reason in (("DONE", "x"), ("ON_HOLD", "x"), ("RECEIVED", None)):
        r = put_status(m, rid, st, 1, reason)
        assert r.status_code == 409 and r.json()["code"] == "INVALID_TRANSITION", st
        assert r.json()["current"]["status"] == "RECEIVED"
    r = put_status(m, rid, "IN_REVIEW", 1, None, 3)
    assert r.status_code == 200 and r.json()["version"] == 2 and r.json()["relocation_qty"] == 3
    assert r.json()["handled_by_login_id"] == "mid_q" and r.json()["handled_at"] is not None
    assert r.json()["allowed_next"] == ["DONE", "ON_HOLD"]
    # 사유 필수
    for reason in (None, "   "):
        r = put_status(m, rid, "DONE", 2, reason)
        assert r.status_code == 400 and code_of(r) == "REQUIRED" and r.json()["field"] == "reason"
    assert put_status(m, rid, "IN_REVIEW", 2).json()["code"] == "INVALID_TRANSITION"
    assert put_status(m, rid, "RECEIVED", 2).json()["code"] == "INVALID_TRANSITION"
    # version 불일치
    r = put_status(m, rid, "ON_HOLD", 1, "보류")
    assert r.status_code == 409 and r.json()["code"] == "VERSION_CONFLICT"
    assert r.json()["current"] == {"status": "IN_REVIEW", "version": 2, "handled_by_login_id": "mid_q",
                                   "handled_at": r.json()["current"]["handled_at"]}
    # 29 relocation_qty 범위, null 이면 유지
    for qty in (-1, 1000):
        assert put_status(m, rid, "ON_HOLD", 2, "보류", qty).status_code == 400
    r = put_status(m, rid, "ON_HOLD", 2, "부품 대기", None)
    assert r.status_code == 200 and r.json()["relocation_qty"] == 3 and r.json()["handle_reason"] == "부품 대기"
    assert r.json()["allowed_next"] == ["IN_REVIEW"]
    assert put_status(m, rid, "DONE", 3, "x").json()["code"] == "INVALID_TRANSITION"
    assert put_status(m, rid, "IN_REVIEW", 3, None, 0).json()["relocation_qty"] == 0
    r = put_status(m, rid, "DONE", 4, "완료", 7)
    assert r.status_code == 200 and r.json()["version"] == 5 and r.json()["allowed_next"] == []
    for st in ("RECEIVED", "IN_REVIEW", "ON_HOLD"):
        assert put_status(m, rid, st, 5, "x").json()["code"] == "INVALID_TRANSITION"
    logs = r.json()["logs"]
    assert [lg["to_status"] for lg in logs] == ["RECEIVED", "IN_REVIEW", "ON_HOLD", "IN_REVIEW", "DONE"]
    assert logs[-1]["actor_login_id"] == "mid_q" and logs[-1]["relocation_qty"] == 7
    # 사용자 상세에는 처리자 login_id 없음
    mine = u.get(f"{MY}/{rid}").json()
    assert mine["status"] == "DONE" and all("actor_login_id" not in lg for lg in mine["logs"])
    # 입력 오류
    assert put_status(m, rid, "CLOSED", 5).status_code == 400
    assert put_status(m, rid, "DONE", 0, "x").status_code == 400
    assert m.put(f"{ADMIN}/{rid}/status", json={"status": "DONE", "version": 5, "extra": 1}).status_code == 400
    assert put_status(m, 999999, "IN_REVIEW", 1).status_code == 404
    assert m.get(f"{ADMIN}/999999").status_code == 404


def test_admin_list(applied, login):
    u, u2, a = login("usr_q"), login("usr_q2"), login("adm_q")
    create(u)
    create(u2, path="/api/stations/01184/requests")
    page = a.get(ADMIN).json()
    assert page["total"] == 2 and page["items"][0]["requester_login_id"] == "usr_q2"
    assert a.get(ADMIN, params={"requester": "usr_q2"}).json()["total"] == 1
    assert a.get(ADMIN, params={"station_id": ST}).json()["total"] == 1
    assert a.get(ADMIN, params={"station_name": "마곡"}).json()["total"] >= 1
    assert a.get(ADMIN, params={"region_id": "강서구"}).json()["total"] >= 1
    assert a.get(ADMIN, params={"status": "DONE"}).json()["total"] == 0
    assert a.get(ADMIN, params={"requested_from": "2000-01-01 00:00:00",
                                "requested_to": "2099-01-01 00:00:00"}).json()["total"] == 2
    r = a.get(ADMIN, params={"requested_from": "2099-01-01 00:00:00", "requested_to": "2000-01-01 00:00:00"})
    assert r.status_code == 400 and r.json()["code"] == "INVALID_RANGE"
    assert a.get(ADMIN, params={"requested_from": "2026-01-01"}).json()["code"] == "INVALID_DATETIME"
    assert a.get(ADMIN, params={"sort": "station_id,asc"}).status_code == 200
    assert a.get(ADMIN, params={"sort": "reason,asc"}).status_code == 400
    assert a.get(ADMIN, params={"status": "X"}).status_code == 400


# ---------------------------------------------------------------- 9.6 정수 엄격 검증(조용한 변환 금지)
@pytest.mark.parametrize("field", ["version", "relocation_qty"])
@pytest.mark.parametrize("bad", [True, "2", 1.0], ids=["bool_true", "str_2", "float_1.0"])
def test_status_change_strict_int(applied, login, field, bad):
    u, m = login("usr_q"), login("mid_q")
    rid = create(u).json()["id"]
    body = {"status": "IN_REVIEW", "version": 1, "reason": None, "relocation_qty": 2}
    body[field] = bad
    r = m.put(f"{ADMIN}/{rid}/status", json=body)
    assert r.status_code == 400, r.json()
    assert r.json()["code"] == "VALIDATION_ERROR" and r.json()["field"] == field
    # 상태·version·relocation_qty 가 바뀌지 않음
    det = m.get(f"{ADMIN}/{rid}").json()
    assert det["status"] == "RECEIVED" and det["version"] == 1 and det["relocation_qty"] is None
    assert [lg["to_status"] for lg in det["logs"]] == ["RECEIVED"]
    # 정수 입력은 기존대로 처리
    r = put_status(m, rid, "IN_REVIEW", 1, None, 2)
    assert r.status_code == 200 and r.json()["version"] == 2 and r.json()["relocation_qty"] == 2


# ---------------------------------------------------------------- 30 권한
def test_permissions(applied, login, engine):
    u, a = login("usr_q"), login("adm_q")
    rid = create(u).json()["id"]
    assert u.get(ADMIN).json()["code"] == "MENU_FORBIDDEN"
    assert put_status(u, rid, "IN_REVIEW", 1).status_code == 403
    sql(engine, "DELETE FROM role_function_grants WHERE role_code='ADMIN' AND menu_code='ADMIN_REQUESTS' "
                "AND function_code='update'")
    r = put_status(a, rid, "IN_REVIEW", 1)
    assert r.status_code == 403 and r.json()["code"] == "FUNCTION_FORBIDDEN"
    assert a.get(f"{ADMIN}/{rid}").status_code == 200
    sql(engine, "DELETE FROM role_function_grants WHERE role_code='USER' AND menu_code='STATIONS' "
                "AND function_code='create'")
    r = create(u, path="/api/stations/01184/requests")
    assert r.status_code == 403 and r.json()["code"] == "FUNCTION_FORBIDDEN"
    assert u.get(f"/api/stations/{ST}").json()["can_request"] is False


# ---------------------------------------------------------------- 31 동시성
def test_concurrent_status_change(applied, login):
    u = login("usr_q")
    rid = create(u).json()["id"]
    clients = [login("mid_q"), login("adm_q")]
    barrier = threading.Barrier(2)
    results: list[int] = []

    def worker(c):
        barrier.wait()
        results.append(put_status(c, rid, "IN_REVIEW", 1).status_code)

    threads = [threading.Thread(target=worker, args=(c,)) for c in clients]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [200, 409]
    assert clients[0].get(f"{ADMIN}/{rid}").json()["version"] == 2
