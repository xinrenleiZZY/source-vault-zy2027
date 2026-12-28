"""
统一导出旧门户模型。IAM 模型由 `app.iam.models` 显式加载；生产结构只由
Alembic 管理，应用启动不再调用 create_all()。
"""
from app.database import Base  # noqa: F401  (确保 metadata 来源一致)

from app.models.role import Role, user_roles, app_roles  # noqa: F401
from app.models.user import User  # noqa: F401
from app.models.app import App  # noqa: F401
from app.models.vm import VirtualMachine, vm_roles  # noqa: F401
from app.models.notification import (  # noqa: F401
    Notification,
    PortalNotificationNameMapping,
)
from app.models.analytics import (  # noqa: F401
    AiConversation,
    Favorite,
    UserPresence,
    VMConnectionSession,
    VisitorEvent,
    XiaohuiUsageEvent,
)
from app.models.feishu import FeishuBinding  # noqa: F401
from app.models.employee_binding import (  # noqa: F401
    EmployeeBinding,
    EmployeeProfileConfirmationHistory,
)
from app.models.resource_share import PortalResourceShare  # noqa: F401
__all__ = [
    "Base",
    "AiConversation",
    "User",
    "Role",
    "App",
    "VirtualMachine",
    "Notification",
    "PortalNotificationNameMapping",
    "Favorite",
    "UserPresence",
    "VisitorEvent",
    "VMConnectionSession",
    "XiaohuiUsageEvent",
    "FeishuBinding",
    "EmployeeBinding",
    "EmployeeProfileConfirmationHistory",
    "PortalResourceShare",
    "user_roles",
    "app_roles",
    "vm_roles",
]
