"""분석 공통 계산 (docs/06_results.md 5절). 활성 결과의 station_hourly 행을 집계한다."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.paging import parse_dt_param
from app.core.datetime_kst import format_kst
from app.core.errors import validation_error
from app.models import ResultActive, ResultUpload, StationHourly
from app.services import results as results_svc

HOURS = ("07", "08", "09")
THRESHOLD = 10  # 점검 후보 기준 순유출 합(D-023)
PERIOD_HOURS = 3


def actives(db: Session) -> list[ResultActive]:
    """활성 결과 목록(period_start 내림차순)."""
    return list(
        db.execute(
            select(ResultActive)
            .where(ResultActive.result_kind == results_svc.RESULT_KIND, ResultActive.output_pin == results_svc.OUTPUT_PIN)
            .order_by(ResultActive.period_start.desc(), ResultActive.id.desc())
        ).scalars()
    )


def period_not_found(field: str = "period_start"):
    return validation_error(field, "PERIOD_NOT_FOUND", "반영된 결과가 있는 기준 기간이 아닙니다.")


def check_hour(hour: str | None) -> None:
    if hour is not None and hour not in HOURS:
        raise validation_error("hour", "INVALID_CHOICE", "시간대는 07, 08, 09 중 하나여야 합니다.")


def pick_active(all_actives: list[ResultActive], start: datetime | None, field: str = "period_start") -> ResultActive:
    """생략 시 가장 최근 활성 기간, 지정 시 그 기간(없으면 400 PERIOD_NOT_FOUND)."""
    if start is None:
        return all_actives[0]
    found = next((a for a in all_actives if a.period_start == start), None)
    if found is None:
        raise period_not_found(field)
    return found


def result_info(db: Session, active: ResultActive) -> dict[str, Any]:
    upload = db.get(ResultUpload, active.upload_id)
    return {
        "period_start": format_kst(active.period_start),
        "period_end": format_kst(active.period_end),
        "file_name": upload.original_file_name if upload else "",
        "uploaded_at": format_kst(upload.uploaded_at if upload else active.applied_at),
    }


def hour_range(active: ResultActive, hour: str) -> tuple[datetime, datetime]:
    start = active.period_start.replace(hour=int(hour), minute=0, second=0)
    return start, start + timedelta(hours=1)


def hour_starts(active: ResultActive, hour: str | None) -> list[datetime]:
    """차트 시간대 목록(전체면 기간의 3개, hour 지정 시 1개)."""
    if hour is not None:
        return [hour_range(active, hour)[0]]
    return [active.period_start + timedelta(hours=i) for i in range(PERIOD_HOURS)]


@dataclass
class Scope:
    """조회 범위 조건. base 는 시간대 제외 조건(Q-5 '데이터 없음' 판정), full 은 시간대 포함."""

    base: list
    full: list


def build_scope(active: ResultActive, hour: str | None, region_id: str | None = None,
                station_id: str | None = None) -> Scope:
    base = [StationHourly.active_id == active.id]
    if region_id:
        base.append(StationHourly.region_id == region_id)
    if station_id:
        base.append(StationHourly.station_id == station_id)
    full = list(base)
    if hour is not None:
        start, end = hour_range(active, hour)
        full += [StationHourly.hour_start >= start, StationHourly.hour_start < end]
    return Scope(base=base, full=full)


def has_rows(db: Session, conds: list) -> bool:
    return db.execute(select(StationHourly.id).where(*conds).limit(1)).first() is not None


def totals(db: Session, conds: list) -> dict[str, int]:
    row = db.execute(
        select(
            func.coalesce(func.sum(StationHourly.checkout_count), 0),
            func.coalesce(func.sum(StationHourly.return_count), 0),
            func.coalesce(func.sum(StationHourly.net_outflow_count), 0),
        ).where(*conds)
    ).one()
    return {"checkout_count": int(row[0]), "return_count": int(row[1]), "net_outflow_count": int(row[2])}


def hourly(db: Session, active: ResultActive, hour: str | None, conds: list) -> list[dict[str, Any]]:
    """시간대별 합계. 행이 없는 시간대는 0(Q-5)."""
    rows = db.execute(
        select(
            StationHourly.hour_start,
            func.sum(StationHourly.checkout_count),
            func.sum(StationHourly.return_count),
            func.sum(StationHourly.net_outflow_count),
        )
        .where(*conds)
        .group_by(StationHourly.hour_start)
    ).all()
    by_hour = {r[0]: (int(r[1]), int(r[2]), int(r[3])) for r in rows}
    out = []
    for h in hour_starts(active, hour):
        c, r, n = by_hour.get(h, (0, 0, 0))
        out.append({"hour_start": format_kst(h), "checkout_count": c, "return_count": r, "net_outflow_count": n})
    return out


NET_SUM = func.sum(StationHourly.net_outflow_count)
CHECKOUT_SUM = func.sum(StationHourly.checkout_count)
RETURN_SUM = func.sum(StationHourly.return_count)


def station_group(conds: list):
    """대여소별 합계 select(이름·권역·용량은 Q-3 에 따라 행마다 같으므로 MAX 로 하나를 취함)."""
    return (
        select(
            StationHourly.station_id.label("station_id"),
            func.max(StationHourly.station_name).label("station_name"),
            func.max(StationHourly.region_id).label("region_id"),
            func.max(StationHourly.region_name).label("region_name"),
            func.max(StationHourly.capacity).label("capacity"),
            CHECKOUT_SUM.label("checkout_count"),
            RETURN_SUM.label("return_count"),
            NET_SUM.label("net_outflow_count"),
        )
        .where(*conds)
        .group_by(StationHourly.station_id)
    )


def station_row_out(r) -> dict[str, Any]:
    net = int(r.net_outflow_count)
    return {
        "station_id": r.station_id,
        "station_name": r.station_name,
        "region_id": r.region_id,
        "region_name": r.region_name,
        "capacity": int(r.capacity),
        "checkout_count": int(r.checkout_count),
        "return_count": int(r.return_count),
        "net_outflow_count": net,
        "is_candidate": net >= THRESHOLD,
    }


def parse_period(value: str | None) -> datetime | None:
    return parse_dt_param(value, "period_start")
