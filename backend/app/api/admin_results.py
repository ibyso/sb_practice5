"""전처리 결과 관리 API (docs/06_results.md 3·4절). 경로 /api/admin/results."""

import csv
import io
from datetime import timedelta

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.paging import IntParam, PageParams, escape_like, page_params, parse_dt_param, parse_sort
from app.core.constants import MENU_ADMIN_RESULTS
from app.core.errors import validation_error
from app.deps import AuthContext, get_db, require_permission
from app.models import ResultActive, ResultUpload, StationHourly, User
from app.schemas.common import Page
from app.schemas.results import (
    ActiveBrief,
    ActiveResult,
    ApplyResult,
    PreviewRow,
    ResultInfo,
    ResultRowOut,
    ResultRowPage,
    UploadErrorOut,
    UploadPreview,
    UploadWarning,
)
from app.services import results as svc

router = APIRouter(prefix="/api/admin/results", tags=["admin-results"])

VIEW = require_permission(MENU_ADMIN_RESULTS, "view")
APPLY = require_permission(MENU_ADMIN_RESULTS, "apply")
DOWNLOAD = require_permission(MENU_ADMIN_RESULTS, "download")

HOURS = ("07", "08", "09")


# ---------------------------------------------------------------- 변환
def _error_out(e) -> UploadErrorOut:
    return UploadErrorOut(row=e.row_no, column=e.column_name, code=e.code, message=e.message)


def _preview(db: Session, upload: ResultUpload, preview_rows: list[dict]) -> UploadPreview:
    errors, _total = svc.error_page(db, upload.id, 0, svc.PREVIEW_ERROR_LIMIT)
    active = svc.active_for(db, upload.period_start, upload.period_end)
    brief = None
    if active is not None:
        cur = db.get(ResultUpload, active.upload_id)
        if cur is not None:
            brief = ActiveBrief(
                upload_id=cur.id, file_name=cur.original_file_name, uploaded_at=cur.uploaded_at,
                row_count=active.row_count,
            )
    return UploadPreview(
        upload_id=upload.id,
        result_kind=upload.result_kind,
        output_pin=upload.output_pin,
        file_name=upload.original_file_name,
        file_size=upload.file_size,
        uploaded_at=upload.uploaded_at,
        expires_at=upload.uploaded_at + svc.EXPIRE_AFTER,
        status=upload.status,
        period_start=upload.period_start,
        period_end=upload.period_end,
        row_count=upload.row_count,
        preview_rows=[PreviewRow(**r) for r in preview_rows],
        error_count=upload.error_count,
        errors=[_error_out(e) for e in errors],
        errors_truncated=upload.error_count > svc.ERROR_STORE_LIMIT,
        warnings=[UploadWarning(**w) for w in svc.warnings_for(db, upload)],
        active=brief,
        can_apply=svc.can_apply(upload),
    )


def _active_out(db: Session, active: ResultActive) -> ActiveResult:
    upload = db.get(ResultUpload, active.upload_id)
    applier = db.get(User, active.applied_by)
    return ActiveResult(
        result_kind=active.result_kind,
        output_pin=active.output_pin,
        period_start=active.period_start,
        period_end=active.period_end,
        upload_id=active.upload_id,
        file_name=upload.original_file_name if upload else "",
        uploaded_at=upload.uploaded_at if upload else active.applied_at,
        applied_at=active.applied_at,
        applied_by_login_id=applier.login_id if applier else None,
        row_count=active.row_count,
    )


# ---------------------------------------------------------------- 업로드·반영
@router.post("/uploads", status_code=status.HTTP_201_CREATED, response_model=UploadPreview)
def create_upload(
    result_kind: str | None = Form(None),
    output_pin: str | None = Form(None),
    file: UploadFile | None = File(None),
    ctx: AuthContext = Depends(APPLY),
    db: Session = Depends(get_db),
):
    name, content = svc.check_upload_input(
        result_kind, output_pin, file.filename if file else None, file.file if file else None
    )
    outcome = svc.create_preview(db, ctx.user, name, content)
    return _preview(db, outcome.upload, outcome.preview_rows)


@router.get("/uploads/{upload_id}", response_model=UploadPreview)
def get_upload(upload_id: IntParam, _ctx: AuthContext = Depends(APPLY), db: Session = Depends(get_db)):
    upload = svc.get_upload(db, upload_id)
    return _preview(db, upload, svc.preview_rows_from_file(upload))


@router.get("/uploads/{upload_id}/errors", response_model=Page[UploadErrorOut])
def list_upload_errors(
    upload_id: IntParam,
    pp: PageParams = Depends(page_params),
    _ctx: AuthContext = Depends(APPLY),
    db: Session = Depends(get_db),
):
    svc.get_upload(db, upload_id)
    rows, total = svc.error_page(db, upload_id, pp.offset, pp.size)
    return Page[UploadErrorOut](items=[_error_out(e) for e in rows], total=total, page=pp.page, size=pp.size)


@router.post("/uploads/{upload_id}/apply", response_model=ApplyResult)
def apply_upload(upload_id: IntParam, ctx: AuthContext = Depends(APPLY), db: Session = Depends(get_db)):
    outcome = svc.apply_upload(db, ctx.user, upload_id)
    message = "반영했습니다." if outcome.result == "APPLIED" else "이미 반영된 내용입니다. 현재 파일 정보만 바꿨습니다."
    return ApplyResult(result=outcome.result, message=message, active=_active_out(db, outcome.active))


@router.get(
    "/uploads/{upload_id}/errors.csv",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}, "description": "오류 행 CSV(UTF-8 BOM)"}},
)
def download_upload_errors(upload_id: IntParam, _ctx: AuthContext = Depends(DOWNLOAD), db: Session = Depends(get_db)):
    upload = svc.get_upload(db, upload_id)
    rows, stored = svc.error_page(db, upload_id, 0, svc.ERROR_STORE_LIMIT)
    buf = io.StringIO()
    writer = csv.writer(buf, quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    writer.writerow(["upload_id", "row_no", "column", "code", "message"])
    for e in rows:
        writer.writerow([upload.id, "" if e.row_no is None else e.row_no, e.column_name or "", e.code, e.message])
    if upload.error_count > stored:
        writer.writerow([upload.id, "", "", "TRUNCATED", f"오류가 {upload.error_count - stored:,}건 더 있습니다."])
    body = "﻿" + buf.getvalue()
    return Response(
        content=body.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="station_hourly_errors_{upload.id}.csv"'},
    )


# ---------------------------------------------------------------- 현재 결과
def _actives(db: Session) -> list[ResultActive]:
    return list(
        db.execute(
            select(ResultActive)
            .where(ResultActive.result_kind == svc.RESULT_KIND, ResultActive.output_pin == svc.OUTPUT_PIN)
            .order_by(ResultActive.period_start.desc(), ResultActive.id.desc())
        ).scalars()
    )


@router.get("/current", response_model=list[ActiveResult])
def list_current(_ctx: AuthContext = Depends(VIEW), db: Session = Depends(get_db)):
    return [_active_out(db, a) for a in _actives(db)]


ROW_SORT = {
    "station_id": StationHourly.station_id,
    "station_name": StationHourly.station_name,
    "region_name": StationHourly.region_name,
    "hour_start": StationHourly.hour_start,
    "capacity": StationHourly.capacity,
    "checkout_count": StationHourly.checkout_count,
    "return_count": StationHourly.return_count,
    "net_outflow_count": StationHourly.net_outflow_count,
}


def _like(col, value: str):
    return col.like("%" + escape_like(value) + "%", escape="\\")


@router.get("/rows", response_model=ResultRowPage)
def list_rows(
    period_start: str | None = Query(None),
    hour: str | None = Query(None),
    region_id: str | None = Query(None),
    station_id: str | None = Query(None),
    station_name: str | None = Query(None),
    region_name: str | None = Query(None),
    sort: str | None = Query(None),
    pp: PageParams = Depends(page_params),
    _ctx: AuthContext = Depends(VIEW),
    db: Session = Depends(get_db),
):
    sort_field, sort_dir = parse_sort(sort, set(ROW_SORT), ("station_id", "asc"))
    start = parse_dt_param(period_start, "period_start")
    if hour is not None and hour not in HOURS:
        raise validation_error("hour", "INVALID_CHOICE", "시간대는 07, 08, 09 중 하나여야 합니다.")

    actives = _actives(db)
    if not actives:
        return ResultRowPage(items=[], total=0, page=pp.page, size=pp.size, result=None)
    if start is None:
        active = actives[0]
    else:
        active = next((a for a in actives if a.period_start == start), None)
        if active is None:
            raise validation_error("period_start", "PERIOD_NOT_FOUND", "반영된 결과가 있는 기준 기간이 아닙니다.")

    conds = [StationHourly.active_id == active.id]
    if hour is not None:
        hour_start = active.period_start.replace(hour=int(hour), minute=0, second=0)
        conds += [StationHourly.hour_start >= hour_start, StationHourly.hour_start < hour_start + timedelta(hours=1)]
    if region_id:
        conds.append(StationHourly.region_id == region_id)
    if station_id:
        conds.append(StationHourly.station_id == station_id)
    if station_name:
        conds.append(_like(StationHourly.station_name, station_name))
    if region_name:
        conds.append(_like(StationHourly.region_name, region_name))

    total = db.execute(select(func.count()).select_from(StationHourly).where(*conds)).scalar_one()
    col = ROW_SORT[sort_field]
    order = [col.asc() if sort_dir == "asc" else col.desc(), StationHourly.station_id.asc(), StationHourly.hour_start.asc()]
    rows = db.execute(select(StationHourly).where(*conds).order_by(*order).offset(pp.offset).limit(pp.size)).scalars()
    items = [
        ResultRowOut(
            id=r.id, source_row_no=r.source_row_no, period_start=r.period_start, period_end=r.period_end,
            hour_start=r.hour_start, station_id=r.station_id, station_name=r.station_name, region_id=r.region_id,
            region_name=r.region_name, capacity=r.capacity, checkout_count=r.checkout_count,
            return_count=r.return_count, net_outflow_count=r.net_outflow_count,
        )
        for r in rows
    ]
    upload = db.get(ResultUpload, active.upload_id)
    info = ResultInfo(
        period_start=active.period_start, period_end=active.period_end,
        file_name=upload.original_file_name if upload else "", uploaded_at=upload.uploaded_at if upload else active.applied_at,
    )
    return ResultRowPage(items=items, total=total, page=pp.page, size=pp.size, result=info)
