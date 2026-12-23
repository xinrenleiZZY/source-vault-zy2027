"""配置里的密钥占位解析：把 `${VAR}` 换成环境变量里的真实值。

为什么需要：密钥按规范**不落配置文件**（`AGENTS.md` 要求走 env / DPAPI 通道），
所以 `.env` / 平台配置页里常常只写 `DEEPSEEK_API_KEY=${DEEPSEEK_API_KEY}`，
真实值放在机器环境变量里。这里统一做一次展开，避免每个调用点各写一套。

只做单层展开、只认大写字母/数字/下划线变量名；变量不存在时展开成空串，
让上层按「没配置」处理（而不是把 `${...}` 当密钥发给服务端换来 401）。
"""

from __future__ import annotations

import os
import re

__all__ = ["expand_env"]

_VAR_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def expand_env(text: str) -> str:
    """把文本里的 `${VAR}` 展开成环境变量值。

    Args:
        text: 原始配置值，如 `${DEEPSEEK_API_KEY}`。

    Returns:
        展开并去掉首尾空白后的结果；不是占位符时原样返回。
    """
    raw = (text or "").strip()
    if not raw or "${" not in raw:
        return raw
    return _VAR_RE.sub(lambda match: os.environ.get(match.group(1), ""), raw).strip()
