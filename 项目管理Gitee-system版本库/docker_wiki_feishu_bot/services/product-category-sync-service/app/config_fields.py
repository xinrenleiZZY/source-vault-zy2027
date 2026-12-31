"""配置中心字段清单（页面表单用）：key、中文名、是否密钥、是否必填。"""

from __future__ import annotations

__all__ = ["ALL_KEYS", "FIELDS"]

FIELDS = (
    {"key": "FEISHU_APP_ID", "label": "飞书 App ID", "secret": False, "required": True},
    {"key": "FEISHU_APP_SECRET", "label": "飞书 App Secret", "secret": True, "required": True},
    {"key": "CATEGORY_TABLE_URL", "label": "分类表链接", "secret": False, "required": True},
    {"key": "DIFY_BASE_URL", "label": "Dify 地址", "secret": False, "required": True},
    {"key": "DIFY_API_KEY", "label": "Dify API Key", "secret": True, "required": True},
    {"key": "DEEPSEEK_API_KEY", "label": "DeepSeek API Key", "secret": True, "required": True},
    {"key": "DEEPSEEK_BASE_URL", "label": "DeepSeek 地址（可选）", "secret": False, "required": False},
    {"key": "DEEPSEEK_MODEL", "label": "DeepSeek 模型（可选）", "secret": False, "required": False},
    {"key": "ALERT_CHAT_ID", "label": "提醒群 chat_id", "secret": False, "required": False},
    {"key": "DEFAULT_MENTION_NAME", "label": "分类提醒默认 @ 人", "secret": False, "required": False},
    {"key": "REVIEW_MENTION_NAME", "label": "审核提醒 @ 人", "secret": False, "required": False},
    {"key": "REVIEW_OPEN_ID", "label": "私聊 open_id（审核提醒 + 品名汇总共用；留空=不私聊）", "secret": False, "required": False},
    {"key": "DRY_RUN", "label": "DRY_RUN（true=只试算 / false=真实写回）", "secret": False, "required": False},
    {"key": "ASSIGN_TABLE_URL", "label": "新品分配表链接（多维表格，带 table= 与 view=）", "secret": False, "required": False},
    {"key": "LEAF_TABLE_URL", "label": "产品分类表链接（电子表格，带 sheet=）", "secret": False, "required": False},
    {"key": "ASSIGN_START_INDEX", "label": "从第几条记录开始查品名（默认 695）", "secret": False, "required": False},
    {"key": "ASSIGN_NAME_FIELD", "label": "品名字段名（默认 新品品名）", "secret": False, "required": False},
    {"key": "ASSIGN_DEV_FIELD", "label": "开发字段名（默认 开发）", "secret": False, "required": False},
    {"key": "NAME_CHECK_CHAT_ID", "label": "品名检查提醒群（留空回落 ALERT_CHAT_ID）", "secret": False, "required": False},
    {"key": "NAME_CHECK_DEFAULT_MENTION", "label": "开发列为空时 @ 谁（留空回落 DEFAULT_MENTION_NAME）", "secret": False, "required": False},
)

ALL_KEYS = frozenset(str(item["key"]) for item in FIELDS)
