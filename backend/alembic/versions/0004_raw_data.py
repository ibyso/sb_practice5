"""원본 데이터: raw_import_files·raw_stations·raw_bike_checkouts·raw_bike_returns (docs/04_raw_data.md 1절)

이벤트 테이블의 station_id 는 raw_stations.station_id 와 업무 키 관계이며 FK 를 두지 않는다.

Revision ID: 0004_raw_data
Revises: 0003_members
Create Date: 2026-12-04
"""

import sqlalchemy as sa
from alembic import op

revision = "0004_raw_data"
down_revision = "0003_members"
branch_labels = None
depends_on = None

TABLE_OPTS = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"}


def _event_table(name: str) -> None:
    op.create_table(
        name,
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column(
            "import_file_id",
            sa.BigInteger,
            sa.ForeignKey("raw_import_files.id", name=f"fk_{name}_import_file"),
            nullable=False,
        ),
        sa.Column("source_row_no", sa.Integer, nullable=False),
        sa.Column("loaded_at", sa.DateTime, nullable=False),
        sa.Column("event_id", sa.String(40), nullable=False),
        sa.Column("station_id", sa.String(20), nullable=False),
        sa.Column("event_at", sa.DateTime, nullable=False),
        sa.Column("event_type", sa.String(10), nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
        **TABLE_OPTS,
    )
    for col in ("event_id", "station_id", "event_at", "updated_at"):
        op.create_index(f"ix_{name}_{col}", name, [col])


def upgrade() -> None:
    op.create_table(
        "raw_import_files",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("file_kind", sa.String(20), nullable=False),
        sa.Column("file_name", sa.String(200), nullable=False),
        sa.Column("sha256", sa.CHAR(64), nullable=False),
        sa.Column("row_count", sa.Integer, nullable=False),
        sa.Column("loaded_at", sa.DateTime, nullable=False),
        **TABLE_OPTS,
    )
    op.create_index("ix_raw_import_files_file_kind", "raw_import_files", ["file_kind"])

    op.create_table(
        "raw_stations",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column(
            "import_file_id",
            sa.BigInteger,
            sa.ForeignKey("raw_import_files.id", name="fk_raw_stations_import_file"),
            nullable=False,
        ),
        sa.Column("source_row_no", sa.Integer, nullable=False),
        sa.Column("loaded_at", sa.DateTime, nullable=False),
        sa.Column("station_id", sa.String(20), nullable=False),
        sa.Column("station_name", sa.String(100), nullable=False),
        sa.Column("region_id", sa.String(50), nullable=False),
        sa.Column("region_name", sa.String(50), nullable=False),
        sa.Column("capacity", sa.Integer, nullable=False),
        sa.Column("latitude", sa.Numeric(10, 8), nullable=True),
        sa.Column("longitude", sa.Numeric(11, 8), nullable=True),
        sa.UniqueConstraint("import_file_id", "station_id", name="uq_raw_stations_file_station"),
        **TABLE_OPTS,
    )
    for col in ("loaded_at", "station_id", "region_id"):
        op.create_index(f"ix_raw_stations_{col}", "raw_stations", [col])

    _event_table("raw_bike_checkouts")
    _event_table("raw_bike_returns")


def downgrade() -> None:
    op.drop_table("raw_bike_returns")
    op.drop_table("raw_bike_checkouts")
    op.drop_table("raw_stations")
    op.drop_table("raw_import_files")
