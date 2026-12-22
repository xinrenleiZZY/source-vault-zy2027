"""环境配置加载（兼容 docker compose 注入与本地 .env）"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    """极简 .env 读取：只在环境变量未设置时写入（不引入额外依赖）"""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv(BASE_DIR / ".env")


def _bool(name: str, default: bool) -> bool:
    val = os.environ.get(name)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class Settings:
    database_url: str
    lingxing_cookie: str
    lingxing_upc_list_url: str
    lingxing_company_id: str
    lingxing_uid: str
    lingxing_proxy: str
    proxy_api_base: str
    proxy_api_user_id: str
    proxy_api_password: str
    sync_interval_seconds: int
    sync_on_request: bool
    audit_require_used: bool
    pass_ttl_seconds: int
    api_token: str


settings = Settings(
    database_url=os.environ.get(
        "DATABASE_URL", "postgresql://upc:upc@db:5432/upc"
    ),
    lingxing_cookie=os.environ.get("LINGXING_COOKIE")
    or os.environ.get("AK_FULL_COOKIE", ""),
    lingxing_upc_list_url=os.environ.get(
        "LINGXING_UPC_LIST_URL",
        "https://huizhixin.lingxing.com/api/module/listingPublish/upc.manager/getList",
    ),
    lingxing_company_id=os.environ.get("LINGXING_COMPANY_ID", ""),
    lingxing_uid=os.environ.get("LINGXING_UID", ""),
    lingxing_proxy=os.environ.get("LINGXING_PROXY", ""),
    proxy_api_base=os.environ.get("PROXY_API_BASE", "").strip().rstrip("/"),
    proxy_api_user_id=os.environ.get("PROXY_API_USER_ID", "").strip(),
    proxy_api_password=os.environ.get("PROXY_API_PASSWORD", "").strip(),
    sync_interval_seconds=_int("SYNC_INTERVAL_SECONDS", 3600),
    sync_on_request=_bool("SYNC_ON_REQUEST", True),
    # 审核是否要求 UPC 已是"已使用"：默认 false = 仅校验 remark==ASIN（领星写备注不改变使用状态时也放行）
    audit_require_used=_bool("AUDIT_REQUIRE_USED", False),
    pass_ttl_seconds=_int("PASS_TTL_SECONDS", 43200),
    api_token=os.environ.get("API_TOKEN", "").strip(),
)
