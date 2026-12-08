"""결과 xlsx 파일 읽기·검증·내용 해시 (docs/06_results.md 2.2·2.3·2.5절). DB 에 접근하지 않는다.

- 파일 수준 오류(2.2의 5~9)는 FileLevelError 로 알린다(업로드 기록을 남기지 않는 400).
- 행 오류(2.3)는 모든 행을 검사해 RowError 목록으로 돌려준다. 값은 가공하지 않는다.
"""

from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from app.core.datetime_kst import format_kst, parse_kst

# 대여소 ID 집합 → {ID: 비교 키}. 비교 키가 같으면 같은 대여소로 본다(validate_rows 참고).
StationKeyFn = Callable[[set[str]], dict[str, Any]]

SHEET_NAME = "result"
MAX_ROWS = 50_000
PREVIEW_ROWS = 10

# 필수 열(요구사항 2절 순서). 파일의 열 순서는 자유(Q-1).
REQUIRED_COLUMNS = [
    "period_start",
    "period_end",
    "region_id",
    "region_name",
    "station_id",
    "station_name",
    "hour_start",
    "checkout_count",
    "return_count",
    "net_outflow_count",
    "capacity",
]
# 내용 해시의 고정 열 순서(2.5)
HASH_COLUMNS = [
    "period_start",
    "period_end",
    "station_id",
    "hour_start",
    "station_name",
    "region_id",
    "region_name",
    "capacity",
    "checkout_count",
    "return_count",
    "net_outflow_count",
]
DATETIME_COLUMNS = ("period_start", "period_end", "hour_start")
ID_COLUMNS = {"station_id": 20, "region_id": 50}
NAME_COLUMNS = {"station_name": 100, "region_name": 50}
INT_COLUMNS = ("capacity", "checkout_count", "return_count", "net_outflow_count")
ATTR_COLUMNS = ("station_name", "region_id", "region_name", "capacity")

INT_MIN, INT_MAX = -2_147_483_648, 2_147_483_647
_INT_TEXT = re.compile(r"-?[0-9]+", re.ASCII)
_INT_MAX_DIGITS = len(str(INT_MAX))  # 앞자리 0 을 뺀 자릿수가 이보다 길면 범위 밖(10자리)
COMMUTE_START_HOUR = 7
PERIOD_LENGTH = timedelta(hours=3)

_COLUMN_LABEL = {
    "period_start": "기간 시작",
    "period_end": "기간 종료",
    "region_id": "권역 ID",
    "region_name": "권역 이름",
    "station_id": "대여소 ID",
    "station_name": "대여소 이름",
    "hour_start": "시간대 시작",
    "checkout_count": "대여 건수",
    "return_count": "반납 건수",
    "net_outflow_count": "순유출",
    "capacity": "거치 용량",
}


class FileLevelError(Exception):
    """파일 수준 오류(2.2의 5~9). code 는 응답 code, errors 는 헤더 오류 목록."""

    def __init__(self, code: str, message: str, errors: list[dict[str, Any]] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.message = message
        self.errors = errors


@dataclass
class RowError:
    row_no: int | None
    column: str | None
    code: str
    message: str


@dataclass
class ParsedFile:
    """검증 결과. rows 는 오류가 없을 때만 정규화된 행 목록(row_no 포함)."""

    row_count: int
    period_start: datetime | None
    period_end: datetime | None
    errors: list[RowError]
    rows: list[dict[str, Any]] = field(default_factory=list)
    preview_rows: list[dict[str, Any]] = field(default_factory=list)
    content_hash: str | None = None


# ---------------------------------------------------------------- 파일·헤더
def _open_sheet(path: Path):
    from openpyxl import load_workbook

    try:
        # 파일을 메모리로 읽어 연다(최대 10MiB). read_only 시트 반복자가 남아도 디스크 파일 핸들을 잡지 않아
        # Windows 에서 검증 직후 파일 삭제가 실패하지 않는다.
        data = io.BytesIO(Path(path).read_bytes())
        wb = load_workbook(data, read_only=True, data_only=True)
    except Exception:  # noqa: BLE001 - zip 손상·암호화·xls 위장 등 모두 같은 오류
        raise FileLevelError(
            "FILE_UNREADABLE", "파일을 읽을 수 없습니다. Excel에서 .xlsx로 다시 저장하세요."
        ) from None
    if SHEET_NAME not in wb.sheetnames:
        wb.close()
        raise FileLevelError("SHEET_NOT_FOUND", "result 시트가 없습니다.")
    return wb, wb[SHEET_NAME]


def _is_blank(value: Any) -> bool:
    return value is None or value == ""


def _check_header(raw: tuple) -> list[str]:
    """1행 헤더 검사. 마지막 비어 있지 않은 셀까지가 헤더. 오류가 있으면 HEADER_INVALID."""
    cells = list(raw or ())
    while cells and _is_blank(cells[-1]):
        cells.pop()
    errors: list[dict[str, Any]] = []
    seen: set[str] = set()
    names: list[str] = []
    for idx, value in enumerate(cells, start=1):
        if _is_blank(value):
            errors.append({"field": None, "code": "HEADER_EMPTY", "message": f"{idx}번째 열의 헤더가 비어 있습니다."})
            names.append("")
            continue
        name = value if isinstance(value, str) else str(value)
        if name not in REQUIRED_COLUMNS:
            errors.append({"field": name[:50], "code": "HEADER_UNKNOWN", "message": f"알 수 없는 열입니다: {name[:50]}"})
        elif name in seen:
            errors.append({"field": name, "code": "HEADER_DUPLICATE", "message": f"같은 이름의 열이 반복됩니다: {name}"})
        seen.add(name)
        names.append(name)
    for col in REQUIRED_COLUMNS:
        if col not in seen:
            errors.append({"field": col, "code": "HEADER_MISSING", "message": f"필수 열이 없습니다: {col}"})
    if errors:
        raise FileLevelError("HEADER_INVALID", errors[0]["message"], errors)
    return names


def read_rows(path: Path, *, limit: int | None = None) -> tuple[list[str], list[tuple[int, dict[str, Any]]]]:
    """파일을 열어 헤더를 검사하고 데이터 행 [(Excel 행 번호, {열: 셀 값})]을 돌려준다.

    완전히 빈 행은 건너뛴다. limit 가 있으면 그만큼만 읽는다(미리보기 복원용, 행 수 검사 생략).
    """
    wb, ws = _open_sheet(path)
    it = None
    try:
        it = ws.iter_rows(values_only=True)
        header = _check_header(next(it, ()))
        width = len(header)
        rows: list[tuple[int, dict[str, Any]]] = []
        for row_no, raw in enumerate(it, start=2):
            values = list(raw[:width]) if raw else []
            if len(values) < width:
                values.extend([None] * (width - len(values)))
            if all(_is_blank(v) for v in values):
                continue
            rows.append((row_no, dict(zip(header, values, strict=True))))
            if limit is not None and len(rows) >= limit:
                break
            if limit is None and len(rows) > MAX_ROWS:
                raise FileLevelError("TOO_MANY_ROWS", f"결과 행은 {MAX_ROWS:,}행 이하여야 합니다.")
    except FileLevelError:
        raise
    except Exception:  # noqa: BLE001 - 시트 내용 손상
        raise FileLevelError(
            "FILE_UNREADABLE", "파일을 읽을 수 없습니다. Excel에서 .xlsx로 다시 저장하세요."
        ) from None
    finally:
        if it is not None:
            it.close()
        wb.close()
    if limit is None and not rows:
        raise FileLevelError("NO_DATA_ROWS", "결과 행이 없어 기준 기간을 읽을 수 없습니다.")
    return header, rows


# ---------------------------------------------------------------- 셀 표시(미리보기)
def display_value(value: Any) -> str | None:
    if _is_blank(value):
        return None
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S") if value.microsecond == 0 else value.isoformat(sep=" ")
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else repr(value)
    if isinstance(value, date):
        return value.isoformat()
    return value if isinstance(value, str) else str(value)


def preview_of(rows: list[tuple[int, dict[str, Any]]]) -> list[dict[str, Any]]:
    result = []
    for row_no, values in rows[:PREVIEW_ROWS]:
        item: dict[str, Any] = {"row_no": row_no}
        for col in REQUIRED_COLUMNS:
            item[col] = display_value(values.get(col))
        result.append(item)
    return result


# ---------------------------------------------------------------- 셀 검증
class _CellError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(code)
        self.code = code
        self.message = message


def _required(col: str) -> _CellError:
    return _CellError("REQUIRED", f"{_COLUMN_LABEL[col]} 값이 비어 있습니다.")


def _text(value: Any, col: str, max_len: int, is_id: bool) -> str:
    if value is None or (isinstance(value, str) and value.strip() == ""):
        raise _required(col)
    if is_id and isinstance(value, (int, float)) and not isinstance(value, bool):
        raise _CellError("NUMERIC_ID", "ID가 숫자로 저장되었습니다. CSV를 텍스트로 다시 가져오세요.")
    if not isinstance(value, str):
        raise _CellError("INVALID_FORMAT", f"{_COLUMN_LABEL[col]} 값은 문자열이어야 합니다.")
    if value != value.strip():
        raise _CellError("INVALID_FORMAT", f"{_COLUMN_LABEL[col]} 값의 앞뒤에 공백이 있습니다.")
    if len(value) > max_len:
        raise _CellError("TOO_LONG", f"{_COLUMN_LABEL[col]} 값은 {max_len}자 이하여야 합니다.")
    return value


def _datetime(value: Any, col: str) -> datetime:
    if value is None or (isinstance(value, str) and value.strip() == ""):
        raise _required(col)
    bad = _CellError("INVALID_DATETIME", f"{_COLUMN_LABEL[col]} 값은 'YYYY-MM-DD HH:mm:ss' 형식의 올바른 일시여야 합니다.")
    if isinstance(value, datetime):
        if value.microsecond != 0:
            raise bad
        return value.replace(tzinfo=None)
    if isinstance(value, str):
        try:
            return parse_kst(value)
        except ValueError:
            raise bad from None
    raise bad  # 숫자 셀·date 만 있는 값 등


def _integer(value: Any, col: str) -> int:
    if value is None or (isinstance(value, str) and value.strip() == ""):
        raise _required(col)
    bad = _CellError("INVALID_INTEGER", f"{_COLUMN_LABEL[col]} 값은 정수여야 합니다.")
    out_of_range = _CellError("INVALID_INTEGER", f"{_COLUMN_LABEL[col]} 값이 허용 범위를 벗어났습니다.")
    if isinstance(value, bool):
        raise bad
    if isinstance(value, int):
        number = value
    elif isinstance(value, float):
        if not value.is_integer():
            raise bad
        number = int(value)
    elif isinstance(value, str):
        if not _INT_TEXT.fullmatch(value):
            raise bad
        # 변환 전 자릿수 검사: Python int() 의 자릿수 제한(4,300자리)에 걸려 ValueError(500)가 나지 않게 한다.
        # 앞자리 0 은 기존과 같이 값으로 본다('007' = 7).
        digits = value.lstrip("-").lstrip("0") or "0"
        if len(digits) > _INT_MAX_DIGITS:
            raise out_of_range
        try:
            number = int(digits)
        except ValueError:
            raise out_of_range from None
        if value.startswith("-"):
            number = -number
    else:
        raise bad
    if not INT_MIN <= number <= INT_MAX:
        raise out_of_range
    if col == "capacity" and number < 1:
        raise _CellError("NOT_POSITIVE", "거치 용량은 1 이상이어야 합니다.")
    if col in ("checkout_count", "return_count") and number < 0:
        raise _CellError("NEGATIVE_COUNT", f"{_COLUMN_LABEL[col]}는 0 이상이어야 합니다.")
    return number


def _convert(values: dict[str, Any]) -> tuple[dict[str, Any], list[tuple[str, _CellError]]]:
    out: dict[str, Any] = {}
    errs: list[tuple[str, _CellError]] = []
    for col in REQUIRED_COLUMNS:
        value = values.get(col)
        try:
            if col in ID_COLUMNS:
                out[col] = _text(value, col, ID_COLUMNS[col], is_id=True)
            elif col in NAME_COLUMNS:
                out[col] = _text(value, col, NAME_COLUMNS[col], is_id=False)
            elif col in DATETIME_COLUMNS:
                out[col] = _datetime(value, col)
            else:
                out[col] = _integer(value, col)
        except _CellError as exc:
            errs.append((col, exc))
    return out, errs


# ---------------------------------------------------------------- 전체 검증
def validate_rows(
    header: list[str],
    rows: list[tuple[int, dict[str, Any]]],
    raw_station_ids: set[str] | None,
    station_keys: StationKeyFn | None = None,
) -> ParsedFile:
    """2.3 행 검증. raw_station_ids 가 None 이면 대여소 연결 검사(D-026)를 생략한다.

    station_keys: 대여소 ID 문자열 집합 → {ID: 비교 키}. 결과 키 중복·대여소 속성 충돌·원본 대여소
    존재 확인(STATION_NOT_FOUND) 판정에서 대여소 ID 를 이 비교 키로 같다/다르다 판단한다. 서비스는
    DB 정렬 규칙(고유 키 열·raw_stations.station_id 와 같은 utf8mb4_unicode_ci)으로 계산한 키를 넘긴다.
    None 이면 문자열 그대로 비교(DB 없는 단위 검사용). 저장·해시·표시 값은 원문 그대로이며 비교에만 쓴다.
    """
    col_pos = {name: i for i, name in enumerate(header)}
    errors: list[RowError] = []
    normalized: list[dict[str, Any]] = []
    base_period: tuple[datetime, datetime] | None = None
    first_key_row: dict[tuple, int] = {}
    first_attr: dict[Any, tuple[int, dict[str, Any]]] = {}

    # 1차: 셀 변환. 형식이 통과한 행의 서로 다른 대여소 ID 만 모아 비교 키를 한 번에 구한다.
    converted = [(row_no, *_convert(values)) for row_no, values in rows]
    ids = {out["station_id"] for _row_no, out, cell_errs in converted if not cell_errs}
    # 원본 대여소 ID 도 같은 비교 키로 바꿔 존재 여부를 판정한다(파일 ID 와 합쳐 한 번에 계산).
    key_ids = ids | raw_station_ids if raw_station_ids is not None and ids else ids
    keys: dict[str, Any] = station_keys(key_ids) if station_keys is not None and key_ids else {}
    raw_keys: set[Any] | None = None
    if raw_station_ids is not None:
        raw_keys = {keys[r] for r in raw_station_ids} if station_keys is not None and ids else set(raw_station_ids)

    for row_no, out, cell_errs in converted:
        row_errs: dict[str, RowError] = {}
        for col, exc in cell_errs:
            row_errs[col] = RowError(row_no, col, exc.code, exc.message)

        if not cell_errs:
            def add(col: str, code: str, message: str) -> None:
                # 한 셀에는 첫 번째 오류 하나만
                if col not in row_errs:
                    row_errs[col] = RowError(row_no, col, code, message)

            ps, pe, hs = out["period_start"], out["period_end"], out["hour_start"]
            if base_period is None:
                base_period = (ps, pe)
            if out["net_outflow_count"] != out["checkout_count"] - out["return_count"]:
                add("net_outflow_count", "NET_MISMATCH", "순유출이 대여 건수 − 반납 건수와 다릅니다.")
            if ps >= pe:
                add("period_end", "INVALID_RANGE", "기간 종료가 기간 시작보다 늦어야 합니다.")
            elif not (ps.hour == COMMUTE_START_HOUR and ps.minute == 0 and ps.second == 0 and pe == ps + PERIOD_LENGTH):
                add("period_start", "PERIOD_NOT_COMMUTE", "기준 기간은 07:00:00에 시작하는 3시간이어야 합니다.")
            if ps != base_period[0]:
                add("period_start", "PERIOD_MIXED", "파일 안에 기준 기간이 여러 개 있습니다.")
            elif pe != base_period[1]:
                add("period_end", "PERIOD_MIXED", "파일 안에 기준 기간이 여러 개 있습니다.")
            if hs.minute != 0 or hs.second != 0:
                add("hour_start", "HOUR_NOT_ON_HOUR", "시간대 시작은 정각이어야 합니다.")
            if hs < ps or hs >= pe:
                add("hour_start", "HOUR_OUT_OF_PERIOD", "시간대 시작이 기준 기간 밖에 있습니다.")
            sid = out["station_id"]
            sid_key = keys[sid] if station_keys is not None else sid  # 대여소 ID 비교 키
            key = (ps, pe, sid_key, hs)
            if key in first_key_row:
                add("station_id", "DUPLICATE_KEY", f"{first_key_row[key]}행과 결과 키가 중복됩니다.")
            else:
                first_key_row[key] = row_no
            if sid_key in first_attr:
                first_row, attrs = first_attr[sid_key]
                for col in ATTR_COLUMNS:
                    if out[col] != attrs[col]:
                        add(col, "STATION_ATTR_CONFLICT", f"{first_row}행과 같은 대여소의 {_COLUMN_LABEL[col]} 값이 다릅니다.")
            else:
                first_attr[sid_key] = (row_no, {c: out[c] for c in ATTR_COLUMNS})
            if raw_keys is not None and sid_key not in raw_keys:
                add("station_id", "STATION_NOT_FOUND", "원본 대여소에 없는 대여소 ID입니다.")
            out["row_no"] = row_no
            normalized.append(out)

        # 열 순서 = 파일 헤더 위치
        errors.extend(sorted(row_errs.values(), key=lambda e: col_pos.get(e.column or "", len(header))))

    parsed = ParsedFile(
        row_count=len(rows),
        period_start=base_period[0] if base_period else None,
        period_end=base_period[1] if base_period else None,
        errors=errors,
        preview_rows=preview_of(rows),
    )
    if not errors:
        parsed.rows = normalized
        parsed.content_hash = content_hash(normalized)
    return parsed


def parse_file(
    path: Path, raw_station_ids: set[str] | None, station_keys: StationKeyFn | None = None
) -> ParsedFile:
    """파일 수준 검사(2.2의 5~9) + 행 검증(2.3). 파일 수준 오류는 FileLevelError."""
    header, rows = read_rows(path)
    return validate_rows(header, rows, raw_station_ids, station_keys)


# ---------------------------------------------------------------- 내용 해시(2.5)
def _hash_value(value: Any) -> str:
    if isinstance(value, datetime):
        return format_kst(value) or ""
    if isinstance(value, int):
        return str(value)
    return value


def content_hash(rows: list[dict[str, Any]]) -> str:
    ordered = sorted(rows, key=lambda r: (r["station_id"], r["hour_start"]))
    text = "\n".join("\x1f".join(_hash_value(r[c]) for c in HASH_COLUMNS) for r in ordered)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
