"""별도 데이터 관리: 원본 CSV 적재본 조회 API (docs/04_raw_data.md 3절). 권한 ADMIN_RAW.view."""

from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.paging import (
    IntParam,
    PageParams,
    check_dt_range,
    check_min_max,
    escape_like,
    page_params,
    parse_dt_param,
    parse_sort,
)
from app.core.constants import MENU_ADMIN_RAW
from app.deps import AuthContext, get_db, require_permission
from app.models import RawBikeCheckout, RawBikeReturn, RawImportFile, RawStation
from app.schemas.raw import RawEventOut, RawFileInfo, RawFileOut, RawPage, RawStationOut

router = APIRouter(prefix="/api/admin/raw", tags=["admin-raw"])

VIEW = require_permission(MENU_ADMIN_RAW, "view")
KIND_ORDER = {"STATIONS": 1, "CHECKOUTS": 2, "RETURNS": 3}


def _current_file(db: Session, kind: str) -> RawImportFile | None:
    """해당 종류의 현재 적재본(가장 최근 적재 파일)."""
    return db.execute(
        select(RawImportFile)
        .where(RawImportFile.file_kind == kind)
        .order_by(RawImportFile.loaded_at.desc(), RawImportFile.id.desc())
        .limit(1)
    ).scalar_one_or_none()


def _file_info(f: RawImportFile | None) -> RawFileInfo | None:
    if f is None:
        return None
    return RawFileInfo(file_name=f.file_name, loaded_at=f.loaded_at, row_count=f.row_count)


def _like(col, value: str):
    return col.like("%" + escape_like(value) + "%", escape="\\")


@router.get("/files", response_model=list[RawFileOut])
def list_files(_ctx: AuthContext = Depends(VIEW), db: Session = Depends(get_db)):
    result = []
    for kind in sorted(KIND_ORDER, key=KIND_ORDER.get):
        f = _current_file(db, kind)
        if f is not None:
            result.append(
                RawFileOut(id=f.id, file_kind=f.file_kind, file_name=f.file_name, row_count=f.row_count,
                           loaded_at=f.loaded_at)
            )
    return result


STATION_SORT = {
    "station_id": RawStation.station_id,
    "station_name": RawStation.station_name,
    "region_name": RawStation.region_name,
    "capacity": RawStation.capacity,
}


@router.get("/stations", response_model=RawPage[RawStationOut])
def list_stations(
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    station_id: str | None = Query(None),
    station_name: str | None = Query(None),
    region_id: str | None = Query(None),
    region_name: str | None = Query(None),
    capacity_min: IntParam | None = Query(None),
    capacity_max: IntParam | None = Query(None),
    latitude_min: Decimal | None = Query(None),
    latitude_max: Decimal | None = Query(None),
    longitude_min: Decimal | None = Query(None),
    longitude_max: Decimal | None = Query(None),
    sort: str | None = Query(None),
    pp: PageParams = Depends(page_params),
    _ctx: AuthContext = Depends(VIEW),
    db: Session = Depends(get_db),
):
    sort_field, sort_dir = parse_sort(sort, set(STATION_SORT), ("station_id", "asc"))
    dt_from = parse_dt_param(date_from, "date_from")
    dt_to = parse_dt_param(date_to, "date_to")
    check_dt_range(dt_from, dt_to, "date_to")
    check_min_max(capacity_min, capacity_max, "capacity_max")
    check_min_max(latitude_min, latitude_max, "latitude_max")
    check_min_max(longitude_min, longitude_max, "longitude_max")

    f = _current_file(db, "STATIONS")
    if f is None:
        return RawPage[RawStationOut](items=[], total=0, page=pp.page, size=pp.size, file=None)
    conds = [RawStation.import_file_id == f.id]
    if dt_from is not None:
        conds.append(RawStation.loaded_at >= dt_from)
    if dt_to is not None:
        conds.append(RawStation.loaded_at < dt_to)
    if station_id:
        conds.append(RawStation.station_id == station_id)
    if station_name:
        conds.append(_like(RawStation.station_name, station_name))
    if region_id:
        conds.append(RawStation.region_id == region_id)
    if region_name:
        conds.append(_like(RawStation.region_name, region_name))
    for col, lo, hi in (
        (RawStation.capacity, capacity_min, capacity_max),
        (RawStation.latitude, latitude_min, latitude_max),
        (RawStation.longitude, longitude_min, longitude_max),
    ):
        if lo is not None:
            conds.append(col >= lo)
        if hi is not None:
            conds.append(col <= hi)

    total = db.execute(select(func.count()).select_from(RawStation).where(*conds)).scalar_one()
    col = STATION_SORT[sort_field]
    order = [col.asc(), RawStation.id.asc()] if sort_dir == "asc" else [col.desc(), RawStation.id.desc()]
    rows = db.execute(select(RawStation).where(*conds).order_by(*order).offset(pp.offset).limit(pp.size)).scalars()
    items = [
        RawStationOut(
            id=r.id,
            source_row_no=r.source_row_no,
            loaded_at=r.loaded_at,
            station_id=r.station_id,
            station_name=r.station_name,
            region_id=r.region_id,
            region_name=r.region_name,
            capacity=r.capacity,
            latitude=r.latitude,
            longitude=r.longitude,
        )
        for r in rows
    ]
    return RawPage[RawStationOut](items=items, total=total, page=pp.page, size=pp.size, file=_file_info(f))


def _list_events(model, kind: str, *, date_field, date_from, date_to, event_id, station_id, event_type, sort, pp, db):
    sort_map = {
        "event_at": model.event_at,
        "updated_at": model.updated_at,
        "event_id": model.event_id,
        "station_id": model.station_id,
    }
    sort_field, sort_dir = parse_sort(sort, set(sort_map), ("event_at", "asc"))
    dt_from = parse_dt_param(date_from, "date_from")
    dt_to = parse_dt_param(date_to, "date_to")
    check_dt_range(dt_from, dt_to, "date_to")

    f = _current_file(db, kind)
    if f is None:
        return RawPage[RawEventOut](items=[], total=0, page=pp.page, size=pp.size, file=None)
    date_col = model.event_at if date_field == "event_at" else model.updated_at
    conds = [model.import_file_id == f.id]
    if dt_from is not None:
        conds.append(date_col >= dt_from)
    if dt_to is not None:
        conds.append(date_col < dt_to)
    if event_id:
        conds.append(model.event_id == event_id)
    if station_id:
        conds.append(model.station_id == station_id)
    if event_type:
        conds.append(model.event_type == event_type)
    total = db.execute(select(func.count()).select_from(model).where(*conds)).scalar_one()
    col = sort_map[sort_field]
    order = [col.asc(), model.id.asc()] if sort_dir == "asc" else [col.desc(), model.id.desc()]
    rows = db.execute(select(model).where(*conds).order_by(*order).offset(pp.offset).limit(pp.size)).scalars()
    items = [
        RawEventOut(
            id=r.id,
            source_row_no=r.source_row_no,
            loaded_at=r.loaded_at,
            event_id=r.event_id,
            station_id=r.station_id,
            event_at=r.event_at,
            event_type=r.event_type,
            updated_at=r.updated_at,
        )
        for r in rows
    ]
    return RawPage[RawEventOut](items=items, total=total, page=pp.page, size=pp.size, file=_file_info(f))


DateField = Literal["event_at", "updated_at"]


@router.get("/checkouts", response_model=RawPage[RawEventOut])
def list_checkouts(
    date_field: DateField = Query("event_at"),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    event_id: str | None = Query(None),
    station_id: str | None = Query(None),
    event_type: str | None = Query(None),
    sort: str | None = Query(None),
    pp: PageParams = Depends(page_params),
    _ctx: AuthContext = Depends(VIEW),
    db: Session = Depends(get_db),
):
    return _list_events(
        RawBikeCheckout, "CHECKOUTS", date_field=date_field, date_from=date_from, date_to=date_to,
        event_id=event_id, station_id=station_id, event_type=event_type, sort=sort, pp=pp, db=db,
    )


@router.get("/returns", response_model=RawPage[RawEventOut])
def list_returns(
    date_field: DateField = Query("event_at"),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    event_id: str | None = Query(None),
    station_id: str | None = Query(None),
    event_type: str | None = Query(None),
    sort: str | None = Query(None),
    pp: PageParams = Depends(page_params),
    _ctx: AuthContext = Depends(VIEW),
    db: Session = Depends(get_db),
):
    return _list_events(
        RawBikeReturn, "RETURNS", date_field=date_field, date_from=date_from, date_to=date_to,
        event_id=event_id, station_id=station_id, event_type=event_type, sort=sort, pp=pp, db=db,
    )
