"""원본 좌표 열 확장: raw_stations.latitude DECIMAL(17,15), longitude DECIMAL(18,15) (D-060, docs/04_raw_data.md 1절)

실제 master.csv 의 일부 좌표는 소수 최대 15자리(부동소수 잔여값, 예 37.520088200000004)라
DECIMAL(10,8)/(11,8) 에 담을 수 없다. 원본 값을 바꾸지 않고 그대로 저장하도록 열을 넓힌다.

downgrade 는 DECIMAL(10,8)/(11,8) 로 되돌린다. 이때 소수 8자리를 넘는 값은 DB 가 반올림하거나
(엄격 모드에 따라) 오류를 낼 수 있어 원본 값이 손실될 수 있다. 되돌리기 전에 원본 테이블을 비우거나
다시 적재하는 것을 권장한다.

Revision ID: 0005_raw_coord_scale
Revises: 0004_raw_data
Create Date: 2026-12-04
"""

import sqlalchemy as sa
from alembic import op

revision = "0005_raw_coord_scale"
down_revision = "0004_raw_data"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "raw_stations",
        "latitude",
        existing_type=sa.Numeric(10, 8),
        type_=sa.Numeric(17, 15),
        existing_nullable=True,
        nullable=True,
    )
    op.alter_column(
        "raw_stations",
        "longitude",
        existing_type=sa.Numeric(11, 8),
        type_=sa.Numeric(18, 15),
        existing_nullable=True,
        nullable=True,
    )


def downgrade() -> None:
    # 소수 8자리를 넘는 값은 손실될 수 있음(모듈 docstring 참고)
    op.alter_column(
        "raw_stations",
        "longitude",
        existing_type=sa.Numeric(18, 15),
        type_=sa.Numeric(11, 8),
        existing_nullable=True,
        nullable=True,
    )
    op.alter_column(
        "raw_stations",
        "latitude",
        existing_type=sa.Numeric(17, 15),
        type_=sa.Numeric(10, 8),
        existing_nullable=True,
        nullable=True,
    )
