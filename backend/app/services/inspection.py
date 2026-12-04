"""점검 요청 등록·조회·상태 변경 (docs/06_results.md 7절, D-040~D-042)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.datetime_kst import format_kst, now_kst
from app.core.db import begin_locking
from app.core.errors import AppError, not_found, validation_error
from app.models import InspectionRequest, InspectionRequestLog, ResultActive, StationHourly, User
from app.services import analytics as an

RECEIVED, IN_REVIEW, DONE, ON_HOLD = "RECEIVED", "IN_REVIEW", "DONE", "ON_HOLD"
STATUSES = (RECEIVED, IN_REVIEW, DONE, ON_HOLD)
OPEN_STATUSES = (RECEIVED, IN_REVIEW, ON_HOLD)
# 7.1 상태 전이 표(Q-8): 접수 → 검토 중 → 완료/보류, 보류 → 검토 중. 완료는 종결.
TRANSITIONS: dict[str, tuple[str, ...]] = {
    RECEIVED: (IN_REVIEW,),
    IN_REVIEW: (DONE, ON_HOLD),
    ON_HOLD: (IN_REVIEW,),
    DONE: (),
}
REASON_REQUIRED = (DONE, ON_HOLD)
REASON_MAX = 500


def _users(db: Session, ids: set[int | None]) -> dict[int, User]:
    ids = {i for i in ids if i is not None}
    if not ids:
        return {}
    return {u.id: u for u in db.execute(select(User).where(User.id.in_(ids))).scalars()}


def summary(req: InspectionRequest) -> dict[str, Any]:
    return {
        "id": str(req.id),
        "station_id": req.station_id,
        "station_name": req.station_name,
        "region_name": req.region_name,
        "period_start": format_kst(req.period_start),
        "period_end": format_kst(req.period_end),
        "reason": req.reason,
        "status": req.status,
        "requested_at": format_kst(req.requested_at),
        "handled_at": format_kst(req.handled_at),
        "handle_reason": req.handle_reason,
        "relocation_qty": req.relocation_qty,
        "version": req.version,
    }


def admin_summary(req: InspectionRequest, users: dict[int, User]) -> dict[str, Any]:
    requester = users.get(req.requested_by)
    handler = users.get(req.handled_by) if req.handled_by else None
    return {
        **summary(req),
        "requester_login_id": requester.login_id if requester else None,
        "requester_display_name": requester.display_name if requester else None,
        "handled_by_login_id": handler.login_id if handler else None,
    }


def _logs(db: Session, req_id: int, admin: bool) -> list[dict[str, Any]]:
    logs = list(
        db.execute(
            select(InspectionRequestLog)
            .where(InspectionRequestLog.request_id == req_id)
            .order_by(InspectionRequestLog.created_at.asc(), InspectionRequestLog.id.asc())
        ).scalars()
    )
    users = _users(db, {lg.actor_user_id for lg in logs})
    out = []
    for lg in logs:
        actor = users.get(lg.actor_user_id)
        item = {
            "action": lg.action,
            "from_status": lg.from_status,
            "to_status": lg.to_status,
            "reason": lg.reason,
            "relocation_qty": lg.relocation_qty,
            "actor_display_name": actor.display_name if actor else None,
            "created_at": format_kst(lg.created_at),
        }
        if admin:
            item["actor_login_id"] = actor.login_id if actor else None
        out.append(item)
    return out


def detail(db: Session, req: InspectionRequest) -> dict[str, Any]:
    return {**summary(req), "net_outflow_count": req.net_outflow_count, "logs": _logs(db, req.id, admin=False)}


def admin_detail(db: Session, req: InspectionRequest) -> dict[str, Any]:
    users = _users(db, {req.requested_by, req.handled_by})
    active = db.execute(
        select(ResultActive).where(
            ResultActive.result_kind == "station_hourly",
            ResultActive.output_pin == "station_hourly",
            ResultActive.period_start == req.period_start,
            ResultActive.period_end == req.period_end,
        )
    ).scalars().first()
    metrics = None
    if active is not None:
        conds = [StationHourly.active_id == active.id, StationHourly.station_id == req.station_id]
        if an.has_rows(db, conds):
            metrics = an.totals(db, conds)
    return {
        **admin_summary(req, users),
        "net_outflow_count": req.net_outflow_count,
        "current_metrics": metrics,
        "allowed_next": list(TRANSITIONS[req.status]),
        "logs": _logs(db, req.id, admin=True),
    }


def my_requests_for_station(db: Session, user_id: int, station_id: str, period_start: datetime) -> list[dict]:
    rows = db.execute(
        select(InspectionRequest)
        .where(
            InspectionRequest.requested_by == user_id,
            InspectionRequest.station_id == station_id,
            InspectionRequest.period_start == period_start,
        )
        .order_by(InspectionRequest.requested_at.desc(), InspectionRequest.id.desc())
        .limit(20)
    ).scalars()
    return [
        {"id": str(r.id), "status": r.status, "reason": r.reason, "requested_at": format_kst(r.requested_at),
         "handled_at": format_kst(r.handled_at), "handle_reason": r.handle_reason,
         "relocation_qty": r.relocation_qty, "version": r.version}
        for r in rows
    ]


def _duplicate() -> AppError:
    return AppError(409, "DUPLICATE_REQUEST", "이미 처리 중인 요청이 있습니다.")


def create_request(db: Session, user: User, station_id: str, period_start: str, reason: str) -> InspectionRequest:
    start = an.parse_period(period_start)
    if not reason.strip():
        raise validation_error("reason", "REQUIRED", "요청 사유를 입력하세요.")
    if len(reason) > REASON_MAX:
        raise validation_error("reason", "TOO_LONG", "요청 사유는 500자 이하여야 합니다.")
    all_actives = an.actives(db)
    active = next((a for a in all_actives if a.period_start == start), None)
    if active is None:
        raise an.period_not_found()
    conds = [StationHourly.active_id == active.id, StationHourly.station_id == station_id]
    first = db.execute(select(StationHourly).where(*conds).limit(1)).scalars().first()
    if first is None:
        raise not_found("선택한 기간에 해당 대여소 결과가 없습니다.")
    open_exists = db.execute(
        select(func.count()).select_from(InspectionRequest).where(
            InspectionRequest.requested_by == user.id,
            InspectionRequest.station_id == station_id,
            InspectionRequest.period_start == active.period_start,
            InspectionRequest.open_key == 1,
        )
    ).scalar_one()
    if open_exists:
        raise _duplicate()
    now = now_kst()
    req = InspectionRequest(
        station_id=station_id,
        station_name=first.station_name,
        region_id=first.region_id,
        region_name=first.region_name,
        period_start=active.period_start,
        period_end=active.period_end,
        net_outflow_count=an.totals(db, conds)["net_outflow_count"],
        reason=reason,
        status=RECEIVED,
        open_key=1,
        version=1,
        requested_by=user.id,
        requested_at=now,
    )
    db.add(req)
    try:
        db.flush()
        db.add(InspectionRequestLog(
            request_id=req.id, action="CREATE", from_status=None, to_status=RECEIVED, reason=reason,
            relocation_qty=None, version_after=1, actor_user_id=user.id, created_at=now,
        ))
        db.commit()
    except IntegrityError:
        # 동시 등록: 고유 제약(uq_inspection_requests_open) 위반 → 409
        db.rollback()
        raise _duplicate() from None
    return req


def _current(db: Session, req: InspectionRequest) -> dict[str, Any]:
    handler = db.get(User, req.handled_by) if req.handled_by else None
    return {
        "status": req.status,
        "version": req.version,
        "handled_by_login_id": handler.login_id if handler else None,
        "handled_at": format_kst(req.handled_at),
    }


def change_status(db: Session, actor: User, req_id: int, status: str, version: int, reason: str | None,
                  relocation_qty: int | None) -> InspectionRequest:
    if status in REASON_REQUIRED and (reason is None or not reason.strip()):
        raise validation_error("reason", "REQUIRED", "완료·보류로 변경할 때는 처리 사유를 입력하세요.")
    begin_locking(db)
    req = db.execute(
        select(InspectionRequest).where(InspectionRequest.id == req_id).with_for_update()
    ).scalars().first()
    if req is None:
        db.rollback()
        raise not_found("점검 요청을 찾을 수 없습니다.")
    if req.version != version:
        current = _current(db, req)
        db.rollback()
        raise AppError(409, "VERSION_CONFLICT", "다른 관리자가 먼저 처리했습니다. 최신 상태를 확인하세요.",
                       extra={"current": current})
    if status not in TRANSITIONS[req.status]:
        current = _current(db, req)
        db.rollback()
        raise AppError(409, "INVALID_TRANSITION", "현재 상태에서 선택한 상태로 변경할 수 없습니다.",
                       extra={"current": current})
    now = now_kst()
    from_status = req.status
    req.status = status
    req.version = req.version + 1
    req.handled_by = actor.id
    req.handled_at = now
    req.handle_reason = reason
    if relocation_qty is not None:
        req.relocation_qty = relocation_qty
    req.open_key = None if status == DONE else 1
    db.add(InspectionRequestLog(
        request_id=req.id, action="STATUS", from_status=from_status, to_status=status, reason=reason,
        relocation_qty=relocation_qty, version_after=req.version, actor_user_id=actor.id, created_at=now,
    ))
    db.commit()
    return req
