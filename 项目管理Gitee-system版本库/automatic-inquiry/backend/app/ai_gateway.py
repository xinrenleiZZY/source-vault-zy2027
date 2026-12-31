"""Central multi-provider AI gateway.

Node Bridge keeps the business prompts and result validation. This module owns
provider selection, encrypted credentials, upstream HTTP calls and normalized
usage attribution in PostgreSQL.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import uuid
from typing import Any

import httpx

from . import config, db, store


class AIGatewayError(RuntimeError):
    pass


def _final_message_content(message: dict[str, Any]) -> str:
    """Return only the provider's customer-visible final content.

    ``reasoning_content`` is private model analysis and must never be used as a
    fallback for an empty final answer. Some providers expose it alongside an
    empty ``content`` field; forwarding it caused internal analysis to be sent
    verbatim to suppliers.
    """
    content = message.get("content")
    if content is None:
        content = ""
    if isinstance(content, list):
        content = "".join(
            str(item.get("text") or "")
            if isinstance(item, dict) else str(item)
            for item in content
        )
    elif not isinstance(content, str):
        content = str(content)
    if not content.strip():
        raise AIGatewayError(
            "AI 厂商未返回最终答案（content 为空；reasoning_content 不会作为答案）"
        )
    return content


def _sanitize_request(body: dict[str, Any]) -> str:
    text = json.dumps(body, ensure_ascii=False)
    return re.sub(
        r"data:image/[a-zA-Z0-9.+-]+;base64,[A-Za-z0-9+/=]+",
        "[base64 image omitted]",
        text,
    )


def _portal_actor(
    campaign_id: int | None,
    job_id: str,
) -> tuple[int | None, str]:
    if not db.enabled():
        return None, ""
    with db.connect_pg(config.SYSTEM_DB_SCHEMA) as conn:
        row = None
        if campaign_id:
            row = conn.execute(
                "SELECT "
                "COALESCE(NULLIF(created_by,''), launched_by, '') AS actor, "
                "COALESCE(NULLIF(created_by_name,''), launched_by_name, '') AS actor_name "
                "FROM campaign_metadata "
                "WHERE campaign_id=?",
                (int(campaign_id),),
            ).fetchone()
        if not row and job_id:
            row = conn.execute(
                "SELECT created_by AS actor, created_by_name AS actor_name "
                "FROM jobs WHERE id=?",
                (str(job_id),),
            ).fetchone()
    if not row:
        return None, ""
    username = str(row.get("actor") or row.get("actor_name") or "")
    return None, username


def _estimated_cost(
    model: dict[str, Any],
    prompt_tokens: int,
    completion_tokens: int,
) -> float | None:
    input_price = model.get("input_price")
    output_price = model.get("output_price")
    if input_price is None and output_price is None:
        return None
    return round(
        (float(input_price or 0) * prompt_tokens
         + float(output_price or 0) * completion_tokens) / 1_000_000,
        8,
    )


def _record_call(
    *,
    trace: dict[str, Any],
    model: dict[str, Any],
    provider: dict[str, Any],
    endpoint: str,
    request_body: dict[str, Any],
    response_text: str,
    response_content: str,
    usage: dict[str, Any],
    status: str,
    http_status: int | None,
    attempts: int,
    elapsed_ms: int,
    error: str = "",
) -> int | None:
    if not db.enabled():
        return None
    campaign_id = int(trace.get("campaign_id") or 0) or None
    job_id = str(trace.get("job_id") or "")
    portal_user_id, portal_username = _portal_actor(campaign_id, job_id)
    prompt_tokens = int(usage.get("prompt_tokens") or 0)
    completion_tokens = int(usage.get("completion_tokens") or 0)
    total_tokens = int(
        usage.get("total_tokens")
        or prompt_tokens + completion_tokens
    )
    request_json = _sanitize_request(request_body)
    request_id = str(trace.get("request_id") or uuid.uuid4())
    epoch = int(trace.get("epoch") or time.time() * 1000)
    meta = {
        **(trace.get("meta") or {}),
        "route_key": trace.get("source") or "other",
        "provider_id": model["provider_id"],
        "gateway": True,
    }
    with db.connect_pg(config.BUSINESS_DB_SCHEMA) as conn:
        row = conn.execute(
            """
            INSERT INTO ai_calls(
                request_id,epoch,finished_at,elapsed_ms,source,endpoint,model,
                status,http_status,attempts,campaign_id,conv_key,job_id,
                request_chars,request_hash,request_json,response_text,
                response_content,usage_json,prompt_tokens,completion_tokens,
                total_tokens,error,meta_json,account_id,provider_id,provider_name,
                model_config_id,portal_user_id,portal_username,estimated_cost,currency
            ) VALUES (
                ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?
            )
            RETURNING id
            """,
            (
                request_id, epoch, int(time.time() * 1000),
                int(elapsed_ms), str(trace.get("source") or "other"),
                endpoint, str(model["model_key"]), status, http_status,
                int(attempts), campaign_id, str(trace.get("conv_key") or ""),
                job_id, len(request_json), hashlib.sha256(
                    request_json.encode("utf-8")
                ).hexdigest(), request_json, response_text, response_content,
                json.dumps(usage, ensure_ascii=False), prompt_tokens,
                completion_tokens, total_tokens, error,
                json.dumps(meta, ensure_ascii=False),
                str(trace.get("account_id") or "no1"),
                str(model["provider_id"]), str(model["provider_name"]),
                int(model["id"]), portal_user_id, portal_username,
                _estimated_cost(model, prompt_tokens, completion_tokens),
                str(model.get("currency") or "CNY"),
            ),
        ).fetchone()
    return int(row["id"]) if row else None


async def chat(
    *,
    route_key: str,
    messages: list[dict[str, Any]],
    temperature: float = 0.2,
    max_tokens: int = 2048,
    json_mode: bool = False,
    model_id: int | None = None,
    thinking: dict[str, Any] | None = None,
    reasoning_effort: str | None = None,
    trace: dict[str, Any] | None = None,
) -> dict[str, Any]:
    model = (
        store.get_ai_model(int(model_id))
        if model_id
        else store.resolve_ai_model(route_key)
    )
    if not model:
        raise AIGatewayError("没有可用的 AI 模型，请先在 IT 配置中心添加并启用模型")
    if not model.get("enabled"):
        raise AIGatewayError("所选 AI 模型已停用")
    provider = store.get_ai_provider_credentials(str(model["provider_id"]))
    if not provider:
        raise AIGatewayError("AI 厂商不存在或已停用")
    api_key = str(provider.get("api_key") or "")
    if not api_key:
        raise AIGatewayError(
            f"{provider['name']} 未配置 API Key，请在 IT 配置中心补充"
        )

    endpoint = str(model["base_url"]).rstrip("/") + "/chat/completions"
    request_body: dict[str, Any] = {
        "model": model["model_key"],
        "messages": messages,
        "temperature": temperature,
        "max_tokens": min(
            int(max_tokens or 2048),
            int(model.get("max_output_tokens") or 4096),
        ),
    }
    if json_mode and model.get("supports_json", True):
        request_body["response_format"] = {"type": "json_object"}
    if thinking and str(model.get("provider_id") or "") == "deepseek":
        request_body["thinking"] = thinking
    if reasoning_effort and str(model.get("provider_id") or "") == "deepseek":
        request_body["reasoning_effort"] = str(reasoning_effort)
    if trace is None:
        trace = {}
    trace = {
        **trace,
        "source": route_key or trace.get("source") or "other",
        "request_id": trace.get("request_id") or uuid.uuid4().hex,
        "epoch": trace.get("epoch") or int(time.time() * 1000),
        "account_id": trace.get("account_id") or "no1",
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    try:
        provider_config = json.loads(provider.get("config_json") or "{}")
    except (TypeError, json.JSONDecodeError):
        provider_config = {}
    extra_headers = provider_config.get("headers")
    if isinstance(extra_headers, dict):
        headers.update({str(k): str(v) for k, v in extra_headers.items()})

    started = time.time()
    last_error = ""
    last_status: int | None = None
    last_text = ""
    for attempt in range(1, 3):
        try:
            async with httpx.AsyncClient(timeout=90.0) as client:
                response = await client.post(
                    endpoint,
                    headers=headers,
                    json=request_body,
                )
            last_status = response.status_code
            last_text = response.text
            if response.status_code >= 400:
                raise AIGatewayError(
                    f"{provider['name']} HTTP {response.status_code}: "
                    + response.text[:300]
                )
            data = response.json()
            try:
                message = data["choices"][0]["message"]
                content = _final_message_content(message)
            except (KeyError, IndexError, TypeError) as exc:
                raise AIGatewayError("AI 厂商返回格式不正确") from exc
            usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
            trace_id = _record_call(
                trace=trace,
                model=model,
                provider=provider,
                endpoint=endpoint,
                request_body=request_body,
                response_text=last_text,
                response_content=str(content or ""),
                usage=usage,
                status="success",
                http_status=last_status,
                attempts=attempt,
                elapsed_ms=int((time.time() - started) * 1000),
            )
            return {
                "content": str(content or ""),
                "usage": usage,
                "model": model["model_key"],
                "provider_id": model["provider_id"],
                "provider_name": model["provider_name"],
                "model_config_id": model["id"],
                "attempts": attempt,
                "trace_id": trace_id or trace["request_id"],
            }
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
            if attempt == 1:
                await _sleep(0.8)
    _record_call(
        trace=trace,
        model=model,
        provider=provider,
        endpoint=endpoint,
        request_body=request_body,
        response_text=last_text,
        response_content="",
        usage={},
        status="error",
        http_status=last_status,
        attempts=2,
        elapsed_ms=int((time.time() - started) * 1000),
        error=last_error,
    )
    raise AIGatewayError(last_error or "AI 调用失败")


async def _sleep(seconds: float) -> None:
    import asyncio

    await asyncio.sleep(seconds)
