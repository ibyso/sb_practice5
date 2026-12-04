"""전처리 결과 업로드·활성 결과·집계 행·점검 요청 (docs/06_results.md 1절)."""

from datetime import datetime

from sqlalchemy import (
    CHAR,
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ResultUpload(Base):
    """업로드 이력(미리보기·반영·정리 전 과정)."""

    __tablename__ = "result_uploads"
    __table_args__ = (
        Index("ix_result_uploads_status_uploaded_at", "status", "uploaded_at"),
        Index("ix_result_uploads_period", "result_kind", "output_pin", "period_start", "period_end"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    result_kind: Mapped[str] = mapped_column(String(30), nullable=False)
    output_pin: Mapped[str] = mapped_column(String(50), nullable=False)
    original_file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    file_sha256: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    content_hash: Mapped[str | None] = mapped_column(CHAR(64), nullable=True)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    period_start: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    period_end: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    exported_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    error_count: Mapped[int] = mapped_column(Integer, nullable=False)
    warnings: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    reused_rows: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    status_message: Mapped[str | None] = mapped_column(String(200), nullable=True)
    uploaded_by: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    applied_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=True)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    file_deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ResultUploadError(Base):
    """검증 오류(오류 행 CSV 원본)."""

    __tablename__ = "result_upload_errors"
    __table_args__ = (UniqueConstraint("upload_id", "seq", name="uq_result_upload_errors_upload_seq"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    upload_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("result_uploads.id"), nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    row_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    column_name: Mapped[str | None] = mapped_column(String(50), nullable=True)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    message: Mapped[str] = mapped_column(String(300), nullable=False)


class ResultActive(Base):
    """기간별 활성 결과. 같은 (종류, Pin, 기간)에는 0개 또는 1개."""

    __tablename__ = "result_active"
    __table_args__ = (
        UniqueConstraint("result_kind", "output_pin", "period_start", "period_end", name="uq_result_active_scope"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    result_kind: Mapped[str] = mapped_column(String(30), nullable=False)
    output_pin: Mapped[str] = mapped_column(String(50), nullable=False)
    period_start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    upload_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("result_uploads.id"), nullable=False)
    content_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    rows_upload_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("result_uploads.id"), nullable=False)
    applied_by: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False)
    applied_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)


class StationHourly(Base):
    """활성 결과의 집계 행."""

    __tablename__ = "station_hourly"
    __table_args__ = (
        UniqueConstraint("period_start", "period_end", "station_id", "hour_start", name="uq_station_hourly_key"),
        Index("ix_station_hourly_period_hour", "period_start", "hour_start"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    active_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("result_active.id"), nullable=False, index=True)
    source_upload_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("result_uploads.id"), nullable=False)
    source_row_no: Mapped[int] = mapped_column(Integer, nullable=False)
    period_start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    hour_start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    station_id: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    station_name: Mapped[str] = mapped_column(String(100), nullable=False)
    region_id: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    region_name: Mapped[str] = mapped_column(String(50), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    checkout_count: Mapped[int] = mapped_column(Integer, nullable=False)
    return_count: Mapped[int] = mapped_column(Integer, nullable=False)
    net_outflow_count: Mapped[int] = mapped_column(Integer, nullable=False)


class InspectionRequest(Base):
    """점검 요청(D-040). API 는 8.6 에서 구현."""

    __tablename__ = "inspection_requests"
    __table_args__ = (
        UniqueConstraint("requested_by", "station_id", "period_start", "open_key", name="uq_inspection_requests_open"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    station_id: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    station_name: Mapped[str] = mapped_column(String(100), nullable=False)
    region_id: Mapped[str] = mapped_column(String(50), nullable=False)
    region_name: Mapped[str] = mapped_column(String(50), nullable=False)
    period_start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    net_outflow_count: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    open_key: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    requested_by: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False, index=True)
    requested_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    handled_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=True)
    handled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    handle_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    relocation_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)


class InspectionRequestLog(Base):
    """점검 요청 처리 이력(수정·삭제 없음)."""

    __tablename__ = "inspection_request_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    request_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("inspection_requests.id"), nullable=False, index=True
    )
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    to_status: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    relocation_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    version_after: Mapped[int] = mapped_column(Integer, nullable=False)
    actor_user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
