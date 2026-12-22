"""飞书客户端契约测试（TS-4）：只 mock 网络边界，断言请求形状与产物。"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Tuple

import pytest
import requests
from pydantic import SecretStr

import app.feishu as feishu
from app.config import settings
from app.exceptions import FeishuError


class _Resp:
    def __init__(self, payload: Dict[str, Any]):
        self._payload = payload

    def json(self) -> Dict[str, Any]:
        return self._payload


def _record_calls(monkeypatch: pytest.MonkeyPatch, responder) -> List[Tuple[str, Dict[str, Any]]]:
    calls: List[Tuple[str, Dict[str, Any]]] = []

    def _post(url: str, **kwargs: Any) -> _Resp:
        calls.append((url, kwargs))
        return responder(url, kwargs)

    monkeypatch.setattr(feishu.requests, "post", _post)
    return calls


def _happy_responder(url: str, kwargs: Dict[str, Any]) -> _Resp:
    if url.endswith("/auth/v3/tenant_access_token/internal"):
        return _Resp({"code": 0, "tenant_access_token": "tok", "expire": 7200})
    return _Resp({"code": 0, "data": {"message_id": "om_1"}})


def test_send_by_app_happy_path_sends_expected_request(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _record_calls(monkeypatch, _happy_responder)
    client = feishu.FeishuClient(settings)

    channel, response = client.send("oc_chat_1", "interactive", '{"a":1}', channel="app")

    assert channel == "app"
    assert response["message_id"] == "om_1"
    assert len(calls) == 2
    # token 请求：携带 app_id / app_secret（从 SecretStr 取值）
    _, token_kwargs = calls[0]
    assert token_kwargs["json"]["app_id"] == settings.feishu_app_id
    assert token_kwargs["json"]["app_secret"] == "test-secret"
    assert token_kwargs["timeout"] > 0
    # 消息请求：receive_id_type 依据前缀推断为 chat_id
    url, msg_kwargs = calls[1]
    assert url.endswith("/im/v1/messages")
    assert msg_kwargs["params"] == {"receive_id_type": "chat_id"}
    assert msg_kwargs["json"]["receive_id"] == "oc_chat_1"
    assert msg_kwargs["headers"]["Authorization"] == "Bearer tok"


def test_send_by_app_raises_on_upstream_error_code(monkeypatch: pytest.MonkeyPatch) -> None:
    def responder(url: str, kwargs: Dict[str, Any]) -> _Resp:
        if url.endswith("/auth/v3/tenant_access_token/internal"):
            return _Resp({"code": 0, "tenant_access_token": "tok", "expire": 7200})
        return _Resp({"code": 99992361, "msg": "Invalid receive_id"})

    _record_calls(monkeypatch, responder)
    client = feishu.FeishuClient(settings)
    with pytest.raises(FeishuError) as excinfo:
        client.send("oc_bad", "interactive", "{}", channel="app")
    assert "99992361" in str(excinfo.value)


def test_send_by_app_does_not_silently_succeed_on_missing_code(monkeypatch: pytest.MonkeyPatch) -> None:
    """上游字段缺失/形状变化必须报错，而不是被当成成功（TS-4）。"""

    def responder(url: str, kwargs: Dict[str, Any]) -> _Resp:
        if url.endswith("/auth/v3/tenant_access_token/internal"):
            return _Resp({"code": 0, "tenant_access_token": "tok", "expire": 7200})
        return _Resp({"result": "ok"})  # 没有 code 字段

    _record_calls(monkeypatch, responder)
    client = feishu.FeishuClient(settings)
    with pytest.raises(FeishuError):
        client.send("oc_chat_1", "interactive", "{}", channel="app")


def test_tenant_token_failure_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    _record_calls(monkeypatch, lambda url, kwargs: _Resp({"code": 10003, "msg": "invalid app_secret"}))
    client = feishu.FeishuClient(settings)
    with pytest.raises(FeishuError) as excinfo:
        client.tenant_access_token()
    assert "tenant_access_token" in str(excinfo.value)


def test_send_by_webhook_reports_success_and_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "feishu_webhook_url", SecretStr("https://hook.example/x"))
    client = feishu.FeishuClient(settings)

    _record_calls(monkeypatch, lambda url, kwargs: _Resp({"code": 0}))
    assert client.send_by_webhook("text", '{"text":"hi"}')["code"] == 0

    _record_calls(monkeypatch, lambda url, kwargs: _Resp({"code": 9499, "msg": "signature error"}))
    with pytest.raises(FeishuError):
        client.send_by_webhook("text", '{"text":"hi"}')


def test_network_timeout_becomes_feishu_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def _boom(url: str, **kwargs: Any) -> Any:
        raise requests.exceptions.Timeout("timed out")

    monkeypatch.setattr(feishu.requests, "post", _boom)
    client = feishu.FeishuClient(settings)
    # 预置 token，跳过需要重试的 token 获取，直接验证发送路径的异常转换
    client._token = "tok"
    client._token_expire_at = time.time() + 3600
    with pytest.raises(FeishuError):
        client.send("oc_chat_1", "text", '{"text":"hi"}', channel="app")
