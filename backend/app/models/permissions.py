"""메뉴·권한·위임·권한 변경 기록 (docs/02_permissions.md 3절)."""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Menu(Base):
    __tablename__ = "menus"

    code: Mapped[str] = mapped_column(String(30), primary_key=True)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    path: Mapped[str] = mapped_column(String(100), nullable=False)
    area: Mapped[str] = mapped_column(String(10), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False)
    updated_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class MenuFunction(Base):
    __tablename__ = "menu_functions"

    menu_code: Mapped[str] = mapped_column(String(30), ForeignKey("menus.code"), primary_key=True)
    function_code: Mapped[str] = mapped_column(String(20), primary_key=True)


class RoleMenuAccess(Base):
    __tablename__ = "role_menu_access"

    role_code: Mapped[str] = mapped_column(String(20), ForeignKey("roles.code"), primary_key=True)
    menu_code: Mapped[str] = mapped_column(String(30), ForeignKey("menus.code"), primary_key=True)
    granted_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    granted_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class RoleFunctionGrant(Base):
    __tablename__ = "role_function_grants"
    __table_args__ = (
        ForeignKeyConstraint(
            ["menu_code", "function_code"],
            ["menu_functions.menu_code", "menu_functions.function_code"],
            name="fk_role_function_grants_menu_function",
        ),
    )

    role_code: Mapped[str] = mapped_column(String(20), ForeignKey("roles.code"), primary_key=True)
    menu_code: Mapped[str] = mapped_column(String(30), primary_key=True)
    function_code: Mapped[str] = mapped_column(String(20), primary_key=True)
    granted_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    granted_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class Delegation(Base):
    __tablename__ = "delegations"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    grantee_user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False, index=True)
    target_role_code: Mapped[str] = mapped_column(String(20), ForeignKey("roles.code"), nullable=False)
    menu_code: Mapped[str] = mapped_column(String(30), ForeignKey("menus.code"), nullable=False)
    function_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False)
    granted_by: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False)
    granted_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    revoked_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class PermissionChangeLog(Base):
    __tablename__ = "permission_change_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    actor_user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False)
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    target_role_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    target_user_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    menu_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    function_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    before_value: Mapped[str | None] = mapped_column(String(200), nullable=True)
    after_value: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
