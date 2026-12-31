"""客户端装配层：把 `portal_common` 的飞书 / Dify 能力装成一组可直接用的对象。

本模块只负责「按配置造对象」，不含任何业务判断；配置缺失一律在启动时报错，
不要等到中途才发现拿不到凭证。

配置来源是 `ToolContext.config(key)` —— 门户在工具配置页里填的键值，由平台
注入 `ctx.configuration`。`ToolContext` 的完整字段见
`hzx-tool-devkit/src/hzx_tool_sdk/context.py`（含 `config` / `log` /
`input_files` / `canceled`），不要拿 `AlgorithmContext` 当入口契约。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import requests
from automation_portal_common.clients import DifyClient
from automation_portal_common.feishu import (
    FeishuAppCredentials,
    FeishuOnlineTableReader,
    MediaClient,
    SpreadsheetWriter,
)

from .feishu_common import build_api
from .llm_client import ChatClient
from ..utils.secrets import expand_env

__all__ = ["PortalClients", "build_clients"]

_KEYS_TABLE_URL = (
    "category_table_url",
)
_KEYS_APP_ID = ("feishu_app_id",)
_KEYS_APP_SECRET = ("feishu_app_secret",)
_KEYS_DIFY_BASE = ("dify_base_url",)
_KEYS_DIFY_KEY = ("dify_api_key",)
_KEYS_DIFY_DRY_RUN = ("dify_dry_run",)
_KEYS_DRY_RUN = ("dry_run",)
_KEYS_LLM_BASE = ("deepseek_base_url",)
_KEYS_LLM_KEY = ("deepseek_api_key",)
_KEYS_LLM_MODEL = ("deepseek_model",)
_KEYS_LLM_EFFORT = ("llm_reasoning_effort",)
_KEYS_LLM_THINKING = ("llm_enable_thinking",)
_KEYS_LLM_TEMPERATURE = ("llm_temperature",)

_DEFAULT_LLM_BASE = "https://api.deepseek.com/v1"
_DEFAULT_LLM_MODEL = "deepseek-chat"
_DEFAULT_LLM_TIMEOUT = 90.0
# 同批数据两跑结论会摆（复用/新建互换）→ 默认贪心解码
_DEFAULT_LLM_TEMPERATURE = 0.0

_DEFAULT_DIFY_TIMEOUT = 90.0
_TRUTHY = frozenset({"1", "true", "yes", "y", "on"})


@dataclass(frozen=True)
class PortalClients:
    """一次运行所需的全部外部客户端。

    Attributes:
        reader: 飞书在线表读取器（同时暴露 `auth` / `api` 供其他客户端复用）。
        writer: 电子表格回写器（只在写回阶段使用）。
        media: 图片下载器。
        notify_api: 公共包 `feishu_msg_common.FeishuApi`（发消息 / 拉群成员用）。
        dify: Dify 工作流客户端；没配 `dify_base_url` / `dify_api_key` 时为 None，
            此时全部产品走「未处理」，链路仍能跑通前五步。
        table_url: 分类表地址（召回与写回共用同一张表）。
        dry_run: 是否只试算不写回。
    """

    reader: FeishuOnlineTableReader
    writer: SpreadsheetWriter
    media: MediaClient
    notify_api: Any
    dify: DifyClient | None
    llm: ChatClient | None
    table_url: str
    dry_run: bool


def _config(ctx: Any, *keys: str, default: str = "") -> str:
    """Read a config value across aliases and platform key casing."""
    for key in keys:
        for candidate in (key, key.lower(), key.upper()):
            try:
                value = ctx.config(candidate, "")
            except (AttributeError, TypeError):
                continue
            if str(value or "").strip():
                return str(value).strip()
    configuration = getattr(ctx, "configuration", {}) or {}
    if isinstance(configuration, Mapping):
        wanted = {key.casefold() for key in keys}
        for name, value in configuration.items():
            if str(name).casefold() in wanted and str(value or "").strip():
                return str(value).strip()
    return default


def _config_key_names(ctx: Any) -> str:
    """List available configuration key names without exposing values."""
    configuration = getattr(ctx, "configuration", {}) or {}
    if not isinstance(configuration, Mapping) or not configuration:
        return "运行时 configuration 为空"
    names = ", ".join(
        f"{name}={'SET' if str(value or '').strip() else 'EMPTY'}"
        for name, value in sorted(configuration.items(), key=lambda item: str(item[0]))
    )
    return f"运行时配置键：{names}"


def _require(ctx: Any, *keys: str) -> str:
    """读取必填配置，缺失即抛错。

    Args:
        ctx: 平台 `ToolContext`。
        key: 配置键。

    Returns:
        去掉首尾空白的配置值。

    Raises:
        ValueError: 配置缺失或为空。
    """
    value = _config(ctx, *keys)
    if not value:
        label = " / ".join(keys)
        raise ValueError(
            f"缺少配置项：{label}（请在工具配置页填写）；{_config_key_names(ctx)}"
        )
    return value


def _as_bool(text: str, default: bool) -> bool:
    """把配置里的文本开关转成布尔值。

    Args:
        text: 原始文本，如 `"true"` / `"0"`。
        default: 文本为空时返回的值。

    Returns:
        解析结果。
    """
    raw = (text or "").strip().lower()
    if not raw:
        return default
    return raw in _TRUTHY


def _resolve_dry_run(ctx: Any) -> bool:
    """确定本次是否试算模式（默认 True）。

    优先读配置项 `dry_run`，其次读任务参数，都没有则默认 True —— 写回是危险操作，
    必须显式传 `false` 才会真写。

    Args:
        ctx: 平台 `ToolContext`。

    Returns:
        是否 dry-run。
    """
    from_config = _config(ctx, *_KEYS_DRY_RUN)
    if from_config:
        return _as_bool(from_config, True)
    params = getattr(ctx, "parameters", None) or {}
    if "dry_run" in params:
        return _as_bool(str(params["dry_run"]), True)
    return True


def _dify_client(ctx: Any) -> DifyClient | None:
    """按配置造 Dify 客户端；没配就不造。

    可选而非必填是刻意的：本地跑、或者 Dify 那边还没就绪时，前面五步
    （读表 → 匹配 → 解析 → 召回 → 闸门）照样要能验证。

    ⚠️ Dify 的试算开关是**独立**的 `dify_dry_run`，不跟 `dry_run` 走。
    两者合并过，后果是「只试算不写回」时 AI 也不调，全 12 个产品直接变
    「未处理」—— 用户会以为工具坏了。

    Args:
        ctx: 平台 `ToolContext`。

    Returns:
        Dify 客户端；缺配置时为 None。
    """
    base = _config(ctx, *_KEYS_DIFY_BASE)
    key = expand_env(_config(ctx, *_KEYS_DIFY_KEY))
    if not base or not key:
        return None
    raw = _config(ctx, *_KEYS_DIFY_DRY_RUN)
    dify_dry = _as_bool(raw, False) if raw else False
    return DifyClient(
        base,
        key,
        timeout=_DEFAULT_DIFY_TIMEOUT,
        dry_run=dify_dry,
        post=_dify_post,
    )


def _dify_post(url: str, **kwargs: Any) -> requests.Response:
    """Accept Dify's valid HTTP 201 response for file uploads.

    The shared client currently accepts only status 200. Dify returns 201 when a
    file is created, so normalize that one success code before its response check.
    """
    response = requests.post(url, **kwargs)
    if response.status_code == 201:
        response.status_code = 200
    return response


def _llm_client(ctx: Any) -> ChatClient | None:
    """按配置造本地/远程对话模型客户端（DeepSeek，OpenAI 兼容）。

    判定已从 Dify 挪到这里，所以缺 key 时整条链路只能跑到「未处理」。
    密钥走 `ctx.config`（env / DPAPI 通道），不落代码也不进日志。

    Args:
        ctx: 平台 `ToolContext`。

    Returns:
        `ChatClient`；缺 `deepseek_api_key` 时为 None。
    """
    key = expand_env(_config(ctx, *_KEYS_LLM_KEY))
    if not key:
        return None
    base = _config(ctx, *_KEYS_LLM_BASE) or _DEFAULT_LLM_BASE
    model = _config(ctx, *_KEYS_LLM_MODEL) or _DEFAULT_LLM_MODEL
    return ChatClient(
        base_url=base,
        api_key=key,
        model=model,
        timeout=_DEFAULT_LLM_TIMEOUT,
        extra=_llm_extra(ctx),
    )


def _llm_extra(ctx: Any) -> dict[str, Any]:
    """把「关掉思考」类参数拼成请求体附加项。

    不同网关支持的开关不一样（`reasoning_effort` / `enable_thinking`），
    两个都发；服务端不认时 `ChatClient` 会自动去掉重试。

    Args:
        ctx: 平台 `ToolContext`。

    Returns:
        附加请求参数（可能为空）。
    """
    extra: dict[str, Any] = {}
    effort = _config(ctx, *_KEYS_LLM_EFFORT)
    if effort:
        extra["reasoning_effort"] = effort
    thinking = _config(ctx, *_KEYS_LLM_THINKING)
    if thinking:
        extra["enable_thinking"] = thinking.lower() in _TRUTHY
    extra["temperature"] = _llm_temperature(ctx)
    return extra


def _llm_temperature(ctx: Any) -> float:
    """判定解码温度：默认 0（同批数据两跑结论会摆）；未配或非法值均回退 0。"""
    raw = _config(ctx, *_KEYS_LLM_TEMPERATURE)
    try:
        return float(raw) if raw else _DEFAULT_LLM_TEMPERATURE
    except ValueError:
        return _DEFAULT_LLM_TEMPERATURE


def build_clients(ctx: Any) -> PortalClients:
    """按平台配置装配全部外部客户端，返回可直接使用的客户端集合。

    Args:
        ctx: 平台 `ToolContext`，提供 `config(key, default)`。

    Raises:
        ValueError: 表地址或飞书凭证缺失。
    """
    table_url = _require(ctx, *_KEYS_TABLE_URL)
    dry_run = _resolve_dry_run(ctx)
    app_id = _require(ctx, *_KEYS_APP_ID)
    app_secret = _require(ctx, *_KEYS_APP_SECRET)
    credentials = FeishuAppCredentials(app_id=app_id, app_secret=app_secret)
    reader = FeishuOnlineTableReader(credentials=credentials)
    return PortalClients(
        reader=reader,
        writer=SpreadsheetWriter(reader.api),
        media=MediaClient(reader.auth, settings=reader.settings),
        notify_api=build_api(app_id, app_secret),
        dify=_dify_client(ctx),
        llm=_llm_client(ctx),
        table_url=table_url,
        dry_run=dry_run,
    )
