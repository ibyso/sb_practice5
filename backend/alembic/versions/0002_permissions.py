"""권한: menus·menu_functions·role_menu_access·role_function_grants·delegations·permission_change_logs
+ 메뉴 8개·사용 가능 기능·초기 권한 데이터 (docs/02_permissions.md 2~4절)

Revision ID: 0002_permissions
Revises: 0001_auth
Create Date: 2026-12-04
"""

from datetime import datetime
from zoneinfo import ZoneInfo

import sqlalchemy as sa
from alembic import op

revision = "0002_permissions"
down_revision = "0001_auth"
branch_labels = None
depends_on = None

TABLE_OPTS = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_unicode_ci"}

# (code, name, path, area, sort_order, 사용 가능 기능)
MENUS = [
    ("DASHBOARD", "대시보드", "/dashboard", "USER", 10, ["view"]),
    ("STATIONS", "대여소 목록", "/stations", "USER", 20, ["view", "create"]),
    ("MY_REQUESTS", "내 점검 요청", "/my/requests", "USER", 30, ["view"]),
    ("ADMIN_MEMBERS", "회원 관리", "/admin/members", "ADMIN", 110, ["view", "create", "update", "status"]),
    ("ADMIN_PERMISSIONS", "권한·메뉴 관리", "/admin/permissions", "ADMIN", 120, ["view", "update"]),
    ("ADMIN_RESULTS", "전처리 결과 관리", "/admin/results", "ADMIN", 130, ["view", "apply", "download"]),
    ("ADMIN_RAW", "별도 데이터 관리", "/admin/raw", "ADMIN", 140, ["view"]),
    ("ADMIN_REQUESTS", "조치 요청 관리", "/admin/requests", "ADMIN", 150, ["view", "update"]),
]

# 초기 권한 (D-035). 메뉴 → 역할 → 기능 목록 (목록에 있으면 메뉴 접근권도 부여)
INITIAL = {
    "DASHBOARD": {"USER": ["view"], "ADMIN": ["view"], "MID_ADMIN": ["view"]},
    "STATIONS": {"USER": ["view", "create"], "ADMIN": ["view", "create"], "MID_ADMIN": ["view", "create"]},
    "MY_REQUESTS": {"USER": ["view"], "ADMIN": ["view"], "MID_ADMIN": ["view"]},
    "ADMIN_MEMBERS": {"ADMIN": ["view", "create"], "MID_ADMIN": ["view", "create", "update", "status"]},
    "ADMIN_PERMISSIONS": {"ADMIN": ["view", "update"], "MID_ADMIN": ["view", "update"]},
    "ADMIN_RESULTS": {"ADMIN": ["view"], "MID_ADMIN": ["view", "apply", "download"]},
    "ADMIN_RAW": {"ADMIN": ["view"], "MID_ADMIN": ["view"]},
    "ADMIN_REQUESTS": {"ADMIN": ["view", "update"], "MID_ADMIN": ["view", "update"]},
}


def upgrade() -> None:
    menus = op.create_table(
        "menus",
        sa.Column("code", sa.String(30), primary_key=True),
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("path", sa.String(100), nullable=False),
        sa.Column("area", sa.String(10), nullable=False),
        sa.Column("sort_order", sa.Integer, nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False),
        sa.Column("updated_by", sa.BigInteger, nullable=True),
        sa.Column("updated_at", sa.DateTime, nullable=False),
        **TABLE_OPTS,
    )
    menu_functions = op.create_table(
        "menu_functions",
        sa.Column(
            "menu_code", sa.String(30), sa.ForeignKey("menus.code", name="fk_menu_functions_menu"), primary_key=True
        ),
        sa.Column("function_code", sa.String(20), primary_key=True),
        **TABLE_OPTS,
    )
    role_menu_access = op.create_table(
        "role_menu_access",
        sa.Column(
            "role_code", sa.String(20), sa.ForeignKey("roles.code", name="fk_role_menu_access_role"), primary_key=True
        ),
        sa.Column(
            "menu_code", sa.String(30), sa.ForeignKey("menus.code", name="fk_role_menu_access_menu"), primary_key=True
        ),
        sa.Column("granted_by", sa.BigInteger, nullable=True),
        sa.Column("granted_at", sa.DateTime, nullable=False),
        **TABLE_OPTS,
    )
    role_function_grants = op.create_table(
        "role_function_grants",
        sa.Column(
            "role_code",
            sa.String(20),
            sa.ForeignKey("roles.code", name="fk_role_function_grants_role"),
            primary_key=True,
        ),
        sa.Column("menu_code", sa.String(30), primary_key=True),
        sa.Column("function_code", sa.String(20), primary_key=True),
        sa.Column("granted_by", sa.BigInteger, nullable=True),
        sa.Column("granted_at", sa.DateTime, nullable=False),
        sa.ForeignKeyConstraint(
            ["menu_code", "function_code"],
            ["menu_functions.menu_code", "menu_functions.function_code"],
            name="fk_role_function_grants_menu_function",
        ),
        **TABLE_OPTS,
    )
    op.create_table(
        "delegations",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column(
            "grantee_user_id",
            sa.BigInteger,
            sa.ForeignKey("users.id", name="fk_delegations_grantee"),
            nullable=False,
        ),
        sa.Column(
            "target_role_code",
            sa.String(20),
            sa.ForeignKey("roles.code", name="fk_delegations_target_role"),
            nullable=False,
        ),
        sa.Column("menu_code", sa.String(30), sa.ForeignKey("menus.code", name="fk_delegations_menu"), nullable=False),
        sa.Column("function_code", sa.String(20), nullable=True),
        sa.Column("is_active", sa.Boolean, nullable=False),
        sa.Column(
            "granted_by", sa.BigInteger, sa.ForeignKey("users.id", name="fk_delegations_granted_by"), nullable=False
        ),
        sa.Column("granted_at", sa.DateTime, nullable=False),
        sa.Column(
            "revoked_by", sa.BigInteger, sa.ForeignKey("users.id", name="fk_delegations_revoked_by"), nullable=True
        ),
        sa.Column("revoked_at", sa.DateTime, nullable=True),
        **TABLE_OPTS,
    )
    op.create_index("ix_delegations_grantee_user_id", "delegations", ["grantee_user_id"])
    op.create_table(
        "permission_change_logs",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column(
            "actor_user_id",
            sa.BigInteger,
            sa.ForeignKey("users.id", name="fk_permission_change_logs_actor"),
            nullable=False,
        ),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("target_role_code", sa.String(20), nullable=True),
        sa.Column("target_user_id", sa.BigInteger, nullable=True),
        sa.Column("menu_code", sa.String(30), nullable=True),
        sa.Column("function_code", sa.String(20), nullable=True),
        sa.Column("before_value", sa.String(200), nullable=True),
        sa.Column("after_value", sa.String(200), nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
        **TABLE_OPTS,
    )
    op.create_index("ix_permission_change_logs_created_at", "permission_change_logs", ["created_at"])

    # ---- 초기 데이터 ----
    now = datetime.now(ZoneInfo("Asia/Seoul")).replace(tzinfo=None, microsecond=0)
    op.bulk_insert(
        menus,
        [
            {"code": c, "name": n, "path": p, "area": a, "sort_order": s, "is_active": True, "updated_by": None,
             "updated_at": now}
            for c, n, p, a, s, _f in MENUS
        ],
    )
    op.bulk_insert(
        menu_functions,
        [{"menu_code": c, "function_code": f} for c, _n, _p, _a, _s, funcs in MENUS for f in funcs],
    )
    access_rows, grant_rows = [], []
    for menu_code, per_role in INITIAL.items():
        for role_code, funcs in per_role.items():
            access_rows.append({"role_code": role_code, "menu_code": menu_code, "granted_by": None, "granted_at": now})
            for f in funcs:
                grant_rows.append(
                    {"role_code": role_code, "menu_code": menu_code, "function_code": f, "granted_by": None,
                     "granted_at": now}
                )
    op.bulk_insert(role_menu_access, access_rows)
    op.bulk_insert(role_function_grants, grant_rows)


def downgrade() -> None:
    op.drop_table("permission_change_logs")
    op.drop_table("delegations")
    op.drop_table("role_function_grants")
    op.drop_table("role_menu_access")
    op.drop_table("menu_functions")
    op.drop_table("menus")
