"""원본 CSV 적재(tools/load_raw.py)와 원본 조회 API (docs/04_raw_data.md).

- 실제 원본 3개(datas/)는 테스트 DB 에만 적재한다(개발 DB 사용 금지, conftest 가드).
- 적재에 시간이 걸리므로 이 모듈은 conftest 의 clean_db 를 덮어써서, `raw_data` 를 요청한 테스트에서는
  원본 테이블을 비우지 않고 유지한다. 원본이 기대 상태(3종 2,789/25,000/25,000행)가 아니면 그때 다시 적재하므로
  다른 테스트 파일·테스트 실행 순서와 무관하게 동작한다.
"""

from __future__ import annotations

import importlib.util
import sys
import time
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import func, insert, select, text

from app.models import Base, RawBikeCheckout, RawBikeReturn, RawImportFile, RawStation
from tests.conftest import MUTABLE_TABLES, SNAPSHOT_TABLES, _state, sql

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "datas"
RAW_TABLES = ["raw_bike_returns", "raw_bike_checkouts", "raw_stations", "raw_import_files"]
# 계약(04 2절) 기대 건수
EXPECTED = {"STATIONS": 2789, "CHECKOUTS": 25000, "RETURNS": 25000}

FILES = "/api/admin/raw/files"
STATIONS = "/api/admin/raw/stations"
CHECKOUTS = "/api/admin/raw/checkouts"
RETURNS = "/api/admin/raw/returns"
MENUS = "/api/admin/menus"
MA = "/api/admin/permissions/menu-access"


def _import_loader():
    spec = importlib.util.spec_from_file_location("load_raw", PROJECT_ROOT / "tools" / "load_raw.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["load_raw"] = module
    spec.loader.exec_module(module)
    return module


load_raw = _import_loader()
SPEC = {s.kind: s for s in load_raw.SPECS}

STATION_HEAD = ",".join(load_raw.STATION_HEADER)
EVENT_HEAD = ",".join(load_raw.EVENT_HEADER)

# ---- 적재 원본 준비 ----
# 실제 master.csv 의 일부 좌표는 소수 최대 15자리(예 37.520088200000004)다. D-060(리비전 0005)으로
# DECIMAL(17,15)/(18,15) 로 넓혀 원본 그대로 2,789행을 적재한다. 원본 파일은 수정하지 않는다.
_REAL_MASTER_ROWS, _REAL_MASTER_ERRORS, _ = load_raw.parse_file(SPEC["STATIONS"], DATA_DIR / "master.csv")
LOADABLE = EXPECTED


@pytest.fixture(scope="module")
def source_dir() -> Path:
    return DATA_DIR


# ---- 픽스처 ----
@pytest.fixture
def clean_db(engine, request):
    """conftest.clean_db 덮어쓰기: `raw_data` 를 쓰는 테스트는 원본 테이블을 유지한다."""
    keep_raw = "raw_data" in request.fixturenames
    tables = [t for t in MUTABLE_TABLES if not (keep_raw and t in RAW_TABLES)]
    with engine.begin() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        for t in tables + SNAPSHOT_TABLES:
            conn.execute(text(f"TRUNCATE TABLE `{t}`"))
        for t in SNAPSHOT_TABLES:
            rows = _state["snapshot"][t]
            if rows:
                conn.execute(insert(Base.metadata.tables[t]), rows)
        conn.execute(text("SET FOREIGN_KEY_CHECKS=1"))
    yield engine


def _truncate_raw(engine) -> None:
    with engine.begin() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        for t in RAW_TABLES:
            conn.execute(text(f"TRUNCATE TABLE `{t}`"))
        conn.execute(text("SET FOREIGN_KEY_CHECKS=1"))


def raw_counts(engine) -> dict:
    """{'files': 파일 기록 수, 'STATIONS': n, 'CHECKOUTS': n, 'RETURNS': n}"""
    with engine.connect() as conn:
        return {
            "files": conn.execute(select(func.count()).select_from(RawImportFile)).scalar_one(),
            "STATIONS": conn.execute(select(func.count()).select_from(RawStation)).scalar_one(),
            "CHECKOUTS": conn.execute(select(func.count()).select_from(RawBikeCheckout)).scalar_one(),
            "RETURNS": conn.execute(select(func.count()).select_from(RawBikeReturn)).scalar_one(),
        }


def _is_fully_loaded(engine) -> bool:
    c = raw_counts(engine)
    return c["files"] == 3 and all(c[k] == v for k, v in LOADABLE.items())


@pytest.fixture
def raw_data(engine, source_dir):
    """원본 3개가 적재된 상태를 보장한다(이미 적재돼 있으면 재사용)."""
    if not _is_fully_loaded(engine):
        _truncate_raw(engine)
        results = load_raw.load_all(engine, source_dir, replace=False)
        assert [r.status for r in results] == ["LOADED"] * 3, [(r.kind, r.errors) for r in results]
    return engine


def write_csv(path: Path, header: str, rows: list[str], bom: bool = False) -> Path:
    content = "\n".join([header, *rows]) + "\n"
    path.write_bytes((b"\xef\xbb\xbf" if bom else b"") + content.encode("utf-8"))
    return path


# ======================================================================
# 1. 적재 스크립트 — 원본이 비어 있는 상태에서 시작하는 테스트
# ======================================================================
def test_real_event_files_validate_25000_each():
    for kind, name in (("CHECKOUTS", "events_checkout.csv"), ("RETURNS", "events_return.csv")):
        rows, errors, total = load_raw.parse_file(SPEC[kind], DATA_DIR / name)
        assert errors == [] and total == 0 and len(rows) == 25000


def test_real_master_validates_2789_rows():
    assert _REAL_MASTER_ERRORS == [] and len(_REAL_MASTER_ROWS) == 2789
    # 소수 8자리를 넘는 좌표(26행)도 반올림 없이 원본 문자열과 같은 값으로 변환된다(D-060)
    by_id = {r["station_id"]: r for r in _REAL_MASTER_ROWS}
    assert str(by_id["00224"]["latitude"]) == "37.520088200000004"
    assert str(by_id["00383"]["latitude"]) == "37.565849299999996"


def test_coordinate_frac_digits_limit_15(tmp_path):
    """좌표 소수 15자리는 그대로 받고, 16자리 이상은 반올림하지 않고 파일 전체를 거부한다."""
    ok = write_csv(tmp_path / "ok.csv", STATION_HEAD,
                   ["00001,가,마포구,마포구,10,37.123456789012345,126.123456789012345",
                    "00002,나,마포구,마포구,10,-90.000000000000000,-180.000000000000000"])
    rows, errors, _ = load_raw.parse_file(SPEC["STATIONS"], ok)
    assert errors == []
    assert [(str(r["latitude"]), str(r["longitude"])) for r in rows] == [
        ("37.123456789012345", "126.123456789012345"),
        ("-90.000000000000000", "-180.000000000000000"),
    ]
    bad = write_csv(tmp_path / "bad.csv", STATION_HEAD,
                    ["00001,가,마포구,마포구,10,37.1234567890123456,126.9",
                     "00002,나,마포구,마포구,10,37.5,126.1234567890123456"])
    rows, errors, total = load_raw.parse_file(SPEC["STATIONS"], bad)
    assert total == 2 and len(errors) == 2
    assert "2행 latitude: 소수 자릿수" in errors[0] and "소수 15자리" in errors[0]
    assert "3행 longitude: 소수 자릿수" in errors[1] and "소수 15자리" in errors[1]


def test_coordinate_15_digits_round_trip_db_and_api(clean_db, tmp_path, login, admins):
    """소수 15자리 좌표가 DB 에 변형 없이 저장되고 조회 API 에서도 같은 값으로 나온다."""
    write_csv(tmp_path / "master.csv", STATION_HEAD,
              ["00224,롯데캐슬 앞,영등포구,영등포구,20,37.520088200000004,126.93236542",
               "00383,신당역 12번 출구 뒤,중구,중구,22,37.565849299999996,127.0164032"])
    result = load_raw.load_file(clean_db, SPEC["STATIONS"], tmp_path / "master.csv", replace=False)
    assert result.status == "LOADED" and result.row_count == 2
    rows = sql(clean_db, "SELECT station_id, latitude, longitude FROM raw_stations ORDER BY station_id").all()
    assert [(r[0], r[1], r[2]) for r in rows] == [
        ("00224", Decimal("37.520088200000004"), Decimal("126.93236542")),
        ("00383", Decimal("37.565849299999996"), Decimal("127.0164032")),
    ]
    # DB 문자열 표현(scale 15): 원본 숫자 뒤에 0 만 붙는다
    assert str(rows[0][1]) == "37.520088200000004" and str(rows[0][2]) == "126.932365420000000"
    # API 응답(JSON 숫자): 원본과 같은 값
    items = login("adm_a").get(STATIONS, params={"sort": "station_id,asc"}).json()["items"]
    assert [(i["station_id"], i["latitude"], i["longitude"]) for i in items] == [
        ("00224", 37.520088200000004, 126.93236542),
        ("00383", 37.565849299999996, 127.0164032),
    ]


def test_load_files_counts_leading_zero_skip_and_replace(clean_db, source_dir, capsys):
    engine = clean_db
    t0 = time.perf_counter()
    results = load_raw.load_all(engine, source_dir, replace=False)
    elapsed = time.perf_counter() - t0
    assert {r.kind: (r.status, r.row_count) for r in results} == {k: ("LOADED", v) for k, v in LOADABLE.items()}
    assert raw_counts(engine) == {"files": 3, **LOADABLE}
    with capsys.disabled():
        print(f"\n[적재 시간] 원본 3개 최초 적재 {elapsed:.1f}초 ({LOADABLE})")

    # 파일 기록: 파일 이름·행 수·sha256
    files = sql(engine, "SELECT file_kind, file_name, row_count, sha256 FROM raw_import_files ORDER BY id").all()
    assert [(f[0], f[1], f[2]) for f in files] == [
        ("STATIONS", "master.csv", LOADABLE["STATIONS"]),
        ("CHECKOUTS", "events_checkout.csv", 25000),
        ("RETURNS", "events_return.csv", 25000),
    ]
    assert files[0][3] == load_raw.sha256_of(source_dir / "master.csv")
    assert files[1][3] == load_raw.sha256_of(DATA_DIR / "events_checkout.csv")
    # events_update.csv 는 적재하지 않음
    assert sql(engine, "SELECT COUNT(*) FROM raw_import_files WHERE file_name='events_update.csv'").scalar() == 0

    # 앞자리 0 보존 (CSV 첫 데이터 행 = source_row_no 2)
    st = sql(engine, "SELECT station_id, source_row_no, capacity, latitude, longitude FROM raw_stations "
                     "WHERE station_id='00102'").one()
    assert st[1] == 2 and st[2] == 15 and str(st[3]) == "37.555648800000000" and str(st[4]) == "126.910629270000000"
    assert sql(engine, "SELECT COUNT(*) FROM raw_stations WHERE station_id LIKE '0%'").scalar() > 0
    ev = sql(engine, "SELECT station_id, event_at, event_type, updated_at, source_row_no FROM raw_bike_checkouts "
                     "WHERE event_id='SEOUL-2606-0011604-C'").one()
    assert ev[0] == "01173" and str(ev[1]) == "2026-06-01 07:00:11" and ev[2] == "CHECKOUT"
    assert str(ev[3]) == "2026-06-01 07:30:11" and ev[4] == 2
    # loaded_at 은 파일 기록과 같은 값(초 단위)
    assert sql(engine, "SELECT COUNT(DISTINCT loaded_at) FROM raw_bike_returns").scalar() == 1

    # 같은 파일 재실행 → 건너뜀, 변화 없음
    ids_before = sql(engine, "SELECT id FROM raw_import_files ORDER BY id").scalars().all()
    results = load_raw.load_all(engine, source_dir, replace=False)
    assert [r.status for r in results] == ["SKIPPED"] * 3
    assert raw_counts(engine) == {"files": 3, **LOADABLE}
    assert sql(engine, "SELECT id FROM raw_import_files ORDER BY id").scalars().all() == ids_before

    # --replace → 기존 행·파일 기록을 지우고 다시 적재, 건수 동일
    t0 = time.perf_counter()
    results = load_raw.load_all(engine, source_dir, replace=True)
    elapsed = time.perf_counter() - t0
    assert [(r.status, r.row_count) for r in results] == [("LOADED", v) for v in LOADABLE.values()]
    assert raw_counts(engine) == {"files": 3, **LOADABLE}
    ids_after = sql(engine, "SELECT id FROM raw_import_files ORDER BY id").scalars().all()
    assert set(ids_after).isdisjoint(ids_before)
    with capsys.disabled():
        print(f"[적재 시간] --replace 재적재 {elapsed:.1f}초")


def test_cli_main_loads_bom_file_into_test_db_and_skips_rerun(clean_db, tmp_path, capsys):
    """CLI(--use-test-db): BOM 있는 정상 파일 적재 → 종료 코드 0, 재실행은 건너뜀."""
    write_csv(tmp_path / "master.csv", STATION_HEAD,
              ["00001,가 대여소,마포구,마포구,10,37.5,126.9", "0002,나 대여소,마포구,마포구,7,,"], bom=True)
    write_csv(tmp_path / "events_checkout.csv", EVENT_HEAD,
              ["E-1,00001,2026-06-01 07:00:00,CHECKOUT,2026-06-01 07:10:00"], bom=True)
    write_csv(tmp_path / "events_return.csv", EVENT_HEAD,
              ["E-1R,0002,2026-06-01 07:20:00,RETURN,2026-06-01 07:30:00"])
    assert load_raw.main(["--data-dir", str(tmp_path), "--use-test-db"]) == 0
    out = capsys.readouterr().out
    assert "[적재] STATIONS master.csv: 2행" in out
    assert raw_counts(clean_db) == {"files": 3, "STATIONS": 2, "CHECKOUTS": 1, "RETURNS": 1}
    rows = sql(clean_db, "SELECT station_id, latitude, longitude FROM raw_stations ORDER BY source_row_no").all()
    assert [(r[0], r[1], r[2]) for r in rows][1] == ("0002", None, None)
    assert rows[0][0] == "00001"

    assert load_raw.main(["--data-dir", str(tmp_path), "--use-test-db"]) == 0
    assert out.count("[건너뜀]") == 0 and capsys.readouterr().out.count("[건너뜀]") == 3
    assert raw_counts(clean_db)["files"] == 3


def test_cli_main_rejects_bad_file_exit_code_1(clean_db, tmp_path, capsys):
    write_csv(tmp_path / "master.csv", STATION_HEAD, ["00001,가,마포구,마포구,abc,37.5,126.9"])
    write_csv(tmp_path / "events_checkout.csv", EVENT_HEAD, [])
    write_csv(tmp_path / "events_return.csv", EVENT_HEAD, [])
    assert load_raw.main(["--data-dir", str(tmp_path), "--use-test-db"]) == 1
    err = capsys.readouterr().err
    assert "[실패] STATIONS master.csv" in err and "2행 capacity" in err
    assert raw_counts(clean_db)["STATIONS"] == 0


def test_cli_main_missing_data_dir_exit_1(clean_db, tmp_path):
    assert load_raw.main(["--data-dir", str(tmp_path / "없음"), "--use-test-db"]) == 1


STATION_OK = "00001,가 대여소,마포구,마포구,10,37.5,126.9"
EVENT_OK = "E-1,00001,2026-06-01 07:00:00,CHECKOUT,2026-06-01 07:10:00"


@pytest.mark.parametrize(
    "kind,header,rows,expect",
    [
        # 헤더 불일치(열 이름·순서·공백·누락)
        ("STATIONS", "station_id,station_name,region_id,region_name,capacity,longitude,latitude", [STATION_OK],
         "헤더가 규격과 다릅니다"),
        ("STATIONS", STATION_HEAD.replace("capacity", "capacity "), [STATION_OK], "헤더가 규격과 다릅니다"),
        ("CHECKOUTS", "event_id,station_id,event_at,event_type", [EVENT_OK], "헤더가 규격과 다릅니다"),
        ("CHECKOUTS", "", [], "헤더"),
        # 필수 공백
        ("STATIONS", STATION_HEAD, ["00001,,마포구,마포구,10,37.5,126.9"], "2행 station_name: 필수 값이 비어"),
        ("STATIONS", STATION_HEAD, ["00001,가,   ,마포구,10,37.5,126.9"], "2행 region_id: 필수 값이 비어"),
        ("CHECKOUTS", EVENT_HEAD, [",00001,2026-06-01 07:00:00,CHECKOUT,2026-06-01 07:10:00"],
         "2행 event_id: 필수 값이 비어"),
        ("RETURNS", EVENT_HEAD, ["E-1,00001,2026-06-01 07:00:00,,2026-06-01 07:10:00"],
         "2행 event_type: 필수 값이 비어"),
        # 앞뒤 공백은 고치지 않고 거부
        ("STATIONS", STATION_HEAD, [" 00001,가,마포구,마포구,10,37.5,126.9"], "2행 station_id: 앞뒤 공백"),
        # 정수 형식·범위
        ("STATIONS", STATION_HEAD, ["00001,가,마포구,마포구,abc,37.5,126.9"], "2행 capacity: 양의 정수가 아닙니다"),
        ("STATIONS", STATION_HEAD, ["00001,가,마포구,마포구,0,37.5,126.9"], "2행 capacity: 양의 정수가 아닙니다"),
        ("STATIONS", STATION_HEAD, ["00001,가,마포구,마포구,1.5,37.5,126.9"], "2행 capacity: 양의 정수가 아닙니다"),
        ("STATIONS", STATION_HEAD, ["00001,가,마포구,마포구,١٢,37.5,126.9"], "2행 capacity: 양의 정수가 아닙니다"),
        ("STATIONS", STATION_HEAD, ["00001,가,마포구,마포구,9999999999,37.5,126.9"], "2행 capacity: 허용 범위"),
        # 소수 형식·자릿수·범위
        ("STATIONS", STATION_HEAD, ["00001,가,마포구,마포구,10,37.5.1,126.9"], "2행 latitude: 소수 형식"),
        ("STATIONS", STATION_HEAD, ["00001,가,마포구,마포구,10,٣٧.٥,126.9"], "2행 latitude: 소수 형식"),
        ("STATIONS", STATION_HEAD, ["00001,가,마포구,마포구,10,1e1,126.9"], "2행 latitude: 소수 형식"),
        ("STATIONS", STATION_HEAD, ["00001,가,마포구,마포구,10,37.1234567890123456,126.9"], "2행 latitude: 소수 자릿수"),
        ("STATIONS", STATION_HEAD, ["00001,가,마포구,마포구,10,37.5,126.1234567890123456"], "2행 longitude: 소수 자릿수"),
        ("STATIONS", STATION_HEAD, ["00001,가,마포구,마포구,10,123.5,126.9"], "2행 latitude: 소수 자릿수"),
        ("STATIONS", STATION_HEAD, ["00001,가,마포구,마포구,10,91,126.9"], "2행 latitude: 범위"),
        ("STATIONS", STATION_HEAD, ["00001,가,마포구,마포구,10,37.5,180.5"], "2행 longitude: 범위"),
        # 좌표 한쪽만
        ("STATIONS", STATION_HEAD, ["00001,가,마포구,마포구,10,37.5,"], "2행 longitude: 위도·경도는 함께"),
        ("STATIONS", STATION_HEAD, ["00001,가,마포구,마포구,10,,126.9"], "2행 latitude: 위도·경도는 함께"),
        # 일시 형식
        ("CHECKOUTS", EVENT_HEAD, ["E-1,00001,2026-06-01T07:00:00,CHECKOUT,2026-06-01 07:10:00"],
         "2행 event_at: 일시 형식"),
        ("CHECKOUTS", EVENT_HEAD, ["E-1,00001,2026-06-01,CHECKOUT,2026-06-01 07:10:00"], "2행 event_at: 일시 형식"),
        ("RETURNS", EVENT_HEAD, ["E-1,00001,2026-06-01 07:00:00,RETURN,2026-02-30 07:10:00"],
         "2행 updated_at: 일시 형식"),
        ("RETURNS", EVENT_HEAD, ["E-1,00001,2026-06-01 07:00:00.5,RETURN,2026-06-01 07:10:00"],
         "2행 event_at: 일시 형식"),
        # 길이 초과·열 수·파일 내 중복 대여소
        ("STATIONS", STATION_HEAD, ["0" * 21 + ",가,마포구,마포구,10,37.5,126.9"], "2행 station_id: 20자"),
        ("CHECKOUTS", EVENT_HEAD, ["E-1,00001,2026-06-01 07:00:00,CHECKOUT"], "2행: 열 수가 4개"),
        ("STATIONS", STATION_HEAD, [STATION_OK, "00001,나,마포구,마포구,5,,"], "3행 station_id: 파일 안에서 중복"),
    ],
)
def test_invalid_file_rejected_without_db_change(clean_db, tmp_path, kind, header, rows, expect):
    """잘못된 파일은 정상 행이 섞여 있어도 파일 전체를 적재하지 않고, 기존 적재본(--replace 여도)은 그대로."""
    spec = SPEC[kind]
    good_dir = tmp_path / "good"
    good_dir.mkdir()
    good_rows = [STATION_OK] if kind == "STATIONS" else [EVENT_OK]
    good_header = STATION_HEAD if kind == "STATIONS" else EVENT_HEAD
    good = write_csv(good_dir / spec.file_name, good_header, good_rows)
    assert load_raw.load_file(clean_db, spec, good, replace=False).status == "LOADED"
    before = raw_counts(clean_db)
    file_ids = sql(clean_db, "SELECT id FROM raw_import_files").scalars().all()

    extra = STATION_OK.replace("00001", "00009") if kind == "STATIONS" else EVENT_OK.replace("E-1,", "E-9,")
    bad_rows = [*rows, extra] if rows else []  # 오류 행 뒤에 정상 행을 섞는다
    bad = write_csv(tmp_path / spec.file_name, header, bad_rows)
    for replace in (False, True):
        result = load_raw.load_file(clean_db, spec, bad, replace=replace)
        assert result.status == "FAILED"
        assert any(expect in m for m in result.errors), result.errors
        assert raw_counts(clean_db) == before
        assert sql(clean_db, "SELECT id FROM raw_import_files").scalars().all() == file_ids


def test_errors_capped_at_20_with_total(clean_db, tmp_path):
    rows = [f"{i:05d},가,마포구,마포구,x,37.5,126.9" for i in range(25)]
    path = write_csv(tmp_path / "master.csv", STATION_HEAD, rows)
    result = load_raw.load_file(clean_db, SPEC["STATIONS"], path, replace=False)
    assert result.status == "FAILED" and result.error_total == 25 and len(result.errors) == 20
    assert result.errors[0].startswith("2행 capacity") and result.errors[-1].startswith("21행 capacity")
    assert raw_counts(clean_db)["files"] == 0


def test_non_utf8_file_rejected(clean_db, tmp_path):
    path = tmp_path / "master.csv"
    path.write_bytes((STATION_HEAD + "\n00001,가,마포구,마포구,10,37.5,126.9\n").encode("cp949"))
    result = load_raw.load_file(clean_db, SPEC["STATIONS"], path, replace=False)
    assert result.status == "FAILED" and any("UTF-8" in m for m in result.errors)
    assert raw_counts(clean_db)["files"] == 0


def test_different_file_without_replace_is_refused(clean_db, tmp_path):
    spec = SPEC["CHECKOUTS"]
    a = write_csv(tmp_path / "events_checkout.csv", EVENT_HEAD, [EVENT_OK])
    assert load_raw.load_file(clean_db, spec, a, replace=False).status == "LOADED"
    d = tmp_path / "b"
    d.mkdir()
    b = write_csv(d / "events_checkout.csv", EVENT_HEAD, [EVENT_OK, EVENT_OK.replace("E-1", "E-2")])
    r = load_raw.load_file(clean_db, spec, b, replace=False)
    assert r.status == "FAILED" and "--replace" in r.errors[0]
    assert raw_counts(clean_db)["CHECKOUTS"] == 1
    # event_id 는 UNIQUE 가 아니므로 같은 event_id 중복 행도 적재된다(D-027)
    c = write_csv(d / "events_checkout.csv", EVENT_HEAD, [EVENT_OK, EVENT_OK])
    r = load_raw.load_file(clean_db, spec, c, replace=True)
    assert r.status == "LOADED" and r.row_count == 2
    assert raw_counts(clean_db) == {"files": 1, "STATIONS": 0, "CHECKOUTS": 2, "RETURNS": 0}


def test_bulk_insert_in_batches_of_1000(clean_db, tmp_path, monkeypatch):
    """1,000행 단위 bulk insert: 2,500행 → 3회 실행."""
    rows = [f"E-{i},00001,2026-06-01 07:00:00,CHECKOUT,2026-06-01 07:10:00" for i in range(2500)]
    path = write_csv(tmp_path / "events_checkout.csv", EVENT_HEAD, rows)
    calls = []
    from sqlalchemy.engine import Connection

    original = Connection.execute

    def spy(self, statement, parameters=None, *a, **kw):
        if isinstance(parameters, list):
            calls.append(len(parameters))
        return original(self, statement, parameters, *a, **kw)

    monkeypatch.setattr(Connection, "execute", spy)
    r = load_raw.load_file(clean_db, SPEC["CHECKOUTS"], path, replace=False)
    monkeypatch.undo()
    assert r.status == "LOADED" and calls == [1000, 1000, 500]
    assert raw_counts(clean_db)["CHECKOUTS"] == 2500


# ---- 같은 종류 동시 적재 직렬화 (9.5, GET_LOCK) ----
def _kind_lock_name(engine, kind: str) -> str:
    """load_raw 가 쓰는 종류별 이름 잠금(DB 이름 포함, 다른 DB 적재와 충돌하지 않음)."""
    return f"load_raw:{engine.url.database}:{kind}"


def _pause_after_existing_check(monkeypatch, wait_seconds: float = 2.0):
    """기존 적재본 확인 SELECT 직후 두 스레드가 서로를 기다리게 해 경쟁 구간을 강제로 겹친다.
    잠금으로 직렬화되면 한쪽은 GET_LOCK 에서 대기하므로 Barrier 가 시간 초과로 깨지고 각자 계속 진행한다."""
    import threading

    from sqlalchemy.engine import Connection
    from sqlalchemy.sql import Select

    barrier = threading.Barrier(2)
    original = Connection.execute

    def spy(self, statement, parameters=None, *a, **kw):
        res = original(self, statement, parameters, *a, **kw)
        if isinstance(statement, Select) and "raw_import_files" in str(statement):
            try:
                barrier.wait(timeout=wait_seconds)
            except threading.BrokenBarrierError:
                pass
        return res

    monkeypatch.setattr(Connection, "execute", spy)


def _run_concurrently(engine, spec, paths, replace=False):
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(load_raw.load_file, engine, spec, p, replace) for p in paths]
        return [f.result(timeout=60) for f in futures]


def test_concurrent_same_file_loads_only_once(clean_db, tmp_path, monkeypatch):
    """빈 DB 에서 두 쪽이 같은 파일을 동시에 적재 → 적재본 1건만 커밋, 다른 쪽은 대기 후 건너뜀."""
    path = write_csv(tmp_path / "master.csv", STATION_HEAD, [STATION_OK])
    _pause_after_existing_check(monkeypatch)
    results = _run_concurrently(clean_db, SPEC["STATIONS"], [path, path])
    monkeypatch.undo()
    assert sorted(r.status for r in results) == ["LOADED", "SKIPPED"], [(r.status, r.errors) for r in results]
    assert raw_counts(clean_db) == {"files": 1, "STATIONS": 1, "CHECKOUTS": 0, "RETURNS": 0}
    assert sql(clean_db, "SELECT IS_FREE_LOCK(:n)", n=_kind_lock_name(clean_db, "STATIONS")).scalar() == 1


def test_concurrent_different_files_second_refused(clean_db, tmp_path, monkeypatch):
    """sha256 이 다른 같은 종류 파일 동시 적재 → 1건만 커밋, 다른 쪽은 기존 규칙대로 거부(--replace 안내)."""
    a = write_csv(tmp_path / "events_checkout.csv", EVENT_HEAD, [EVENT_OK])
    d = tmp_path / "b"
    d.mkdir()
    b = write_csv(d / "events_checkout.csv", EVENT_HEAD, [EVENT_OK, EVENT_OK.replace("E-1", "E-2")])
    _pause_after_existing_check(monkeypatch)
    results = _run_concurrently(clean_db, SPEC["CHECKOUTS"], [a, b])
    monkeypatch.undo()
    assert sorted(r.status for r in results) == ["FAILED", "LOADED"], [(r.status, r.errors) for r in results]
    failed = next(r for r in results if r.status == "FAILED")
    assert "--replace" in failed.errors[0]
    assert raw_counts(clean_db)["files"] == 1
    loaded = next(r for r in results if r.status == "LOADED")
    assert raw_counts(clean_db)["CHECKOUTS"] == loaded.row_count


def test_concurrent_replace_serialized_single_file(clean_db, tmp_path, monkeypatch):
    """--replace 동시 실행도 직렬화되어 최종 적재본은 1건."""
    a = write_csv(tmp_path / "events_return.csv", EVENT_HEAD, [EVENT_OK])
    d = tmp_path / "b"
    d.mkdir()
    b = write_csv(d / "events_return.csv", EVENT_HEAD, [EVENT_OK, EVENT_OK.replace("E-1", "E-2")])
    _pause_after_existing_check(monkeypatch)
    results = _run_concurrently(clean_db, SPEC["RETURNS"], [a, b], replace=True)
    monkeypatch.undo()
    assert [r.status for r in results] == ["LOADED", "LOADED"]
    c = raw_counts(clean_db)
    assert c["files"] == 1 and c["RETURNS"] in (1, 2)
    assert sql(clean_db, "SELECT row_count FROM raw_import_files").scalar() == c["RETURNS"]


def test_lock_timeout_fails_with_exit_1_and_no_change(clean_db, tmp_path, monkeypatch, capsys):
    """다른 접속이 그 종류의 잠금을 쥐고 있으면 timeout 후 [실패]·종료 코드 1, 그 종류 데이터 변화 없음.
    다른 종류는 각자 처리된다."""
    write_csv(tmp_path / "master.csv", STATION_HEAD, [STATION_OK])
    write_csv(tmp_path / "events_checkout.csv", EVENT_HEAD, [EVENT_OK])
    write_csv(tmp_path / "events_return.csv", EVENT_HEAD, [EVENT_OK])
    monkeypatch.setattr(load_raw, "LOCK_TIMEOUT_SECONDS", 1, raising=False)
    name = _kind_lock_name(clean_db, "STATIONS")
    with clean_db.connect() as holder:
        assert holder.execute(text("SELECT GET_LOCK(:n, 0)"), {"n": name}).scalar() == 1
        try:
            t0 = time.perf_counter()
            code = load_raw.main(["--data-dir", str(tmp_path), "--use-test-db"])
            elapsed = time.perf_counter() - t0
        finally:
            holder.execute(text("SELECT RELEASE_LOCK(:n)"), {"n": name})
    assert code == 1
    captured = capsys.readouterr()
    assert "[실패] STATIONS master.csv: 오류 1건" in captured.err
    assert "다른 적재가 진행 중" in captured.err
    assert "[적재] CHECKOUTS events_checkout.csv: 1행" in captured.out
    assert "[적재] RETURNS events_return.csv: 1행" in captured.out
    assert raw_counts(clean_db) == {"files": 2, "STATIONS": 0, "CHECKOUTS": 1, "RETURNS": 1}
    assert elapsed >= 1


def test_lock_released_on_exception(clean_db, tmp_path, monkeypatch):
    """적재 도중 DB 예외가 나도 잠금이 해제되고 트랜잭션은 롤백된다(다음 적재가 바로 가능)."""
    from sqlalchemy.engine import Connection
    from sqlalchemy.exc import OperationalError

    path = write_csv(tmp_path / "master.csv", STATION_HEAD, [STATION_OK])
    original = Connection.execute

    def boom(self, statement, parameters=None, *a, **kw):
        if isinstance(parameters, list):  # 행 bulk insert 시점
            raise OperationalError("bulk insert", {}, Exception("강제 실패"))
        return original(self, statement, parameters, *a, **kw)

    monkeypatch.setattr(Connection, "execute", boom)
    results = load_raw.load_all(clean_db, tmp_path, replace=False)
    monkeypatch.undo()
    assert results[0].status == "FAILED" and results[0].errors == ["DB 오류: OperationalError"]
    assert raw_counts(clean_db)["files"] == 0
    assert sql(clean_db, "SELECT IS_FREE_LOCK(:n)", n=_kind_lock_name(clean_db, "STATIONS")).scalar() == 1
    monkeypatch.setattr(load_raw, "LOCK_TIMEOUT_SECONDS", 1, raising=False)
    assert load_raw.load_file(clean_db, SPEC["STATIONS"], path, replace=False).status == "LOADED"


# ======================================================================
# 2. 조회 API — 적재 없음·권한
# ======================================================================
@pytest.fixture
def admins(make_user):
    return {
        "sup_a": make_user("sup_a", role="SUPER_ADMIN"),
        "adm_a": make_user("adm_a", role="ADMIN"),
        "usr_a": make_user("usr_a", role="USER"),
    }


def test_no_loaded_data_returns_empty_and_file_null(login, admins):
    c = login("adm_a")
    assert c.get(FILES).json() == []
    for path in (STATIONS, CHECKOUTS, RETURNS):
        r = c.get(path)
        assert r.status_code == 200
        assert r.json() == {"items": [], "total": 0, "page": 1, "size": 20, "file": None}
    # 적재가 없어도 입력 검증은 먼저 수행
    assert c.get(STATIONS, params={"sort": "nope,asc"}).status_code == 400
    assert c.get(CHECKOUTS, params={"date_from": "2026-06-01"}).status_code == 400


def test_raw_api_auth_and_permissions(client, login, admins):
    for path in (FILES, STATIONS, CHECKOUTS, RETURNS):
        r = client.get(path)
        assert r.status_code == 401 and r.json()["code"] == "AUTH_REQUIRED"
    usr = login("usr_a")
    for path in (FILES, STATIONS, CHECKOUTS, RETURNS):
        r = usr.get(path)
        assert r.status_code == 403 and r.json()["code"] == "MENU_FORBIDDEN"
    sup, adm = login("sup_a"), login("adm_a")
    for path in (FILES, STATIONS, CHECKOUTS, RETURNS):
        assert sup.get(path).status_code == 200 and adm.get(path).status_code == 200

    # 접근권 회수 → 다음 요청부터 403
    assert sup.put(MA, json={"role_code": "ADMIN", "menu_code": "ADMIN_RAW", "granted": False}).status_code == 200
    for path in (FILES, STATIONS, CHECKOUTS, RETURNS):
        r = adm.get(path)
        assert r.status_code == 403 and r.json()["code"] == "MENU_FORBIDDEN"
    assert sup.get(STATIONS).status_code == 200
    assert sup.put(MA, json={"role_code": "ADMIN", "menu_code": "ADMIN_RAW", "granted": True}).status_code == 200
    assert adm.get(STATIONS).status_code == 200

    # 메뉴 비활성 → 최고관리자도 403
    assert sup.patch(f"{MENUS}/ADMIN_RAW", json={"is_active": False}).status_code == 200
    for c in (sup, adm):
        for path in (FILES, STATIONS, CHECKOUTS, RETURNS):
            r = c.get(path)
            assert r.status_code == 403 and r.json()["code"] == "MENU_FORBIDDEN"


# ======================================================================
# 3. 조회 API — 실제 원본 적재본 사용 (raw_data: 모듈 내 재사용)
# ======================================================================
@pytest.fixture
def adm(raw_data, login, admins):
    return login("adm_a")


def _db_scalar(engine, statement, **params):
    return sql(engine, statement, **params).scalar()


def test_files_list(adm, raw_data):
    r = adm.get(FILES)
    assert r.status_code == 200
    body = r.json()
    assert [(f["file_kind"], f["file_name"], f["row_count"]) for f in body] == [
        ("STATIONS", "master.csv", LOADABLE["STATIONS"]),
        ("CHECKOUTS", "events_checkout.csv", 25000),
        ("RETURNS", "events_return.csv", 25000),
    ]
    for f in body:
        assert set(f) == {"id", "file_kind", "file_name", "row_count", "loaded_at"}
        assert isinstance(f["id"], str) and f["id"].isdigit()
        assert len(f["loaded_at"]) == 19 and f["loaded_at"][10] == " "


def test_stations_default_page_fields_and_file_meta(adm, raw_data):
    r = adm.get(STATIONS)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == LOADABLE["STATIONS"] and body["page"] == 1 and body["size"] == 20 and len(body["items"]) == 20
    assert set(body["file"]) == {"file_name", "loaded_at", "row_count"}
    assert body["file"]["file_name"] == "master.csv" and body["file"]["row_count"] == LOADABLE["STATIONS"]
    item = body["items"][0]
    assert set(item) == {"id", "source_row_no", "loaded_at", "station_id", "station_name", "region_id",
                         "region_name", "capacity", "latitude", "longitude"}
    assert isinstance(item["id"], str)
    assert item["loaded_at"] == body["file"]["loaded_at"]
    # 기본 정렬 station_id asc, 앞자리 0 보존
    ids = [i["station_id"] for i in body["items"]]
    assert ids == sorted(ids) and ids[0].startswith("0")
    first = adm.get(STATIONS, params={"station_id": "00102"}).json()
    assert first["total"] == 1
    st = first["items"][0]
    assert st["station_id"] == "00102" and st["source_row_no"] == 2 and st["capacity"] == 15
    assert st["latitude"] == 37.5556488 and st["longitude"] == 126.91062927
    assert isinstance(st["capacity"], int) and isinstance(st["latitude"], float)
    # 소수 15자리 원본 좌표도 반올림 없이 같은 값으로 응답(D-060)
    st = adm.get(STATIONS, params={"station_id": "00224"}).json()["items"][0]
    assert st["latitude"] == 37.520088200000004 and st["longitude"] == 126.93236542
    # 일치 검색: 앞자리 0 이 빠진 값은 다른 값
    assert adm.get(STATIONS, params={"station_id": "102"}).json()["total"] == 0


def test_stations_null_coordinates(adm, raw_data):
    """빈 좌표는 null (원본에 없으면 한 행을 테스트 DB 에서 비워서 확인)."""
    sid = _db_scalar(raw_data, "SELECT station_id FROM raw_stations ORDER BY id LIMIT 1")
    lat, lon = sql(raw_data, "SELECT latitude, longitude FROM raw_stations WHERE station_id=:s", s=sid).one()
    sql(raw_data, "UPDATE raw_stations SET latitude=NULL, longitude=NULL WHERE station_id=:s", s=sid)
    try:
        item = adm.get(STATIONS, params={"station_id": sid}).json()["items"][0]
        assert item["latitude"] is None and item["longitude"] is None
    finally:
        sql(raw_data, "UPDATE raw_stations SET latitude=:a, longitude=:b WHERE station_id=:s", a=lat, b=lon, s=sid)


def test_stations_filters(adm, raw_data):
    e = raw_data
    # 부분 검색(대여소명·지역명), 일치(region_id)
    r = adm.get(STATIONS, params={"station_name": "망원역", "size": 100}).json()
    assert r["total"] == _db_scalar(e, "SELECT COUNT(*) FROM raw_stations WHERE station_name LIKE '%망원역%'") > 0
    assert all("망원역" in i["station_name"] for i in r["items"])
    r = adm.get(STATIONS, params={"region_id": "마포구"}).json()
    assert r["total"] == _db_scalar(e, "SELECT COUNT(*) FROM raw_stations WHERE region_id='마포구'") > 0
    assert adm.get(STATIONS, params={"region_id": "마포"}).json()["total"] == 0  # 일치 검색
    r = adm.get(STATIONS, params={"region_name": "포구"}).json()
    assert r["total"] == _db_scalar(e, "SELECT COUNT(*) FROM raw_stations WHERE region_name LIKE '%포구%'") > 0
    # LIKE 특수문자는 문자 그대로
    assert adm.get(STATIONS, params={"station_name": "%"}).json()["total"] == _db_scalar(
        e, "SELECT COUNT(*) FROM raw_stations WHERE INSTR(station_name, '%') > 0")
    # 용량 범위(양 끝 포함)
    r = adm.get(STATIONS, params={"capacity_min": 10, "capacity_max": 15, "size": 100}).json()
    assert r["total"] == _db_scalar(e, "SELECT COUNT(*) FROM raw_stations WHERE capacity BETWEEN 10 AND 15") > 0
    assert all(10 <= i["capacity"] <= 15 for i in r["items"])
    # 좌표 범위
    r = adm.get(STATIONS, params={"latitude_min": "37.55", "latitude_max": "37.56",
                                  "longitude_min": "126.9", "longitude_max": "126.92"}).json()
    assert r["total"] == _db_scalar(
        e, "SELECT COUNT(*) FROM raw_stations WHERE latitude BETWEEN 37.55 AND 37.56 "
           "AND longitude BETWEEN 126.9 AND 126.92") > 0
    # 같은 값 min=max 허용
    assert adm.get(STATIONS, params={"capacity_min": 15, "capacity_max": 15}).status_code == 200
    # 적재일(loaded_at) 기간: 시작 포함·종료 미포함
    loaded = adm.get(STATIONS).json()["file"]["loaded_at"]
    assert adm.get(STATIONS, params={"date_from": loaded}).json()["total"] == LOADABLE["STATIONS"]
    assert adm.get(STATIONS, params={"date_to": loaded}).json()["total"] == 0
    assert adm.get(STATIONS, params={"date_from": "2000-01-01 00:00:00", "date_to": "2999-01-01 00:00:00"}
                   ).json()["total"] == LOADABLE["STATIONS"]


@pytest.mark.parametrize("sort_field,column", [
    ("station_id", "station_id"), ("station_name", "station_name"), ("region_name", "region_name"),
    ("capacity", "capacity"),
])
def test_stations_sort(adm, raw_data, sort_field, column):
    for direction in ("asc", "desc"):
        r = adm.get(STATIONS, params={"sort": f"{sort_field},{direction}", "size": 5})
        assert r.status_code == 200
        got = [i["id"] for i in r.json()["items"]]
        order = "ASC" if direction == "asc" else "DESC"
        expect = sql(raw_data, f"SELECT id FROM raw_stations ORDER BY {column} {order}, id {order} LIMIT 5"
                     ).scalars().all()
        assert got == [str(x) for x in expect]


def test_stations_paging(adm, raw_data):
    p1 = adm.get(STATIONS, params={"size": 100, "page": 1}).json()
    p2 = adm.get(STATIONS, params={"size": 100, "page": 2}).json()
    assert len(p1["items"]) == 100 and p2["page"] == 2
    assert {i["id"] for i in p1["items"]}.isdisjoint({i["id"] for i in p2["items"]})
    n = LOADABLE["STATIONS"]
    last_page = (n + 99) // 100
    last = adm.get(STATIONS, params={"size": 100, "page": last_page}).json()
    assert len(last["items"]) == n - (last_page - 1) * 100 and last["total"] == n
    assert adm.get(STATIONS, params={"size": 100, "page": last_page + 1}).json()["items"] == []
    for bad in ({"size": 101}, {"size": 0}, {"page": 0}, {"page": "x"}):
        r = adm.get(STATIONS, params=bad)
        assert r.status_code == 400 and r.json()["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize("params,code,field", [
    ({"sort": "latitude,asc"}, "VALIDATION_ERROR", "sort"),
    ({"sort": "station_id"}, "VALIDATION_ERROR", "sort"),
    ({"sort": "station_id,up"}, "VALIDATION_ERROR", "sort"),
    ({"date_from": "2026-06-01"}, "INVALID_DATETIME", "date_from"),
    ({"date_to": "2026-06-01T00:00:00"}, "INVALID_DATETIME", "date_to"),
    ({"date_to": "2026-06-01 00:00:00+09:00"}, "INVALID_DATETIME", "date_to"),
    ({"date_from": "2026-02-30 00:00:00"}, "INVALID_DATETIME", "date_from"),
    ({"date_from": "2026-06-02 00:00:00", "date_to": "2026-06-01 00:00:00"}, "INVALID_RANGE", "date_to"),
    ({"date_from": "2026-06-01 00:00:00", "date_to": "2026-06-01 00:00:00"}, "INVALID_RANGE", "date_to"),
    ({"capacity_min": 20, "capacity_max": 10}, "INVALID_RANGE", "capacity_max"),
    ({"latitude_min": "37.6", "latitude_max": "37.5"}, "INVALID_RANGE", "latitude_max"),
    ({"longitude_min": "127", "longitude_max": "126"}, "INVALID_RANGE", "longitude_max"),
    ({"capacity_min": "abc"}, "VALIDATION_ERROR", "capacity_min"),
    ({"latitude_min": "NaN"}, "VALIDATION_ERROR", "latitude_min"),
])
def test_stations_bad_params_400(adm, raw_data, params, code, field):
    r = adm.get(STATIONS, params=params)
    assert r.status_code == 400
    assert r.json()["code"] == code and r.json()["field"] == field


@pytest.mark.parametrize("path,model_table,file_name,etype", [
    (CHECKOUTS, "raw_bike_checkouts", "events_checkout.csv", "CHECKOUT"),
    (RETURNS, "raw_bike_returns", "events_return.csv", "RETURN"),
])
def test_events_list_filters_sort_paging(adm, raw_data, path, model_table, file_name, etype):
    e = raw_data
    body = adm.get(path).json()
    assert body["total"] == 25000 and len(body["items"]) == 20
    assert body["file"]["file_name"] == file_name and body["file"]["row_count"] == 25000
    item = body["items"][0]
    assert set(item) == {"id", "source_row_no", "loaded_at", "event_id", "station_id", "event_at", "event_type",
                         "updated_at"}
    assert isinstance(item["id"], str)
    # 기본 정렬 event_at asc (동률은 id asc)
    expect = sql(e, f"SELECT id FROM {model_table} ORDER BY event_at, id LIMIT 20").scalars().all()
    assert [i["id"] for i in body["items"]] == [str(x) for x in expect]

    # 일치 필터
    sample = sql(e, f"SELECT event_id, station_id FROM {model_table} WHERE station_id LIKE '0%' "
                    f"ORDER BY id LIMIT 1").one()
    r = adm.get(path, params={"event_id": sample[0]}).json()
    assert r["total"] == _db_scalar(e, f"SELECT COUNT(*) FROM {model_table} WHERE event_id=:v", v=sample[0]) >= 1
    assert all(i["event_id"] == sample[0] for i in r["items"])
    assert adm.get(path, params={"event_id": sample[0][:-1]}).json()["total"] == 0
    r = adm.get(path, params={"station_id": sample[1]}).json()
    assert r["total"] == _db_scalar(e, f"SELECT COUNT(*) FROM {model_table} WHERE station_id=:v", v=sample[1]) >= 1
    assert all(i["station_id"] == sample[1] for i in r["items"])  # 앞자리 0 보존
    assert adm.get(path, params={"station_id": sample[1].lstrip("0")}).json()["total"] == 0
    assert adm.get(path, params={"event_type": etype}).json()["total"] == _db_scalar(
        e, f"SELECT COUNT(*) FROM {model_table} WHERE event_type=:v", v=etype)
    assert adm.get(path, params={"event_type": "NOPE"}).json()["total"] == 0

    # 정렬 허용 목록
    for sort_field in ("event_at", "updated_at", "event_id", "station_id"):
        for direction in ("asc", "desc"):
            r = adm.get(path, params={"sort": f"{sort_field},{direction}", "size": 5})
            assert r.status_code == 200
            order = direction.upper()
            expect = sql(e, f"SELECT id FROM {model_table} ORDER BY {sort_field} {order}, id {order} LIMIT 5"
                         ).scalars().all()
            assert [i["id"] for i in r.json()["items"]] == [str(x) for x in expect]
    for bad in ("event_type,asc", "id,asc", "event_at,ASC"):
        r = adm.get(path, params={"sort": bad})
        assert r.status_code == 400 and r.json()["field"] == "sort"

    # 페이지
    last = adm.get(path, params={"size": 100, "page": 250}).json()
    assert len(last["items"]) == 100
    assert adm.get(path, params={"size": 100, "page": 251}).json()["items"] == []


@pytest.mark.parametrize("path,model_table", [(CHECKOUTS, "raw_bike_checkouts"), (RETURNS, "raw_bike_returns")])
def test_events_date_field_and_boundaries(adm, raw_data, path, model_table):
    e = raw_data
    for date_field in ("event_at", "updated_at"):
        # 경계값: 실제 존재하는 일시를 시작/종료로 사용
        boundary = sql(e, f"SELECT {date_field} FROM {model_table} ORDER BY {date_field} LIMIT 1 OFFSET 1000"
                       ).scalar()
        b = boundary.strftime("%Y-%m-%d %H:%M:%S")
        at_boundary = _db_scalar(e, f"SELECT COUNT(*) FROM {model_table} WHERE {date_field}=:b", b=boundary)
        assert at_boundary >= 1
        params = {"date_field": date_field, "date_to": b}
        if date_field == "event_at":
            params.pop("date_field")  # 기본값 event_at
        # 종료 미포함
        r = adm.get(path, params=params).json()
        assert r["total"] == _db_scalar(e, f"SELECT COUNT(*) FROM {model_table} WHERE {date_field} < :b", b=boundary)
        # 시작 포함
        r = adm.get(path, params={"date_field": date_field, "date_from": b, "size": 100}).json()
        assert r["total"] == _db_scalar(e, f"SELECT COUNT(*) FROM {model_table} WHERE {date_field} >= :b",
                                        b=boundary)
        # 시작=경계, 종료=경계+1초 → 경계값과 같은 행만
        nxt = (boundary + timedelta(seconds=1)).strftime("%Y-%m-%d %H:%M:%S")
        r = adm.get(path, params={"date_field": date_field, "date_from": b, "date_to": nxt, "size": 100,
                                  "sort": f"{date_field},asc"}).json()
        assert r["total"] == at_boundary
        assert all(i[date_field] == b for i in r["items"])
    # date_field 별로 결과가 다름(updated_at 기준 필터가 실제로 적용됨)
    mid = "2026-06-01 08:00:00"
    by_event = adm.get(path, params={"date_field": "event_at", "date_to": mid}).json()["total"]
    by_updated = adm.get(path, params={"date_field": "updated_at", "date_to": mid}).json()["total"]
    assert by_event == _db_scalar(e, f"SELECT COUNT(*) FROM {model_table} WHERE event_at < :m", m=mid)
    assert by_updated == _db_scalar(e, f"SELECT COUNT(*) FROM {model_table} WHERE updated_at < :m", m=mid)


@pytest.mark.parametrize("path", [CHECKOUTS, RETURNS])
@pytest.mark.parametrize("params,code,field", [
    ({"sort": "nope,asc"}, "VALIDATION_ERROR", "sort"),
    ({"date_field": "loaded_at"}, "VALIDATION_ERROR", "date_field"),
    ({"date_from": "2026/06/01 00:00:00"}, "INVALID_DATETIME", "date_from"),
    ({"date_to": "2026-06-01 24:00:00"}, "INVALID_DATETIME", "date_to"),
    ({"date_from": "2026-06-01 00:00:00.000"}, "INVALID_DATETIME", "date_from"),
    ({"date_from": "2026-06-02 00:00:00", "date_to": "2026-06-01 00:00:00"}, "INVALID_RANGE", "date_to"),
    ({"date_field": "updated_at", "date_from": "2026-06-01 09:00:00", "date_to": "2026-06-01 09:00:00"},
     "INVALID_RANGE", "date_to"),
])
def test_events_bad_params_400(adm, raw_data, path, params, code, field):
    r = adm.get(path, params=params)
    assert r.status_code == 400
    assert r.json()["code"] == code and r.json()["field"] == field
