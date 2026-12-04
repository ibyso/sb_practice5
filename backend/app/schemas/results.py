"""전처리 결과 관리 DTO (docs/06_results.md 3절)."""

from typing import Literal

from pydantic import BaseModel

from app.schemas.common import IdStr, KstDateTime


class UploadErrorOut(BaseModel):
    row: int | None
    column: str | None
    code: str
    message: str


class UploadWarning(BaseModel):
    code: str
    message: str


class ActiveBrief(BaseModel):
    """미리보기의 같은 범위 현재 활성 결과."""

    upload_id: IdStr
    file_name: str
    uploaded_at: KstDateTime
    row_count: int


class PreviewRow(BaseModel):
    row_no: int
    period_start: str | None
    period_end: str | None
    region_id: str | None
    region_name: str | None
    station_id: str | None
    station_name: str | None
    hour_start: str | None
    checkout_count: str | None
    return_count: str | None
    net_outflow_count: str | None
    capacity: str | None


class UploadPreview(BaseModel):
    upload_id: IdStr
    result_kind: str
    output_pin: str
    file_name: str
    file_size: int
    uploaded_at: KstDateTime
    expires_at: KstDateTime
    status: str
    period_start: KstDateTime | None
    period_end: KstDateTime | None
    row_count: int
    preview_rows: list[PreviewRow]
    error_count: int
    errors: list[UploadErrorOut]
    errors_truncated: bool
    warnings: list[UploadWarning]
    active: ActiveBrief | None
    can_apply: bool


class ActiveResult(BaseModel):
    result_kind: str
    output_pin: str
    period_start: KstDateTime
    period_end: KstDateTime
    upload_id: IdStr
    file_name: str
    uploaded_at: KstDateTime
    applied_at: KstDateTime
    applied_by_login_id: str | None
    row_count: int


class ApplyResult(BaseModel):
    result: Literal["APPLIED", "ALREADY_APPLIED"]
    message: str
    active: ActiveResult


class ResultInfo(BaseModel):
    period_start: KstDateTime
    period_end: KstDateTime
    file_name: str
    uploaded_at: KstDateTime


class ResultRowOut(BaseModel):
    id: IdStr
    source_row_no: int
    period_start: KstDateTime
    period_end: KstDateTime
    hour_start: KstDateTime
    station_id: str
    station_name: str
    region_id: str
    region_name: str
    capacity: int
    checkout_count: int
    return_count: int
    net_outflow_count: int


class ResultRowPage(BaseModel):
    items: list[ResultRowOut]
    total: int
    page: int
    size: int
    result: ResultInfo | None
