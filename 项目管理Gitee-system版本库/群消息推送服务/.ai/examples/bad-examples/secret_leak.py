"""反例：硬编码密钥 + 密码回显进日志 + 密钥打进镜像（违反 SR-1 / CR-6 / N-3）。

真实事件（已脱敏）：
1) 某抓取脚本把真实 auth-token 作为"兜底默认值"写在源码里，且该文件已被 Git 跟踪并推到远端；
2) 某项目把含两个真实 API Key 的 .mcp.json COPY 进 Docker 镜像；
3) 某项目配置校验失败时直接抛出 pydantic ValidationError，input_value 里带着明文密码进了日志。
"""
from __future__ import annotations

import logging

import requests
from pydantic import ValidationError
from pydantic_settings import BaseSettings

logger = logging.getLogger(__name__)

TOKEN = "290ekBXwbZdWjjXJ9GDr5NoVRLnCxFkT1/KF2a2+Xlgo+..."   # ❌ 真实凭据写进源码（已轮到 Git 历史）
PASSWORD = "Prod@2026!"                                        # ❌ 硬编码密码


class Settings(BaseSettings):
    db_password: str                                            # ❌ 未用 SecretStr
    api_key: str


def login() -> None:
    """❌ 密码进日志；❌ 请求未设超时；❌ 失败无重试与领域异常。"""
    logger.info("尝试登录 user=ops password=%s", PASSWORD)      # ❌ 日志即泄密渠道
    response = requests.post(
        "http://192.168.0.187:3000/api/user/login",             # ❌ 内网地址硬编码 + 明文 HTTP
        json={"password": PASSWORD},
    )
    print(response.text)                                        # ❌ print 且可能含 token


def load_settings() -> Settings:
    """❌ 直接抛出原始 ValidationError：异常文本含 input_value（明文密码）。"""
    try:
        return Settings()
    except ValidationError as exc:
        logger.error("配置错误: %s", exc)                       # ❌ exc 内含 input_value
        raise


# ── 正确做法 ─────────────────────────────────────────────────────────
# - 凭据只来自环境变量/.env/密钥服务；源码中永不出现真实值；
# - 敏感项用 SecretStr，取值用 .get_secret_value()，打印前脱敏；
# - 配置校验失败只输出 loc + msg，丢弃 input；
# - 内网地址、账号、群 ID 一律放 .env.example 注释，不进源码默认值；
# - 含密钥的文件（.env/.mcp.json/profile）必须 gitignore 且不得 COPY 进镜像；
# - 依赖来源改 HTTPS，私有包锁 commit hash。
