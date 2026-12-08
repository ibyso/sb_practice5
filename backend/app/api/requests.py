"""점검 요청 API (docs/06_results.md 7.2절): 등록, 내 요청, 관리자 조회·상태 변경."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, status
from pydantic import Field, StrictInt
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.paging import IntParam, PageParams, check_dt_range, escape_like, page_params, parse_dt_param, parse_sort
from app.core.constants import MENU_ADMIN_REQUESTS, MENU_MY_REQUESTS, MENU_STATIONS
from app.core.errors import AppError, not_found, validation_error
from app.deps import AuthContext, get_db, require_permission
from app.models import InspectionRequest, User
from app.schemas.common import StrictInput
from app.services import inspection as svc

router = APIRouter(tags=["inspection-requests"])

STATIONS_CREATE = require_permission(MENU_STATIONS, "create")
MY_VIEW = require_permission(MENU_MY_REQUESTS, "view")
ADMIN_VIEW = require_permission(MENU_ADMIN_REQUESTS, "view")
ADMIN_UPDATE = require_permission(MENU_ADMIN_REQUESTS, "update")


class RequestCreate(StrictInput):
    period_start: str
    reason: str


class StatusChange(StrictInput):
    status: Literal["RECEIVED", "IN_REVIEW", "DONE", "ON_HOLD"]
    # 정수만 허용(true·"2"·1.0 의 조용한 변환 금지, docs/00_common.md)
    version: Annotated[StrictInt, Field(ge=1)]
    reason: str | None = Field(default=None, max_length=svc.REASON_MAX)
    relocation_qty: Annotated[StrictInt, Field(ge=0, le=999)] | None = None


def _check_status(value: str | None) -> None:
    if value is not None and value not in svc.STATUSES:
        raise validation_error("status", "INVALID_CHOICE", "상태 값이 올바르지 않습니다.")


def _like(col, value: str):
    return col.like("%" + escape_like(value) + "%", escape="\\")


def _get(db: Session, req_id: int) -> InspectionRequest:
    req = db.get(InspectionRequest, req_id)
    if req is None:
        raise not_found("점검 요청을 찾을 수 없습니다.")
    return req


# ---------------------------------------------------------------- 등록
@router.post("/api/stations/{station_id}/requests", status_code=status.HTTP_201_CREATED)
def create_request(
    body: RequestCreate,
    station_id: str = Path(..., min_length=1, max_length=20),
    ctx: AuthContext = Depends(STATIONS_CREATE),
    db: Session = Depends(get_db),
):
    req = svc.create_request(db, ctx.user, station_id, body.period_start, body.reason)
    return svc.detail(db, req)


# ---------------------------------------------------------------- 내 요청
MY_SORT = {"requested_at": InspectionRequest.requested_at, "status": InspectionRequest.status}


@router.get("/api/my/requests")
def list_my_requests(
    status_: str | None = Query(None, alias="status"),
    sort: str | None = Query(None),
    pp: PageParams = Depends(page_params),
    ctx: AuthContext = Depends(MY_VIEW),
    db: Session = Depends(get_db),
):
    field, direction = parse_sort(sort, set(MY_SORT), ("requested_at", "desc"))
    _check_status(status_)
    conds = [InspectionRequest.requested_by == ctx.user.id]
    if status_:
        conds.append(InspectionRequest.status == status_)
    total = db.execute(select(func.count()).select_from(InspectionRequest).where(*conds)).scalar_one()
    col = MY_SORT[field]
    rows = db.execute(
        select(InspectionRequest).where(*conds)
        .order_by(col.asc() if direction == "asc" else col.desc(), InspectionRequest.id.desc())
        .offset(pp.offset).limit(pp.size)
    ).scalars()
    return {"items": [svc.summary(r) for r in rows], "total": int(total), "page": pp.page, "size": pp.size}


@router.get("/api/my/requests/{req_id}")
def get_my_request(req_id: IntParam, ctx: AuthContext = Depends(MY_VIEW), db: Session = Depends(get_db)):
    req = _get(db, req_id)
    if req.requested_by != ctx.user.id:
        raise AppError(403, "FORBIDDEN", "본인이 등록한 요청만 볼 수 있습니다.")
    return svc.detail(db, req)


# ---------------------------------------------------------------- 관리자
ADMIN_SORT = {
    "requested_at": InspectionRequest.requested_at,
    "status": InspectionRequest.status,
    "station_id": InspectionRequest.station_id,
    "handled_at": InspectionRequest.handled_at,
}


@router.get("/api/admin/requests")
def list_admin_requests(
    status_: str | None = Query(None, alias="status"),
    station_id: str | None = Query(None),
    station_name: str | None = Query(None),
    region_id: str | None = Query(None),
    requester: str | None = Query(None),
    requested_from: str | None = Query(None),
    requested_to: str | None = Query(None),
    sort: str | None = Query(None),
    pp: PageParams = Depends(page_params),
    _ctx: AuthContext = Depends(ADMIN_VIEW),
    db: Session = Depends(get_db),
):
    field, direction = parse_sort(sort, set(ADMIN_SORT), ("requested_at", "desc"))
    _check_status(status_)
    start = parse_dt_param(requested_from, "requested_from")
    end = parse_dt_param(requested_to, "requested_to")
    check_dt_range(start, end, "requested_to")
    conds = []
    if status_:
        conds.append(InspectionRequest.status == status_)
    if station_id:
        conds.append(InspectionRequest.station_id == station_id)
    if station_name:
        conds.append(_like(InspectionRequest.station_name, station_name))
    if region_id:
        conds.append(InspectionRequest.region_id == region_id)
    if start is not None:
        conds.append(InspectionRequest.requested_at >= start)
    if end is not None:
        conds.append(InspectionRequest.requested_at < end)
    base = select(InspectionRequest).join(User, User.id == InspectionRequest.requested_by)
    if requester:
        conds.append(or_(_like(User.login_id, requester), _like(User.display_name, requester)))
    total = db.execute(
        select(func.count()).select_from(InspectionRequest)
        .join(User, User.id == InspectionRequest.requested_by).where(*conds)
    ).scalar_one()
    col = ADMIN_SORT[field]
    rows = list(db.execute(
        base.where(*conds)
        .order_by(col.asc() if direction == "asc" else col.desc(), InspectionRequest.id.desc())
        .offset(pp.offset).limit(pp.size)
    ).scalars())
    users = svc._users(db, {r.requested_by for r in rows} | {r.handled_by for r in rows})
    return {"items": [svc.admin_summary(r, users) for r in rows], "total": int(total), "page": pp.page,
            "size": pp.size}


@router.get("/api/admin/requests/{req_id}")
def get_admin_request(req_id: IntParam, _ctx: AuthContext = Depends(ADMIN_VIEW), db: Session = Depends(get_db)):
    return svc.admin_detail(db, _get(db, req_id))


@router.put("/api/admin/requests/{req_id}/status")
def change_request_status(
    req_id: IntParam,
    body: StatusChange,
    ctx: AuthContext = Depends(ADMIN_UPDATE),
    db: Session = Depends(get_db),
):
    req = svc.change_status(db, ctx.user, req_id, body.status, body.version, body.reason, body.relocation_qty)
    return svc.admin_detail(db, req)
