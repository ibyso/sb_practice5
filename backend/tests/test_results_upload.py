"""전처리 결과 업로드·반영·오류 행 CSV (docs/06_results.md 2·3·4절, 10.1절 1~16·CSV, 10.2절).

- xlsx 는 tools/make_test_xlsx.py 의 build_workbook() 으로 만든다(실제 datas/station_hourly.csv 기반).
- 업로드 저장소는 tmp_path 로 바꾼다(settings.upload_dir). DB 는 TEST_DATABASE_URL 만 사용.
"""

from __future__ import annotations

import csv
import importlib.util
import io
import os
import sys
import threading
import time
from datetime import timedelta
from functools import lru_cache
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.core.datetime_kst import now_kst
from app.core.errors import AppError, register_exception_handlers
from app.core.settings import BACKEND_DIR, get_settings, upload_root
from tests.conftest import sql

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "datas"
SRC = DATA_DIR / "station_hourly.csv"

UPLOADS = "/api/admin/results/uploads"
CURRENT = "/api/admin/results/current"
ROWS = "/api/admin/results/rows"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _load_module(name: str, path: Path):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


make_xlsx = _load_module("make_test_xlsx", PROJECT_ROOT / "tools" / "make_test_xlsx.py")
load_raw = _load_module("load_raw", PROJECT_ROOT / "tools" / "load_raw.py")


@lru_cache(maxsize=None)
def xlsx(case: str = "valid", rows: int | None = None, text_numbers: bool = False, datetime_cells: bool = False):
    return make_xlsx.build_workbook(SRC, case, rows, text_numbers, datetime_cells)


# ---------------------------------------------------------------- 픽스처
@pytest.fixture(autouse=True)
def upload_dir(tmp_path, monkeypatch):
    target = tmp_path / "uploads"
    monkeypatch.setattr(get_settings(), "upload_dir", str(target))
    return target / "results"


@pytest.fixture
def users(make_user):
    return {
        "sup": make_user("sup_r", role="SUPER_ADMIN"),
        "mid": make_user("mid_r", role="MID_ADMIN"),
        "adm": make_user("adm_r", role="ADMIN"),
        "usr": make_user("usr_r", role="USER"),
    }


@pytest.fixture
def mid(users, login):
    return login("mid_r")


@pytest.fixture
def stations(clean_db):
    """원본 대여소(master.csv 2,789곳)를 테스트 DB 에 적재한다."""
    spec = next(s for s in load_raw.SPECS if s.kind == "STATIONS")
    result = load_raw.load_file(clean_db, spec, DATA_DIR / "master.csv", replace=False)
    assert result.status == "LOADED" and result.row_count == 2789
    return clean_db


def post_upload(c, content: bytes | None, name: str = "station_hourly.xlsx", kind="station_hourly",
                pin="station_hourly"):
    data = {}
    if kind is not None:
        data["result_kind"] = kind
    if pin is not None:
        data["output_pin"] = pin
    files = {"file": (name, content, XLSX_MIME)} if content is not None else None
    return c.post(UPLOADS, data=data, files=files)


def preview_ok(c, content: bytes, name: str = "station_hourly.xlsx") -> dict:
    r = post_upload(c, content, name)
    assert r.status_code == 201, r.text
    return r.json()


def apply(c, upload_id: str):
    return c.post(f"{UPLOADS}/{upload_id}/apply")


def count(engine, table: str, where: str = "1=1", **params) -> int:
    return sql(engine, f"SELECT COUNT(*) FROM {table} WHERE {where}", **params).scalar()


def upload_row(engine, upload_id) -> dict:
    return dict(sql(engine, "SELECT * FROM result_uploads WHERE id=:i", i=int(upload_id)).mappings().one())


# ================================================================ 10.2 xlsx 생성 스크립트
def test_make_xlsx_reproduces_real_csv(tmp_path):
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(xlsx()), read_only=True)
    assert wb.sheetnames == ["result"]
    rows = list(wb["result"].iter_rows(values_only=True))
    with SRC.open(encoding="utf-8") as f:
        src = list(csv.reader(f))
    assert list(rows[0]) == src[0]  # 헤더는 원본 CSV 순서 그대로
    assert len(rows) == 6999 and len(src) == 6999
    first = dict(zip(rows[0], rows[1], strict=True))
    assert first["station_id"] == "00102" and first["hour_start"] == "2026-06-01 08:00:00"
    assert first["checkout_count"] == 12 and isinstance(first["capacity"], int)

    wb = load_workbook(io.BytesIO(xlsx("valid", 5, text_numbers=True, datetime_cells=True)), read_only=True)
    first = dict(zip(*list(wb["result"].iter_rows(values_only=True))[:2], strict=True))
    assert first["checkout_count"] == "12" and first["hour_start"].hour == 8


def test_make_xlsx_cli_exit_codes(tmp_path, capsys):
    out = tmp_path / "out" / "case.xlsx"
    assert make_xlsx.main(["--src", str(SRC), "--out", str(out), "--case", "numeric_id", "--rows", "3"]) == 0
    assert out.exists() and out.stat().st_size > 0
    assert make_xlsx.main(["--src", str(SRC), "--out", str(out), "--case", "nope"]) == 1
    assert make_xlsx.main(["--src", str(tmp_path / "없음.csv"), "--out", str(out)]) == 1
    # 저장소 안이면 backend/storage/ 아래만 허용
    assert make_xlsx.main(["--src", str(SRC), "--out", str(PROJECT_ROOT / "x.xlsx")]) == 1
    assert not (PROJECT_ROOT / "x.xlsx").exists()
    assert make_xlsx.main(["--src", str(SRC), "--out", str(out), "--rows", "0"]) == 1
    with pytest.raises(SystemExit) as exc:
        make_xlsx.main(["--out", str(out)])  # --src 누락
    assert exc.value.code == 1
    capsys.readouterr()


# ================================================================ 1~3 실제 파일 미리보기·반영·재반영
def test_real_file_preview_apply_and_reapply_same_file(mid, stations, upload_dir, engine):
    content = xlsx()
    p = preview_ok(mid, content)
    assert p["status"] == "VALID" and p["can_apply"] is True
    assert (p["period_start"], p["period_end"]) == ("2026-06-01 07:00:00", "2026-06-01 10:00:00")
    assert p["row_count"] == 6998 and p["error_count"] == 0 and p["errors"] == [] and p["errors_truncated"] is False
    assert len(p["preview_rows"]) == 10 and p["preview_rows"][0]["row_no"] == 2
    assert p["preview_rows"][0]["station_id"] == "00102"  # 앞자리 0 유지
    assert p["preview_rows"][0]["checkout_count"] == "12"
    assert p["warnings"] == [] and p["active"] is None
    assert p["file_name"] == "station_hourly.xlsx" and p["file_size"] == len(content)
    assert p["upload_id"].isdigit()
    up = upload_row(engine, p["upload_id"])
    assert up["stored_path"] == f"results/{p['upload_id']}.xlsx" and up["exported_at"] is None
    assert p["expires_at"] == (up["uploaded_at"] + timedelta(hours=24)).strftime("%Y-%m-%d %H:%M:%S")
    assert (upload_dir / f"{p['upload_id']}.xlsx").exists()
    # 미리보기는 활성 결과를 바꾸지 않는다
    assert mid.get(CURRENT).json() == [] and count(engine, "station_hourly") == 0
    # 새로 고침 복원
    g = mid.get(f"{UPLOADS}/{p['upload_id']}").json()
    assert g["status"] == "VALID" and g["preview_rows"] == p["preview_rows"]

    r = apply(mid, p["upload_id"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["result"] == "APPLIED" and body["message"] == "반영했습니다."
    act = body["active"]
    assert act["upload_id"] == p["upload_id"] and act["row_count"] == 6998
    assert act["applied_by_login_id"] == "mid_r" and act["file_name"] == "station_hourly.xlsx"
    # 실제 데이터 반영 결과
    assert count(engine, "station_hourly") == 6998
    stats = sql(engine, "SELECT COUNT(DISTINCT station_id), COUNT(DISTINCT period_start), SUM(checkout_count), "
                        "SUM(return_count), SUM(net_outflow_count) FROM station_hourly").one()
    assert tuple(int(v) for v in stats) == (2643, 1, 25000, 23694, 1306)
    hourly = sql(engine, "SELECT HOUR(hour_start), SUM(checkout_count), SUM(return_count), SUM(net_outflow_count) "
                         "FROM station_hourly GROUP BY HOUR(hour_start) ORDER BY 1").all()
    assert [tuple(int(v) for v in h) for h in hourly] == [
        (7, 8661, 6799, 1862), (8, 11125, 11408, -283), (9, 5214, 5487, -273)]
    assert sql(engine, "SELECT COUNT(*) FROM station_hourly WHERE station_id LIKE '0%'").scalar() == 6998
    up = upload_row(engine, p["upload_id"])
    assert up["status"] == "APPLIED" and up["reused_rows"] == 0 and up["file_deleted_at"] is None
    assert (upload_dir / f"{p['upload_id']}.xlsx").exists()  # APPLIED 파일 보관
    cur = mid.get(CURRENT).json()
    assert len(cur) == 1 and cur[0]["upload_id"] == p["upload_id"]
    rows = mid.get(ROWS, params={"size": 100}).json()
    assert rows["total"] == 6998 and rows["result"]["file_name"] == "station_hourly.xlsx"
    ids_before = sql(engine, "SELECT id FROM station_hourly ORDER BY id").scalars().all()

    # 같은 파일 재업로드 → 동일 내용 경고 → 반영 ALREADY_APPLIED
    time.sleep(1.05)  # uploaded_at 이 초 단위로 달라지도록
    p2 = preview_ok(mid, content, name="재업로드.xlsx")
    assert p2["status"] == "VALID"
    assert [w["code"] for w in p2["warnings"]] == ["SAME_AS_ACTIVE"]
    assert p2["active"]["upload_id"] == p["upload_id"] and p2["active"]["row_count"] == 6998
    r = apply(mid, p2["upload_id"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["result"] == "ALREADY_APPLIED"
    assert body["message"] == "이미 반영된 내용입니다. 현재 파일 정보만 바꿨습니다."
    assert sql(engine, "SELECT id FROM station_hourly ORDER BY id").scalars().all() == ids_before  # 행 재사용
    cur = mid.get(CURRENT).json()
    assert len(cur) == 1 and cur[0]["upload_id"] == p2["upload_id"] and cur[0]["file_name"] == "재업로드.xlsx"
    assert cur[0]["uploaded_at"] == p2["uploaded_at"] != p["uploaded_at"]
    active = sql(engine, "SELECT upload_id, rows_upload_id, version FROM result_active").one()
    assert (active[0], active[1], active[2]) == (int(p2["upload_id"]), int(p["upload_id"]), 2)
    old = upload_row(engine, p["upload_id"])
    assert old["status"] == "REPLACED" and old["file_deleted_at"] is not None
    assert not (upload_dir / f"{p['upload_id']}.xlsx").exists()
    assert upload_row(engine, p2["upload_id"])["reused_rows"] == 1


# ================================================================ 4·5 순서 바꾼 파일, 숫자 바꾼 파일
def test_shuffled_is_same_content_and_changed_replaces(mid, stations, engine):
    p = preview_ok(mid, xlsx())
    assert apply(mid, p["upload_id"]).status_code == 200

    ps = preview_ok(mid, xlsx("shuffled"), name="shuffled.xlsx")
    assert ps["status"] == "VALID" and ps["preview_rows"][0]["row_no"] == 2
    assert [w["code"] for w in ps["warnings"]] == ["SAME_AS_ACTIVE"]
    r = apply(mid, ps["upload_id"])
    assert r.status_code == 200 and r.json()["result"] == "ALREADY_APPLIED"

    pc = preview_ok(mid, xlsx("changed"), name="changed.xlsx")
    assert [w["code"] for w in pc["warnings"]] == ["REPLACES_ACTIVE"]
    r = apply(mid, pc["upload_id"])
    assert r.status_code == 200 and r.json()["result"] == "APPLIED"
    assert upload_row(engine, pc["upload_id"])["reused_rows"] == 0
    assert upload_row(engine, ps["upload_id"])["status"] == "REPLACED"
    assert count(engine, "station_hourly") == 6998
    assert sql(engine, "SELECT COUNT(DISTINCT station_id, hour_start) FROM station_hourly").scalar() == 6998
    assert count(engine, "station_hourly", "source_upload_id = :u", u=int(pc["upload_id"])) == 6998
    row = sql(engine, "SELECT checkout_count, return_count, net_outflow_count, source_row_no FROM station_hourly "
                      "WHERE station_id='00102' AND hour_start='2026-06-01 08:00:00'").one()
    assert tuple(row) == (13, 4, 9, 2)
    assert sql(engine, "SELECT SUM(checkout_count), SUM(net_outflow_count) FROM station_hourly").one() == (25001, 1307)
    active = sql(engine, "SELECT upload_id, rows_upload_id, version FROM result_active").one()
    assert tuple(active) == (int(pc["upload_id"]), int(pc["upload_id"]), 3)


# ================================================================ 9 셀 형식이 달라도 같은 내용
def test_datetime_cells_and_text_numbers_same_content_hash(mid, stations, engine):
    hashes = []
    for kw in ({}, {"datetime_cells": True}, {"text_numbers": True}, {"datetime_cells": True, "text_numbers": True}):
        p = preview_ok(mid, xlsx("valid", 200, **kw))
        assert p["status"] == "VALID", (kw, p["errors"])
        assert p["preview_rows"][0]["hour_start"] == "2026-06-01 08:00:00"
        assert p["preview_rows"][0]["checkout_count"] == "12"
        hashes.append(upload_row(engine, p["upload_id"])["content_hash"])
    assert len(set(hashes)) == 1 and len(hashes[0]) == 64


# ================================================================ 6 파일 수준 오류
def _corrupt() -> bytes:
    data = bytearray(xlsx("valid", 5))
    return bytes(data[:200]) + b"\x00" * 50


FILE_CASES = [
    # (설명, 내용, 파일명, kind, pin, 기대 code, field, errors[0].code)
    ("csv 확장자", lambda: SRC.read_bytes(), "station_hourly.csv", "station_hourly", "station_hourly",
     "FILE_TYPE_NOT_ALLOWED", "file", None),
    ("대문자 확장자 xls", lambda: b"abc", "a.XLS", "station_hourly", "station_hourly", "FILE_TYPE_NOT_ALLOWED", "file",
     None),
    ("손상 파일", _corrupt, "broken.xlsx", "station_hourly", "station_hourly", "FILE_UNREADABLE", "file", None),
    ("xlsx 위장 텍스트", lambda: b"not a zip file", "fake.XLSX", "station_hourly", "station_hourly",
     "FILE_UNREADABLE", "file", None),
    ("result 시트 없음", lambda: xlsx("no_sheet", 5), "a.xlsx", "station_hourly", "station_hourly",
     "SHEET_NOT_FOUND", "file", None),
    ("헤더만", lambda: xlsx("header_only"), "a.xlsx", "station_hourly", "station_hourly", "NO_DATA_ROWS", "file",
     None),
    ("열 누락", lambda: xlsx("missing_header", 5), "a.xlsx", "station_hourly", "station_hourly", "HEADER_INVALID",
     "file", "HEADER_MISSING"),
    ("10MiB 초과", lambda: b"P" * (10 * 1024 * 1024 + 1), "big.xlsx", "station_hourly", "station_hourly",
     "FILE_TOO_LARGE", "file", None),
    ("0바이트", lambda: b"", "empty.xlsx", "station_hourly", "station_hourly", "FILE_EMPTY", "file", None),
    ("결과 종류 오류", lambda: xlsx("valid", 5), "a.xlsx", "other", "station_hourly", "VALIDATION_ERROR",
     "result_kind", "INVALID_CHOICE"),
    ("Pin 누락", lambda: xlsx("valid", 5), "a.xlsx", "station_hourly", None, "VALIDATION_ERROR", "output_pin",
     "REQUIRED"),
    ("파일 누락", lambda: None, "a.xlsx", "station_hourly", "station_hourly", "VALIDATION_ERROR", "file", "REQUIRED"),
]


def test_file_level_errors_leave_no_record_and_keep_active(mid, stations, engine, upload_dir):
    p = preview_ok(mid, xlsx("valid", 30))
    assert apply(mid, p["upload_id"]).status_code == 200
    before_files = sorted(f.name for f in upload_dir.iterdir())
    for label, make, name, kind, pin, code, field, first_code in FILE_CASES:
        r = post_upload(mid, make(), name=name, kind=kind, pin=pin)
        assert r.status_code == 400, (label, r.text)
        body = r.json()
        assert body["code"] == code and body.get("field") == field, (label, body)
        if first_code:
            assert body["errors"][0]["code"] == first_code, (label, body)
        assert count(engine, "result_uploads") == 1, label  # 업로드 기록 없음
        assert count(engine, "result_upload_errors") == 0, label
        assert sorted(f.name for f in upload_dir.iterdir()) == before_files, label  # 저장 파일 없음
    cur = mid.get(CURRENT).json()
    assert len(cur) == 1 and cur[0]["upload_id"] == p["upload_id"] and count(engine, "station_hourly") == 30


def test_header_errors_detail(mid, users, tmp_path):
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "result"
    header = list(make_xlsx.SPEC_ORDER)
    header.remove("capacity")
    ws.append([*header[:2], None, *header[2:], "extra", "station_id"])
    ws.append(["x"] * 14)
    buf = io.BytesIO()
    wb.save(buf)
    body = post_upload(mid, buf.getvalue()).json()
    assert body["code"] == "HEADER_INVALID" and body["field"] == "file"
    assert [(e["code"], e["field"]) for e in body["errors"]] == [
        ("HEADER_EMPTY", None), ("HEADER_UNKNOWN", "extra"), ("HEADER_DUPLICATE", "station_id"),
        ("HEADER_MISSING", "capacity")]
    assert body["message"] == body["errors"][0]["message"]


def test_too_many_rows(mid, users, monkeypatch):
    from app.services import result_file

    monkeypatch.setattr(result_file, "MAX_ROWS", 20)
    body = post_upload(mid, xlsx("valid", 21)).json()
    assert body["code"] == "TOO_MANY_ROWS" and body["field"] == "file"
    assert post_upload(mid, xlsx("valid", 20)).status_code == 201


# ================================================================ 7·8 행 오류
ROW_CASES = [
    # case, 기대 (row, column, code)
    ("numeric_id", (2, "station_id", "NUMERIC_ID")),
    ("period_mixed", (3, "period_start", "PERIOD_MIXED")),
    ("bad_datetime", (2, "hour_start", "INVALID_DATETIME")),
    ("duplicate_key", (32, "station_id", "DUPLICATE_KEY")),
    ("net_mismatch", (2, "net_outflow_count", "NET_MISMATCH")),
    ("negative_count", (2, "return_count", "NEGATIVE_COUNT")),
    ("blank_required", (2, "station_name", "REQUIRED")),
    ("unknown_station", (2, "station_id", "STATION_NOT_FOUND")),
    ("attr_conflict", (3, "capacity", "STATION_ATTR_CONFLICT")),
    ("hour_out_of_period", (2, "hour_start", "HOUR_OUT_OF_PERIOD")),
    ("period_not_commute", (2, "period_start", "PERIOD_NOT_COMMUTE")),
]


@pytest.mark.parametrize("case,expect", ROW_CASES, ids=[c for c, _ in ROW_CASES])
def test_row_error_cases(mid, stations, engine, upload_dir, case, expect):
    p = preview_ok(mid, xlsx(case, 30))
    assert p["status"] == "INVALID" and p["can_apply"] is False
    assert p["error_count"] >= 1 and p["warnings"] == []
    found = [e for e in p["errors"] if (e["row"], e["column"], e["code"]) == expect]
    assert len(found) == 1, p["errors"][:5]
    assert "None" not in found[0]["message"]
    if case == "duplicate_key":
        assert found[0]["message"] == "2행과 결과 키가 중복됩니다."
    first = p["errors"][0]  # 행 번호 → 열(파일 헤더) 순서의 첫 오류
    if case == "period_not_commute":
        assert p["error_count"] == 30 and {e["code"] for e in p["errors"]} == {"PERIOD_NOT_COMMUTE"}
    # 파일 즉시 삭제
    up = upload_row(engine, p["upload_id"])
    assert up["status"] == "INVALID" and up["file_deleted_at"] is not None and up["content_hash"] is None
    assert not (upload_dir / f"{p['upload_id']}.xlsx").exists()
    assert mid.get(f"{UPLOADS}/{p['upload_id']}").json()["preview_rows"] == []
    # 8: INVALID 반영 → 400 UPLOAD_INVALID(row·field), 활성 결과 그대로
    r = apply(mid, p["upload_id"])
    assert r.status_code == 400
    body = r.json()
    assert body["code"] == "UPLOAD_INVALID" and (body["row"], body["field"]) == (first["row"], first["column"])
    assert body["errors"][0] == {"field": first["column"], "code": first["code"], "message": first["message"]}
    assert len(body["errors"]) <= 20
    assert mid.get(CURRENT).json() == [] and count(engine, "station_hourly") == 0


def test_cell_rules_unit():
    """셀 규칙 단위 검사: 정수·일시·ID 셀 형식."""
    from datetime import datetime

    from app.services.result_file import REQUIRED_COLUMNS, validate_rows

    base = {"period_start": "2026-06-01 07:00:00", "period_end": "2026-06-01 10:00:00", "region_id": "마포구",
            "region_name": "마포구", "station_id": "00102", "station_name": "가", "hour_start": "2026-06-01 07:00:00",
            "checkout_count": 3, "return_count": 1, "net_outflow_count": 2, "capacity": 10}

    def check(**changes):
        row = {**base, **changes}
        parsed = validate_rows(REQUIRED_COLUMNS, [(2, row)], None)
        return [(e.column, e.code) for e in parsed.errors]

    assert check() == []
    assert check(checkout_count=3.0, net_outflow_count="2", capacity="10") == []
    assert check(hour_start=datetime(2026, 6, 1, 8)) == []
    assert check(checkout_count=3.5) == [("checkout_count", "INVALID_INTEGER")]
    assert check(checkout_count="1,000") == [("checkout_count", "INVALID_INTEGER")]
    assert check(checkout_count=" 3") == [("checkout_count", "INVALID_INTEGER")]
    assert check(checkout_count=True) == [("checkout_count", "INVALID_INTEGER")]
    assert check(capacity=2**31) == [("capacity", "INVALID_INTEGER")]
    assert check(capacity=0) == [("capacity", "NOT_POSITIVE")]
    assert check(station_id=" 00102") == [("station_id", "INVALID_FORMAT")]
    assert check(station_id="   ") == [("station_id", "REQUIRED")]
    assert check(region_id=12.0) == [("region_id", "NUMERIC_ID")]
    assert check(station_id="0" * 21) == [("station_id", "TOO_LONG")]
    assert check(station_name=5) == [("station_name", "INVALID_FORMAT")]
    assert check(hour_start="2026-06-01 07:00:00.5") == [("hour_start", "INVALID_DATETIME")]
    assert check(hour_start="2026-02-30 07:00:00") == [("hour_start", "INVALID_DATETIME")]
    assert check(hour_start=datetime(2026, 6, 1, 8, 0, 0, 5)) == [("hour_start", "INVALID_DATETIME")]
    assert check(hour_start=datetime(2026, 6, 1).date()) == [("hour_start", "INVALID_DATETIME")]
    assert check(hour_start=46174.0) == [("hour_start", "INVALID_DATETIME")]
    assert check(hour_start="2026-06-01 07:30:00") == [("hour_start", "HOUR_NOT_ON_HOUR")]
    assert check(period_end="2026-06-01 07:00:00", hour_start="2026-06-01 07:00:00") == [
        ("period_end", "INVALID_RANGE"), ("hour_start", "HOUR_OUT_OF_PERIOD")]
    # 여러 열 오류는 각각 기록(열 순서 = 헤더 순서)
    assert check(station_id=None, capacity=None) == [("station_id", "REQUIRED"), ("capacity", "REQUIRED")]


def test_error_store_cap_and_pages(mid, stations, engine, db):
    from app.services import results as svc
    from app.services.result_file import RowError

    p = preview_ok(mid, xlsx("period_not_commute", 30))
    r = mid.get(f"{UPLOADS}/{p['upload_id']}/errors", params={"page": 2, "size": 20})
    assert r.status_code == 200
    page = r.json()
    assert page["total"] == 30 and page["page"] == 2 and len(page["items"]) == 10
    assert page["items"][0] == {"row": 22, "column": "period_start", "code": "PERIOD_NOT_COMMUTE",
                                "message": page["items"][0]["message"]}
    # 저장 상한 10,000건
    errors = [RowError(i, "station_id", "REQUIRED", "x") for i in range(2, 10_007)]
    svc._save_errors(db, int(p["upload_id"]), errors)
    db.commit()
    assert count(engine, "result_upload_errors", "upload_id=:u", u=int(p["upload_id"])) == 10_000
    assert sql(engine, "SELECT MAX(seq) FROM result_upload_errors").scalar() == 10_000


# ================================================================ 10 원본 미적재 경고
def test_raw_stations_empty_warning(mid, users, engine):
    p = preview_ok(mid, xlsx("unknown_station", 30))
    assert p["status"] == "VALID"
    assert p["warnings"] == [{"code": "RAW_STATIONS_EMPTY",
                              "message": "원본 대여소가 적재되지 않아 대여소 ID 연결 검사를 생략했습니다."}]
    assert upload_row(engine, p["upload_id"])["warnings"] == '["RAW_STATIONS_EMPTY"]'


# ================================================================ 11·12·13 만료·이미 반영·최신성
def test_expired_upload(mid, stations, engine, upload_dir):
    p = preview_ok(mid, xlsx("valid", 30))
    sql(engine, "UPDATE result_uploads SET uploaded_at = :t WHERE id=:i",
        t=now_kst() - timedelta(hours=25), i=int(p["upload_id"]))
    assert mid.get(f"{UPLOADS}/{p['upload_id']}").json()["can_apply"] is False
    r = apply(mid, p["upload_id"])
    assert r.status_code == 409 and r.json()["code"] == "UPLOAD_EXPIRED"
    up = upload_row(engine, p["upload_id"])
    assert up["status"] == "EXPIRED" and up["file_deleted_at"] is not None
    assert not (upload_dir / f"{p['upload_id']}.xlsx").exists()
    r = apply(mid, p["upload_id"])
    assert r.status_code == 409 and r.json()["code"] == "UPLOAD_STATE"
    assert count(engine, "station_hourly") == 0


def test_reapply_applied_upload_is_state_error(mid, stations):
    p = preview_ok(mid, xlsx("valid", 30))
    assert apply(mid, p["upload_id"]).status_code == 200
    r = apply(mid, p["upload_id"])
    assert r.status_code == 409 and r.json() == {
        "code": "UPLOAD_STATE", "message": "이미 처리된 업로드입니다. 다시 업로드하세요.", "trace_id": None}


def test_stale_upload_keeps_newer_active(mid, stations, engine, upload_dir):
    a = preview_ok(mid, xlsx("valid", 30), name="a.xlsx")
    b = preview_ok(mid, xlsx("changed", 30), name="b.xlsx")
    assert int(b["upload_id"]) > int(a["upload_id"])
    assert apply(mid, b["upload_id"]).json()["result"] == "APPLIED"
    r = apply(mid, a["upload_id"])
    assert r.status_code == 409 and r.json()["code"] == "UPLOAD_STALE"
    assert r.json()["message"] == "더 최근 업로드가 이미 반영되어 있습니다. 현재 결과를 유지합니다."
    assert upload_row(engine, a["upload_id"])["status"] == "STALE"
    assert not (upload_dir / f"{a['upload_id']}.xlsx").exists()
    cur = mid.get(CURRENT).json()
    assert [c["upload_id"] for c in cur] == [b["upload_id"]]
    assert count(engine, "station_hourly", "source_upload_id=:u", u=int(b["upload_id"])) == 30


# ================================================================ 14 저장 실패
def test_insert_failure_rolls_back_and_marks_failed(mid, stations, engine, upload_dir, monkeypatch):
    from app.services import results as svc

    a = preview_ok(mid, xlsx("valid", 30))
    assert apply(mid, a["upload_id"]).status_code == 200
    ids_before = sql(engine, "SELECT id FROM station_hourly ORDER BY id").scalars().all()
    b = preview_ok(mid, xlsx("changed", 30))

    def boom(*_a, **_k):
        raise RuntimeError("bulk insert 실패 모의")

    monkeypatch.setattr(svc, "insert_rows", boom)
    r = apply(mid, b["upload_id"])
    assert r.status_code == 500
    assert r.json()["code"] == "INTERNAL_ERROR" and r.json()["trace_id"]
    assert sql(engine, "SELECT id FROM station_hourly ORDER BY id").scalars().all() == ids_before
    assert [c["upload_id"] for c in mid.get(CURRENT).json()] == [a["upload_id"]]
    assert upload_row(engine, a["upload_id"])["status"] == "APPLIED"
    up = upload_row(engine, b["upload_id"])
    assert up["status"] == "FAILED" and up["file_deleted_at"] is not None
    assert not (upload_dir / f"{b['upload_id']}.xlsx").exists()


# ================================================================ 동시 반영 직렬화
def _parallel(clients, paths):
    barrier = threading.Barrier(len(clients))
    results = [None] * len(clients)

    def run(i):
        barrier.wait()
        results[i] = clients[i].post(paths[i])

    threads = [threading.Thread(target=run, args=(i,)) for i in range(len(clients))]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    return results


def test_concurrent_apply_same_upload_only_one_succeeds(users, login, stations, engine):
    c1, c2 = login("mid_r"), login("sup_r")
    p = preview_ok(c1, xlsx("valid", 300))
    path = f"{UPLOADS}/{p['upload_id']}/apply"
    r1, r2 = _parallel([c1, c2], [path, path])
    codes = sorted([r1.status_code, r2.status_code])
    assert codes == [200, 409], (r1.text, r2.text)
    loser = r1 if r1.status_code == 409 else r2
    assert loser.json()["code"] in ("UPLOAD_STATE", "CONFLICT")
    assert count(engine, "result_active") == 1 and count(engine, "station_hourly") == 300


def test_concurrent_apply_different_uploads_same_scope(users, login, stations, engine):
    c1, c2 = login("mid_r"), login("sup_r")
    a = preview_ok(c1, xlsx("valid", 300))
    b = preview_ok(c2, xlsx("changed", 300))
    r1, r2 = _parallel([c1, c2], [f"{UPLOADS}/{a['upload_id']}/apply", f"{UPLOADS}/{b['upload_id']}/apply"])
    statuses = [r1.status_code, r2.status_code]
    assert 200 in statuses and set(statuses) <= {200, 409}, (r1.text, r2.text)
    for r in (r1, r2):
        if r.status_code == 409:
            assert r.json()["code"] in ("CONFLICT", "UPLOAD_STALE")
    # 어떤 순서로 처리돼도 활성 결과는 1개, 행은 그 결과의 행만 중복 없이 300행
    assert count(engine, "result_active") == 1
    active = sql(engine, "SELECT upload_id, rows_upload_id, row_count FROM result_active").one()
    assert active[2] == 300 and count(engine, "station_hourly") == 300
    assert count(engine, "station_hourly", "source_upload_id=:u", u=active[1]) == 300
    applied = sql(engine, "SELECT id FROM result_uploads WHERE status='APPLIED'").scalars().all()
    assert applied == [active[0]]


# ================================================================ 15 권한
def test_permissions(client, users, login, stations, engine):
    content = xlsx("valid", 30)
    m = login("mid_r")
    p = preview_ok(m, content)
    uid = p["upload_id"]
    get_paths = [f"{UPLOADS}/{uid}", f"{UPLOADS}/{uid}/errors", f"{UPLOADS}/{uid}/errors.csv", CURRENT, ROWS]
    # 비로그인 401
    assert post_upload(client, content).status_code == 401
    assert client.post(f"{UPLOADS}/{uid}/apply").json()["code"] == "AUTH_REQUIRED"
    for path in get_paths:
        assert client.get(path).status_code == 401, path
    # CSRF 없음 403
    nocsrf = login("mid_r")
    nocsrf.headers.pop("X-CSRF-Token")
    assert post_upload(nocsrf, content).json()["code"] == "CSRF_INVALID"
    assert nocsrf.post(f"{UPLOADS}/{uid}/apply").json()["code"] == "CSRF_INVALID"
    # USER: 메뉴 없음
    usr = login("usr_r")
    assert post_upload(usr, content).json()["code"] == "MENU_FORBIDDEN"
    for path in get_paths:
        r = usr.get(path)
        assert r.status_code == 403 and r.json()["code"] == "MENU_FORBIDDEN", path
    # ADMIN: view 만
    adm = login("adm_r")
    assert post_upload(adm, content).json()["code"] == "FUNCTION_FORBIDDEN"
    assert adm.post(f"{UPLOADS}/{uid}/apply").json()["code"] == "FUNCTION_FORBIDDEN"
    for path in get_paths[:3]:
        assert adm.get(path).json()["code"] == "FUNCTION_FORBIDDEN", path
    assert adm.get(CURRENT).status_code == 200 and adm.get(ROWS).status_code == 200
    # 업로드 기록은 MID 의 1건뿐
    assert count(engine, "result_uploads") == 1
    # 없는 ID 404
    for path in (f"{UPLOADS}/999999", f"{UPLOADS}/999999/errors", f"{UPLOADS}/999999/errors.csv"):
        assert m.get(path).status_code == 404, path
    assert m.post(f"{UPLOADS}/999999/apply").json()["code"] == "NOT_FOUND"
    # MID: 반영 200
    assert apply(m, uid).status_code == 200


def test_menu_disabled_blocks_super(users, login, engine):
    sup = login("sup_r")
    assert sup.get(CURRENT).status_code == 200
    sql(engine, "UPDATE menus SET is_active=0 WHERE code='ADMIN_RESULTS'")
    assert sup.get(CURRENT).json()["code"] == "MENU_FORBIDDEN"


# ================================================================ 16 결과 행 목록
def test_rows_listing(mid, stations):
    empty = mid.get(ROWS).json()
    assert empty == {"items": [], "total": 0, "page": 1, "size": 20, "result": None}
    assert mid.get(ROWS, params={"period_start": "2026-06-01"}).json()["code"] == "INVALID_DATETIME"
    p = preview_ok(mid, xlsx("valid", 60))
    assert apply(mid, p["upload_id"]).status_code == 200

    body = mid.get(ROWS).json()
    assert body["total"] == 60 and len(body["items"]) == 20
    assert body["result"] == {"period_start": "2026-06-01 07:00:00", "period_end": "2026-06-01 10:00:00",
                              "file_name": "station_hourly.xlsx", "uploaded_at": p["uploaded_at"]}
    items = body["items"]
    assert [(i["station_id"], i["hour_start"]) for i in items] == sorted((i["station_id"], i["hour_start"])
                                                                       for i in items)
    first = items[0]
    assert isinstance(first["id"], str) and isinstance(first["checkout_count"], int)
    assert set(first) == {"id", "source_row_no", "period_start", "period_end", "hour_start", "station_id",
                          "station_name", "region_id", "region_name", "capacity", "checkout_count",
                          "return_count", "net_outflow_count"}
    # 필터·정렬·페이지
    h07 = mid.get(ROWS, params={"hour": "07", "size": 100}).json()
    assert h07["total"] > 0 and all(i["hour_start"] == "2026-06-01 07:00:00" for i in h07["items"])
    one = mid.get(ROWS, params={"station_id": "00102"}).json()
    assert one["total"] == 3 and {i["station_id"] for i in one["items"]} == {"00102"}
    assert [i["hour_start"][11:13] for i in one["items"]] == ["07", "08", "09"]
    name = mid.get(ROWS, params={"station_name": "망원역"}).json()
    assert name["total"] >= 3 and all("망원역" in i["station_name"] for i in name["items"])
    assert mid.get(ROWS, params={"station_name": "%"}).json()["total"] == 0
    region = mid.get(ROWS, params={"region_id": "마포구", "size": 100}).json()
    assert region["total"] > 0 and {i["region_id"] for i in region["items"]} == {"마포구"}
    desc = mid.get(ROWS, params={"sort": "net_outflow_count,desc", "size": 100}).json()["items"]
    keys = [(-i["net_outflow_count"], i["station_id"], i["hour_start"]) for i in desc]
    assert keys == sorted(keys)
    p2 = mid.get(ROWS, params={"page": 3, "size": 25}).json()
    assert p2["page"] == 3 and len(p2["items"]) == 10
    assert mid.get(ROWS, params={"period_start": "2026-06-01 07:00:00"}).json()["total"] == 60
    # 입력 오류
    assert mid.get(ROWS, params={"sort": "nope,asc"}).status_code == 400
    r = mid.get(ROWS, params={"hour": "10"}).json()
    assert r["code"] == "VALIDATION_ERROR" and r["errors"][0]["code"] == "INVALID_CHOICE" and r["field"] == "hour"
    r = mid.get(ROWS, params={"period_start": "2026-06-02 07:00:00"}).json()
    assert r["code"] == "VALIDATION_ERROR" and r["errors"][0]["code"] == "PERIOD_NOT_FOUND"
    assert r["field"] == "period_start"


# ================================================================ 8.7 오류 행 CSV
def test_errors_csv(mid, users, login, stations, engine):
    p = preview_ok(mid, xlsx("net_mismatch", 30))
    r = mid.get(f"{UPLOADS}/{p['upload_id']}/errors.csv")
    assert r.status_code == 200
    assert r.headers["content-type"] == "text/csv; charset=utf-8"
    assert r.headers["content-disposition"] == f'attachment; filename="station_hourly_errors_{p["upload_id"]}.csv"'
    raw = r.content
    assert raw.startswith(b"\xef\xbb\xbf")
    text = raw[3:].decode("utf-8")
    assert text.endswith("\r\n") and "\n" not in text.replace("\r\n", "")
    lines = list(csv.reader(io.StringIO(text, newline="")))
    assert lines[0] == ["upload_id", "row_no", "column", "code", "message"]
    assert len(lines) == 1 + p["error_count"]
    assert lines[1][:4] == [p["upload_id"], "2", "net_outflow_count", "NET_MISMATCH"]

    # 상한 초과(저장 건수 < error_count) → TRUNCATED 줄
    sql(engine, "UPDATE result_uploads SET error_count = error_count + 5 WHERE id=:i", i=int(p["upload_id"]))
    lines = list(csv.reader(io.StringIO(mid.get(f"{UPLOADS}/{p['upload_id']}/errors.csv").content[3:].decode(),
                                        newline="")))
    assert lines[-1] == [p["upload_id"], "", "", "TRUNCATED", "오류가 5건 더 있습니다."]

    # 0건 → 헤더만
    ok = preview_ok(mid, xlsx("valid", 30))
    r = mid.get(f"{UPLOADS}/{ok['upload_id']}/errors.csv")
    assert r.status_code == 200 and r.content == b"\xef\xbb\xbfupload_id,row_no,column,code,message\r\n"
    # 권한·404
    assert login("adm_r").get(f"{UPLOADS}/{p['upload_id']}/errors.csv").json()["code"] == "FUNCTION_FORBIDDEN"
    assert mid.get(f"{UPLOADS}/999999/errors.csv").json()["code"] == "NOT_FOUND"


def test_errors_csv_file_level_revalidation_errors(mid, stations, engine, upload_dir):
    """반영 시 재검증에서 파일이 사라졌으면 INVALID + 행 번호 없는 오류, CSV 는 row_no·column 빈칸."""
    p = preview_ok(mid, xlsx("valid", 30))
    (upload_dir / f"{p['upload_id']}.xlsx").unlink()
    r = apply(mid, p["upload_id"])
    assert r.status_code == 400 and r.json()["code"] == "UPLOAD_INVALID"
    assert "row" not in r.json() and "field" not in r.json()
    assert upload_row(engine, p["upload_id"])["status"] == "INVALID"
    lines = mid.get(f"{UPLOADS}/{p['upload_id']}/errors.csv").content[3:].decode().split("\r\n")
    assert lines[1].startswith(f"{p['upload_id']},,,FILE_UNREADABLE,")


def test_cors_exposes_content_disposition(client):
    r = client.get(CURRENT, headers={"Origin": get_settings().frontend_origin})
    assert "content-disposition" in r.headers.get("access-control-expose-headers", "").lower()


# ================================================================ 정리(2.8)
def test_cleanup_expires_and_removes_orphans(mid, stations, engine, upload_dir, db):
    from app.services import results as svc

    a = preview_ok(mid, xlsx("valid", 30))
    b = preview_ok(mid, xlsx("changed", 30))
    assert apply(mid, b["upload_id"]).status_code == 200
    sql(engine, "UPDATE result_uploads SET uploaded_at=:t WHERE id=:i",
        t=now_kst() - timedelta(hours=24), i=int(a["upload_id"]))
    # 고아·임시 파일: 25시간 전 → 삭제, 방금 만든 것 → 유지
    old_ts = time.time() - 25 * 3600
    for name in ("9999.part", "9998.xlsx"):
        (upload_dir / name).write_bytes(b"x")
        os.utime(upload_dir / name, (old_ts, old_ts))
    (upload_dir / "9997.part").write_bytes(b"x")
    # 방금 만든 고아 파일은 24시간 전까지 유지
    (upload_dir / "9996.xlsx").write_bytes(b"x")
    os.utime(upload_dir / f"{b['upload_id']}.xlsx", (old_ts, old_ts))  # APPLIED 파일은 오래돼도 유지

    counts = svc.cleanup_result_uploads(db, now_kst())
    assert counts["expired"] == 1 and counts["orphans"] == 2
    up = upload_row(engine, a["upload_id"])
    assert up["status"] == "EXPIRED" and up["file_deleted_at"] is not None
    names = sorted(f.name for f in upload_dir.iterdir())
    assert names == sorted([f"{b['upload_id']}.xlsx", "9997.part", "9996.xlsx"])

    # 미리보기 요청에서도 정리가 실행된다
    c = preview_ok(mid, xlsx("valid", 30))
    sql(engine, "UPDATE result_uploads SET uploaded_at=:t WHERE id=:i",
        t=now_kst() - timedelta(hours=30), i=int(c["upload_id"]))
    preview_ok(mid, xlsx("valid", 30))
    assert upload_row(engine, c["upload_id"])["status"] == "EXPIRED"


def test_cli_cleanup_uploads(users, capsys):
    from app import cli

    assert cli.main(["cleanup-uploads"]) == 0
    assert "정리 완료" in capsys.readouterr().out


# ================================================================ 공통 변경 단위 검사
def test_app_error_extra_adds_current_only_when_given():
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/a")
    def a():
        raise AppError(409, "VERSION_CONFLICT", "충돌", extra={"current": {"status": "IN_REVIEW", "version": 3}})

    @app.get("/b")
    def b():
        raise AppError(409, "CONFLICT", "충돌")

    c = TestClient(app)
    assert c.get("/a").json() == {"code": "VERSION_CONFLICT", "message": "충돌",
                                  "current": {"status": "IN_REVIEW", "version": 3}, "trace_id": None}
    assert c.get("/b").json() == {"code": "CONFLICT", "message": "충돌", "trace_id": None}


def test_upload_root_relative_to_backend(monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "upload_dir", "storage/uploads")
    assert upload_root() == BACKEND_DIR / "storage" / "uploads"
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path))
    assert upload_root() == tmp_path


def test_require_any_permission(users, db):
    from app.deps import AuthContext, require_any_permission
    from app.models import User

    dep = require_any_permission([("DASHBOARD", "view"), ("ADMIN_RESULTS", "apply")])
    req = Request({"type": "http", "method": "GET", "headers": []})

    def run(login_id):
        user = db.query(User).filter_by(login_id=login_id).one()
        return dep(req, AuthContext(user=user, session=None), db)

    for login_id in ("usr_r", "adm_r", "mid_r", "sup_r"):
        assert run(login_id).user.login_id == login_id
    only = require_any_permission([("ADMIN_RESULTS", "apply")])
    user = db.query(User).filter_by(login_id="adm_r").one()
    with pytest.raises(AppError) as exc:
        only(req, AuthContext(user=user, session=None), db)
    assert exc.value.status_code == 403 and exc.value.code == "MENU_FORBIDDEN"


def test_blank_rows_skipped_and_row_numbers_kept(mid, stations):
    """완전히 빈 행(중간·끝 서식 행)은 행 수에서 빠지고, 오류 행 번호는 Excel 행 번호 그대로."""
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(xlsx("valid", 5)))
    ws = wb["result"]
    ws.insert_rows(4)  # 4행을 빈 행으로(원래 4행 이후는 한 칸씩 밀림)
    ws.cell(row=9, column=1).value = ""  # 9행: 빈 문자열만 있는 행
    ws.cell(row=20, column=3).value = None  # 끝쪽 서식만 있는 행
    col = [c.value for c in ws[1]].index("checkout_count") + 1
    ws.cell(row=5, column=col).value = "x"  # 원래 데이터 3행째 → Excel 5행
    buf = io.BytesIO()
    wb.save(buf)
    p = preview_ok(mid, buf.getvalue())
    assert p["row_count"] == 5 and p["status"] == "INVALID"
    assert [(e["row"], e["column"], e["code"]) for e in p["errors"]] == [(5, "checkout_count", "INVALID_INTEGER")]
    assert [r["row_no"] for r in p["preview_rows"]] == [2, 3, 5, 6, 7]


# ================================================================ 9.4 결과 키 DB 정렬 기준·긴 정수(QA 7·8)
def _rows_xlsx(changes: list[dict]) -> bytes:
    """실제 CSV 첫 행을 바탕으로 행마다 값을 바꿔 xlsx 를 만든다(정수 열은 숫자 셀)."""
    from openpyxl import Workbook

    header, data = make_xlsx.read_csv(SRC, 1)
    base = dict(data[0])
    for col in make_xlsx.INT_COLUMNS:
        base[col] = int(base[col])
    wb = Workbook()
    ws = wb.active
    ws.title = "result"
    ws.append(header)
    for change in changes:
        row = {**base, **change}
        ws.append([row[c] for c in header])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _codes(p: dict) -> list[tuple]:
    return [(e["row"], e["column"], e["code"]) for e in p["errors"]]


def test_station_id_collation_matches_unique_key(engine, db, monkeypatch):
    """판정에 쓰는 정렬 규칙이 실제 고유 키 열(station_hourly.station_id)의 정렬 규칙과 같고,
    비교 키는 묶음 질의(KEY_BATCH)를 나눠도 ID 별로 바르게 대응한다."""
    from app.services import results as svc

    got = sql(engine, "SELECT COLLATION_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() "
                      "AND TABLE_NAME='station_hourly' AND COLUMN_NAME='station_id'").scalar()
    assert got == svc.STATION_ID_COLLATION
    monkeypatch.setattr(svc, "KEY_BATCH", 2)
    keys = svc.station_id_keys(db, {"ST-A", "st-a", "ST-B", "00102", "００１０２"})
    assert len(keys) == 5
    assert keys["ST-A"] == keys["st-a"] and keys["00102"] == keys["００１０２"]
    assert len({keys["ST-A"], keys["ST-B"], keys["00102"]}) == 3
    assert svc.station_id_keys(db, set()) == {}


def test_duplicate_key_case_only_raw_empty(mid, users, engine):
    """원본 대여소가 비어 있어도 대소문자만 다른 대여소 ID 두 행(같은 시간)은 DUPLICATE_KEY(반영 시 1062 가 아님)."""
    p = preview_ok(mid, _rows_xlsx([{"station_id": "ST-A"}, {"station_id": "st-a"}]))
    assert p["status"] == "INVALID" and p["can_apply"] is False
    assert _codes(p) == [(3, "station_id", "DUPLICATE_KEY")]
    assert p["errors"][0]["message"] == "2행과 결과 키가 중복됩니다."
    assert count(engine, "station_hourly") == 0


def test_duplicate_key_case_only_with_raw_stations(mid, stations, engine):
    """원본 대여소가 있을 때: 첫 행은 STATION_NOT_FOUND, 둘째 행은 DUPLICATE_KEY(한 셀 첫 오류)."""
    p = preview_ok(mid, _rows_xlsx([{"station_id": "ST-A"}, {"station_id": "st-a"}]))
    assert p["status"] == "INVALID"
    assert _codes(p) == [(2, "station_id", "STATION_NOT_FOUND"), (3, "station_id", "DUPLICATE_KEY")]
    # 원본에 있는 ID 와 DB 정렬상 같은 전각 숫자 ID → 둘째 행 DUPLICATE_KEY
    p = preview_ok(mid, _rows_xlsx([{"station_id": "00102"}, {"station_id": "００１０２"}]))
    assert _codes(p) == [(3, "station_id", "DUPLICATE_KEY")]


def test_station_attr_conflict_case_only(mid, users):
    """대소문자만 다른 대여소 ID 는 같은 대여소로 보고 속성 충돌을 판정한다. 저장 값은 원문 유지."""
    rows = [{"station_id": "ST-A", "hour_start": "2026-06-01 07:00:00", "capacity": 10},
            {"station_id": "st-a", "hour_start": "2026-06-01 08:00:00", "capacity": 11}]
    p = preview_ok(mid, _rows_xlsx(rows))
    assert _codes(p) == [(3, "capacity", "STATION_ATTR_CONFLICT")]
    # 서로 다른 ID 는 그대로 VALID, 미리보기 표시는 원문
    rows[1]["station_id"] = "ST-B"
    p = preview_ok(mid, _rows_xlsx(rows))
    assert p["status"] == "VALID"
    assert [r["station_id"] for r in p["preview_rows"]] == ["ST-A", "ST-B"]


def test_revalidate_uses_db_collation(mid, users, engine, upload_dir):
    """반영 재검증도 같은 기준: 저장 파일이 대소문자 중복으로 바뀌면 400 UPLOAD_INVALID(DUPLICATE_KEY)."""
    p = preview_ok(mid, _rows_xlsx([{"station_id": "ST-A"}, {"station_id": "ST-B"}]))
    assert p["status"] == "VALID"
    (upload_dir / f"{p['upload_id']}.xlsx").write_bytes(_rows_xlsx([{"station_id": "ST-A"}, {"station_id": "st-a"}]))
    r = apply(mid, p["upload_id"])
    assert r.status_code == 400, r.text
    body = r.json()
    assert body["code"] == "UPLOAD_INVALID" and body["errors"][0]["code"] == "DUPLICATE_KEY"
    assert count(engine, "station_hourly") == 0


def test_long_integer_text_is_invalid_integer(mid, stations):
    """5,000자리 정수 문자열 셀은 500 이 아니라 INVALID_INTEGER 행 오류(201)."""
    from app.services.result_file import REQUIRED_COLUMNS, validate_rows

    base = {"period_start": "2026-06-01 07:00:00", "period_end": "2026-06-01 10:00:00", "region_id": "마포구",
            "region_name": "마포구", "station_id": "00102", "station_name": "가", "hour_start": "2026-06-01 07:00:00",
            "checkout_count": 3, "return_count": 1, "net_outflow_count": 2, "capacity": 10}
    for value in ("1" * 5000, "-" + "9" * 5000, "1" * 11, "-2147483649"):
        parsed = validate_rows(REQUIRED_COLUMNS, [(2, {**base, "capacity": value})], None)
        assert [(e.column, e.code, e.message) for e in parsed.errors] == [
            ("capacity", "INVALID_INTEGER", "거치 용량 값이 허용 범위를 벗어났습니다.")], value
    # 앞자리 0 은 기존과 같이 값으로 본다(경계값 포함)
    for value, expect in (("0" * 5000 + "10", []), ("2147483647", []), ("-2147483648", ["NOT_POSITIVE"])):
        parsed = validate_rows(REQUIRED_COLUMNS, [(2, {**base, "capacity": value})], None)
        assert [e.code for e in parsed.errors] == expect, value

    r = post_upload(mid, _rows_xlsx([{"checkout_count": "1" * 5000}]))
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["status"] == "INVALID" and _codes(p) == [(2, "checkout_count", "INVALID_INTEGER")]


# ================================================================ 10.3 원본 대여소 존재 확인 DB 정렬 기준(T6-3)
def _add_raw_station(engine, station_id: str) -> None:
    """현재 STATIONS 적재본(최신 1건)에 대여소 1곳을 추가한다(테스트 DB 전용)."""
    sql(engine, "INSERT INTO raw_stations (import_file_id, source_row_no, loaded_at, station_id, station_name, "
                "region_id, region_name, capacity) SELECT id, 99999, loaded_at, :s, '테스트', 'R', 'R', 10 "
                "FROM raw_import_files WHERE file_kind='STATIONS' ORDER BY loaded_at DESC, id DESC LIMIT 1",
        s=station_id)


def test_station_not_found_uses_db_collation(mid, stations, engine, upload_dir):
    """원본 ID 와 대소문자·전각만 다른 ID 는 원본에 있는 것으로 본다(분석 조인의 ci 정렬과 같음).
    저장·표시 값은 원문 그대로, 반영 재검증도 같은 기준. 정말 없는 ID 는 여전히 STATION_NOT_FOUND."""
    _add_raw_station(engine, "ST-A")
    # 대소문자만 다름
    p = preview_ok(mid, _rows_xlsx([{"station_id": "st-a"}]))
    assert p["status"] == "VALID", p["errors"]
    assert p["preview_rows"][0]["station_id"] == "st-a"
    # 전각 숫자(원본 '00102')
    p2 = preview_ok(mid, _rows_xlsx([{"station_id": "００１０２", "hour_start": "2026-06-01 08:00:00"}]))
    assert p2["status"] == "VALID", p2["errors"]
    # 원본에 정말 없는 ID
    p3 = preview_ok(mid, _rows_xlsx([{"station_id": "st-b"}]))
    assert _codes(p3) == [(2, "station_id", "STATION_NOT_FOUND")]
    # 반영 재검증도 같은 기준 → 200, 저장 값은 원문
    r = apply(mid, p["upload_id"])
    assert r.status_code == 200, r.text
    assert sql(engine, "SELECT station_id FROM station_hourly").scalars().all() == ["st-a"]


def test_revalidate_station_not_found_uses_db_collation(mid, stations, engine, upload_dir):
    """반영 재검증: 저장 파일이 원본과 대소문자만 다른 ID 로 바뀌면 STATION_NOT_FOUND 가 아니라 내용 불일치로 판정된다."""
    _add_raw_station(engine, "ST-A")
    p = preview_ok(mid, _rows_xlsx([{"station_id": "ST-A"}]))
    assert p["status"] == "VALID", p["errors"]
    (upload_dir / f"{p['upload_id']}.xlsx").write_bytes(_rows_xlsx([{"station_id": "st-a"}]))
    r = apply(mid, p["upload_id"])
    assert r.status_code == 400, r.text
    assert [e["code"] for e in r.json()["errors"]] == ["FILE_UNREADABLE"]  # 행 오류(STATION_NOT_FOUND) 없음
