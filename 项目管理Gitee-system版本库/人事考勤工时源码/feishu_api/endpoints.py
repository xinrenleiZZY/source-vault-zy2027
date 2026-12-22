"""飞书服务端 API 分组入口（自动生成，勿手工修改）。

用法::

    from feishu_api.endpoints import get_group
    ep = get_group("contact")          # dry-run，返回 ApiRequest
    ep.post_contact_v3_users(body={...})
"""

from __future__ import annotations

from typing import Any

from .ai_endpoints import AiEndpoints
from .okr_endpoints import OkrEndpoints
from .payroll_endpoints import PayrollEndpoints
from .personal_settings_endpoints import PersonalSettingsEndpoints
from .event_endpoints import EventEndpoints
from .docs_endpoints import DocsEndpoints
from .task_endpoints import TaskEndpoints
from .tenant_info_endpoints import TenantInfoEndpoints
from .group_label_endpoints import GroupLabelEndpoints
from .moments_endpoints import MomentsEndpoints
from .trust_party_endpoints import TrustPartyEndpoints
from .minutes_endpoints import MinutesEndpoints
from .security_endpoints import SecurityEndpoints
from .identity_endpoints import IdentityEndpoints
from .approval_endpoints import ApprovalEndpoints
from .approval_read_endpoints import ApprovalReadEndpoints  # 手工：只读便捷层（仅查询/读取）
from .workplace_endpoints import WorkplaceEndpoints
from .blocks_endpoints import BlocksEndpoints
from .app_info_endpoints import AppInfoEndpoints
from .hire_endpoints import HireEndpoints
from .search_endpoints import SearchEndpoints
from .calendar_endpoints import CalendarEndpoints
from .access_control_endpoints import AccessControlEndpoints
from .helpdesk_endpoints import HelpdeskEndpoints
from .bot_endpoints import BotEndpoints
from .report_endpoints import ReportEndpoints
from .im_endpoints import ImEndpoints
from .feed_endpoints import FeedEndpoints
from .admin_endpoints import AdminEndpoints
from .organization_endpoints import OrganizationEndpoints
from .performance_endpoints import PerformanceEndpoints
from .chat_endpoints import ChatEndpoints
from .attendance_full_endpoints import AttendanceFullEndpoints
from .vc_endpoints import VcEndpoints
from .verification_endpoints import VerificationEndpoints
from .auth_endpoints import AuthEndpoints
from .contact_endpoints import ContactEndpoints
from .mail_endpoints import MailEndpoints
from .aily_endpoints import AilyEndpoints
from .apaas_endpoints import ApaasEndpoints
from .mdm_endpoints import MdmEndpoints
from .cardkit_endpoints import CardkitEndpoints
from .lingo_endpoints import LingoEndpoints


GROUPS: dict[str, type] = {
    "ai": AiEndpoints,
    "okr": OkrEndpoints,
    "payroll": PayrollEndpoints,
    "personal_settings": PersonalSettingsEndpoints,
    "event": EventEndpoints,
    "docs": DocsEndpoints,
    "task": TaskEndpoints,
    "tenant_info": TenantInfoEndpoints,
    "group_label": GroupLabelEndpoints,
    "moments": MomentsEndpoints,
    "trust_party": TrustPartyEndpoints,
    "minutes": MinutesEndpoints,
    "security": SecurityEndpoints,
    "identity": IdentityEndpoints,
    "approval": ApprovalEndpoints,
    "approval_read": ApprovalReadEndpoints,  # 手工：只读便捷层（仅查询/读取，不碰增删改）
    "workplace": WorkplaceEndpoints,
    "blocks": BlocksEndpoints,
    "app_info": AppInfoEndpoints,
    "hire": HireEndpoints,
    "search": SearchEndpoints,
    "calendar": CalendarEndpoints,
    "access_control": AccessControlEndpoints,
    "helpdesk": HelpdeskEndpoints,
    "bot": BotEndpoints,
    "report": ReportEndpoints,
    "im": ImEndpoints,
    "feed": FeedEndpoints,
    "admin": AdminEndpoints,
    "organization": OrganizationEndpoints,
    "performance": PerformanceEndpoints,
    "chat": ChatEndpoints,
    "attendance_full": AttendanceFullEndpoints,
    "vc": VcEndpoints,
    "verification": VerificationEndpoints,
    "auth": AuthEndpoints,
    "contact": ContactEndpoints,
    "mail": MailEndpoints,
    "aily": AilyEndpoints,
    "apaas": ApaasEndpoints,
    "mdm": MdmEndpoints,
    "cardkit": CardkitEndpoints,
    "lingo": LingoEndpoints,
}


def get_group(slug: str, client: Any = None):
    """按分类获取端点组；``client=None`` 为 dry-run。"""
    try:
        group_cls = GROUPS[slug]
    except KeyError as exc:
        raise ValueError(
            f"unknown group {slug!r}, available: {sorted(GROUPS)}"
        ) from exc
    return group_cls(client)


def list_groups() -> dict[str, int]:
    """返回各分类的接口数量。"""
    return {slug: len(cls.api_index) for slug, cls in GROUPS.items()}
