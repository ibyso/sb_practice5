"""분석 API (docs/06_results.md 5·6절): 기간·권역 선택지, 대시보드, 기간 비교, 대여소 목록·상세."""

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.paging import STRICT_INT_PARAM, PageParams, escape_like, page_params, parse_dt_param, parse_sort
from app.core.constants import MENU_ADMIN_RESULTS, MENU_DASHBOARD, MENU_STATIONS
from app.core.datetime_kst import format_kst
from app.core.errors import validation_error
from app.deps import AuthContext, get_db, require_any_permission, require_permission
from app.models import ResultActive, StationHourly
from app.services import analytics as an
from app.services import inspection as insp
from app.services import permissions as perm

router = APIRouter(tags=["analytics"])

CHOICES = require_any_permission(
    [(MENU_DASHBOARD, "view"), (MENU_STATIONS, "view"), (MENU_ADMIN_RESULTS, "view")]
)
DASHBOARD_VIEW = require_permission(MENU_DASHBOARD, "view")
STATIONS_VIEW = require_permission(MENU_STATIONS, "view")


def _filter(active: ResultActive, hour, region_id=None, station_id=None, *, group=True) -> dict:
    out = {
        "period_start": format_kst(active.period_start),
        "period_end": format_kst(active.period_end),
        "hour": hour,
    }
    if group:
        out["region_id"] = region_id or None
        out["station_id"] = station_id or None
    return out


# ---------------------------------------------------------------- 6.1 선택지
@router.get("/api/results/periods")
def list_periods(_ctx: AuthContext = Depends(CHOICES), db: Session = Depends(get_db)):
    return [an.result_info(db, a) for a in an.actives(db)]


@router.get("/api/results/regions")
def list_regions(
    period_start: str | None = Query(None),
    _ctx: AuthContext = Depends(CHOICES),
    db: Session = Depends(get_db),
):
    start = an.parse_period(period_start)
    all_actives = an.actives(db)
    if not all_actives:
        return []
    active = an.pick_active(all_actives, start)
    rows = db.execute(
        select(StationHourly.region_id, func.max(StationHourly.region_name))
        .where(StationHourly.active_id == active.id)
        .group_by(StationHourly.region_id)
        .order_by(StationHourly.region_id.asc())
    ).all()
    return [{"region_id": r[0], "region_name": r[1]} for r in rows]


# ---------------------------------------------------------------- 6.2 대시보드
@router.get("/api/dashboard")
def dashboard(
    period_start: str | None = Query(None),
    hour: str | None = Query(None),
    region_id: str | None = Query(None),
    station_id: str | None = Query(None),
    top: Annotated[int, Query(ge=1, le=50), STRICT_INT_PARAM] = 10,
    _ctx: AuthContext = Depends(DASHBOARD_VIEW),
    db: Session = Depends(get_db),
):
    start = an.parse_period(period_start)
    an.check_hour(hour)
    all_actives = an.actives(db)
    if not all_actives:
        return {"result": None, "filter": None, "has_rows": False, "kpi": None, "hourly": [], "ranking": []}
    active = an.pick_active(all_actives, start)
    scope = an.build_scope(active, hour, region_id, station_id)
    out = {"result": an.result_info(db, active), "filter": _filter(active, hour, region_id, station_id)}
    if not an.has_rows(db, scope.base):
        return {**out, "has_rows": False, "kpi": None, "hourly": [], "ranking": []}

    sums = an.totals(db, scope.full)
    grouped = an.station_group(scope.full).subquery()
    station_count = db.execute(select(func.count()).select_from(grouped)).scalar_one()
    candidate_count = db.execute(
        select(func.count()).select_from(grouped).where(grouped.c.net_outflow_count >= an.THRESHOLD)
    ).scalar_one()
    ranking_rows = db.execute(
        an.station_group(scope.full)
        .order_by(an.NET_SUM.desc(), StationHourly.station_id.asc())
        .limit(top)
    ).all()
    ranking = [{"rank": i, **an.station_row_out(r)} for i, r in enumerate(ranking_rows, start=1)]
    for item in ranking:
        item.pop("capacity", None)
    return {
        **out,
        "has_rows": True,
        "kpi": {**sums, "station_count": int(station_count), "candidate_count": int(candidate_count)},
        "hourly": an.hourly(db, active, hour, scope.full),
        "ranking": ranking,
    }


# ---------------------------------------------------------------- 6.3 기간 비교
def _parse_hour_start(value: str | None, field: str):
    dt = parse_dt_param(value, field)
    if dt is not None and (dt.minute != 0 or dt.second != 0):
        raise validation_error(field, "INVALID_HOUR", "시간대 시작은 정각이어야 합니다.")
    return dt


def _active_containing(all_actives: list[ResultActive], dt, field: str) -> ResultActive:
    for a in all_actives:
        if a.period_start <= dt < a.period_end:
            return a
    raise an.period_not_found(field)


@router.get("/api/dashboard/compare")
def dashboard_compare(
    base_hour_start: str | None = Query(None),
    compare_hour_start: str | None = Query(None),
    region_id: str | None = Query(None),
    station_id: str | None = Query(None),
    _ctx: AuthContext = Depends(DASHBOARD_VIEW),
    db: Session = Depends(get_db),
):
    base_dt = _parse_hour_start(base_hour_start, "base_hour_start")
    cmp_dt = _parse_hour_start(compare_hour_start, "compare_hour_start")
    all_actives = an.actives(db)
    filt = {"region_id": region_id or None, "station_id": station_id or None}
    if not all_actives:
        return {"result": None, "filter": filt, "metric": "net_outflow_count", "unit": "건",
                "base": None, "compare": None, "diff": None}
    latest = all_actives[0]
    if base_dt is None:
        base_dt = latest.period_start
    if cmp_dt is None:
        cmp_dt = latest.period_start + timedelta(hours=1)
    base_active = _active_containing(all_actives, base_dt, "base_hour_start")
    cmp_active = _active_containing(all_actives, cmp_dt, "compare_hour_start")
    if base_dt == cmp_dt:
        raise validation_error("compare_hour_start", "SAME_PERIOD", "기준 시간대와 비교 시간대가 같습니다.")

    def side(active: ResultActive, dt):
        scope = an.build_scope(active, None, region_id, station_id)
        value = None
        if an.has_rows(db, scope.base):
            conds = scope.base + [StationHourly.hour_start >= dt, StationHourly.hour_start < dt + timedelta(hours=1)]
            value = an.totals(db, conds)["net_outflow_count"]
        info = an.result_info(db, active)
        return {
            "hour_start": format_kst(dt), "hour_end": format_kst(dt + timedelta(hours=1)), "value": value,
            "period_start": info["period_start"], "uploaded_at": info["uploaded_at"],
        }

    base = side(base_active, base_dt)
    compare = side(cmp_active, cmp_dt)
    diff = None if base["value"] is None or compare["value"] is None else compare["value"] - base["value"]
    return {"result": an.result_info(db, latest), "filter": filt, "metric": "net_outflow_count", "unit": "건",
            "base": base, "compare": compare, "diff": diff}


# ---------------------------------------------------------------- 6.4 대여소 목록
STATION_SORT = {
    "net_outflow_count": "net_outflow_count",
    "checkout_count": "checkout_count",
    "return_count": "return_count",
    "capacity": "capacity",
    "station_id": "station_id",
    "station_name": "station_name",
    "region_name": "region_name",
}


@router.get("/api/stations")
def list_stations(
    period_start: str | None = Query(None),
    hour: str | None = Query(None),
    region_id: str | None = Query(None),
    station_id: str | None = Query(None),
    station_name: str | None = Query(None),
    candidate_only: str | None = Query(None),
    sort: str | None = Query(None),
    pp: PageParams = Depends(page_params),
    _ctx: AuthContext = Depends(STATIONS_VIEW),
    db: Session = Depends(get_db),
):
    sort_field, sort_dir = parse_sort(sort, set(STATION_SORT), ("net_outflow_count", "desc"))
    start = an.parse_period(period_start)
    an.check_hour(hour)
    if candidate_only not in (None, "true", "false"):
        raise validation_error("candidate_only", "INVALID_CHOICE", "candidate_only 는 true 또는 false 여야 합니다.")
    only = candidate_only == "true"
    page_base = {"page": pp.page, "size": pp.size, "threshold": an.THRESHOLD}
    all_actives = an.actives(db)
    if not all_actives:
        return {"items": [], "total": 0, **page_base, "result": None, "filter": None}
    active = an.pick_active(all_actives, start)
    scope = an.build_scope(active, hour, region_id, station_id)
    conds = list(scope.full)
    if station_name:
        conds.append(StationHourly.station_name.like("%" + escape_like(station_name) + "%", escape="\\"))
    grouped_q = an.station_group(conds)
    if only:
        grouped_q = grouped_q.having(an.NET_SUM >= an.THRESHOLD)
    sub = grouped_q.subquery()
    total = db.execute(select(func.count()).select_from(sub)).scalar_one()
    col = sub.c[STATION_SORT[sort_field]]
    order = [col.asc() if sort_dir == "asc" else col.desc()]
    if sort_field != "station_id":
        order.append(sub.c.station_id.asc())
    rows = db.execute(select(sub).order_by(*order).offset(pp.offset).limit(pp.size)).all()
    filt = _filter(active, hour, region_id, station_id)
    return {"items": [an.station_row_out(r) for r in rows], "total": int(total), **page_base,
            "result": an.result_info(db, active), "filter": filt}


# ---------------------------------------------------------------- 6.5 대여소 상세
@router.get("/api/stations/{station_id}")
def station_detail(
    station_id: str = Path(..., min_length=1, max_length=20),
    period_start: str | None = Query(None),
    hour: str | None = Query(None),
    ctx: AuthContext = Depends(STATIONS_VIEW),
    db: Session = Depends(get_db),
):
    start = an.parse_period(period_start)
    an.check_hour(hour)
    all_actives = an.actives(db)
    empty = {"has_rows": False, "station": None, "totals": None, "hourly": [], "is_candidate": False,
             "candidate_reason": None, "threshold": an.THRESHOLD, "can_request": False, "my_requests": []}
    if not all_actives:
        return {"result": None, "filter": None, **empty}
    active = an.pick_active(all_actives, start)
    out = {"result": an.result_info(db, active), "filter": _filter(active, hour, group=False)}
    mine = insp.my_requests_for_station(db, ctx.user.id, station_id, active.period_start)
    scope = an.build_scope(active, hour, None, station_id)
    first = db.execute(select(StationHourly).where(*scope.base).limit(1)).scalars().first()
    if first is None:
        return {**out, **empty, "my_requests": mine}
    sums = an.totals(db, scope.full)
    is_candidate = sums["net_outflow_count"] >= an.THRESHOLD
    reason = None
    if is_candidate:
        if hour is None:
            r_start, r_end = active.period_start, active.period_end
        else:
            r_start, r_end = an.hour_range(active, hour)
        net = sums["net_outflow_count"]
        reason = (
            f"{r_start:%Y-%m-%d} {r_start:%H:%M}~{r_end:%H:%M} 순유출 합계 "
            f"{'+' if net > 0 else ''}{net}건이 점검 기준 +{an.THRESHOLD}건 이상입니다."
        )
    can_create = perm.has_function(db, ctx.user, MENU_STATIONS, "create")
    has_open = any(r["status"] in insp.OPEN_STATUSES for r in mine)
    return {
        **out,
        "has_rows": True,
        "station": {"station_id": first.station_id, "station_name": first.station_name, "region_id": first.region_id,
                    "region_name": first.region_name, "capacity": first.capacity},
        "totals": sums,
        "hourly": an.hourly(db, active, hour, scope.full),
        "is_candidate": is_candidate,
        "candidate_reason": reason,
        "threshold": an.THRESHOLD,
        "can_request": bool(can_create and not has_open),
        "my_requests": mine,
    }
