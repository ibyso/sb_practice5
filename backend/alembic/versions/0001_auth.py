"""인증: roles(초기 4행)·users·auth_sessions·auth_tokens (docs/01_auth.md 1절)

Revision ID: 0001_auth
Revises:
Create Date: 2026-12-04
"""

import sqlalchemy as sa
from alembic import op

revision = "0001_auth"
down_revision = None
branch_labels = None
depends_on = None

TABLE_OPTS = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"}


def upgrade() -> None:
    roles = op.create_table(
        "roles",
        sa.Column("code", sa.String(20), primary_key=True),
        sa.Column("name", sa.String(30), nullable=False),
        sa.Column("rank_no", sa.SmallInteger, nullable=False),
        sa.UniqueConstraint("rank_no", name="uq_roles_rank_no"),
        **TABLE_OPTS,
    )
    op.bulk_insert(
        roles,
        [
            {"code": "SUPER_ADMIN", "name": "최고관리자", "rank_no": 1},
            {"code": "MID_ADMIN", "name": "중간관리자", "rank_no": 2},
            {"code": "ADMIN", "name": "일반 관리자", "rank_no": 3},
            {"code": "USER", "name": "사용자", "rank_no": 4},
        ],
    )

    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("login_id", sa.String(20), nullable=False),
        sa.Column("display_name", sa.String(50), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("phone", sa.String(11), nullable=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role_code", sa.String(20), sa.ForeignKey("roles.code", name="fk_users_role"), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("signup_source", sa.String(10), nullable=False),
        sa.Column("created_by", sa.BigInteger, sa.ForeignKey("users.id", name="fk_users_created_by"), nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
        sa.UniqueConstraint("login_id", name="uq_users_login_id"),
        sa.UniqueConstraint("email", name="uq_users_email"),
        **TABLE_OPTS,
    )

    op.create_table(
        "auth_sessions",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.BigInteger, sa.ForeignKey("users.id", name="fk_auth_sessions_user"), nullable=False),
        sa.Column("csrf_token", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("last_refreshed_at", sa.DateTime, nullable=False),
        sa.Column("revoked_at", sa.DateTime, nullable=True),
        sa.Column("revoke_reason", sa.String(20), nullable=True),
        **TABLE_OPTS,
    )
    op.create_index("ix_auth_sessions_user_id", "auth_sessions", ["user_id"])

    op.create_table(
        "auth_tokens",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column(
            "session_id",
            sa.BigInteger,
            sa.ForeignKey("auth_sessions.id", name="fk_auth_tokens_session"),
            nullable=False,
        ),
        sa.Column("token_type", sa.String(10), nullable=False),
        sa.Column("token_hash", sa.CHAR(64), nullable=False),
        sa.Column("issued_at", sa.DateTime, nullable=False),
        sa.Column("expires_at", sa.DateTime, nullable=False),
        sa.Column("used_at", sa.DateTime, nullable=True),
        sa.Column("revoked_at", sa.DateTime, nullable=True),
        sa.UniqueConstraint("token_hash", name="uq_auth_tokens_token_hash"),
        **TABLE_OPTS,
    )
    op.create_index("ix_auth_tokens_session_id", "auth_tokens", ["session_id"])


def downgrade() -> None:
    op.drop_table("auth_tokens")
    op.drop_table("auth_sessions")
    op.drop_table("users")
    op.drop_table("roles")
