"""OpenAI 兼容的对话客户端（当前接 DeepSeek，用于本地判定）。

为什么自己写而不复用：`automation_portal_common.ai` 只提供 `DifyClient`，
没有通用的 chat 客户端；这里只做「发一条 system+user、要回一段文本」这一件事，
换模型只改 `base_url` / `model`，不动上层。

密钥不落代码：由 `portal.build_clients` 从 `ctx.config` 取（走 env / DPAPI 通道）。
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Mapping

import requests

__all__ = ["ChatClient", "LlmClientError"]

_RETRY_TIMES = 2
_BACKOFF_SECONDS = 1.5
_DEFAULT_TIMEOUT = 90.0
_DEFAULT_TOKENS = 1200
_RETRYABLE_STATUS = frozenset({408, 429, 500, 502, 503, 504})


class LlmClientError(RuntimeError):
    """调用对话模型失败（网络、鉴权、返回体不合预期）。"""


@dataclass(frozen=True)
class ChatClient:
    """最小可用的 chat 客户端（OpenAI 兼容协议）。

    Attributes:
        base_url: 形如 `https://api.deepseek.com/v1`。
        api_key: 密钥（由配置层注入，不写进代码）。
        model: 模型名，如 `deepseek-chat`。
        timeout: 单次请求超时（秒）。
        dry_run: 只拼请求不发网络（供本地联调与测试）。
        extra: 额外请求参数（如 `reasoning_effort` / `enable_thinking`）；
            服务端不认这些参数时会自动去掉再试一次。
    """

    base_url: str
    api_key: str
    model: str
    timeout: float = _DEFAULT_TIMEOUT
    dry_run: bool = False
    extra: Mapping[str, Any] | None = None

    @property
    def endpoint(self) -> str:
        """`/chat/completions` 完整地址。"""
        return f"{self.base_url.rstrip('/')}/chat/completions"

    def complete(
        self,
        system: str,
        user: str,
        *,
        max_tokens: int = _DEFAULT_TOKENS,
        json_mode: bool = True,
    ) -> str:
        """发一轮对话，返回助手文本。

        Args:
            system: System Prompt 正文。
            user: User Prompt 正文。
            max_tokens: 输出上限。
            json_mode: 是否要求 `json_object` 响应格式。

        Returns:
            助手返回的文本（已去掉首尾空白）。

        Raises:
            LlmClientError: 重试后仍失败，或返回体里没有可用内容。
        """
        if self.dry_run:
            raise LlmClientError("dry_run 模式不会真的调用模型")
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        extras = {key: value for key, value in (self.extra or {}).items() if key not in payload}
        payload.update(extras)
        last = ""
        for attempt in range(_RETRY_TIMES + 1):
            try:
                return self._post(payload)
            except LlmClientError as exc:
                last = str(exc)
                # ① 服务端不认自定义参数（reasoning_effort / enable_thinking）→ 去掉再试
                if extras and last.startswith("HTTP_400"):
                    for key in extras:
                        payload.pop(key, None)
                    extras = {}
                    continue
                # ② JSON 模式被某些模型（尤其推理型）吞光 token 时，改普通模式再试一次
                if payload.get("response_format") and "空内容" in last:
                    payload.pop("response_format", None)
                    continue
                if not _retryable(last) or attempt == _RETRY_TIMES:
                    break
                time.sleep(_BACKOFF_SECONDS * (attempt + 1))
        raise LlmClientError(last or "模型调用失败")

    def _post(self, payload: dict[str, Any]) -> str:
        """发一次请求并取出文本（内部方法，重试在外层）。"""
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        try:
            response = requests.post(
                self.endpoint,
                headers=headers,
                json=payload,
                timeout=self.timeout,
            )
        except requests.exceptions.ProxyError:
            # 本机代理失效时仍允许直连；平台若正常走代理，不会进入此分支。
            with requests.Session() as session:
                session.trust_env = False
                try:
                    response = session.post(
                        self.endpoint,
                        headers=headers,
                        json=payload,
                        timeout=self.timeout,
                    )
                except requests.exceptions.RequestException as exc:
                    raise LlmClientError(f"HTTP_ERR {exc}") from exc
        except requests.exceptions.RequestException as exc:
            raise LlmClientError(f"HTTP_ERR {exc}") from exc
        if response.status_code != 200:
            raise LlmClientError(f"HTTP_{response.status_code} {response.text[:200]}")
        try:
            body = response.json()
        except ValueError as exc:
            raise LlmClientError(f"返回体不是 JSON：{exc}") from exc
        choices = body.get("choices") if isinstance(body, dict) else None
        if not isinstance(choices, list) or not choices:
            raise LlmClientError("返回体缺少 choices")
        message = choices[0].get("message") or {}
        text = str(message.get("content") or "").strip()
        if not text:
            # 推理型模型（如 v4-pro / 部分 flash）会把输出全放 reasoning_content，
            # content 为空；这里回退取它，总比整个产品判失败好。
            text = str(message.get("reasoning_content") or "").strip()
        if not text:
            finish = choices[0].get("finish_reason")
            usage = body.get("usage") if isinstance(body, dict) else None
            raise LlmClientError(f"模型返回空内容（finish={finish}, usage={usage}）")
        return text


def _retryable(message: str) -> bool:
    """按错误文本判断是否值得重试（只重试网络与 5xx/429）。"""
    if message.startswith("HTTP_ERR"):
        return True
    for code in _RETRYABLE_STATUS:
        if message.startswith(f"HTTP_{code}"):
            return True
    return False
