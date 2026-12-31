"""Message-center synchronization, SSE fan-out and manual-reply hooks."""

from __future__ import annotations

import asyncio
import hashlib
import html
import json
import re
import time
import uuid
from collections import defaultdict
from typing import Any

from . import accounts, config, message_center_bridge, message_center_store, repo, store
from .dsh_bridge import DSHBridgeClient, DSHBridgeError
from .dsh_service import DSHService

RECONCILE_INTERVAL_SEC = 30
HISTORY_BATCH_PER_ACCOUNT = 3
_NICK_PREFIX_RE = re.compile(
    r"^(?:cnalichn|cntaobao|cnalibaba|alibaba|enaliint|wangwang)",
    flags=re.IGNORECASE,
)


def canonical_nickname(value: Any) -> str:
    text = str(value or "").strip().strip('"')
    return _NICK_PREFIX_RE.sub("", text).strip()


def canonical_message_id(account_id: str, conv_key: str, source_message_id: str) -> str:
    source_id = str(source_message_id or "").strip()
    if not source_id:
        digest = hashlib.sha256(
            f"{account_id}|{conv_key}|{time.time_ns()}".encode("utf-8")
        ).hexdigest()[:24]
        source_id = f"derived-{digest}"
    conv_hash = hashlib.sha256(conv_key.encode("utf-8")).hexdigest()[:16]
    safe_source = "".join(c for c in source_id if c.isalnum() or c in "-_.:")[:80]
    return f"ais:{account_id}:{conv_hash}:{safe_source}"


def _sent_at_ms(value: Any) -> int:
    try:
        number = int(value or 0)
    except (TypeError, ValueError):
        return 0
    if 0 < number < 10_000_000_000:
        return number * 1000
    return number


def _message_type(value: Any) -> str:
    try:
        msg_type = int(value or 0)
    except (TypeError, ValueError):
        msg_type = 0
    return {
        101: "text",
        102: "image",
        129: "card",
    }.get(msg_type, "other")


_URL_RE = re.compile(r"https?://[^\s<>\"']+", flags=re.IGNORECASE)


def _clean_card_text(value: Any) -> str:
    text = html.unescape(str(value or ""))
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _extract_card_data(raw: dict[str, Any]) -> dict[str, str]:
    ext = raw.get("ext") if isinstance(raw.get("ext"), dict) else {}
    texts: list[str] = []
    images: list[str] = []
    links: list[str] = []
    seen_text: set[str] = set()
    seen_image: set[str] = set()
    seen_link: set[str] = set()

    def add_text(value: Any) -> None:
        text = _clean_card_text(value)
        if len(text) > 1 and text not in {"[卡片消息]", "[图片消息]"} and text not in seen_text:
            seen_text.add(text)
            texts.append(text)

    def add_link(value: Any) -> None:
        link = str(value or "").strip()
        if link.lower().startswith(("http://", "https://")) and link not in seen_link:
            seen_link.add(link)
            links.append(link[:4000])

    def add_image(value: Any) -> None:
        url = str(value or "").strip()
        if url.lower().startswith(("http://", "https://")) and url not in seen_image:
            seen_image.add(url)
            images.append(url[:4000])

    def walk(node: Any, depth: int = 0) -> None:
        if depth > 8:
            return
        if isinstance(node, str):
            candidate = node.strip()
            if candidate.startswith(("{", "[")):
                try:
                    walk(json.loads(candidate), depth + 1)
                except (TypeError, ValueError):
                    pass
            return
        if isinstance(node, list):
            for item in node[:100]:
                walk(item, depth + 1)
            return
        if not isinstance(node, dict):
            return
        for key, value in node.items():
            lowered = str(key).casefold().replace("_", "")
            if lowered in {"content", "title", "offertitle", "text"}:
                add_text(value)
            elif lowered in {
                "imageurl", "image", "imgurl", "picurl",
                "mainimage", "mainimageurl", "productimage",
            }:
                add_image(value)
            elif lowered in {
                "jumpurl", "pcjumpurl", "actionjumpurl",
                "updatejumpurl", "linkurl", "url", "link",
            }:
                add_link(value)
            if isinstance(value, (dict, list)):
                walk(value, depth + 1)
            elif isinstance(value, str) and value.strip().startswith(("{", "[")):
                walk(value, depth + 1)

    summary = _clean_card_text(raw.get("summary"))
    if summary and summary != "[卡片消息]":
        add_text(summary)
    dynamic = ext.get("dynamic_msg_content")
    if dynamic:
        walk(dynamic)
    # Prefer explicit card content when the legacy summary is only a label.
    text = "\n".join(texts[:8])[:50000]
    image_url = images[0] if images else str(raw.get("imageUrl") or "")
    link_url = links[0] if links else ""
    if not link_url:
        match = _URL_RE.search(str(raw.get("text") or ""))
        link_url = match.group(0).rstrip(".,);]}>") if match else ""
    return {
        "text": text,
        "image_url": image_url,
        "link_url": link_url,
    }


def identity_context_from_conversation(raw: dict[str, Any]) -> dict[str, set[str]]:
    stored = raw.get("raw") if isinstance(raw.get("raw"), dict) else {}
    ext = stored.get("ext") if isinstance(stored.get("ext"), dict) else {}
    if not ext and isinstance(raw.get("ext"), dict):
        ext = raw["ext"]
    self_ids = {
        str(value).strip()
        for value in (
            ext.get("selfMainUid"),
            ext.get("selfUid"),
        )
        if str(value or "").strip()
    }
    self_names = {
        str(value).strip().casefold()
        for value in (
            ext.get("selfMainNick"),
            ext.get("selfNick"),
            raw.get("selfName"),
        )
        if str(value or "").strip()
    }
    peer_names = {
        str(value).strip().casefold()
        for value in (
            ext.get("targetNick"),
            raw.get("peer"),
            raw.get("name"),
        )
        if str(value or "").strip()
    }
    return {
        "self_ids": self_ids,
        "self_names": self_names,
        "peer_names": peer_names,
    }


def identity_context_from_store(account_id: str, conv_key: str) -> dict[str, set[str]]:
    row = message_center_store.get_conversation(account_id, conv_key) or {}
    try:
        raw = json.loads(row.get("raw_json") or "{}")
    except (TypeError, ValueError):
        raw = {}
    context = identity_context_from_conversation(raw)
    if row.get("self_name"):
        context["self_names"].add(str(row["self_name"]).strip().casefold())
    if row.get("peer_name"):
        context["peer_names"].add(str(row["peer_name"]).strip().casefold())
    return context


def _message_role(
    raw: dict[str, Any],
    identity_context: dict[str, set[str]] | None,
) -> str:
    if raw.get("loginIdentityAvailable"):
        if raw.get("senderMatchesLogin") or raw.get("senderMainMatchesLogin"):
            return "buyer"
        if raw.get("senderSameMaster"):
            return "buyer"
        return "supplier"
    context = identity_context or {
        "self_ids": set(),
        "self_names": set(),
        "peer_names": set(),
    }
    ext = raw.get("ext") if isinstance(raw.get("ext"), dict) else {}
    sender_ids = {
        str(value).strip()
        for value in (
            raw.get("senderId"),
            ext.get("senderMainUserId"),
            ext.get("senderUserId"),
        )
        if str(value or "").strip()
    }
    sender_names = {
        canonical_nickname(value).casefold()
        for value in (
            raw.get("senderName"),
            ext.get("senderNickName"),
            ext.get("sender_nick"),
        )
        if canonical_nickname(value)
    }
    if sender_ids & context.get("self_ids", set()):
        return "buyer"
    if sender_names & context.get("self_names", set()):
        return "buyer"
    if sender_names & context.get("peer_names", set()):
        return "supplier"
    if context.get("self_names") and sender_names:
        return "supplier"
    # selfState is only a final fallback because card/system messages can carry
    # an unreliable value even when the sender identity is known.
    return "buyer" if int(raw.get("selfState") or 0) == 1 else "supplier"


def normalize_webim_message(
    account_id: str,
    conv_key: str,
    raw: dict[str, Any],
    identity_context: dict[str, set[str]] | None = None,
) -> dict[str, Any]:
    source_message_id = str(raw.get("sourceMessageId") or "").strip()
    if not source_message_id:
        stable = json.dumps(
            {
                "conversation": conv_key,
                "type": raw.get("msgType"),
                "time": raw.get("sendTime"),
                "sender": raw.get("senderId"),
                "text": raw.get("text"),
                "image": raw.get("imageUrl"),
                "summary": raw.get("summary"),
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        source_message_id = "derived-" + hashlib.sha256(stable.encode("utf-8")).hexdigest()[:24]
    role = _message_role(raw, identity_context)
    message_type = _message_type(raw.get("msgType"))
    text = str(raw.get("text") or "").strip()
    image_url = str(raw.get("imageUrl") or "")
    link_url = ""
    if message_type == "card":
        card = _extract_card_data(raw)
        if card["text"]:
            text = card["text"]
        image_url = image_url or card["image_url"]
        link_url = card["link_url"]
    if not link_url:
        match = _URL_RE.search(text)
        link_url = match.group(0).rstrip(".,);]}>") if match else ""
    return {
        "conv_key": conv_key,
        "message_id": canonical_message_id(account_id, conv_key, source_message_id),
        "source_message_id": source_message_id,
        "client_message_id": str(raw.get("clientMessageId") or ""),
        "source": "1688-webim",
        "role": role,
        "sender_id": str(raw.get("senderId") or ""),
        "sender_name": canonical_nickname(raw.get("senderName")),
        "receiver_id": str(raw.get("receiverId") or ""),
        "receiver_name": canonical_nickname(raw.get("receiverName")),
        "sent_at": _sent_at_ms(raw.get("sendTime")),
        "message_type": message_type,
        "text_content": text[:50000],
        "image_url": image_url,
        "link_url": link_url,
        "raw_type": str(raw.get("msgType") or ""),
        "raw": {
            "status": raw.get("status"),
            "selfState": raw.get("selfState"),
            "summary": raw.get("summary"),
            "originalData": raw.get("originalData"),
            "ext": raw.get("ext"),
            "sourceType": raw.get("sourceType"),
        },
        "send_status": "received",
    }


def normalize_conversation(
    account_id: str,
    raw: dict[str, Any],
) -> dict[str, Any]:
    conv_key = str(raw.get("conversationCode") or "")
    identity_context = identity_context_from_conversation(raw)
    last_raw = raw.get("lastMessage") if isinstance(raw.get("lastMessage"), dict) else None
    last = (
        normalize_webim_message(account_id, conv_key, last_raw, identity_context)
        if last_raw else None
    )
    return {
        "conv_key": conv_key,
        "conv_name": canonical_nickname(raw.get("name")),
        "peer_name": canonical_nickname(raw.get("peer")),
        "self_name": canonical_nickname(raw.get("selfName")),
        "source_unread_count": int(raw.get("unreadCount") or 0),
        "last_message_id": str(last.get("message_id") or "") if last else "",
        "last_message_preview": (
            str(last.get("text_content") or "") if last and last.get("text_content")
            else ("[图片]" if last and last.get("image_url") else "")
        ),
        "last_message_role": str(last.get("role") or "") if last else "",
        "last_message_at": int(last.get("sent_at") or 0) if last else 0,
        "source": "1688-webim",
        "raw": raw.get("raw") or {},
    }


class MessageEventHub:
    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=200)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self._subscribers.discard(queue)

    async def publish(self, event: dict[str, Any]) -> None:
        for queue in list(self._subscribers):
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                try:
                    queue.get_nowait()
                    queue.put_nowait(event)
                except (asyncio.QueueEmpty, asyncio.QueueFull):
                    pass


hub = MessageEventHub()


def _history_publish_payload(account_id: str, conv_key: str, outcome: dict[str, Any]) -> dict[str, Any]:
    message = outcome.get("message") or {}
    return {
        "type": "message",
        "account_id": account_id,
        "conv_key": conv_key,
        "message_id": message.get("message_id") or "",
        "action": outcome.get("action") or "",
        "at": message_center_store.now_ms(),
    }


async def _poll_account_events(account_id: str) -> dict[str, Any]:
    result = await message_center_bridge.call(
        account_id,
        "messageCenter.poll",
        {"limit": 300},
        timeout=15,
    )
    health = (result or {}).get("health") or {}
    events = (result or {}).get("events") or []
    message_center_store.upsert_sync_health(account_id, health)
    changed = 0
    contexts: dict[str, dict[str, set[str]]] = {}
    for event in events:
        raw = event.get("message") if isinstance(event.get("message"), dict) else {}
        conv_key = str(raw.get("conversationCode") or "")
        if not conv_key:
            continue
        if conv_key not in contexts:
            contexts[conv_key] = identity_context_from_store(account_id, conv_key)
        normalized = normalize_webim_message(
            account_id, conv_key, raw, contexts[conv_key],
        )
        outcome = message_center_store.upsert_message(account_id, normalized)
        if outcome.get("action") in ("inserted", "updated", "merged"):
            changed += 1
            await hub.publish(_history_publish_payload(account_id, conv_key, outcome))
    if changed:
        await hub.publish({
            "type": "conversations_changed",
            "account_id": account_id,
            "at": message_center_store.now_ms(),
        })
    return {"health": health, "events": len(events), "changed": changed}


async def _reconcile_account(account_id: str) -> list[tuple[str, str]]:
    result = await message_center_bridge.call(
        account_id,
        "messageCenter.conversations",
        {},
        timeout=25,
    )
    health = (result or {}).get("health") or {}
    raw_items = (result or {}).get("conversations") or []
    normalized = [
        normalize_conversation(account_id, item)
        for item in raw_items
        if isinstance(item, dict) and item.get("conversationCode")
    ]
    message_center_store.upsert_conversations(account_id, normalized)
    existing = message_center_store.conversation_watermarks(account_id)
    candidates = [
        (item["conv_key"], item.get("last_message_id") or "")
        for item in normalized
        if item.get("last_message_id")
        and existing.get(item["conv_key"]) != item.get("last_message_id")
    ]
    message_center_store.upsert_sync_health(account_id, health, reconcile=True)
    await hub.publish({
        "type": "conversations_changed",
        "account_id": account_id,
        "at": message_center_store.now_ms(),
    })
    return candidates


async def _fetch_history_once(account_id: str, conv_key: str) -> int:
    result = await message_center_bridge.call(
        account_id,
        "messageCenter.history",
        {"conversationCode": conv_key, "count": 50},
        timeout=25,
    )
    identity_context = identity_context_from_store(account_id, conv_key)
    changed = 0
    for raw in (result or {}).get("messages") or []:
        normalized = normalize_webim_message(
            account_id, conv_key, raw, identity_context,
        )
        outcome = message_center_store.upsert_message(account_id, normalized)
        if outcome.get("action") in ("inserted", "updated", "merged"):
            changed += 1
            await hub.publish(_history_publish_payload(account_id, conv_key, outcome))
    if changed:
        await hub.publish({
            "type": "conversations_changed",
            "account_id": account_id,
            "at": message_center_store.now_ms(),
        })
    message_center_store.mark_conversation_history_synced(account_id, conv_key)
    return changed


async def load_older_history(
    account_id: str,
    conv_key: str,
    *,
    count: int = 50,
) -> dict[str, Any]:
    oldest = message_center_store.oldest_message_sent_at(account_id, conv_key)
    if oldest <= 0:
        result = await _fetch_history_once(account_id, conv_key)
        return {"ok": True, "loaded": result, "exhausted": False}
    raw_result = await message_center_bridge.call(
        account_id,
        "messageCenter.history",
        {
            "conversationCode": conv_key,
            "cursor": {"sendTime": oldest},
            "count": max(1, min(100, int(count))),
        },
        timeout=25,
    )
    identity_context = identity_context_from_store(account_id, conv_key)
    changed = 0
    for raw in (raw_result or {}).get("messages") or []:
        normalized = normalize_webim_message(
            account_id, conv_key, raw, identity_context,
        )
        outcome = message_center_store.upsert_message(account_id, normalized)
        if outcome.get("action") in ("inserted", "updated", "merged"):
            changed += 1
            await hub.publish(_history_publish_payload(account_id, conv_key, outcome))
    if changed:
        await hub.publish({
            "type": "conversations_changed",
            "account_id": account_id,
            "at": message_center_store.now_ms(),
        })
    return {
        "ok": True,
        "loaded": changed,
        "exhausted": changed == 0 or not bool((raw_result or {}).get("hasMore")),
    }


async def sync_account_now(account_id: str, *, max_history: int = 5) -> dict[str, Any]:
    """Run one bounded refresh for an explicit UI action."""
    polled = await _poll_account_events(account_id)
    health = polled.get("health") or {}
    if not health.get("available") or not health.get("login"):
        return {
            "ok": False,
            "account_id": account_id,
            "events": int(polled.get("events") or 0),
            "changed": int(polled.get("changed") or 0),
            "queued": 0,
            "fetched": 0,
            "error": (
                str(health.get("lastError") or "")
                or ("账户尚未登录 1688 旺旺" if health.get("available") else "聊天页 SDK 不可用")
            ),
        }
    candidates = await _reconcile_account(account_id)
    changed = int(polled.get("changed") or 0)
    fetched = 0
    for conv_key, _watermark in candidates[:max(1, min(20, int(max_history)))]:
        try:
            changed += await _fetch_history_once(account_id, conv_key)
            fetched += 1
        except Exception:
            continue
    return {
        "ok": True,
        "account_id": account_id,
        "events": int(polled.get("events") or 0),
        "changed": changed,
        "queued": len(candidates),
        "fetched": fetched,
    }


async def sync_loop(instance_id: str) -> None:
    """Single-leader background loop: SDK events + periodic reconciliation."""
    queues: dict[str, list[str]] = defaultdict(list)
    last_reconcile: dict[str, float] = defaultdict(float)
    while True:
        try:
            if not store.acquire_runtime_lease("message-center-sync", instance_id, 15):
                await asyncio.sleep(2)
                continue
            for account in accounts.list_accounts():
                account_id = account.id
                try:
                    await _poll_account_events(account_id)
                    if time.monotonic() - last_reconcile[account_id] >= RECONCILE_INTERVAL_SEC:
                        candidates = await _reconcile_account(account_id)
                        known = set(queues[account_id])
                        for key, _watermark in candidates:
                            if key and key not in known:
                                queues[account_id].append(key)
                                known.add(key)
                        last_reconcile[account_id] = time.monotonic()
                    for _ in range(HISTORY_BATCH_PER_ACCOUNT):
                        if not queues[account_id]:
                            break
                        conv_key = queues[account_id][0]
                        try:
                            await _fetch_history_once(account_id, conv_key)
                            queues[account_id].pop(0)
                        except Exception:
                            queues[account_id].pop(0)
                            queues[account_id].append(conv_key)
                            break
                except Exception as exc:  # noqa: BLE001
                    message_center_store.upsert_sync_health(
                        account_id,
                        {"available": False, "bound": False, "login": False},
                        status="unavailable",
                        error=str(exc),
                    )
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            store.add_log("warn", "message-center", f"消息中心同步异常：{exc}")
        await asyncio.sleep(1)


def _dsh_message_payload(message: dict[str, Any]) -> dict[str, Any]:
    content: dict[str, Any] = {"text": str(message.get("text_content") or "")}
    if message.get("image_url"):
        content["images"] = [{"url": str(message["image_url"])}]
    else:
        content["images"] = []
    return {
        "message_id": str(message.get("message_id") or ""),
        "role": "buyer",
        "sender": {
            "id": str(message.get("sender_id") or ""),
            "name": str(message.get("sender_name") or ""),
        },
        "sent_at": int(message.get("sent_at") or 0),
        "content": content,
        "source": "1688-chat",
        "within_task_scope": True,
    }


async def dsh_outbox_loop(instance_id: str) -> None:
    service = DSHService()
    while True:
        try:
            if not store.acquire_runtime_lease("message-center-dsh", instance_id, 15):
                await asyncio.sleep(2)
                continue
            client = DSHBridgeClient()
            if not client.configured:
                await asyncio.sleep(10)
                continue
            for item in message_center_store.due_outbox(limit=20):
                if item.get("kind") != "dsh.append":
                    message_center_store.finish_outbox(
                        item["id"], status="skipped", error="unsupported outbox kind",
                    )
                    continue
                campaign_id = int(item.get("campaign_id") or 0)
                if campaign_id <= 0:
                    message_center_store.finish_outbox(
                        item["id"], status="skipped", error="conversation has no DSH campaign",
                    )
                    continue
                mapping = store.get_dsh_session(campaign_id, str(item.get("conv_key") or ""))
                if not mapping or not mapping.get("session_id"):
                    message_center_store.finish_outbox(
                        item["id"], status="skipped", error="DSH session mapping not found",
                    )
                    continue
                try:
                    payload = json.loads(item.get("payload_json") or "{}")
                    message = payload.get("message") if isinstance(payload.get("message"), dict) else payload
                    body = {
                        "batch_id": item["id"],
                        "source": {
                            "account_id": str(item.get("account_id") or ""),
                            "campaign_id": campaign_id,
                        },
                        "messages": [_dsh_message_payload(message)],
                    }
                    await service.append_messages(
                        campaign_id,
                        str(item["conv_key"]),
                        body,
                        idempotency_key=item["id"],
                    )
                    message_center_store.finish_outbox(item["id"], status="done")
                except DSHBridgeError as exc:
                    if exc.retryable:
                        message_center_store.retry_outbox(item["id"], str(exc))
                    else:
                        message_center_store.finish_outbox(
                            item["id"], status="failed", error=str(exc),
                        )
                except Exception as exc:  # noqa: BLE001
                    message_center_store.retry_outbox(item["id"], str(exc))
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            store.add_log("warn", "message-center", f"DSH 消息回传异常：{exc}")
        await asyncio.sleep(2)


def enqueue_manual_reply_dsh(
    *,
    account_id: str,
    conv_key: str,
    message_id: str,
    campaign_id: int,
) -> None:
    message = message_center_store.get_message(account_id, message_id)
    if not message:
        return
    message_center_store.add_outbox(
        outbox_id=f"dsh:{message_id}",
        kind="dsh.append",
        account_id=account_id,
        conv_key=conv_key,
        message_id=message_id,
        campaign_id=campaign_id,
        payload={"message": message},
    )


async def complete_manual_send(payload: dict[str, Any], result: Any) -> None:
    message_id = str(payload.get("_messageCenterMessageId") or "")
    account_id = str(payload.get("_accountId") or "")
    conv_key = str(payload.get("conv_key") or "")
    if not message_id or not account_id or not conv_key:
        return
    data = result if isinstance(result, dict) else {}
    nested = data.get("send") if isinstance(data.get("send"), dict) else {}
    sent = bool(nested.get("ok")) and not bool(data.get("blocked"))
    status = "sent" if sent else "failed"
    error = "" if sent else str(data.get("why") or "发送未确认")
    message_center_store.mark_message_status(
        account_id,
        message_id,
        status=status,
        error=error,
        result=data,
    )
    if sent:
        enqueue_manual_reply_dsh(
            account_id=account_id,
            conv_key=conv_key,
            message_id=message_id,
            campaign_id=int(payload.get("_messageCenterCampaignId") or 0),
        )
    await hub.publish({
        "type": "message_status",
        "account_id": account_id,
        "conv_key": conv_key,
        "message_id": message_id,
        "status": status,
        "at": message_center_store.now_ms(),
    })


async def fail_manual_send(payload: dict[str, Any], error: str) -> None:
    message_id = str(payload.get("_messageCenterMessageId") or "")
    account_id = str(payload.get("_accountId") or "")
    conv_key = str(payload.get("conv_key") or "")
    if not message_id or not account_id:
        return
    message_center_store.mark_message_status(
        account_id,
        message_id,
        status="failed",
        error=str(error),
    )
    await hub.publish({
        "type": "message_status",
        "account_id": account_id,
        "conv_key": conv_key,
        "message_id": message_id,
        "status": "failed",
        "at": message_center_store.now_ms(),
    })


def create_pending_manual_reply(
    *,
    account_id: str,
    conv_key: str,
    conv_name: str,
    text: str,
    username: str,
    display_name: str,
    client_request_id: str,
    campaign_id: int,
) -> tuple[dict[str, Any], bool]:
    request_id = "".join(
        c for c in str(client_request_id or uuid.uuid4().hex)
        if c.isalnum() or c in "-_"
    )[:100]
    if not request_id:
        request_id = uuid.uuid4().hex
    message_id = f"ais:{account_id}:manual:{request_id}"
    existing = message_center_store.get_message(account_id, message_id)
    if existing:
        return existing, False
    now = message_center_store.now_ms()
    item = {
        "conv_key": conv_key,
        "message_id": message_id,
        "source_message_id": "",
        "client_message_id": request_id,
        "source": "ais-manual",
        "role": "buyer",
        "sender_id": username,
        "sender_name": display_name or username,
        "receiver_id": conv_key,
        "receiver_name": conv_name,
        "sent_at": now,
        "message_type": "text",
        "text_content": text,
        "image_url": "",
        "raw_type": "manual",
        "raw": {
            "client_request_id": request_id,
            "campaign_id": campaign_id,
            "created_by": username,
        },
        "send_status": "pending",
    }
    outcome = message_center_store.upsert_message(account_id, item)
    return outcome["message"], True


def candidate_campaign_id(
    account_id: str,
    conv_key: str,
    *,
    preferred: int | None = None,
) -> int:
    linked = repo.customer_campaign_ids([conv_key], account_id).get(conv_key) or []
    if preferred and int(preferred) in {int(x) for x in linked}:
        return int(preferred)
    return max((int(x) for x in linked), default=0)


async def publish_conversation_changed(account_id: str, conv_key: str) -> None:
    await hub.publish({
        "type": "conversation_changed",
        "account_id": account_id,
        "conv_key": conv_key,
        "at": message_center_store.now_ms(),
    })

