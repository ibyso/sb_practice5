"""분석 API (docs/06_results.md 5·6절, 10.1절 17~24). 실제 datas/station_hourly.csv 6,998행을 반영한 뒤 확인한다."""

from __future__ import annotations

import pytest

from app.core.settings import get_settings
from tests.conftest import sql
from tests.test_results_upload import DATA_DIR, apply, load_raw, preview_ok, xlsx

PERIODS = "/api/results/periods"
REGIONS = "/api/results/regions"
DASH = "/api/dashboard"
COMPARE = "/api/dashboard/compare"
STATIONS = "/api/stations"
P = "2026-06-01 07:00:00"


@pytest.fixture(autouse=True)
def upload_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path / "uploads"))


@pytest.fixture
def users(make_user):
    return {
        "mid": make_user("mid_a", role="MID_ADMIN"),
        "adm": make_user("adm_a", role="ADMIN"),
        "usr": make_user("usr_a", role="USER"),
    }


@pytest.fixture
def applied(users, login, clean_db):
    """원본 대여소 적재 + 실제 결과 파일 반영."""
    spec = next(s for s in load_raw.SPECS if s.kind == "STATIONS")
    assert load_raw.load_file(clean_db, spec, DATA_DIR / "master.csv", replace=False).status == "LOADED"
    m = login("mid_a")
    p = preview_ok(m, xlsx())
    assert apply(m, p["upload_id"]).status_code == 200
    return m


def code_of(r):
    body = r.json()
    return body["errors"][0]["code"] if body.get("errors") else body["code"]


# ---------------------------------------------------------------- 결과 없음
def test_no_active_result(users, login):
    u = login("usr_a")
    assert u.get(PERIODS).json() == []
    assert u.get(REGIONS).json() == []
    d = u.get(DASH, params={"period_start": P}).json()
    assert d["result"] is None and d["kpi"] is None and d["has_rows"] is False and d["ranking"] == []
    s = u.get(STATIONS).json()
    assert s["result"] is None and s["items"] == [] and s["total"] == 0
    c = u.get(COMPARE).json()
    assert c["result"] is None and c["diff"] is None
    det = u.get(f"{STATIONS}/01167").json()
    assert det["result"] is None and det["has_rows"] is False
    # 형식 오류는 결과 없음보다 먼저 400
    assert u.get(DASH, params={"period_start": "2026-06-01"}).json()["code"] == "INVALID_DATETIME"


# ---------------------------------------------------------------- 17·18·19 대시보드
def test_dashboard_real_data(applied, login):
    u = login("usr_a")
    periods = u.get(PERIODS).json()
    assert [x["period_start"] for x in periods] == [P] and periods[0]["period_end"] == "2026-06-01 10:00:00"
    regions = u.get(REGIONS).json()
    assert len(regions) == 25 and regions == sorted(regions, key=lambda r: r["region_id"])

    d = u.get(DASH).json()
    assert d["result"]["period_start"] == P and d["result"]["file_name"] == "station_hourly.xlsx"
    assert d["filter"] == {"period_start": P, "period_end": "2026-06-01 10:00:00", "hour": None,
                           "region_id": None, "station_id": None}
    assert d["has_rows"] is True
    assert d["kpi"] == {"checkout_count": 25000, "return_count": 23694, "net_outflow_count": 1306,
                        "station_count": 2643, "candidate_count": 300}
    assert [(h["hour_start"][11:13], h["checkout_count"], h["return_count"], h["net_outflow_count"])
            for h in d["hourly"]] == [("07", 8661, 6799, 1862), ("08", 11125, 11408, -283), ("09", 5214, 5487, -273)]
    rk = d["ranking"]
    assert len(rk) == 10 and [r["rank"] for r in rk] == list(range(1, 11))
    assert [(r["station_id"], r["net_outflow_count"]) for r in rk[:5]] == [
        ("01167", 52), ("01184", 46), ("02611", 45), ("00787", 42), ("03789", 41)]
    assert rk[0]["checkout_count"] == 61 and rk[0]["return_count"] == 9 and rk[0]["is_candidate"] is True
    # 동률은 station_id 오름차순
    full = u.get(DASH, params={"top": 50}).json()["ranking"]
    keys = [(-r["net_outflow_count"], r["station_id"]) for r in full]
    assert keys == sorted(keys) and len(full) == 50

    # 18 hour=07 → KPI 에도 적용(Q-17)
    d7 = u.get(DASH, params={"hour": "07"}).json()
    assert d7["kpi"]["checkout_count"] == 8661 and d7["kpi"]["net_outflow_count"] == 1862
    assert d7["kpi"]["candidate_count"] == 83 and len(d7["hourly"]) == 1
    assert u.get(DASH, params={"hour": "08"}).json()["kpi"]["candidate_count"] == 67
    assert u.get(DASH, params={"hour": "09"}).json()["kpi"]["candidate_count"] == 4

    # 권역 필터: KPI·차트·순위 같은 조건
    region = "강서구"
    dr = u.get(DASH, params={"region_id": region, "top": 50}).json()
    assert dr["filter"]["region_id"] == region
    assert sum(h["checkout_count"] for h in dr["hourly"]) == dr["kpi"]["checkout_count"]
    assert all(r["region_id"] == region for r in dr["ranking"])
    s = u.get(STATIONS, params={"region_id": region, "size": 100}).json()
    assert s["total"] == dr["kpi"]["station_count"]

    # 19 없는 대여소 → has_rows false
    dn = u.get(DASH, params={"station_id": "99999"}).json()
    assert dn["has_rows"] is False and dn["kpi"] is None and dn["hourly"] == [] and dn["result"] is not None


# ---------------------------------------------------------------- 20 비교
def test_compare(applied, login):
    u = login("usr_a")
    c = u.get(COMPARE).json()
    assert c["base"]["value"] == 1862 and c["compare"]["value"] == -283 and c["diff"] == -2145
    assert c["base"]["hour_start"] == P and c["compare"]["hour_end"] == "2026-06-01 09:00:00"
    assert c["metric"] == "net_outflow_count" and c["unit"] == "건"
    c2 = u.get(COMPARE, params={"base_hour_start": "2026-06-01 09:00:00",
                                "compare_hour_start": "2026-06-01 07:00:00"}).json()
    assert c2["diff"] == 1862 - (-273)
    r = u.get(COMPARE, params={"base_hour_start": P, "compare_hour_start": P})
    assert r.status_code == 400 and code_of(r) == "SAME_PERIOD" and r.json()["field"] == "compare_hour_start"
    r = u.get(COMPARE, params={"base_hour_start": "2026-06-01 07:30:00"})
    assert r.status_code == 400 and code_of(r) == "INVALID_HOUR"
    r = u.get(COMPARE, params={"compare_hour_start": "2026-06-01 10:00:00"})
    assert r.status_code == 400 and code_of(r) == "PERIOD_NOT_FOUND" and r.json()["field"] == "compare_hour_start"
    r = u.get(COMPARE, params={"base_hour_start": "2026-06-01T07:00:00"})
    assert r.status_code == 400 and r.json()["code"] == "INVALID_DATETIME"
    # 그룹 범위에 행이 없으면 null
    cn = u.get(COMPARE, params={"station_id": "99999"}).json()
    assert cn["base"]["value"] is None and cn["diff"] is None


# ---------------------------------------------------------------- 21 입력 오류
def test_filter_errors(applied, login):
    u = login("usr_a")
    for path in (DASH, STATIONS, REGIONS, f"{STATIONS}/01167"):
        r = u.get(path, params={"period_start": "2026-06-01 07:00"})
        assert r.status_code == 400 and r.json()["code"] == "INVALID_DATETIME", path
        r = u.get(path, params={"period_start": "2026-06-02 07:00:00"})
        assert r.status_code == 400 and code_of(r) == "PERIOD_NOT_FOUND", path
    for path in (DASH, STATIONS, f"{STATIONS}/01167"):
        r = u.get(path, params={"hour": "10"})
        assert r.status_code == 400 and code_of(r) == "INVALID_CHOICE" and r.json()["field"] == "hour", path
    assert u.get(DASH, params={"top": 51}).status_code == 400
    assert u.get(DASH, params={"top": 0}).status_code == 400
    assert u.get(f"{STATIONS}/{'1' * 21}").status_code == 400


# ---------------------------------------------------------------- 22 목록
def test_stations_list(applied, login, engine):
    u = login("usr_a")
    s = u.get(STATIONS).json()
    assert s["total"] == 2643 and s["page"] == 1 and s["size"] == 20 and s["threshold"] == 10
    assert s["items"][0]["station_id"] == "01167" and s["items"][0]["capacity"] >= 1
    keys = [(-i["net_outflow_count"], i["station_id"]) for i in s["items"]]
    assert keys == sorted(keys)
    c = u.get(STATIONS, params={"candidate_only": "true", "size": 100}).json()
    assert c["total"] == 300 and all(i["is_candidate"] for i in c["items"])
    assert u.get(STATIONS, params={"candidate_only": "true", "hour": "07"}).json()["total"] == 83
    assert u.get(STATIONS, params={"candidate_only": "false"}).json()["total"] == 2643
    r = u.get(STATIONS, params={"candidate_only": "yes"})
    assert r.status_code == 400 and r.json()["field"] == "candidate_only"
    assert u.get(STATIONS, params={"sort": "reason,asc"}).status_code == 400
    p2 = u.get(STATIONS, params={"page": 2, "size": 20}).json()
    assert p2["items"][0]["station_id"] not in {i["station_id"] for i in s["items"]}
    asc = u.get(STATIONS, params={"sort": "station_id,asc", "size": 5}).json()["items"]
    assert [i["station_id"] for i in asc] == sorted(i["station_id"] for i in asc)
    # 시간대 필터 시 그 시간대 행이 없는 대여소는 제외(Q-6)
    hour_totals = [u.get(STATIONS, params={"hour": h}).json()["total"] for h in ("07", "08", "09")]
    expected = [
        sql(engine, "SELECT COUNT(DISTINCT station_id) FROM station_hourly WHERE HOUR(hour_start)=:h", h=h).scalar()
        for h in (7, 8, 9)
    ]
    assert hour_totals == expected and all(t < 2643 for t in hour_totals)
    named = u.get(STATIONS, params={"station_name": "마곡수명산파크3단지"}).json()
    assert any(i["station_id"] == "01167" for i in named["items"])


# ---------------------------------------------------------------- 23 상세
def test_station_detail(applied, login, engine):
    u = login("usr_a")
    d = u.get(f"{STATIONS}/01167").json()
    assert d["has_rows"] is True and d["station"]["station_name"] == "마곡수명산파크3단지 교차로"
    assert d["totals"] == {"checkout_count": 61, "return_count": 9, "net_outflow_count": 52}
    assert [h["net_outflow_count"] for h in d["hourly"]] == [34, 15, 3]
    assert d["is_candidate"] is True and d["threshold"] == 10
    assert d["candidate_reason"] == "2026-06-01 07:00~10:00 순유출 합계 +52건이 점검 기준 +10건 이상입니다."
    assert d["can_request"] is True and d["my_requests"] == []
    d7 = u.get(f"{STATIONS}/01167", params={"hour": "07"}).json()
    assert d7["totals"]["net_outflow_count"] == 34
    assert d7["candidate_reason"].startswith("2026-06-01 07:00~08:00 순유출 합계 +34건")

    # 시간대 행이 없는 대여소의 0 채움(Q-5)
    sid = sql(engine, "SELECT station_id FROM station_hourly GROUP BY station_id HAVING COUNT(*) = 1 "
                      "ORDER BY station_id LIMIT 1").scalar()
    dz = u.get(f"{STATIONS}/{sid}").json()
    assert dz["has_rows"] is True and len(dz["hourly"]) == 3
    assert sum(1 for h in dz["hourly"] if h["checkout_count"] == 0 and h["return_count"] == 0) == 2
    # 기간에 없는 대여소
    dn = u.get(f"{STATIONS}/99999").json()
    assert dn["has_rows"] is False and dn["station"] is None and dn["totals"] is None
    assert dn["hourly"] == [] and dn["is_candidate"] is False and dn["candidate_reason"] is None
    # 후보 아님
    low = u.get(STATIONS, params={"sort": "net_outflow_count,asc", "size": 1}).json()["items"][0]
    dl = u.get(f"{STATIONS}/{low['station_id']}").json()
    assert dl["is_candidate"] is False and dl["candidate_reason"] is None


# ---------------------------------------------------------------- 24 권한
def test_permissions(applied, login, engine):
    u = login("usr_a")
    assert login("adm_a").get(DASH).status_code == 200
    sql(engine, "DELETE FROM role_function_grants WHERE role_code='USER' AND menu_code='DASHBOARD' "
                "AND function_code='view'")
    r = u.get(DASH)
    assert r.status_code == 403 and r.json()["code"] in ("MENU_FORBIDDEN", "FUNCTION_FORBIDDEN")
    assert u.get(COMPARE).status_code == 403
    # periods 는 셋 중 하나(STATIONS.view)만 있어도 200
    assert u.get(PERIODS).status_code == 200
    sql(engine, "DELETE FROM role_function_grants WHERE role_code='USER' AND menu_code='STATIONS' "
                "AND function_code='view'")
    assert u.get(STATIONS).status_code == 403
    assert u.get(f"{STATIONS}/01167").status_code == 403
    r = u.get(PERIODS)
    assert r.status_code == 403 and r.json()["code"] == "MENU_FORBIDDEN"
    # 비로그인 401
    from fastapi.testclient import TestClient

    from app.main import app
    with TestClient(app) as anon:
        assert anon.get(DASH).status_code == 401
