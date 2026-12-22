"""环境与基础运行配置的唯一来源（pydantic-settings + SecretStr）。

- 所有环境相关值只在本文件读取，业务代码 MUST NOT 直接读 `os.environ`（CR-6.1）；
- 敏感项用 `SecretStr`，取值显式 `.get_secret_value()`（CR-6.2 / SR-1）；
- 校验失败只报告字段名，不回显输入值（CR-6.5 / SR-6）；
- 环境变量 > .env > 代码默认值（CR-6.6）。页面可维护的服务、机器人、
  群和人员配置由 `app.catalog` 持久化到 SQLite。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


def _split_items(raw: str) -> List[str]:
    text = str(raw or "")
    for sep in ("；", "，", ";", "\n"):
        text = text.replace(sep, ",")
    return [p.strip() for p in text.split(",") if p.strip()]


def parse_groups(raw: str) -> List[Dict[str, str]]:
    """解析群配置，支持三种写法：

    1) JSON 数组：[{"name": "运营一组", "chat_id": "oc_xxx"}]
    2) JSON 对象：{"运营一组": "oc_xxx"}
    3) 简洁写法：运营一组:oc_xxx,运营二组:oc_yyy
    """
    text = str(raw or "").strip()
    if not text:
        return []
    if text[0] in "[{":
        try:
            data: Any = json.loads(text)
        except json.JSONDecodeError:
            data = None
        if isinstance(data, dict):
            data = [{"name": k, "chat_id": v} for k, v in data.items()]
        if isinstance(data, list):
            groups: List[Dict[str, str]] = []
            for item in data:
                if not isinstance(item, dict):
                    continue
                chat_id = str(item.get("chat_id") or item.get("id") or "").strip()
                if not chat_id:
                    continue
                name = str(item.get("name") or item.get("group") or "").strip()
                groups.append({"name": name or chat_id, "chat_id": chat_id})
            return groups
    groups = []
    for piece in _split_items(text):
        normalized = piece.replace("：", ":")
        if ":" in normalized:
            name, _, chat_id = normalized.partition(":")
        else:
            name, chat_id = "", normalized
        chat_id = chat_id.strip()
        if chat_id:
            groups.append({"name": name.strip() or chat_id, "chat_id": chat_id})
    return groups


def parse_at_map(raw: str) -> Dict[str, str]:
    """解析"运营 -> open_id"映射，用于消息里 @ 到具体的人"""
    text = str(raw or "").strip()
    if not text:
        return {}
    if text.startswith("{"):
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return {}
        if isinstance(data, dict):
            return {
                str(k).strip(): str(v).strip()
                for k, v in data.items()
                if str(v).strip()
            }
        return {}
    mapping: Dict[str, str] = {}
    for piece in _split_items(text):
        name, _, uid = piece.replace("：", ":").partition(":")
        if name.strip() and uid.strip():
            mapping[name.strip()] = uid.strip()
    return mapping


def parse_at_map_file(path: Path) -> Dict[str, str]:
    """从 JSON 文件读取"负责人 -> open_id"映射（忽略 FEISHU_APP_ID 等非人员项）"""
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    if not isinstance(data, dict):
        return {}
    mapping: Dict[str, str] = {}
    for key, value in data.items():
        name = str(key).strip()
        uid = str(value or "").strip()
        if not name or not uid:
            continue
        if name.upper() == "FEISHU_APP_ID" or uid.startswith("cli_"):
            continue
        mapping[name] = uid
    return mapping


class Settings(BaseSettings):
    """全部运行期配置，可通过环境变量或 .env 覆盖。"""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        populate_by_name=True,
    )

    # ── 路径 ──
    base_dir: Path = BASE_DIR

    # ── 服务 ──
    app_name: str = "群消息推送服务"
    app_host: str = "0.0.0.0"
    app_port: int = 7609

    # ── 存储（容器内路径） ──
    alert_db_path: str = Field(default="", alias="ALERT_DB_PATH")
    alert_log_path: str = Field(default="", alias="ALERT_LOG_PATH")
    # 机器人敏感配置的本地加密主密钥；留空时放在数据库同目录 `.config.key`
    config_key_path: str = Field(default="", alias="CONFIG_KEY_PATH")

    # ── 飞书自建应用（走 im/v1/messages，可指定任意群） ──
    feishu_app_id: str = ""
    feishu_app_secret: SecretStr = SecretStr("")
    # ── 群机器人 Webhook（只能发到它所在的那个群） ──
    feishu_webhook_url: SecretStr = SecretStr("")
    # 发送通道：auto / app / webhook
    channel: str = "auto"
    # 默认群（请求里未指定群时使用）
    feishu_default_chat_id: str = ""
    # 群列表原始串，解析结果见 groups 属性
    feishu_groups: str = ""
    # 运营 @ 映射（JSON 或 运营名:open_id）
    feishu_at_map: str = ""
    # 运营 @ 映射文件路径（默认 app/feishu_name_open_id.json）
    feishu_at_map_file: str = Field(default="", alias="FEISHU_AT_MAP_FILE")

    # ── 消息 ──
    default_title: str = "店铺绩效缺陷预警"
    default_mode: str = "post_md"
    max_rows: int = 1000
    # 严重度阈值（按"缺陷率"百分比）
    warn_pct: float = Field(default=0.5, alias="SEVERITY_WARN_PCT")
    high_pct: float = Field(default=1.0, alias="SEVERITY_HIGH_PCT")

    # ── 可选令牌 ──
    api_token: SecretStr = SecretStr("")
    send_token: SecretStr = SecretStr("")
    # 是否把卡片原文完整写入数据库
    log_payload: bool = False

    # ── 可观测性 ──
    log_max_bytes: int = Field(default=10 * 1024 * 1024, alias="LOG_MAX_BYTES")
    log_backup_count: int = Field(default=7, alias="LOG_BACKUP_COUNT")
    run_id_header: str = Field(default="X-Run-Id", alias="RUN_ID_HEADER")

    # ── 安全 ──
    # CORS 白名单，逗号分隔；留空表示不启用跨域（同源控制台不受影响）
    cors_allow_origins: str = Field(default="", alias="CORS_ALLOW_ORIGINS")

    # ─────────── 校验器 ───────────

    @field_validator("channel")
    @classmethod
    def _norm_channel(cls, value: Any) -> str:
        return str(value or "").strip().lower() or "auto"

    @field_validator("default_mode")
    @classmethod
    def _norm_mode(cls, value: Any) -> str:
        return str(value or "").strip().lower() or "post_md"

    @field_validator(
        "app_name",
        "app_host",
        "feishu_app_id",
        "feishu_default_chat_id",
        "feishu_at_map_file",
        "config_key_path",
        "default_title",
        mode="before",
    )
    @classmethod
    def _strip_text(cls, value: Any) -> str:
        return str(value or "").strip()

    @field_validator("log_payload", mode="before")
    @classmethod
    def _cn_bool(cls, value: Any) -> Any:
        if isinstance(value, str):
            text = value.strip().lower()
            if text in ("是", "y", "yes", "true", "1", "on"):
                return True
            if text in ("否", "n", "no", "false", "0", "off", ""):
                return False
        return value

    # ─────────── 派生属性 ───────────

    @property
    def data_dir(self) -> Path:
        return self.base_dir / "data"

    @property
    def log_dir(self) -> Path:
        return self.base_dir / "logs"

    @property
    def db_path(self) -> str:
        return self.alert_db_path or str(self.data_dir / "alerts.db")

    @property
    def log_path(self) -> str:
        return self.alert_log_path or str(self.log_dir / "app.log")

    @property
    def groups(self) -> List[Dict[str, str]]:
        return parse_groups(self.feishu_groups)

    @property
    def at_map(self) -> Dict[str, str]:
        if self.feishu_at_map_file:
            path = Path(self.feishu_at_map_file).expanduser()
            if not path.is_absolute():
                path = self.base_dir / path
        else:
            path = self.base_dir / "app" / "feishu_name_open_id.json"
        return {**parse_at_map_file(path), **parse_at_map(self.feishu_at_map)}

    @property
    def cors_origins(self) -> List[str]:
        return _split_items(self.cors_allow_origins)

    @property
    def app_ready(self) -> bool:
        return bool(
            self.feishu_app_id.strip()
            and self.feishu_app_secret.get_secret_value().strip()
        )

    @property
    def webhook_ready(self) -> bool:
        return bool(self.feishu_webhook_url.get_secret_value().strip())

    @property
    def send_ready(self) -> bool:
        return self.app_ready or self.webhook_ready

    def find_group(self, target: str) -> Optional[Dict[str, str]]:
        """按群名或 chat_id 精确匹配已配置的群"""
        text = str(target or "").strip()
        if not text:
            return None
        for group in self.groups:
            if text == group["name"] or text == group["chat_id"]:
                return dict(group)
        return None

    def describe(self) -> Dict[str, Any]:
        """对外暴露的运行配置（不含任何密钥明文）"""
        return {
            "app_name": self.app_name,
            "port": self.app_port,
            "channel": self.channel,
            "app_configured": self.app_ready,
            "webhook_configured": self.webhook_ready,
            "default_chat_id": self.feishu_default_chat_id,
            "groups": self.groups,
            "default_title": self.default_title,
            "default_mode": self.default_mode,
            "max_rows": self.max_rows,
            "severity": {"warn_pct": self.warn_pct, "high_pct": self.high_pct},
            "api_token_required": bool(self.api_token.get_secret_value()),
            "send_token_required": bool(self.send_token.get_secret_value()),
            "log_payload": self.log_payload,
            "at_map_size": len(self.at_map),
            "cors_allow_origins": self.cors_origins,
            "log_rotation": {
                "max_bytes": self.log_max_bytes,
                "backup_count": self.log_backup_count,
            },
        }


def _load_settings() -> Settings:
    """构造配置；失败时只报告字段名，不回显输入值（CR-6.5）。"""
    try:
        return Settings()
    except ValidationError as exc:
        fields = sorted(
            {".".join(str(part) for part in err.get("loc", ())) for err in exc.errors()}
        )
        raise RuntimeError(
            "配置校验失败（仅列出字段名，不回显取值）：" + (", ".join(fields) or "未知字段")
        ) from None


settings = _load_settings()

__all__ = [
    "BASE_DIR",
    "Settings",
    "parse_at_map",
    "parse_at_map_file",
    "parse_groups",
    "settings",
]
