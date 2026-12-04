"""시험용 결과 xlsx 생성 스크립트 (docs/06_results.md 10.2절, D-014, 제출물 아님).

실행: cd backend && uv run python ../tools/make_test_xlsx.py --src ../datas/station_hourly.csv --out <경로.xlsx>
      [--case CASE] [--rows N] [--text-numbers] [--datetime-cells]

- --src: UTF-8(BOM 허용) CSV. 모든 값을 문자열로 읽는다. --rows N: 앞 N 데이터 행만(기본 전체).
- --out: 출력 경로. 저장소 안이면 backend/storage/ 아래만 허용(Git 제외). 기존 파일은 덮어쓴다.
- 셀 형식: ID·이름·일시는 문자열 셀, 정수 열은 숫자 셀. --text-numbers 면 정수 열도 문자열,
  --datetime-cells 면 일시 열을 datetime 셀(number_format "yyyy-mm-dd hh:mm:ss")로 쓴다.
- 시트 이름 result, 1행 헤더는 원본 CSV 순서 그대로.
- --case 로 오류 케이스를 만든다(CASES 참고). pytest 는 build_workbook() 을 직접 호출한다.
- DB 에 접속하지 않고 비밀값을 읽지 않는다. 종료 코드: 성공 0, 인자·입력 오류 1.
"""

from __future__ import annotations

import argparse
import csv
import io
import sys
from datetime import datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STORAGE_DIR = PROJECT_ROOT / "backend" / "storage"

# 요구사항 2절 열 순서(shuffled 케이스)
SPEC_ORDER = [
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
INT_COLUMNS = {"capacity", "checkout_count", "return_count", "net_outflow_count"}
DATETIME_COLUMNS = {"period_start", "period_end", "hour_start"}
DT_FORMAT = "%Y-%m-%d %H:%M:%S"

CASES = {
    "valid": "원본 그대로 → VALID",
    "shuffled": "행 역순 + 열 순서를 요구사항 2절 순서로 → VALID, 동일 내용",
    "changed": "2행 checkout_count +1, net_outflow_count +1 → VALID, 내용 다름",
    "numeric_id": "2행 station_id 를 숫자 셀로 → NUMERIC_ID",
    "period_mixed": "3행 기간을 2026-06-02 07:00:00~10:00:00 으로 → PERIOD_MIXED",
    "bad_datetime": "2행 hour_start 를 T 구분자로 → INVALID_DATETIME",
    "blank_required": "2행 station_name 빈 셀 → REQUIRED",
    "duplicate_key": "2행을 복제해 끝에 추가 → DUPLICATE_KEY",
    "net_mismatch": "2행 net_outflow_count +1 → NET_MISMATCH",
    "negative_count": "2행 return_count −1(net 맞춤) → NEGATIVE_COUNT",
    "unknown_station": "2행 station_id 99999 → STATION_NOT_FOUND(원본 적재 시)",
    "attr_conflict": "같은 대여소 둘째 행 capacity +1 → STATION_ATTR_CONFLICT",
    "hour_out_of_period": "2행 hour_start 를 기간 종료 시각으로 → HOUR_OUT_OF_PERIOD",
    "period_not_commute": "모든 행 period_end +1시간 → PERIOD_NOT_COMMUTE",
    "missing_header": "hour_start 열 제거 → 400 HEADER_INVALID",
    "no_sheet": "시트 이름 Sheet1 → 400 SHEET_NOT_FOUND",
    "header_only": "데이터 행 없음 → 400 NO_DATA_ROWS",
}


class InputError(Exception):
    """인자·입력 오류(종료 코드 1)."""


def read_csv(src_csv: Path, rows: int | None = None) -> tuple[list[str], list[dict[str, str]]]:
    """CSV 를 문자열 그대로 읽는다(UTF-8, BOM 허용)."""
    try:
        text = Path(src_csv).read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise InputError(f"입력 파일이 없습니다: {src_csv}") from None
    except UnicodeDecodeError:
        raise InputError("입력 파일이 UTF-8 이 아닙니다.") from None
    reader = csv.reader(io.StringIO(text, newline=""))
    header = next(reader, None)
    if not header:
        raise InputError("입력 파일에 헤더가 없습니다.")
    missing = [c for c in SPEC_ORDER if c not in header]
    if missing:
        raise InputError(f"입력 파일에 필요한 열이 없습니다: {', '.join(missing)}")
    data: list[dict[str, str]] = []
    for line_no, values in enumerate(reader, start=2):
        if not values:
            continue
        if len(values) != len(header):
            raise InputError(f"{line_no}행: 열 수가 헤더와 다릅니다.")
        data.append(dict(zip(header, values, strict=True)))
        if rows is not None and len(data) >= rows:
            break
    return header, data


def _dt(value: str) -> datetime:
    return datetime.strptime(value, DT_FORMAT)


def _apply_case(case: str, header: list[str], data: list[dict]) -> tuple[list[str], list[dict], str]:
    """케이스 변형. 반환 (열 순서, 행 목록, 시트 이름). 행 값은 정수 열만 int, 나머지 str/None."""
    if case not in CASES:
        raise InputError(f"알 수 없는 case 입니다: {case} (가능: {', '.join(CASES)})")
    need = 2 if case in ("period_mixed",) else 1
    if case not in ("header_only", "valid", "shuffled", "missing_header", "no_sheet") and len(data) < need:
        raise InputError(f"case {case} 에는 데이터 행이 {need}개 이상 필요합니다.")
    sheet = "result"
    first = data[0] if data else None
    if case == "shuffled":
        data = list(reversed(data))
        header = list(SPEC_ORDER)
    elif case == "changed":
        first["checkout_count"] += 1
        first["net_outflow_count"] += 1
    elif case == "numeric_id":
        first["station_id"] = int(first["station_id"])
    elif case == "period_mixed":
        data[1]["period_start"] = "2026-06-02 07:00:00"
        data[1]["period_end"] = "2026-06-02 10:00:00"
    elif case == "bad_datetime":
        first["hour_start"] = first["hour_start"].replace(" ", "T")
    elif case == "blank_required":
        first["station_name"] = None
    elif case == "duplicate_key":
        data.append(dict(first))
    elif case == "net_mismatch":
        first["net_outflow_count"] += 1
    elif case == "negative_count":
        first["return_count"] = -1
        first["net_outflow_count"] = first["checkout_count"] + 1
    elif case == "unknown_station":
        first["station_id"] = "99999"
    elif case == "attr_conflict":
        seen: set[str] = set()
        for row in data:
            if row["station_id"] in seen:
                row["capacity"] += 1
                break
            seen.add(row["station_id"])
        else:
            raise InputError("case attr_conflict 에는 같은 대여소가 2행 이상 필요합니다.")
    elif case == "hour_out_of_period":
        first["hour_start"] = first["period_end"]
    elif case == "period_not_commute":
        for row in data:
            row["period_end"] = (_dt(row["period_end"]) + timedelta(hours=1)).strftime(DT_FORMAT)
    elif case == "missing_header":
        header = [c for c in header if c != "hour_start"]
    elif case == "no_sheet":
        sheet = "Sheet1"
    elif case == "header_only":
        data = []
    return header, data, sheet


def build_workbook(
    src_csv: Path,
    case: str = "valid",
    rows: int | None = None,
    text_numbers: bool = False,
    datetime_cells: bool = False,
) -> bytes:
    """케이스에 맞는 xlsx 바이트를 만든다."""
    from openpyxl import Workbook

    header, data = read_csv(Path(src_csv), rows)
    # 정수 열은 변형하기 쉽게 int 로 바꿔 둔다(원본이 정수가 아니면 입력 오류)
    converted = []
    for i, row in enumerate(data, start=2):
        item: dict = dict(row)
        for col in INT_COLUMNS:
            try:
                item[col] = int(row[col])
            except ValueError:
                raise InputError(f"{i}행 {col}: 정수가 아닙니다.") from None
        converted.append(item)
    header, converted, sheet = _apply_case(case, header, converted)

    wb = Workbook()
    ws = wb.active
    ws.title = sheet
    ws.append(header)
    for r, row in enumerate(converted, start=2):
        for c, col in enumerate(header, start=1):
            value = row.get(col)
            if value is not None and col in INT_COLUMNS and text_numbers and isinstance(value, int):
                value = str(value)
            cell = ws.cell(row=r, column=c)
            if datetime_cells and col in DATETIME_COLUMNS and isinstance(value, str):
                try:
                    cell.value = _dt(value)
                    cell.number_format = "yyyy-mm-dd hh:mm:ss"
                    continue
                except ValueError:
                    pass  # 형식이 틀린 값(bad_datetime 등)은 문자열 그대로 둔다
            cell.value = value
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _check_out(out: Path) -> Path:
    out = out.resolve()
    if out.suffix.lower() != ".xlsx":
        raise InputError("--out 은 .xlsx 파일이어야 합니다.")
    if out.is_relative_to(PROJECT_ROOT) and not out.is_relative_to(STORAGE_DIR.resolve()):
        raise InputError("저장소 안에서는 backend/storage/ 아래에만 쓸 수 있습니다.")
    return out


class _Parser(argparse.ArgumentParser):
    def error(self, message: str):  # 인자 오류는 종료 코드 1
        self.print_usage(sys.stderr)
        print(f"인자 오류: {message}", file=sys.stderr)
        raise SystemExit(1)


def main(argv: list[str] | None = None) -> int:
    parser = _Parser(prog="make_test_xlsx.py", description="시험용 결과 xlsx 생성")
    parser.add_argument("--src", required=True, type=Path, help="원본 CSV(UTF-8)")
    parser.add_argument("--out", required=True, type=Path, help="출력 .xlsx 경로")
    parser.add_argument("--case", default="valid", help="케이스: " + ", ".join(CASES))
    parser.add_argument("--rows", type=int, default=None, help="앞 N 데이터 행만")
    parser.add_argument("--text-numbers", action="store_true", help="정수 열을 문자열 셀로")
    parser.add_argument("--datetime-cells", action="store_true", help="일시 열을 datetime 셀로")
    args = parser.parse_args(argv)
    try:
        if args.rows is not None and args.rows < 1:
            raise InputError("--rows 는 1 이상이어야 합니다.")
        out = _check_out(args.out)
        content = build_workbook(args.src, args.case, args.rows, args.text_numbers, args.datetime_cells)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(content)
    except InputError as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 1
    print(f"생성: {out} (case={args.case}, {len(content):,}바이트)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
