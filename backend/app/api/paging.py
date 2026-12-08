"""목록 조회 공통 (docs/00_common.md 5절) 및 쿼리 일시·범위 파싱."""

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any

from fastapi import Query
from pydantic import BeforeValidator
from pydantic_core import PydanticCustomError

from app.core.datetime_kst import parse_kst
from app.core.errors import invalid_datetime, invalid_range, validation_error


# 쿼리·경로 정수 파라미터 허용 형식 (D-072·D-074, docs/00 6절).
# 표준 10진 표기만 허용: '0' 또는 앞자리 0 없는 ASCII 숫자. 길이 상한 19자리 + 값 상한은 DB ID 열(BIGINT, 부호 있음)의 최대값.
_INT_PARAM_RE = re.compile(r"0|[1-9][0-9]{0,18}")
INT_PARAM_MAX = 2**63 - 1


def _strict_int_param(value: Any) -> Any:
    """문자열을 그대로 검사해 정수로 바꾼다. '1.0'·' 2 '·'+2'·'2_0'·'02'·'-1' 등은 조용히 바꾸지 않고 거부."""
    if isinstance(value, int) and not isinstance(value, bool):
        return value  # 코드에 적힌 기본값
    if isinstance(value, str) and _INT_PARAM_RE.fullmatch(value) and int(value) <= INT_PARAM_MAX:
        return int(value)
    # 공통 변환기(app.core.errors)가 대문자 type 을 그대로 오류 code 로 쓴다 → 기존 INVALID_FORMAT 응답과 같은 형식
    raise PydanticCustomError("INVALID_FORMAT", "형식이 올바르지 않습니다.")


STRICT_INT_PARAM = BeforeValidator(_strict_int_param)
# 쿼리·경로의 정수 파라미터 공통 타입(범위 제약 없는 경우): `x: IntParam`, `x: IntParam | None = Query(None)`.
IntParam = Annotated[int, STRICT_INT_PARAM]
# 주의: 범위(ge·le)가 있으면 `x: IntParam = Query(1, ge=1)` 형태에서 검증기가 빠진다(FastAPI 0.165 확인).
# 반드시 `x: Annotated[int, Query(ge=1), STRICT_INT_PARAM] = 1` 처럼 Query 를 검증기보다 앞에 둔다
# (이 순서여야 OpenAPI 에 minimum·maximum 이 그대로 나온다).


@dataclass
class PageParams:
    page: int
    size: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.size


def page_params(
    page: Annotated[int, Query(ge=1), STRICT_INT_PARAM] = 1,
    size: Annotated[int, Query(ge=1, le=100), STRICT_INT_PARAM] = 20,
) -> PageParams:
    return PageParams(page=page, size=size)


def parse_sort(value: str | None, allowed: set[str], default: tuple[str, str]) -> tuple[str, str]:
    """'필드,asc|desc' 파싱. 허용 목록 외 값은 400."""
    if value is None or value == "":
        return default
    parts = value.split(",")
    if len(parts) != 2 or parts[0] not in allowed or parts[1] not in ("asc", "desc"):
        raise validation_error("sort", "INVALID_VALUE", "정렬 조건이 올바르지 않습니다.")
    return parts[0], parts[1]


def escape_like(value: str) -> str:
    """LIKE 패턴 특수문자를 이스케이프한다(검색어 자체는 바꾸지 않음). escape='\\' 와 함께 사용."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def parse_dt_param(value: str | None, field: str) -> datetime | None:
    if value is None:
        return None
    try:
        return parse_kst(value)
    except ValueError:
        raise invalid_datetime(field) from None


def check_dt_range(start: datetime | None, end: datetime | None, end_field: str) -> None:
    """시작 >= 종료 이면 INVALID_RANGE (범위는 시작 <= 값 < 종료)."""
    if start is not None and end is not None and start >= end:
        raise invalid_range(end_field)


def check_min_max(min_value, max_value, max_field: str) -> None:
    """최소 > 최대 이면 INVALID_RANGE."""
    if min_value is not None and max_value is not None and min_value > max_value:
        raise invalid_range(max_field)
