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
    {"key": "REVIEW_OPEN_ID", "label": "审核提醒私聊 open_id（留空=不私聊）", "secret": False, "required": False},
    {"key": "DRY_RUN", "label": "DRY_RUN（true=只试算 / false=真实写回）", "secret": False, "required": False},
)

ALL_KEYS = frozenset(str(item["key"]) for item in FIELDS)
