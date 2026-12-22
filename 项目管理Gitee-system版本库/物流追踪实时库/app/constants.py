"""业务常量唯一事实源（CR-9.3 / N-8：同一口径禁止两处定义）。

配置默认值、请求模型上限、口径版本号都从这里取，避免"代码一处、配置一处"的漂移。
"""

from __future__ import annotations

from typing import Final

# 计算口径版本：任何影响产出的规则变化都必须改这里，并记入 CHANGELOG。
LOGIC_VERSION: Final = "arrival=eta+sailing_offset_days;v2"

DEFAULT_ARRIVAL_OFFSET_DAYS: Final = 14
DEFAULT_MAX_ASINS: Final = 200
DEFAULT_MAX_PUSH_RECORDS: Final = 20000
DEFAULT_SOURCE_MAX_LENGTH: Final = 100

# 导入批次状态
STATUS_SUCCESS: Final = "success"
STATUS_PARTIAL: Final = "partial"
STATUS_FAILED: Final = "failed"
STATUS_RUNNING: Final = "running"
STATUS_REJECTED: Final = "rejected"

# 鉴权模式（SR-3）：token=默认拒绝；open=显式降级（临时开放，必须登记例外并限期收回）
AUTH_MODE_TOKEN: Final = "token"
AUTH_MODE_OPEN: Final = "open"

__all__ = [
    "AUTH_MODE_OPEN",
    "AUTH_MODE_TOKEN",
    "DEFAULT_ARRIVAL_OFFSET_DAYS",
    "DEFAULT_MAX_ASINS",
    "DEFAULT_MAX_PUSH_RECORDS",
    "DEFAULT_SOURCE_MAX_LENGTH",
    "LOGIC_VERSION",
    "STATUS_FAILED",
    "STATUS_PARTIAL",
    "STATUS_REJECTED",
    "STATUS_RUNNING",
    "STATUS_SUCCESS",
]
