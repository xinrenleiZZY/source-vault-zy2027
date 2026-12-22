"""已登录过的门户账号及本系统内部权限方案。"""

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class PortalAccount(Base):
    __tablename__ = "portal_accounts"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    portal_user_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    portal_uid: Mapped[int | None] = mapped_column(BigInteger, index=True)
    portal_tenant_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    username: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    display_name: Mapped[str | None] = mapped_column(String(100))
    avatar_url: Mapped[str | None] = mapped_column(Text)
    portal_roles_json: Mapped[str] = mapped_column(Text, default="[]")
    system_level: Mapped[str] = mapped_column(String(20), default="guest", index=True)
    custom_permissions_json: Mapped[str | None] = mapped_column(Text)
    permission_allow_json: Mapped[str] = mapped_column(Text, default="[]")
    permission_deny_json: Mapped[str] = mapped_column(Text, default="[]")
    portal_is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    last_login_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, index=True)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.now,
        onupdate=datetime.now,
    )


class PermissionRoleTemplate(Base):
    __tablename__ = "permission_role_templates"

    level: Mapped[str] = mapped_column(String(20), primary_key=True)
    permissions_json: Mapped[str] = mapped_column(Text, default="[]")
    updated_by: Mapped[str | None] = mapped_column(String(100))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.now,
        onupdate=datetime.now,
    )
