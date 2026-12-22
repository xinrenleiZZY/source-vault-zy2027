"""领域异常树。

约定：
- `clients` 层把飞书错误码与网络异常翻译成本文件的异常后再上抛；
- `services` 只捕本文件的异常，不感知 `requests` / HTTP 状态码。
"""

from __future__ import annotations


class DailyIssueError(Exception):
    """本项目所有领域异常的基类。"""


class ConfigError(DailyIssueError):
    """配置缺失或非法。"""


class FeishuError(DailyIssueError):
    """飞书接口调用失败。"""


class FeishuAuthError(FeishuError):
    """应用凭证无效，拿不到 tenant_access_token。"""


class FeishuPermissionError(FeishuError):
    """权限不足：未开通权限范围、未加为表格协作者、或机器人不在群内。"""


class SheetReadError(FeishuError):
    """读表失败。"""


class SheetWriteError(FeishuError):
    """写表失败。"""


class MessageSendError(FeishuError):
    """群消息发送失败。"""


class RosterError(DailyIssueError):
    """群成员获取或姓名匹配失败。"""


class DataError(DailyIssueError):
    """源表数据问题（需人工修正后才可继续）。"""


class DirtyModuleError(DataError):
    """存在不在汇总表表头模块列里的「问题模块」值。

    Attributes:
        items: `[(行号, 人员, 模块值)]`，便于直接到源表定位。
    """

    def __init__(self, items: list[tuple[int, str, str]]) -> None:
        self.items = items
        detail = "；".join(f"第 {row} 行 {person} → {value!r}" for row, person, value in items)
        super().__init__(f"问题模块值不在汇总表表头内，需人工修正后重跑：{detail}")


class UnknownRoleError(DataError):
    """存在枚举外的人员类型。

    Attributes:
        items: `[(行号, 人员, 人员类型)]`。
    """

    def __init__(self, items: list[tuple[int, str, str]]) -> None:
        self.items = items
        detail = "；".join(f"第 {row} 行 {person} → {value!r}" for row, person, value in items)
        super().__init__(f"人员类型不在枚举内，需人工修正后重跑：{detail}")


class SummaryStructureError(DataError):
    """汇总表结构异常（表头缺列 / 缺必要列）。"""


class SummaryLocateError(DataError):
    """汇总表定位失败（写入位置无法确定）。"""
