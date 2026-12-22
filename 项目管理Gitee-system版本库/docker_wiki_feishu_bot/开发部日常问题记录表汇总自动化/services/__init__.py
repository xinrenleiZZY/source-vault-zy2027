"""应用服务层（用例）：编排领域模型，clients 由外部注入。"""

from .aggregate import (
    build_details,
    count_by_role,
    last_record_by_person,
    records_of_day,
    unknown_role_items,
    validate_for_summary,
)
from .check_service import CheckService, render_issue
from .missing_service import MissingService, render_text
from .normalize_service import Normalizer
from .notify import Notifier
from .period import (
    last_week_range,
    month_anchor,
    owner_month,
    period_of,
    week_no_from_text,
    week_range,
)
from .records import RecordService
from .remind_service import RemindService
from .roster_service import RosterCache, RosterService
from .summary_service import SummaryService, build_column_plan

__all__ = [
    # 纯函数
    "build_details",
    "count_by_role",
    "last_record_by_person",
    "last_week_range",
    "month_anchor",
    "owner_month",
    "period_of",
    "week_no_from_text",
    "records_of_day",
    "unknown_role_items",
    "validate_for_summary",
    "week_range",
    "build_column_plan",
    "render_issue",
    "render_text",
    # 服务
    "CheckService",
    "MissingService",
    "Normalizer",
    "Notifier",
    "RecordService",
    "RemindService",
    "RosterCache",
    "RosterService",
    "SummaryService",
]
