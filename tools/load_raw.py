"""원본 CSV 적재 스크립트 (docs/04_raw_data.md 2절).

실행: cd backend && uv run python ../tools/load_raw.py --data-dir ../datas [--replace] [--use-test-db]

- master.csv → STATIONS, events_checkout.csv → CHECKOUTS, events_return.csv → RETURNS (events_update.csv 는 적재하지 않음)
- UTF-8(BOM 허용), 모든 값은 문자열로 읽은 뒤 검증해 변환한다. 값을 고쳐서 넣지 않는다.
- 헤더가 규격과 다르거나 값 검증에 실패하면 그 파일은 적재하지 않고 오류(최대 20건)를 출력, 종료 코드 1.
- 같은 sha256 이 이미 적재돼 있으면 건너뛴다. 같은 종류의 다른(sha256 다른) 파일이 있으면 --replace 없이는 거부(종료 코드 1).
  --replace 면 해당 종류의 기존 행·파일 기록을 지우고 다시 적재.
- 한 파일 = 한 트랜잭션, 1,000행 단위 bulk insert. DB 주소는 루트 .env 의 DATABASE_URL (출력하지 않음).
  --use-test-db 를 주면 TEST_DATABASE_URL 의 테스트 DB 에 적재한다(개발 DB 와 같은 DB 면 거부).
- 같은 종류의 동시 적재는 종류별 이름 잠금(GET_LOCK)으로 직렬화한다. LOCK_TIMEOUT_SECONDS 안에 잠금을 얻지 못하면
  그 파일은 적재하지 않고 [실패](종료 코드 1).
- 테스트·다른 DB 적재는 load_all(engine, data_dir, replace) / load_file(engine, spec, path, replace) 를 직접 호출한다.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Callable

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import Connection, Engine, delete, insert, make_url, select, text  # noqa: E402
from sqlalchemy.exc import SQLAlchemyError  # noqa: E402

from app.core.datetime_kst import now_kst, parse_kst  # noqa: E402
from app.models import RawBikeCheckout, RawBikeReturn, RawImportFile, RawStation  # noqa: E402

BATCH_SIZE = 1000
MAX_ERRORS = 20
# 같은 종류 동시 적재 시 잠금 대기 상한(초). 원본 한 파일 적재(최대 25,000행)는 수 초 안에 끝나므로
# 정상적인 동시 실행은 기다렸다가 기존 규칙(건너뜀·거부·교체)대로 처리되고, 그보다 오래 막히면 [실패]로 알린다.
LOCK_TIMEOUT_SECONDS = 60

STATION_HEADER = ["station_id", "station_name", "region_id", "region_name", "capacity", "latitude", "longitude"]
EVENT_HEADER = ["event_id", "station_id", "event_at", "event_type", "updated_at"]

# re.ASCII: 유니코드 숫자(예: '١٢')를 int()/Decimal() 이 조용히 변환하지 않도록 ASCII 숫자만 허용
_INT_RE = re.compile(r"^\d+$", re.ASCII)
_DECIMAL_RE = re.compile(r"^-?\d+(\.\d+)?$", re.ASCII)
INT_MAX = 2_147_483_647  # DB INT 상한


@dataclass
class FileSpec:
    kind: str
    file_name: str
    header: list[str]
    table: object
    convert: Callable[[dict[str, str], Callable[[str, str], None]], dict | None]


@dataclass
class LoadResult:
    kind: str
    file_name: str
    status: str  # LOADED / SKIPPED / FAILED
    row_count: int = 0
    errors: list[str] = field(default_factory=list)
    error_total: int = 0


class _RowErrors(Exception):
    pass


# ---- 값 검증 (조용히 고치지 않고 거부) ----
def _required(value: str, col: str, max_len: int | None, err) -> str | None:
    if value is None or value.strip() == "":
        err(col, "필수 값이 비어 있습니다.")
        return None
    if value != value.strip():
        err(col, "앞뒤 공백이 있습니다.")
        return None
    if max_len is not None and len(value) > max_len:
        err(col, f"{max_len}자를 넘습니다.")
        return None
    return value


# 좌표 소수 자릿수 상한: raw_stations DECIMAL(17,15)/(18,15) 의 scale (D-060, 리비전 0005)
COORD_FRAC_DIGITS = 15


def _decimal(
    value: str, col: str, int_digits: int, low: Decimal, high: Decimal, err, frac_digits: int = COORD_FRAC_DIGITS
) -> Decimal | None:
    """소수 문자열을 Decimal 로 변환한다. 자릿수·범위를 넘으면 반올림하지 않고 거부한다."""
    if not _DECIMAL_RE.match(value):
        err(col, "소수 형식이 아닙니다.")
        return None
    try:
        d = Decimal(value)
    except InvalidOperation:
        err(col, "소수 형식이 아닙니다.")
        return None
    whole, _, frac = value.lstrip("-").partition(".")
    if len(frac) > frac_digits or len(whole.lstrip("0") or "0") > int_digits:
        err(col, f"소수 자릿수가 허용 범위(정수 {int_digits}자리·소수 {frac_digits}자리)를 넘습니다.")
        return None
    if not (low <= d <= high):
        err(col, f"범위({low}~{high})를 벗어났습니다.")
        return None
    return d


def convert_station(row: dict[str, str], err) -> dict | None:
    out = {
        "station_id": _required(row["station_id"], "station_id", 20, err),
        "station_name": _required(row["station_name"], "station_name", 100, err),
        "region_id": _required(row["region_id"], "region_id", 50, err),
        "region_name": _required(row["region_name"], "region_name", 50, err),
    }
    cap = _required(row["capacity"], "capacity", 10, err)
    if cap is not None:
        if not _INT_RE.match(cap) or int(cap) <= 0:
            err("capacity", "양의 정수가 아닙니다.")
        elif int(cap) > INT_MAX:
            err("capacity", f"허용 범위(1~{INT_MAX})를 벗어났습니다.")
        else:
            out["capacity"] = int(cap)
    lat_raw, lon_raw = row["latitude"], row["longitude"]
    if lat_raw == "" and lon_raw == "":
        out["latitude"] = out["longitude"] = None
    elif lat_raw == "" or lon_raw == "":
        err("latitude" if lat_raw == "" else "longitude", "위도·경도는 함께 입력해야 합니다.")
    else:
        out["latitude"] = _decimal(lat_raw, "latitude", 2, Decimal(-90), Decimal(90), err)
        out["longitude"] = _decimal(lon_raw, "longitude", 3, Decimal(-180), Decimal(180), err)
    return out


def _datetime(value: str, col: str, err) -> datetime | None:
    v = _required(value, col, None, err)  # 길이가 아니라 형식으로 판정
    if v is None:
        return None
    try:
        return parse_kst(v)
    except ValueError:
        err(col, "일시 형식(YYYY-MM-DD HH:mm:ss)이 아니거나 존재하지 않는 날짜입니다.")
        return None


def convert_event(row: dict[str, str], err) -> dict | None:
    return {
        "event_id": _required(row["event_id"], "event_id", 40, err),
        "station_id": _required(row["station_id"], "station_id", 20, err),
        "event_at": _datetime(row["event_at"], "event_at", err),
        "event_type": _required(row["event_type"], "event_type", 10, err),
        "updated_at": _datetime(row["updated_at"], "updated_at", err),
    }


SPECS = [
    FileSpec("STATIONS", "master.csv", STATION_HEADER, RawStation.__table__, convert_station),
    FileSpec("CHECKOUTS", "events_checkout.csv", EVENT_HEADER, RawBikeCheckout.__table__, convert_event),
    FileSpec("RETURNS", "events_return.csv", EVENT_HEADER, RawBikeReturn.__table__, convert_event),
]


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fp:
        for chunk in iter(lambda: fp.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_file(spec: FileSpec, path: Path) -> tuple[list[dict], list[str], int]:
    """파일을 검증·변환한다. (행 목록, 오류 메시지(최대 20), 전체 오류 수)."""
    errors: list[str] = []
    error_total = 0
    rows: list[dict] = []

    def add_error(msg: str) -> None:
        nonlocal error_total
        error_total += 1
        if len(errors) < MAX_ERRORS:
            errors.append(msg)

    with path.open("r", encoding="utf-8-sig", newline="") as fp:
        reader = csv.reader(fp)
        try:
            header = next(reader)
        except StopIteration:
            return [], ["헤더가 없습니다."], 1
        except UnicodeDecodeError:
            return [], ["UTF-8 로 읽을 수 없는 파일입니다."], 1
        if header != spec.header:
            return [], [f"헤더가 규격과 다릅니다. 기대: {','.join(spec.header)}"], 1
        seen_station_ids: set[str] = set()
        try:
            for row_no, values in enumerate(reader, start=2):
                if len(values) != len(spec.header):
                    add_error(f"{row_no}행: 열 수가 {len(values)}개입니다(기대 {len(spec.header)}개).")
                    continue
                row = dict(zip(spec.header, values))
                row_failed = False

                def err(col: str, reason: str, _row_no=row_no) -> None:
                    nonlocal row_failed
                    row_failed = True
                    add_error(f"{_row_no}행 {col}: {reason}")

                out = spec.convert(row, err)
                if spec.kind == "STATIONS" and out.get("station_id") is not None:
                    if out["station_id"] in seen_station_ids:
                        err("station_id", "파일 안에서 중복된 대여소 ID 입니다.")
                    seen_station_ids.add(out["station_id"])
                if not row_failed:
                    out["source_row_no"] = row_no
                    rows.append(out)
        except UnicodeDecodeError:
            add_error("UTF-8 로 읽을 수 없는 내용이 있습니다.")
        except csv.Error as exc:
            add_error(f"CSV 형식 오류: {exc}")
    return rows, errors, error_total


def lock_name(engine: Engine, kind: str) -> str:
    """종류별 이름 잠금. MariaDB 이름 잠금은 서버 전체 범위이므로 DB 이름을 넣어 다른 DB(개발/테스트) 적재와
    서로 막지 않게 한다. 이름 상한(64자)을 넘으면 DB 이름을 해시로 줄인다."""
    name = f"load_raw:{engine.url.database}:{kind}"
    if len(name) > 64:
        name = f"load_raw:{hashlib.sha256(str(engine.url.database).encode()).hexdigest()[:32]}:{kind}"
    return name


def _release_lock(conn: Connection, name: str) -> None:
    """같은 접속에서 잠금을 해제한다. 해제에 실패하면 잠금을 쥔 접속이 풀로 돌아가지 않도록 무효화한다
    (접속이 끊기면 MariaDB 가 그 세션의 이름 잠금을 자동 해제한다)."""
    try:
        if conn.in_transaction():
            conn.rollback()  # 본 트랜잭션은 이미 커밋/롤백됨. 남은 것이 있으면 정리
        conn.execute(text("SELECT RELEASE_LOCK(:name)"), {"name": name})
        conn.commit()
    except SQLAlchemyError:
        conn.invalidate()


def load_file(engine: Engine, spec: FileSpec, path: Path, replace: bool) -> LoadResult:
    result = LoadResult(kind=spec.kind, file_name=path.name, status="FAILED")
    digest = sha256_of(path)
    rows, errors, error_total = parse_file(spec, path)
    if errors:
        result.errors, result.error_total = errors, error_total
        return result

    # 같은 종류의 '기존 적재본 확인 → 적재 → 커밋'을 종류별 이름 잠금으로 직렬화한다(스키마 변경 없음).
    # 이름 잠금은 접속(세션) 단위라 획득·해제를 같은 접속에서 하고, 해제 뒤에 접속을 풀로 돌려준다.
    name = lock_name(engine, spec.kind)
    with engine.connect() as conn:
        conn: Connection
        got = conn.execute(
            text("SELECT GET_LOCK(:name, :timeout)"), {"name": name, "timeout": LOCK_TIMEOUT_SECONDS}
        ).scalar()
        conn.commit()  # 잠금 대기 동안 열린 트랜잭션을 닫아, 아래 확인이 잠금 획득 뒤의 최신 커밋을 보게 한다
        if got != 1:
            # 0 = 시간 초과, NULL = 오류. 이 파일은 적재하지 않는다.
            result.errors = [
                f"다른 적재가 진행 중이라 {LOCK_TIMEOUT_SECONDS}초 안에 {spec.kind} 적재 잠금을 얻지 못했습니다. "
                "잠시 후 다시 실행하세요."
            ]
            result.error_total = 1
            return result
        try:
            loaded = _load_locked(conn, spec, path, replace, digest, rows, result)
        finally:
            _release_lock(conn, name)
    if loaded:
        result.status = "LOADED"
        result.row_count = len(rows)
    return result


def _load_locked(
    conn: Connection, spec: FileSpec, path: Path, replace: bool, digest: str, rows: list[dict], result: LoadResult
) -> bool:
    """잠금을 쥔 상태에서 기존 적재본을 확인하고 적재한다. 적재·커밋했으면 True."""
    with conn.begin():  # 한 파일 = 한 트랜잭션
        existing = conn.execute(
            select(RawImportFile.id, RawImportFile.sha256).where(RawImportFile.file_kind == spec.kind)
        ).all()
        if existing and not replace:
            if any(sha == digest for _id, sha in existing):
                result.status = "SKIPPED"
                result.row_count = len(rows)
                return False
            result.errors = ["같은 종류의 다른 파일이 이미 적재돼 있습니다. 교체하려면 --replace 를 사용하세요."]
            result.error_total = 1
            return False
        if existing:
            ids = [i for i, _sha in existing]
            conn.execute(delete(spec.table).where(spec.table.c.import_file_id.in_(ids)))
            conn.execute(delete(RawImportFile.__table__).where(RawImportFile.id.in_(ids)))
        loaded_at = now_kst()
        file_id = conn.execute(
            insert(RawImportFile.__table__).values(
                file_kind=spec.kind, file_name=path.name, sha256=digest, row_count=len(rows), loaded_at=loaded_at
            )
        ).inserted_primary_key[0]
        for start in range(0, len(rows), BATCH_SIZE):
            batch = rows[start : start + BATCH_SIZE]
            for r in batch:
                r["import_file_id"] = file_id
                r["loaded_at"] = loaded_at
            conn.execute(insert(spec.table), batch)
    return True


def load_all(engine: Engine, data_dir: Path, replace: bool) -> list[LoadResult]:
    results = []
    for spec in SPECS:
        path = data_dir / spec.file_name
        if not path.is_file():
            results.append(LoadResult(spec.kind, spec.file_name, "FAILED", errors=["파일이 없습니다."], error_total=1))
            continue
        try:
            results.append(load_file(engine, spec, path, replace))
        except SQLAlchemyError as exc:
            # 트랜잭션은 롤백됨. 접속 정보가 섞일 수 있어 예외 메시지는 출력하지 않고 종류만 남긴다.
            results.append(
                LoadResult(spec.kind, spec.file_name, "FAILED", errors=[f"DB 오류: {type(exc).__name__}"], error_total=1)
            )
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="원본 CSV 를 로컬 DB 에 적재합니다.")
    parser.add_argument("--data-dir", required=True, type=Path, help="master.csv 등이 있는 폴더")
    parser.add_argument("--replace", action="store_true", help="기존 적재본을 지우고 다시 적재")
    parser.add_argument(
        "--use-test-db", action="store_true", help="DATABASE_URL 대신 TEST_DATABASE_URL 의 테스트 DB 에 적재"
    )
    args = parser.parse_args(argv)

    from app.core.db import make_engine
    from app.core.settings import get_settings

    settings = get_settings()
    if args.use_test_db:
        url = settings.test_database_url
        if not url:
            print("TEST_DATABASE_URL 이 설정되지 않았습니다.", file=sys.stderr)
            return 1
        if settings.database_url and make_url(url).database == make_url(settings.database_url).database:
            print("TEST_DATABASE_URL 이 개발 DB 와 같습니다. 적재하지 않습니다.", file=sys.stderr)
            return 1
    else:
        url = settings.database_url
        if not url:
            print("DATABASE_URL 이 설정되지 않았습니다.", file=sys.stderr)
            return 1
    if not args.data_dir.is_dir():
        print("--data-dir 폴더가 없습니다.", file=sys.stderr)
        return 1

    engine = make_engine(url)
    try:
        results = load_all(engine, args.data_dir, args.replace)
    finally:
        engine.dispose()

    failed = False
    for r in results:
        if r.status == "LOADED":
            print(f"[적재] {r.kind} {r.file_name}: {r.row_count:,}행")
        elif r.status == "SKIPPED":
            print(f"[건너뜀] {r.kind} {r.file_name}: 같은 파일이 이미 적재돼 있습니다.")
        else:
            failed = True
            print(f"[실패] {r.kind} {r.file_name}: 오류 {r.error_total}건 (최대 {MAX_ERRORS}건 표시)", file=sys.stderr)
            for msg in r.errors:
                print(f"  - {msg}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
