"""회원 관리: member_change_logs (docs/03_members.md 2절)

Revision ID: 0003_members
Revises: 0002_permissions
Create Date: 2026-12-04
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_members"
down_revision = "0002_permissions"
branch_labels = None
depends_on = None

TABLE_OPTS = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"}


def upgrade() -> None:
    op.create_table(
        "member_change_logs",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column(
            "target_user_id",
            sa.BigInteger,
            sa.ForeignKey("users.id", name="fk_member_change_logs_target"),
            nullable=False,
        ),
        sa.Column(
            "actor_user_id",
            sa.BigInteger,
            sa.ForeignKey("users.id", name="fk_member_change_logs_actor"),
            nullable=False,
        ),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("before_value", sa.String(500), nullable=True),
        sa.Column("after_value", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
        **TABLE_OPTS,
    )
    op.create_index("ix_member_change_logs_target_user_id", "member_change_logs", ["target_user_id"])


def downgrade() -> None:
    op.drop_table("member_change_logs")
