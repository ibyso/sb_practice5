"""목록 조회 공통 (docs/00_common.md 5절) 및 쿼리 일시·범위 파싱."""

from dataclasses import dataclass
from datetime import datetime

from fastapi import Query

from app.core.datetime_kst import parse_kst
from app.core.errors import invalid_datetime, invalid_range, validation_error


@dataclass
class PageParams:
    page: int
    size: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.size


def page_params(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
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
