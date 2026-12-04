"""전처리 결과·점검 요청: result_uploads·result_upload_errors·result_active·station_hourly·
inspection_requests·inspection_request_logs (docs/06_results.md 1절)

Revision ID: 0006_results
Revises: 0005_raw_coord_scale
Create Date: 2026-12-04
"""

import sqlalchemy as sa
from alembic import op

revision = "0006_results"
down_revision = "0005_raw_coord_scale"
branch_labels = None
depends_on = None

TABLE_OPTS = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"}


def _fk(target: str, name: str) -> sa.ForeignKey:
    return sa.ForeignKey(target, name=name)


def upgrade() -> None:
    op.create_table(
        "result_uploads",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("result_kind", sa.String(30), nullable=False),
        sa.Column("output_pin", sa.String(50), nullable=False),
        sa.Column("original_file_name", sa.String(255), nullable=False),
        sa.Column("stored_path", sa.String(500), nullable=True),
        sa.Column("file_size", sa.Integer, nullable=False),
        sa.Column("file_sha256", sa.CHAR(64), nullable=False),
        sa.Column("content_hash", sa.CHAR(64), nullable=True),
        sa.Column("row_count", sa.Integer, nullable=False),
        sa.Column("period_start", sa.DateTime, nullable=True),
        sa.Column("period_end", sa.DateTime, nullable=True),
        sa.Column("exported_at", sa.DateTime, nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("error_count", sa.Integer, nullable=False),
        sa.Column("warnings", sa.String(1000), nullable=True),
        sa.Column("reused_rows", sa.Boolean, nullable=True),
        sa.Column("status_message", sa.String(200), nullable=True),
        sa.Column("uploaded_by", sa.BigInteger, _fk("users.id", "fk_result_uploads_uploaded_by"), nullable=False),
        sa.Column("uploaded_at", sa.DateTime, nullable=False),
        sa.Column("applied_by", sa.BigInteger, _fk("users.id", "fk_result_uploads_applied_by"), nullable=True),
        sa.Column("applied_at", sa.DateTime, nullable=True),
        sa.Column("file_deleted_at", sa.DateTime, nullable=True),
        **TABLE_OPTS,
    )
    op.create_index("ix_result_uploads_status_uploaded_at", "result_uploads", ["status", "uploaded_at"])
    op.create_index(
        "ix_result_uploads_period", "result_uploads", ["result_kind", "output_pin", "period_start", "period_end"]
    )

    op.create_table(
        "result_upload_errors",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column(
            "upload_id", sa.BigInteger, _fk("result_uploads.id", "fk_result_upload_errors_upload"), nullable=False
        ),
        sa.Column("seq", sa.Integer, nullable=False),
        sa.Column("row_no", sa.Integer, nullable=True),
        sa.Column("column_name", sa.String(50), nullable=True),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("message", sa.String(300), nullable=False),
        sa.UniqueConstraint("upload_id", "seq", name="uq_result_upload_errors_upload_seq"),
        **TABLE_OPTS,
    )

    op.create_table(
        "result_active",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("result_kind", sa.String(30), nullable=False),
        sa.Column("output_pin", sa.String(50), nullable=False),
        sa.Column("period_start", sa.DateTime, nullable=False),
        sa.Column("period_end", sa.DateTime, nullable=False),
        sa.Column("upload_id", sa.BigInteger, _fk("result_uploads.id", "fk_result_active_upload"), nullable=False),
        sa.Column("content_hash", sa.CHAR(64), nullable=False),
        sa.Column("row_count", sa.Integer, nullable=False),
        sa.Column(
            "rows_upload_id", sa.BigInteger, _fk("result_uploads.id", "fk_result_active_rows_upload"), nullable=False
        ),
        sa.Column("applied_by", sa.BigInteger, _fk("users.id", "fk_result_active_applied_by"), nullable=False),
        sa.Column("applied_at", sa.DateTime, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.UniqueConstraint("result_kind", "output_pin", "period_start", "period_end", name="uq_result_active_scope"),
        **TABLE_OPTS,
    )

    op.create_table(
        "station_hourly",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("active_id", sa.BigInteger, _fk("result_active.id", "fk_station_hourly_active"), nullable=False),
        sa.Column(
            "source_upload_id",
            sa.BigInteger,
            _fk("result_uploads.id", "fk_station_hourly_source_upload"),
            nullable=False,
        ),
        sa.Column("source_row_no", sa.Integer, nullable=False),
        sa.Column("period_start", sa.DateTime, nullable=False),
        sa.Column("period_end", sa.DateTime, nullable=False),
        sa.Column("hour_start", sa.DateTime, nullable=False),
        sa.Column("station_id", sa.String(20), nullable=False),
        sa.Column("station_name", sa.String(100), nullable=False),
        sa.Column("region_id", sa.String(50), nullable=False),
        sa.Column("region_name", sa.String(50), nullable=False),
        sa.Column("capacity", sa.Integer, nullable=False),
        sa.Column("checkout_count", sa.Integer, nullable=False),
        sa.Column("return_count", sa.Integer, nullable=False),
        sa.Column("net_outflow_count", sa.Integer, nullable=False),
        sa.UniqueConstraint("period_start", "period_end", "station_id", "hour_start", name="uq_station_hourly_key"),
        **TABLE_OPTS,
    )
    op.create_index("ix_station_hourly_active_id", "station_hourly", ["active_id"])
    op.create_index("ix_station_hourly_period_hour", "station_hourly", ["period_start", "hour_start"])
    op.create_index("ix_station_hourly_station_id", "station_hourly", ["station_id"])
    op.create_index("ix_station_hourly_region_id", "station_hourly", ["region_id"])

    op.create_table(
        "inspection_requests",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("station_id", sa.String(20), nullable=False),
        sa.Column("station_name", sa.String(100), nullable=False),
        sa.Column("region_id", sa.String(50), nullable=False),
        sa.Column("region_name", sa.String(50), nullable=False),
        sa.Column("period_start", sa.DateTime, nullable=False),
        sa.Column("period_end", sa.DateTime, nullable=False),
        sa.Column("net_outflow_count", sa.Integer, nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("open_key", sa.SmallInteger, nullable=True),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column(
            "requested_by", sa.BigInteger, _fk("users.id", "fk_inspection_requests_requested_by"), nullable=False
        ),
        sa.Column("requested_at", sa.DateTime, nullable=False),
        sa.Column("handled_by", sa.BigInteger, _fk("users.id", "fk_inspection_requests_handled_by"), nullable=True),
        sa.Column("handled_at", sa.DateTime, nullable=True),
        sa.Column("handle_reason", sa.String(500), nullable=True),
        sa.Column("relocation_qty", sa.Integer, nullable=True),
        # MariaDB 고유 인덱스는 NULL 중복을 허용하므로 미종결(open_key=1) 요청만 1건으로 제한된다(D-041)
        sa.UniqueConstraint(
            "requested_by", "station_id", "period_start", "open_key", name="uq_inspection_requests_open"
        ),
        **TABLE_OPTS,
    )
    for col in ("status", "station_id", "requested_by", "requested_at"):
        op.create_index(f"ix_inspection_requests_{col}", "inspection_requests", [col])

    op.create_table(
        "inspection_request_logs",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column(
            "request_id",
            sa.BigInteger,
            _fk("inspection_requests.id", "fk_inspection_request_logs_request"),
            nullable=False,
        ),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("from_status", sa.String(20), nullable=True),
        sa.Column("to_status", sa.String(20), nullable=False),
        sa.Column("reason", sa.String(500), nullable=True),
        sa.Column("relocation_qty", sa.Integer, nullable=True),
        sa.Column("version_after", sa.Integer, nullable=False),
        sa.Column(
            "actor_user_id", sa.BigInteger, _fk("users.id", "fk_inspection_request_logs_actor"), nullable=False
        ),
        sa.Column("created_at", sa.DateTime, nullable=False),
        **TABLE_OPTS,
    )
    op.create_index("ix_inspection_request_logs_request_id", "inspection_request_logs", ["request_id"])


def downgrade() -> None:
    op.drop_table("inspection_request_logs")
    op.drop_table("inspection_requests")
    op.drop_table("station_hourly")
    op.drop_table("result_active")
    op.drop_table("result_upload_errors")
    op.drop_table("result_uploads")
