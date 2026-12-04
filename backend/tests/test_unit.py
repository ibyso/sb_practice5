"""DB 없이 실행 가능한 단위 테스트."""

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.datetime_kst import format_kst, now_kst, parse_kst
from app.deps import get_db
from app.main import app

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import load_raw  # noqa: E402


@pytest.mark.parametrize(
    "value",
    ["2026-06-01", "2026-06-01T07:00:00", "2026-02-30 07:00:00", "2026-06-01 07:00:00+09:00",
     "2026-06-01 07:00:00.5", "2026-06-01 7:00:00", "", "2026-13-01 00:00:00",
     "2026-06-01 07:00:00Z", "2026-06-01 07:00:00\n", " 2026-06-01 07:00:00", "2026-06-01  07:00:00",
     "2026-06-01 24:00:00", "2026-06-01 07:00:60", "2026/06/01 07:00:00",
     "٢٠٢٦-06-01 07:00:00"],  # 마지막: 유니코드(아라비아-인도) 숫자
)
def test_parse_kst_rejects(value):
    with pytest.raises(ValueError):
        parse_kst(value)


def test_parse_and_format_kst():
    dt = parse_kst("2026-06-01 07:00:00")
    assert format_kst(dt) == "2026-06-01 07:00:00"
    assert now_kst().microsecond == 0 and now_kst().tzinfo is None


@pytest.fixture
def nodb_client():
    app.dependency_overrides[get_db] = lambda: None
    try:
        with TestClient(app) as c:
            yield c
    finally:
        app.dependency_overrides.clear()


def test_validation_error_is_400(nodb_client):
    r = nodb_client.post(
        "/api/auth/signup",
        json={"login_id": "1bad", "display_name": "  ", "email": "nope", "phone": "12-34",
              "password": "short", "password_confirm": "short", "extra": 1},
    )
    assert r.status_code == 400
    body = r.json()
    assert body["code"] == "VALIDATION_ERROR"
    codes = {e["field"]: e["code"] for e in body["errors"]}
    assert codes["login_id"] == "INVALID_FORMAT"
    assert codes["display_name"] == "REQUIRED"
    assert codes["email"] == "INVALID_FORMAT"
    assert codes["phone"] == "INVALID_FORMAT"
    assert codes["password"] == "TOO_SHORT"
    assert codes["extra"] == "NOT_ALLOWED"
    assert body["field"] == "login_id"
    assert "short" not in r.text  # 입력 원문(비밀번호) 미포함


def test_openapi_has_no_422():
    schema = app.openapi()
    for item in schema["paths"].values():
        for op in item.values():
            assert "422" not in op.get("responses", {})


def test_unauthenticated_is_401(nodb_client):
    r = nodb_client.get("/api/auth/me")
    assert r.status_code == 401 and r.json()["code"] == "AUTH_REQUIRED"


def test_cors_preflight(nodb_client):
    r = nodb_client.options(
        "/api/auth/login",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST",
                 "Access-Control-Request-Headers": "Content-Type, X-CSRF-Token"},
    )
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert r.headers["access-control-allow-credentials"] == "true"


def test_format_kst_aware_to_kst():
    from datetime import datetime, timezone

    assert format_kst(datetime(2026, 5, 31, 22, 0, 0, tzinfo=timezone.utc)) == "2026-06-01 07:00:00"
    assert format_kst(None) is None


def test_query_datetime_errors():
    from app.api.paging import check_dt_range, parse_dt_param
    from app.core.errors import AppError

    assert parse_dt_param(None, "from") is None
    assert parse_dt_param("2026-06-01 07:00:00", "from") == parse_kst("2026-06-01 07:00:00")
    with pytest.raises(AppError) as ei:
        parse_dt_param("2026-06-01T07:00:00", "from")
    assert ei.value.status_code == 400 and ei.value.code == "INVALID_DATETIME" and ei.value.field == "from"
    # 범위는 시작 <= 값 < 종료: 시작 == 종료 도 거부
    start = parse_kst("2026-06-01 07:00:00")
    check_dt_range(start, parse_kst("2026-06-01 07:00:01"), "to")
    with pytest.raises(AppError) as ei:
        check_dt_range(start, start, "to")
    assert ei.value.status_code == 400 and ei.value.code == "INVALID_RANGE" and ei.value.field == "to"


def test_invalid_json_body_is_400_without_position_field(nodb_client):
    r = nodb_client.post("/api/auth/signup", content=b"{bad json", headers={"Content-Type": "application/json"})
    assert r.status_code == 400
    body = r.json()
    assert body["code"] == "VALIDATION_ERROR" and "field" not in body
    assert "bad json" not in r.text


def test_validation_error_hides_input_and_password(nodb_client):
    secret = "my-secret-pw-value"
    r = nodb_client.post(
        "/api/auth/signup",
        json={"login_id": "valid_id", "display_name": "이름", "email": "a@example.com",
              "password": secret, "password_confirm": secret, "unknown": secret},
    )
    assert r.status_code == 400 and r.json()["code"] == "VALIDATION_ERROR"
    assert secret not in r.text
    assert set(r.json()) <= {"code", "message", "field", "errors", "row", "trace_id"}


def test_openapi_400_uses_error_response():
    schema = app.openapi()
    assert "ErrorResponse" in schema["components"]["schemas"]
    ops = [op for item in schema["paths"].values() for op in item.values() if isinstance(op, dict)]
    assert ops
    for op in ops:
        ref = op["responses"]["400"]["content"]["application/json"]["schema"]["$ref"]
        assert ref.endswith("/ErrorResponse")


def test_unhandled_error_is_500_with_trace_id():
    import uuid

    from app.main import create_app

    test_app = create_app()

    @test_app.get("/api/_test_boom")
    def _boom():
        raise RuntimeError("내부 상세 정보")

    with TestClient(test_app, raise_server_exceptions=False) as c:
        r = c.get("/api/_test_boom", headers={"Origin": "http://localhost:5173"})
    assert r.status_code == 500
    body = r.json()
    assert body["code"] == "INTERNAL_ERROR"
    assert body["message"] == "일시적인 오류가 발생했습니다. 잠시 후 다시 시도하세요."
    uuid.UUID(body["trace_id"])
    assert "내부 상세 정보" not in r.text and "Traceback" not in r.text
    # 오류 응답에도 CORS 헤더가 붙는다
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_cors_allowed_methods_and_headers(nodb_client):
    r = nodb_client.options(
        "/api/auth/login",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "DELETE",
                 "Access-Control-Request-Headers": "X-CSRF-Token"},
    )
    assert r.status_code == 200
    methods = {m.strip() for m in r.headers["access-control-allow-methods"].split(",")}
    assert methods == {"GET", "POST", "PUT", "PATCH", "DELETE"}
    headers = {h.strip().lower() for h in r.headers["access-control-allow-headers"].split(",")}
    assert {"content-type", "x-csrf-token"} <= headers
    # 허용되지 않은 출처는 허용 헤더를 받지 못한다
    r = nodb_client.options(
        "/api/auth/login",
        headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert r.headers.get("access-control-allow-origin") is None


def test_dev_db_guard_blocks_engine():
    """conftest 가드: 테스트 중 개발 DB 로 엔진 생성 시도 → 접속 전에 RuntimeError."""
    from app.core import db as db_module
    from app.core.settings import get_settings

    url = get_settings().database_url
    if not url:
        pytest.skip("DATABASE_URL 미설정")
    with pytest.raises(RuntimeError):
        db_module.make_engine(url)


# ---- load_raw 파일 검증 ----
def _write(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


def test_load_raw_parse_ok(tmp_path):
    p = _write(tmp_path, "master.csv",
               "﻿station_id,station_name,region_id,region_name,capacity,latitude,longitude\n"
               "00102,망원역,마포구,마포구,15,37.5556488,126.91062927\n"
               "00103,망원2,마포구,마포구,3,,\n")
    rows, errors, _ = load_raw.parse_file(load_raw.SPECS[0], p)
    assert errors == []
    assert rows[0]["station_id"] == "00102" and rows[0]["source_row_no"] == 2
    assert rows[1]["latitude"] is None and rows[1]["longitude"] is None


def test_load_raw_parse_errors(tmp_path):
    p = _write(tmp_path, "master.csv",
               "station_id,station_name,region_id,region_name,capacity,latitude,longitude\n"
               "00102,망원역,마포구,마포구,0,37.5,\n"
               ",x,y,z,1.5,100,10\n")
    rows, errors, total = load_raw.parse_file(load_raw.SPECS[0], p)
    assert total >= 4
    assert any("2행 capacity" in e for e in errors)
    assert any("2행 longitude" in e for e in errors)
    assert any("3행 station_id" in e for e in errors)
    assert any("3행 latitude" in e for e in errors)


def test_load_raw_header_mismatch(tmp_path):
    p = _write(tmp_path, "events_checkout.csv", "event_id,station_id,event_at,updated_at,event_type\n")
    _rows, errors, _ = load_raw.parse_file(load_raw.SPECS[1], p)
    assert errors and "헤더" in errors[0]


def test_load_raw_event_datetime(tmp_path):
    p = _write(tmp_path, "events_checkout.csv",
               "event_id,station_id,event_at,event_type,updated_at\n"
               "E1,01173,2026-06-01 07:00:11,CHECKOUT,2026-06-01 07:30:11\n"
               "E2,01173,2026-06-01T07:00:11,CHECKOUT,2026-02-30 07:30:11\n")
    rows, errors, total = load_raw.parse_file(load_raw.SPECS[1], p)
    assert total == 2 and len(rows) == 1
