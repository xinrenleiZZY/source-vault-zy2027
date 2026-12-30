"""
小汇助手 · 飞书机器人网关

链路：
    飞书（长连接 WebSocket，无需公网回调地址）
        → 本服务
        → portal-api POST /api/search/llm/stream（服务账号 JWT）
        → 回复文本消息

设计要点：
1. 用 lark-oapi 的 WS 长连接接收 im.message.receive_v1，内网可直接跑
2. 群聊默认只在 @小汇助手 时响应，私聊全部响应
3. 每个 (chat_id, 发送人 open_id) 保留最近 N 轮，支持追问
4. 事件处理立即返回，耗时查询丢到线程里做，避免飞书回调超时
5. 复用门户的意图判定 / 检索 / DeepSeek / 经营分析工具，不重复实现业务逻辑
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import unicodedata
from collections import OrderedDict, deque
from typing import Optional
from urllib.parse import quote

import requests
from lark_oapi import EventDispatcherHandler, LogLevel
from lark_oapi.api.im.v1.model.p2_im_message_message_read_v1 import (
    P2ImMessageMessageReadV1,
)
from lark_oapi.api.im.v1.model.p2_im_message_reaction_created_v1 import (
    P2ImMessageReactionCreatedV1,
)
from lark_oapi.api.im.v1.model.p2_im_message_reaction_deleted_v1 import (
    P2ImMessageReactionDeletedV1,
)
from lark_oapi.api.im.v1.model.p2_im_message_receive_v1 import P2ImMessageReceiveV1
from lark_oapi.api.im.v1.model.p2_im_message_recalled_v1 import (
    P2ImMessageRecalledV1,
)
from lark_oapi.ws import Client as WSClient

from feishu_identity.callback_router import build_card_action_handler
from feishu_identity.config import IdentityConfig
from feishu_identity.identity_service import IdentityService
from feishu_identity.identity_auth import validity_label
from feishu_identity.report import build_identity_export
from feishu_identity.user_directory import lookup_group_member, lookup_users

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("xiaohui-bot")

FEISHU_BASE = "https://open.feishu.cn/open-apis"
APP_ID = os.getenv("FEISHU_APP_ID", "").strip()
APP_SECRET = os.getenv("FEISHU_APP_SECRET", "").strip()

PORTAL_API_BASE = os.getenv("PORTAL_API_BASE", "http://portal-api:8000").rstrip("/")
PORTAL_PUBLIC_BASE = os.getenv(
    "PORTAL_PUBLIC_BASE", "http://192.168.40.194:6680"
).rstrip("/")
PORTAL_USERNAME = os.getenv("PORTAL_USERNAME", "xiaohui-bot")
PORTAL_PASSWORD = os.getenv("PORTAL_PASSWORD", "")
PORTAL_TENANT_ID = os.getenv("PORTAL_TENANT_ID", "").strip()
PORTAL_TENANT_CODE = os.getenv("PORTAL_TENANT_CODE", "").strip()
PORTAL_AGENT_ENABLED = os.getenv("PORTAL_AGENT_ENABLED", "true").lower() in (
    "1", "true", "yes", "on"
)

# 空 = 不限群；填写后只响应这些 chat_id（逗号分隔）
ALLOWED_CHAT_IDS = {
    x.strip() for x in os.getenv("BOT_ALLOWED_CHAT_IDS", "").split(",") if x.strip()
}
REQUIRE_MENTION = os.getenv("BOT_REQUIRE_MENTION", "true").lower() in (
    "1", "true", "yes", "on"
)
MENTION_NAMES = [
    x.strip() for x in os.getenv("BOT_MENTION_NAMES", "小汇助手,小汇").split(",") if x.strip()
]
HISTORY_TURNS = int(os.getenv("BOT_HISTORY_TURNS", "3"))
PORTAL_TIMEOUT = float(os.getenv("BOT_PORTAL_TIMEOUT", "180"))

MODE_LABELS = {
    "agent": "智能体",
    "portal": "基于门户数据",
    "portal-partial": "基于门户数据 + 通用补充",
    "portal-miss": "门户数据未命中 · 通用回答",
    "general": "通用回答",
}

HELP_HINTS = (
    "帮助", "help", "你会什么", "能做什么", "有什么功能", "能力清单",
    "支持哪些", "使用说明", "数据源", "数据库有哪些",
)
CAPABILITY_CATEGORIES = (
    ("运营决策", "decision"),
    ("产品与销售", "product"),
    ("成本与利润", "profit"),
    ("数据质量", "quality"),
    ("基础资料", "basic"),
    ("系统监控", "monitor"),
    ("领星接口", "lingxing"),
    ("门户检索", "portal"),
    ("通用问答", "general"),
)


# ---------------------------------------------------------------------------
# 飞书 API
# ---------------------------------------------------------------------------
class Feishu:
    def __init__(self, app_id: str, app_secret: str) -> None:
        self.app_id = app_id
        self.app_secret = app_secret
        self._token: Optional[str] = None
        self._token_exp = 0.0
        self._lock = threading.Lock()

    def token(self, force: bool = False) -> str:
        with self._lock:
            if not force and self._token and time.time() < self._token_exp - 120:
                return self._token
            resp = requests.post(
                f"{FEISHU_BASE}/auth/v3/tenant_access_token/internal",
                json={"app_id": self.app_id, "app_secret": self.app_secret},
                timeout=10,
            )
            data = resp.json()
            if data.get("code") != 0:
                raise RuntimeError(
                    f"获取 tenant_access_token 失败: {data.get('msg')} (code={data.get('code')})"
                )
            self._token = data["tenant_access_token"]
            self._token_exp = time.time() + int(data.get("expire", 7200))
            return self._token

    def bot_info(self) -> dict:
        resp = requests.get(
            f"{FEISHU_BASE}/bot/v3/info",
            headers={"Authorization": f"Bearer {self.token()}"},
            timeout=10,
        ).json()
        if resp.get("code") != 0:
            raise RuntimeError(f"获取机器人信息失败: {resp.get('msg')}")
        return resp.get("bot") or {}

    def send_text(self, chat_id: str, text: str) -> None:
        """发送纯文本消息；超长自动分片。"""
        for chunk in _split_text(text, 3000):
            resp = requests.post(
                f"{FEISHU_BASE}/im/v1/messages",
                params={"receive_id_type": "chat_id"},
                headers={
                    "Authorization": f"Bearer {self.token()}",
                    "Content-Type": "application/json; charset=utf-8",
                },
                json={
                    "receive_id": chat_id,
                    "msg_type": "text",
                    "content": json.dumps({"text": chunk}, ensure_ascii=False),
                },
                timeout=15,
            ).json()
            if resp.get("code") != 0:
                raise RuntimeError(f"发送消息失败: {resp.get('msg')} (code={resp.get('code')})")

    def send_card(self, chat_id: str, card: dict) -> str:
        """发送消息卡片，返回 message_id（用于后续原地更新）。"""
        resp = requests.post(
            f"{FEISHU_BASE}/im/v1/messages",
            params={"receive_id_type": "chat_id"},
            headers={
                "Authorization": f"Bearer {self.token()}",
                "Content-Type": "application/json; charset=utf-8",
            },
            json={
                "receive_id": chat_id,
                "msg_type": "interactive",
                "content": json.dumps(card, ensure_ascii=False),
            },
            timeout=15,
        ).json()
        if resp.get("code") != 0:
            raise RuntimeError(
                f"发送卡片失败: {resp.get('msg')} (code={resp.get('code')})"
            )
        return (resp.get("data") or {}).get("message_id") or ""

    def update_card(self, message_id: str, card: dict) -> bool:
        """原地更新卡片；成功返回 True。"""
        if not message_id:
            return False
        try:
            resp = requests.patch(
                f"{FEISHU_BASE}/im/v1/messages/{message_id}",
                headers={
                    "Authorization": f"Bearer {self.token()}",
                    "Content-Type": "application/json; charset=utf-8",
                },
                json={"content": json.dumps(card, ensure_ascii=False)},
                timeout=15,
            ).json()
        except Exception as e:
            log.warning("update_card request failed: %s", e)
            return False
        if resp.get("code") != 0:
            log.warning(
                "update_card failed: %s (code=%s)", resp.get("msg"), resp.get("code")
            )
            return False
        return True

    def add_reaction(self, message_id: str, emoji: str = "OK") -> None:
        """给用户消息点个表情，作为"已收到，正在处理"的即时反馈。"""
        if not message_id:
            return
        try:
            requests.post(
                f"{FEISHU_BASE}/im/v1/messages/{message_id}/reactions",
                headers={
                    "Authorization": f"Bearer {self.token()}",
                    "Content-Type": "application/json; charset=utf-8",
                },
                json={"reaction_type": {"emoji_type": emoji}},
                timeout=10,
            )
        except Exception as e:  # 表情失败不影响主流程
            log.warning("add_reaction failed: %s", e)

    def upload_file(
        self,
        filename: str,
        content: str,
        content_type: str = "text/plain; charset=utf-8",
    ) -> str:
        """上传 UTF-8 文本文件，返回飞书 file_key。"""
        raw = content.encode("utf-8")
        resp = requests.post(
            f"{FEISHU_BASE}/im/v1/files",
            headers={"Authorization": f"Bearer {self.token()}"},
            data={
                "file_type": "stream",
                "file_name": filename,
            },
            files={
                "file": (
                    filename,
                    raw,
                    content_type,
                ),
            },
            timeout=30,
        ).json()
        if resp.get("code") != 0:
            raise RuntimeError(
                f"上传身份名单文件失败: {resp.get('msg')} "
                f"(code={resp.get('code')})"
            )
        file_key = str((resp.get("data") or {}).get("file_key") or "")
        if not file_key:
            raise RuntimeError("上传身份名单文件失败：响应缺少 file_key")
        return file_key

    def send_file(self, chat_id: str, file_key: str) -> None:
        if not chat_id or not file_key:
            raise ValueError("缺少 chat_id 或 file_key")
        resp = requests.post(
            f"{FEISHU_BASE}/im/v1/messages",
            params={"receive_id_type": "chat_id"},
            headers={
                "Authorization": f"Bearer {self.token()}",
                "Content-Type": "application/json; charset=utf-8",
            },
            json={
                "receive_id": chat_id,
                "msg_type": "file",
                "content": json.dumps(
                    {"file_key": file_key},
                    ensure_ascii=False,
                ),
            },
            timeout=20,
        ).json()
        if resp.get("code") != 0:
            raise RuntimeError(
                f"发送身份名单文件失败: {resp.get('msg')} "
                f"(code={resp.get('code')})"
            )


# ---------------------------------------------------------------------------
# 门户 API
# ---------------------------------------------------------------------------
class Portal:
    def __init__(
        self,
        base: str,
        username: str,
        password: str,
        tenant_id: str = "",
        tenant_code: str = "",
    ) -> None:
        self.base = base
        self.username = username
        self.password = password
        self.tenant_id = int(tenant_id) if tenant_id.isdigit() else None
        if tenant_id and self.tenant_id is None:
            raise ValueError("PORTAL_TENANT_ID 必须是数字")
        self.tenant_code = tenant_code
        self.active_tenant_id: Optional[int] = None
        self._token: Optional[str] = None
        self._lock = threading.Lock()

    def login(self) -> str:
        with self._lock:
            resp = requests.post(
                f"{self.base}/api/auth/login",
                json={"username": self.username, "password": self.password},
                timeout=15,
            )
            if resp.status_code != 200:
                raise RuntimeError(
                    f"门户服务账号登录失败（HTTP {resp.status_code}）：{resp.text[:200]}"
                )
            data = resp.json()
            token = str(data.get("access_token") or "")
            if token:
                self._token = token
                tenant = data.get("tenant_id")
                self.active_tenant_id = int(tenant) if tenant is not None else None
                return self._token

            # 服务账号属于多个租户时，门户先返回租户选择票据，不直接签发 JWT。
            if not data.get("requires_tenant_selection"):
                raise RuntimeError("门户登录响应缺少 access_token")

            ticket = str(data.get("tenant_ticket") or "")
            tenants = [
                item for item in (data.get("tenants") or []) if isinstance(item, dict)
            ]
            if not ticket or not tenants:
                raise RuntimeError("门户登录要求选择租户，但未返回有效租户列表")

            selected = self._choose_tenant(tenants)
            selected_id = int(selected["tenant_id"])
            selected_resp = requests.post(
                f"{self.base}/api/auth/select-tenant",
                params={"ticket": ticket, "tenant_id": selected_id},
                timeout=15,
            )
            if selected_resp.status_code != 200:
                raise RuntimeError(
                    "门户租户选择失败"
                    f"（HTTP {selected_resp.status_code}）：{selected_resp.text[:200]}"
                )

            selected_data = selected_resp.json()
            self._token = str(selected_data.get("access_token") or "")
            if not self._token:
                raise RuntimeError(
                    f"门户租户 {selected_id} 登录响应缺少 access_token"
                )
            self.active_tenant_id = selected_id
            log.info("portal tenant selected: tenant_id=%s", selected_id)
            return self._token

    def _choose_tenant(self, tenants: list[dict]) -> dict:
        if self.tenant_id is not None:
            for tenant in tenants:
                if int(tenant.get("tenant_id") or 0) == self.tenant_id:
                    return tenant
            raise RuntimeError(f"门户服务账号不属于指定租户 {self.tenant_id}")
        if self.tenant_code:
            for tenant in tenants:
                if str(tenant.get("tenant_code") or "") == self.tenant_code:
                    return tenant
            raise RuntimeError(f"门户服务账号不属于指定租户 {self.tenant_code}")
        for tenant in tenants:
            if tenant.get("is_default"):
                return tenant
        return tenants[0]

    def token(self, force: bool = False) -> str:
        if force or not self._token:
            return self.login()
        return self._token

    def ask(self, question: str, history: list[dict]) -> dict:
        """调用门户流式问答，聚合为最终结果。"""
        last_err: Optional[Exception] = None
        for attempt in (0, 1):
            token = self.token(force=attempt == 1)
            try:
                with requests.post(
                    f"{self.base}/api/search/llm/stream",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                    },
                    json={"q": question, "mode": "auto", "history": history},
                    timeout=(10, PORTAL_TIMEOUT),
                    stream=True,
                ) as resp:
                    if resp.status_code == 401 and attempt == 0:
                        last_err = RuntimeError("门户登录已过期")
                        continue
                    if resp.status_code != 200:
                        raise RuntimeError(
                            f"门户问答失败（HTTP {resp.status_code}）：{resp.text[:200]}"
                        )

                    answer_parts: list[str] = []
                    analysis: list[dict] = []
                    tool_results: list[dict] = []
                    mode = ""
                    for raw in resp.iter_lines(decode_unicode=True):
                        if not raw:
                            continue
                        try:
                            evt = json.loads(raw)
                        except json.JSONDecodeError:
                            continue
                        etype = evt.get("type")
                        if etype == "delta":
                            answer_parts.append(evt.get("text") or "")
                        elif etype == "results":
                            analysis = evt.get("analysis") or []
                            tool_results = evt.get("tool_results") or []
                        elif etype == "done":
                            return {
                                "answer": evt.get("answer") or "".join(answer_parts),
                                "analysis": analysis,
                                "tool_results": tool_results,
                                "mode": evt.get("answer_mode") or mode,
                                "error": evt.get("llm_error") or None,
                            }
                        elif etype == "error":
                            raise RuntimeError(evt.get("message") or "门户问答异常")
                    return {
                        "answer": "".join(answer_parts),
                        "analysis": analysis,
                        "tool_results": tool_results,
                        "mode": mode,
                        "error": None if answer_parts else "AI 未返回内容",
                    }
            except requests.RequestException as e:
                last_err = e
                if attempt == 0:
                    time.sleep(1)
                    continue
                raise RuntimeError(f"连接门户失败: {e}") from e
        raise RuntimeError(str(last_err or "门户问答失败"))

    def ask_agent(
        self,
        question: str,
        history: list[dict],
        client_context: Optional[dict] = None,
    ) -> dict:
        """调用与网页版完全相同的流式智能体，并聚合为飞书结果。"""
        last_err: Optional[Exception] = None
        for attempt in (0, 1):
            token = self.token(force=attempt == 1)
            try:
                with requests.post(
                    f"{self.base}/api/search/agent/stream",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                        "Accept": "application/x-ndjson",
                    },
                    json={
                        "q": question,
                        "history": history,
                        **({"client": client_context} if client_context else {}),
                    },
                    timeout=(10, PORTAL_TIMEOUT),
                    stream=True,
                ) as resp:
                    if resp.status_code == 401 and attempt == 0:
                        last_err = RuntimeError("门户登录已过期")
                        continue
                    if resp.status_code != 200:
                        raise RuntimeError(
                            f"门户智能体失败（HTTP {resp.status_code}）："
                            f"{resp.text[:200]}"
                        )
                    answer_parts: list[str] = []
                    tool_results: list[dict] = []
                    trace: list[dict] = []
                    mode = "agent"
                    for raw in resp.iter_lines(decode_unicode=True):
                        if not raw:
                            continue
                        try:
                            evt = json.loads(raw)
                        except json.JSONDecodeError:
                            continue
                        etype = evt.get("type")
                        if etype == "results":
                            tool_results = evt.get("tool_results") or tool_results
                            trace = evt.get("trace") or trace
                        elif etype == "delta":
                            answer_parts.append(evt.get("text") or "")
                        elif etype == "done":
                            answer = (
                                evt.get("answer") or "".join(answer_parts)
                            ).strip()
                            return {
                                "answer": answer,
                                "tool_results": (
                                    evt.get("tool_results") or tool_results
                                ),
                                "trace": evt.get("trace") or trace,
                                "mode": evt.get("answer_mode") or mode,
                                "error": None if answer else "智能体未返回内容",
                            }
                        elif etype == "error":
                            raise RuntimeError(
                                evt.get("message") or "门户智能体异常"
                            )
                    answer = "".join(answer_parts).strip()
                    return {
                        "answer": answer,
                        "tool_results": tool_results,
                        "trace": trace,
                        "mode": mode,
                        "error": None if answer else "智能体未返回内容",
                    }
            except requests.RequestException as e:
                last_err = e
                if attempt == 0:
                    continue
                raise RuntimeError(f"连接门户智能体失败: {e}") from e
        raise RuntimeError(str(last_err or "门户智能体调用失败"))

    def capabilities(self, category: Optional[str] = None) -> dict:
        """拉取能力清单（分类 + 示例 + 数据源状态）。"""
        params = {"category": category} if category else None
        for attempt in (0, 1):
            token = self.token(force=attempt == 1)
            try:
                resp = requests.get(
                    f"{self.base}/api/search/capabilities",
                    headers={"Authorization": f"Bearer {token}"},
                    params=params,
                    timeout=20,
                )
            except requests.RequestException as e:
                if attempt == 0:
                    continue
                raise RuntimeError(f"连接门户失败: {e}") from e
            if resp.status_code == 401 and attempt == 0:
                continue
            if resp.status_code != 200:
                raise RuntimeError(
                    f"能力清单获取失败（HTTP {resp.status_code}）：{resp.text[:160]}"
                )
            return resp.json()
        raise RuntimeError("能力清单获取失败")


# ---------------------------------------------------------------------------
# 会话与消息处理
# ---------------------------------------------------------------------------
_sessions: dict[str, deque] = {}
_sessions_lock = threading.Lock()
_seen: "OrderedDict[str, float]" = OrderedDict()
_seen_lock = threading.Lock()


def _mark_seen(message_id: str) -> bool:
    """同一消息只处理一次（长连接重连时可能重复投递）。"""
    if not message_id:
        return True
    with _seen_lock:
        if message_id in _seen:
            return False
        _seen[message_id] = time.time()
        if len(_seen) > 1000:
            _seen.popitem(last=False)
    return True


def _session_key(chat_id: str, sender_id: str) -> str:
    return f"{chat_id}:{sender_id}"


def _history(key: str) -> list[dict]:
    with _sessions_lock:
        return list(_sessions.get(key, []))


def _push_turn(key: str, question: str, answer: str) -> None:
    with _sessions_lock:
        dq = _sessions.setdefault(key, deque(maxlen=HISTORY_TURNS * 2))
        dq.append({"role": "user", "content": question[:1000]})
        dq.append({"role": "assistant", "content": answer[:2000]})


def _clear_session(key: str) -> None:
    with _sessions_lock:
        _sessions.pop(key, None)


def _split_text(text: str, size: int) -> list[str]:
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= size:
        return [text]
    chunks: list[str] = []
    while text:
        chunks.append(text[:size])
        text = text[size:]
    return chunks


def _normalize_mention_value(value: str) -> str:
    text = unicodedata.normalize("NFKC", str(value or ""))
    text = re.sub(r"[\u200b-\u200f\ufeff]", "", text)
    return re.sub(r"\s+", "", text).casefold()


def _mention_aliases() -> list[str]:
    names = [*MENTION_NAMES]
    if BOT_NAME:
        names.append(BOT_NAME)
    return sorted(
        {name.strip() for name in names if name and name.strip()},
        key=len,
        reverse=True,
    )


def _extract_text(msg) -> str:
    try:
        content = json.loads(msg.content or "{}")
    except (json.JSONDecodeError, TypeError):
        content = {}
    text = content.get("text", "") if isinstance(content, dict) else ""
    # 去掉 @_user_1 之类的占位符
    text = re.sub(r"@_user_\d+", " ", text)
    text = re.sub(r"<at[^>]*>.*?</at>", " ", text)
    for name in _mention_aliases():
        text = text.replace(f"@{name}", " ")
    return re.sub(r"\s+", " ", text).strip()


def _is_bot_mentioned(msg, bot_open_id: str) -> bool:
    aliases = {
        _normalize_mention_value(name)
        for name in _mention_aliases()
        if _normalize_mention_value(name)
    }
    for m in msg.mentions or []:
        open_id = m.id.open_id if getattr(m, "id", None) else ""
        if open_id and open_id == bot_open_id:
            return True
        mention_name = _normalize_mention_value(getattr(m, "name", "") or "")
        if mention_name and mention_name in aliases:
            return True
    # 某些飞书事件版本只保留 mention 名称，或名称含零宽字符/全半角差异。
    # 如果消息正文直接包含 @机器人名称，也视为真实提及。
    try:
        content = json.loads(msg.content or "{}")
        text = str(content.get("text") or "") if isinstance(content, dict) else ""
    except (json.JSONDecodeError, TypeError):
        text = ""
    normalized_text = _normalize_mention_value(text)
    for alias in aliases:
        if f"@{alias}" in normalized_text:
            return True
    return False


def _is_help(question: str) -> bool:
    q = (question or "").strip().lower()
    if not q or len(q) > 60:
        return False
    # 具体接口/参数问题交给 AI 意图分析，不能拦截成通用能力清单
    if any(w in q for w in ("接口", "api", "参数", "传参", "怎么用", "怎么调用")):
        return False
    return q in ("help", "/help") or any(h in q for h in HELP_HINTS)


def _help_category(question: str) -> Optional[str]:
    for name, key in CAPABILITY_CATEGORIES:
        if name in question:
            return key
    return None


def _identity_help_text() -> str:
    return (
        "身份采集管理命令（群里 @ 小汇可唤醒管理卡片，其余命令请私聊）：\n"
        "1. 发送身份卡：身份采集启动 <群ID> <令牌> [批次ID]\n"
        "   指定机器人：身份采集启动 <机器人名称> <群ID> <令牌> [批次ID]\n"
        "   表单方式：身份管理卡片\n"
        "2. 群聊管理表单：群聊管理卡片\n"
        "3. 机器人管理表单：机器人管理卡片\n"
        "4. 身份认证表单：身份认证卡片\n"
        "5. 管理员全部机器人认证：管理员认证卡片\n"
        "6. 群成员收集：群成员收集卡片\n"
        "7. 使用身份认证：使用身份认证 <令牌> <1d|1w|1m|1y> [open_id或姓名]\n"
        "8. 管理员直接认证：管理员认证 <永久令牌> <管理密码> [1d|1w|1m|1y] [open_id或姓名]\n"
        "9. 审核回复：<申请ID> 审核通过\n"
        "10. 导出已采集名单：身份名单 <令牌> [群ID] [txt|json]\n"
        "11. 添加白名单：身份白名单添加 <令牌> <群ID> [备注]\n"
        "12. 修改白名单名称：身份白名单修改 <令牌> <群ID> <备注>\n"
        "13. 移除白名单：身份白名单移除 <令牌> <群ID>\n"
        "14. 查看白名单：身份白名单列表 <令牌>\n"
        "15. 申请临时令牌：申请临时令牌 <永久令牌> <1h|4h|1d|7d>\n"
        "16. 更换永久令牌：更换永久令牌 <原永久令牌> <管理密码>\n"
        "17. 二次确认：确认更换永久令牌 <管理密码>\n"
        "18. 机器人列表：机器人列表 <令牌>\n"
        "19. 启用机器人监听：机器人启用 <令牌> <机器人名称>\n"
        "20. 本帮助：身份帮助\n\n"
        "临时令牌可用于身份采集、名单、白名单和员工查询，"
        "但不能申请新令牌或更换永久令牌。\n"
        "永久令牌更换申请 30 分钟内有效；超时自动失效。"
        "身份名单始终以 TXT/JSON 附件返回，聊天正文不展开 open_id。"
        "表单令牌可留空，系统会自动核验当前飞书身份的认证有效期。"
    )


def _identity_token_valid(token: str, permanent: bool = False) -> bool:
    return (
        identity_service.authenticate_token(token, require_permanent=permanent)
        is not None
    )


def _run_identity_command(
    command: str,
    parts: list[str],
    chat_id: str,
    sender_id: str,
) -> None:
    try:
        if command == "身份管理卡片":
            identity_service.send_management_card(chat_id)
            feishu.send_text(
                chat_id,
                "身份管理表单已发送，请填写机器人、群 ID、令牌等参数后提交。",
            )
            return
        if command == "群聊管理卡片":
            identity_service.send_group_management_card(chat_id)
            feishu.send_text(
                chat_id,
                "群聊管理表单已发送，请填写群 ID、令牌和群名称后提交。",
            )
            return
        if command == "机器人管理卡片":
            identity_service.send_robot_management_card(chat_id)
            feishu.send_text(
                chat_id,
                "机器人管理表单已发送，可查看机器人列表或启用监听。",
            )
            return
        if command == "身份认证卡片":
            identity_service.send_identity_auth_card(chat_id)
            feishu.send_text(
                chat_id,
                "身份认证表单已发送。用户身份留空时会自动使用你的 open_id。",
            )
            return
        if command == "管理员认证卡片":
            identity_service.send_admin_auth_card(chat_id)
            feishu.send_text(
                chat_id,
                "管理员认证表单已发送：选择有效期后认证全部机器人。",
            )
            return
        if command == "群成员收集卡片":
            identity_service.send_group_member_collection_card(chat_id)
            feishu.send_text(
                chat_id,
                "群成员收集表单已发送，请选择机器人、群聊和格式。",
            )
            return
        if len(parts) < 2:
            raise RuntimeError("命令参数不足")
        if command == "身份采集启动":
            if len(parts) < 3:
                raise RuntimeError(
                    "格式：身份采集启动 [机器人名称] <群ID> <令牌> [批次ID]"
                )
            if parts[1].strip().startswith("oc_"):
                bot_name = ""
                target_chat_id = parts[1].strip()
                provided_token = parts[2].strip()
                campaign_index = 3
            else:
                if len(parts) < 4:
                    raise RuntimeError(
                        "指定机器人格式：身份采集启动 <机器人名称> "
                        "<群ID> <令牌> [批次ID]"
                    )
                bot_name = parts[1].strip()
                target_chat_id = parts[2].strip()
                provided_token = parts[3].strip()
                campaign_index = 4
            campaign_id = (
                parts[campaign_index].strip()
                if len(parts) > campaign_index
                else identity_service.config.campaign_id
            )
            if not _identity_token_valid(provided_token):
                raise RuntimeError("令牌无效")
            if not identity_service.is_chat_allowed(target_chat_id):
                raise RuntimeError("该群未加入身份采集白名单")
            message_id = identity_service.send_identity_card(
                target_chat_id,
                campaign_id,
                bot_name,
            )
            feishu.send_text(
                chat_id,
                f"身份确认卡片已发送。\n"
                f"机器人：{bot_name or identity_service.config.default_bot_name}\n"
                f"群ID：{target_chat_id}\n"
                f"批次：{campaign_id}\n消息ID：{message_id or '—'}",
            )
            return

        if command == "身份名单":
            provided_token = parts[1].strip()
            if not _identity_token_valid(provided_token):
                raise RuntimeError("令牌无效")
            scope_arg = parts[2].strip() if len(parts) > 2 else ""
            if scope_arg.lower() in ("txt", "json"):
                target_chat_id = ""
                export_format = scope_arg.lower()
            else:
                target_chat_id = (
                    "" if scope_arg.lower() in ("", "all") else scope_arg
                )
                export_format = (
                    parts[3].strip().lower()
                    if len(parts) > 3
                    else "txt"
                )
            if export_format not in ("txt", "json"):
                raise RuntimeError("名单格式只支持 txt 或 json")
            rows = identity_service.identities_with_bot_names()
            if target_chat_id:
                rows = [
                    row for row in rows if row.get("chat_id") == target_chat_id
                ]
            if not rows:
                feishu.send_text(chat_id, "系统中暂无已采集的飞书身份。")
                return
            filename, content, content_type = build_identity_export(
                rows,
                target_chat_id,
                export_format,
            )
            file_key = feishu.upload_file(filename, content, content_type)
            feishu.send_file(chat_id, file_key)
            feishu.send_text(
                chat_id,
                f"已导出 {len(rows)} 人的完整飞书身份名单（{export_format.upper()}）。\n"
                f"文件名：{filename}\n"
                "文件包含 open_id、姓名、群ID、批次和确认时间。",
            )
            return

        if command in ("身份白名单添加", "身份白名单修改"):
            if len(parts) < 3:
                raise RuntimeError(
                    "格式：身份白名单添加 <令牌> <群ID> [备注]；"
                    "修改：身份白名单修改 <令牌> <群ID> <备注>"
                )
            provided_token = parts[1].strip()
            target_chat_id = parts[2].strip()
            label = parts[3].strip() if len(parts) > 3 else ""
            if command == "身份白名单修改" and not label:
                raise RuntimeError(
                    "格式：身份白名单修改 <令牌> <群ID> <备注>"
                )
            if not _identity_token_valid(provided_token):
                raise RuntimeError("令牌无效")
            result = identity_service.add_chat_whitelist(
                [target_chat_id],
                label,
            )
            feishu.send_text(
                chat_id,
                f"白名单已更新。\n群ID：{target_chat_id}\n"
                f"新增：{result['added']}；更新名称：{result['updated']}；"
                f"未变化：{result['existing']}\n"
                f"当前白名单数量：{len(identity_service.whitelist.chat_ids())}",
            )
            return

        if command == "身份白名单移除":
            if len(parts) < 3:
                raise RuntimeError("格式：身份白名单移除 <令牌> <群ID>")
            provided_token = parts[1].strip()
            target_chat_id = parts[2].strip()
            if not _identity_token_valid(provided_token):
                raise RuntimeError("令牌无效")
            result = identity_service.remove_chat_whitelist([target_chat_id])
            feishu.send_text(
                chat_id,
                f"白名单已更新。\n群ID：{target_chat_id}\n"
                f"移除：{result['removed']}",
            )
            return

        if command == "身份白名单列表":
            provided_token = parts[1].strip()
            if not _identity_token_valid(provided_token):
                raise RuntimeError("令牌无效")
            entries = identity_service.list_chat_whitelist()["entries"]
            if not entries:
                feishu.send_text(chat_id, "当前身份采集白名单为空。")
                return
            lines = [f"当前白名单共 {len(entries)} 项："]
            for entry in entries:
                source = "环境变量" if entry["source"] == "environment" else "在线添加"
                suffix = f" | {entry.get('label')}" if entry.get("label") else ""
                lines.append(f"- {entry['chat_id']} | {source}{suffix}")
            feishu.send_text(chat_id, "\n".join(lines))
            return

        if command == "申请临时令牌":
            if len(parts) < 3:
                raise RuntimeError(
                    "格式：申请临时令牌 <永久令牌> <1h|4h|1d|7d>"
                )
            result = identity_service.issue_temporary_token(
                parts[1].strip(),
                parts[2].strip(),
            )
            feishu.send_text(
                chat_id,
                "临时令牌已生成（仅显示一次，请妥善保存）：\n"
                f"{result['token']}\n"
                f"时长：{result['ttl']}\n"
                f"到期时间：{result['expires_at']}\n"
                "临时令牌不能申请新令牌或更换永久令牌。",
            )
            return

        if command == "更换永久令牌":
            if len(parts) < 3:
                raise RuntimeError(
                    "格式：更换永久令牌 <原永久令牌> <管理密码>"
                )
            result = identity_service.prepare_permanent_token_change(
                parts[1].strip(),
                parts[2],
                chat_id,
                sender_id,
            )
            feishu.send_text(
                chat_id,
                "原永久令牌和管理密码验证通过。\n"
                "请在 30 分钟内私聊发送：\n"
                "确认更换永久令牌 <管理密码>\n"
                f"确认截止：{result['expires_at']}\n"
                "超时未确认将自动失效，旧令牌暂不变更。",
            )
            return

        if command == "确认更换永久令牌":
            if len(parts) < 2:
                raise RuntimeError("格式：确认更换永久令牌 <管理密码>")
            result = identity_service.confirm_permanent_token_change(
                parts[1],
                chat_id,
                sender_id,
            )
            feishu.send_text(
                chat_id,
                "永久令牌已更换成功。\n"
                f"新永久令牌（仅显示一次）：\n{result['token']}\n"
                f"已同时失效临时令牌：{result['invalidated_temporary_tokens']} 个\n"
                "旧永久令牌和原临时令牌现已全部失效。",
            )
            return

        if command == "使用身份认证":
            if len(parts) < 3:
                raise RuntimeError(
                    "格式：使用身份认证 <令牌> <1d|1w|1m|1y> [open_id或姓名]"
                )
            request = identity_service.submit_identity_authorization(
                parts[1].strip(),
                sender_id,
                parts[2].strip(),
                parts[3].strip() if len(parts) > 3 else "",
            )
            feishu.send_text(
                chat_id,
                f"身份认证申请已提交。\n申请ID：{request['id']}\n"
                f"机器人：{request['bot_name']}\n"
                f"身份：{request.get('employee_name') or request['open_id']}\n"
                f"有效期：{validity_label(request['validity'])}\n"
                "状态：待审核",
            )
            return

        if command == "管理员认证":
            if len(parts) < 3:
                raise RuntimeError(
                    "格式：管理员认证 <永久令牌> <管理密码> "
                    "[1d|1w|1m|1y] [open_id或姓名]"
                )
            validity = "1m"
            user_identity = ""
            if len(parts) > 3:
                if parts[3].strip() in (
                    "1d", "1w", "1m", "1y",
                    "1天", "一天", "一周", "7天",
                    "一个月", "30天", "一年", "365天",
                ):
                    validity = parts[3].strip()
                    user_identity = parts[4].strip() if len(parts) > 4 else ""
                else:
                    user_identity = parts[3].strip()
            request = identity_service.direct_authorize_identity(
                parts[1].strip(),
                parts[2],
                sender_id,
                validity,
                user_identity,
            )
            feishu.send_text(
                chat_id,
                f"管理员身份认证成功。\n申请ID：{request['id']}\n"
                f"机器人：{request['bot_name']}\n"
                f"身份：{request.get('employee_name') or request['open_id']}\n"
                f"有效期：{validity_label(request['validity'])}\n"
                f"到期时间：{request['expires_at']}",
            )
            return

        if command == "身份认证待审核":
            if len(parts) < 2:
                raise RuntimeError("格式：身份认证待审核 <管理密码>")
            if not identity_service.verify_admin_password(parts[1]):
                raise PermissionError("管理密码错误")
            pending = identity_service.authorization.list_requests("PENDING")
            if not pending:
                feishu.send_text(chat_id, "当前没有待审核的身份认证申请。")
                return
            lines = [f"待审核身份认证共 {len(pending)} 条："]
            for row in pending:
                lines.append(
                    f"- {row['id']} | "
                    f"{row.get('employee_name') or row.get('user_identity') or '未命名'} | "
                    f"{row.get('bot_name') or ''} | "
                    f"{validity_label(str(row.get('validity') or ''))} | "
                    f"{row.get('requested_at') or ''}"
                )
            feishu.send_text(chat_id, "\n".join(lines))
            return

        if command == "通过身份认证":
            if len(parts) < 3:
                raise RuntimeError("格式：通过身份认证 <管理密码> <申请ID>")
            approved = identity_service.approve_identity_authorization(
                parts[2].strip(),
                parts[1],
                sender_id,
            )
            feishu.send_text(
                chat_id,
                f"身份认证已通过。\n申请ID：{approved['id']}\n"
                f"到期时间：{approved['expires_at']}",
            )
            return

        if command == "机器人列表":
            provided_token = parts[1].strip()
            if not _identity_token_valid(provided_token):
                raise RuntimeError("令牌无效")
            data = identity_service.list_bots()
            if not data.get("bots"):
                raise RuntimeError("机器人注册表为空")
            lines = [f"可用机器人共 {len(data['bots'])} 个："]
            for bot in data["bots"]:
                active = bot.get("active")
                lines.append(
                    f"- {bot['name']} | {bot['app_id']} | "
                    f"Secret:{'已配置' if bot['app_secret_configured'] else '缺失'} | "
                    f"OpenID:{'已配置' if bot['open_id_configured'] else '未配置'} | "
                    f"监听:{'已启用' if active else '未启用'}"
                )
            if data.get("credentials_api_error"):
                lines.append(f"凭据接口提示：{data['credentials_api_error']}")
            feishu.send_text(chat_id, "\n".join(lines))
            return

        if command == "机器人启用":
            if len(parts) < 3:
                raise RuntimeError("格式：机器人启用 <令牌> <机器人名称>")
            provided_token = parts[1].strip()
            bot_name = parts[2].strip()
            if not _identity_token_valid(provided_token):
                raise RuntimeError("令牌无效")
            bot = identity_service.registry.get(name=bot_name)
            if bot is None:
                raise RuntimeError(f"机器人不存在：{bot_name}")
            if bot.app_id == APP_ID:
                message = f"{bot.name} 是当前主机器人，监听已启用。"
            else:
                result = identity_service.start_bot_listener(bot.name)
                message = result["message"]
            feishu.send_text(chat_id, message)
            return
    except Exception as exc:
        feishu.send_text(chat_id, f"身份管理命令失败：{exc}")


def _handle_identity_command(
    question: str,
    chat_id: str,
    sender_id: str,
    chat_type: str,
) -> bool:
    text = question.strip()
    if text in ("身份帮助", "OpenID帮助", "OPENID帮助"):
        threading.Thread(
            target=feishu.send_text,
            args=(chat_id, _identity_help_text()),
            daemon=True,
        ).start()
        return True
    if not any(
        text.startswith(prefix)
        for prefix in (
            "身份采集启动",
            "身份管理卡片",
            "群聊管理卡片",
            "机器人管理卡片",
            "身份认证卡片",
            "管理员认证卡片",
            "群成员收集卡片",
            "使用身份认证",
            "管理员认证",
            "身份认证待审核",
            "通过身份认证",
            "身份名单",
            "身份白名单添加",
            "身份白名单修改",
            "身份白名单移除",
            "身份白名单列表",
            "申请临时令牌",
            "更换永久令牌",
            "确认更换永久令牌",
            "机器人列表",
            "机器人启用",
        )
    ):
        return False
    parts = text.split()
    group_card_commands = {
        "身份管理卡片",
        "群聊管理卡片",
        "机器人管理卡片",
        "身份认证卡片",
        "群成员收集卡片",
    }
    if chat_type != "p2p":
        if parts and parts[0] in group_card_commands:
            threading.Thread(
                target=_run_identity_command,
                args=(parts[0], parts, chat_id, sender_id),
                daemon=True,
            ).start()
            return True
        threading.Thread(
            target=feishu.send_text,
            args=(
                chat_id,
                "该身份管理命令请私聊发送；群里可唤醒四张管理卡片。",
            ),
            daemon=True,
        ).start()
        return True
    protected_commands = {
        "身份采集启动",
        "身份名单",
        "身份白名单添加",
        "身份白名单修改",
        "身份白名单移除",
        "身份白名单列表",
        "申请临时令牌",
        "更换永久令牌",
        "确认更换永久令牌",
        "机器人列表",
        "机器人启用",
        "管理员认证",
        "身份认证待审核",
        "通过身份认证",
    }
    if (
        parts
        and parts[0] in protected_commands
        and not identity_service.is_superadmin(sender_id, APP_ID)
        and not (
            parts[0] == "管理员认证"
            and identity_service.get_superadmin() is None
        )
    ):
        feishu.send_text(chat_id, "仅唯一超管可以执行该身份管理操作。")
        return True
    threading.Thread(
        target=_run_identity_command,
        args=(parts[0], parts, chat_id, sender_id),
        daemon=True,
    ).start()
    return True


def _handle_superadmin_auth_approval(
    question: str,
    chat_id: str,
    sender_id: str,
) -> bool:
    match = re.fullmatch(
        r"\s*(\S+)\s+(审核通过|通过)\s*",
        question or "",
    )
    if not match:
        return False
    if not identity_service.is_superadmin(sender_id, APP_ID):
        return False
    try:
        approved = identity_service.approve_identity_authorization_as_superadmin(
            match.group(1).strip(),
            sender_id,
        )
        feishu.send_text(
            chat_id,
            f"身份认证已通过。\n申请ID：{approved['id']}\n"
            f"身份：{approved.get('employee_name') or approved.get('open_id')}\n"
            f"到期时间：{approved['expires_at']}",
        )
    except Exception as exc:
        feishu.send_text(chat_id, f"身份认证审核失败：{exc}")
    return True


def _format_reply(result: dict) -> str:
    label = MODE_LABELS.get(result.get("mode") or "", "AI 回答")
    body = (result.get("answer") or "").strip()
    parts = [f"【小汇 · {label}】", body or "这次没有生成回答，请换个说法再试。"]

    if result.get("error"):
        parts.append(f"\n提示：{result['error']}")

    analysis = result.get("analysis") or []
    if analysis:
        lines = ["", "经营数据"]
        for it in analysis:
            gp = it.get("gross_profit")
            gm = it.get("gross_margin_pct")
            units = it.get("units")
            lines.append(
                f"- {it.get('asin')}《{it.get('product_name') or '未命名'}》"
                f"  {it.get('period') or it.get('period_label') or ''}"
            )
            lines.append(
                "  毛利润 "
                + (f"¥{gp:.2f}" if gp is not None else "—")
                + " ｜ 毛利率 "
                + (f"{gm:.2f}%" if gm is not None else "—")
                + " ｜ 销量 "
                + (str(units) if units is not None else "—")
            )
        parts.append("\n".join(lines))

    tool_results = result.get("tool_results") or []
    if tool_results:
        parts.append("\n补货决策数据")
        for tr in tool_results[:2]:
            parts.append(f"- {tr.get('title')}")
            for line in (tr.get("lines") or [])[:8]:
                parts.append(f"  · {line}")
    return "\n".join(parts)


def _card_header(title: str, template: str) -> dict:
    return {
        "template": template,
        "title": {"tag": "plain_text", "content": title},
    }


def _thinking_card(question: str) -> dict:
    """先发一张"思考中"卡片，查询结束后原地更新。"""
    return {
        "config": {"wide_screen_mode": True, "update_multi": True},
        "header": _card_header("✨ AI 智能问答", "blue"),
        "elements": [
            {
                "tag": "note",
                "elements": [{"tag": "plain_text", "content": question[:200]}],
            },
            {"tag": "markdown", "content": "**DeepSeek**　·　正在思考"},
            {"tag": "markdown", "content": "*正在检索门户应用、虚拟机与业务数据…*"},
            {
                "tag": "note",
                "elements": [{"tag": "plain_text", "content": "门户检索 · 经营报表"}],
            },
        ],
    }


def _error_card(message: str) -> dict:
    return {
        "config": {"wide_screen_mode": True, "update_multi": True},
        "header": _card_header("小汇暂时不可用", "red"),
        "elements": [
            {"tag": "markdown", "content": f"⚠️ {message[:800]}"},
            {
                "tag": "note",
                "elements": [{"tag": "plain_text", "content": "请稍后重试或联系管理员"}],
            },
        ],
    }


def _help_card(data: dict, question: str) -> dict:
    categories = data.get("categories") or []
    elements: list[dict] = [
        {
            "tag": "note",
            "elements": [
                {
                    "tag": "plain_text",
                    "content": "点示例可直接发问；说「运营决策类帮助」只看该类",
                }
            ],
        }
    ]
    for c in categories:
        lines = [f"**{c.get('name') or ''}**"]
        for it in (c.get("items") or [])[:8]:
            ex = (it.get("examples") or [""])[0]
            lines.append(
                f"- {it.get('name')}：{it.get('desc')}"
                + (f"\n  例：{ex}" if ex else "")
            )
        elements.append({"tag": "markdown", "content": "\n".join(lines)})

    sources = data.get("data_sources") or []
    if sources:
        lines = ["**数据源状态**"]
        for s in sources[:10]:
            mark = "🟢" if s.get("status") == "ok" else "🔴"
            lines.append(
                f"{mark} {s.get('name')}（{s.get('type')}）：{s.get('detail')}"
            )
        elements.append({"tag": "markdown", "content": "\n".join(lines)})

    tips = data.get("tips") or []
    if tips:
        elements.append(
            {
                "tag": "note",
                "elements": [
                    {"tag": "plain_text", "content": " | ".join(tips[:3])[:400]}
                ],
            }
        )
    return {
        "config": {"wide_screen_mode": True, "update_multi": True},
        "header": _card_header("✨ 小汇能力清单", "blue"),
        "elements": elements,
    }


def _answer_card(result: dict, question: str) -> dict:
    """按门户网页的回答卡片样式生成飞书卡片。

    对齐网页版：✨ AI 智能问答标题、灰色小字问题、DeepSeek 标识、
    正文结论/依据、底部来源标签；经营分析额外渲染指标区。
    """
    mode = result.get("mode") or ""
    label = MODE_LABELS.get(mode, "AI 回答")

    answer = (result.get("answer") or "").strip()
    if len(answer) > 4500:
        answer = answer[:4500] + "\n\n…（内容过长已截断）"

    elements: list[dict] = [
        {
            "tag": "note",
            "elements": [{"tag": "plain_text", "content": question[:200]}],
        },
        {"tag": "markdown", "content": f"**DeepSeek**　·　{label}"},
        {"tag": "markdown", "content": answer or "这次没有生成回答，请换个说法再试。"}
    ]
    if result.get("error"):
        elements.append(
            {"tag": "markdown", "content": f"⚠️ {result['error']}"}
        )

    analysis = result.get("analysis") or []
    for idx, it in enumerate(analysis):
        if idx == 0:
            elements.append({"tag": "hr"})
            elements.append({"tag": "markdown", "content": "**经营数据**"})
        elif idx > 0:
            elements.append({"tag": "hr"})

        gp = it.get("gross_profit")
        gm = it.get("gross_margin_pct")
        units = it.get("units")
        elements.append(
            {
                "tag": "markdown",
                "content": (
                    f"**{it.get('asin') or '-'}**  {it.get('product_name') or '未命名商品'}\n"
                    f"{it.get('period') or it.get('period_label') or ''}"
                ),
            }
        )
        metrics = [
            ("毛利润", f"¥{gp:.2f}" if gp is not None else "—"),
            ("毛利率", f"{gm:.2f}%" if gm is not None else "—"),
            ("销量", str(units) if units is not None else "—"),
        ]
        elements.append(
            {
                "tag": "column_set",
                "flex_mode": "none",
                "columns": [
                    {
                        "tag": "column",
                        "width": "weighted",
                        "weight": 1,
                        "elements": [
                            {
                                "tag": "markdown",
                                "content": f"**{name}**\n{value}",
                            }
                        ],
                    }
                    for name, value in metrics
                ],
            }
        )
        if it.get("source"):
            elements.append(
                {
                    "tag": "note",
                    "elements": [
                        {"tag": "plain_text", "content": f"来源：{it['source']}"}
                    ],
                }
            )

    tool_results = result.get("tool_results") or []
    for idx, tr in enumerate(tool_results[:2]):
        if idx == 0:
            elements.append({"tag": "hr"})
            elements.append({"tag": "markdown", "content": "**补货决策数据**"})
        else:
            elements.append({"tag": "hr"})
        lines = [str(x) for x in (tr.get("lines") or [])[:8]]
        elements.append(
            {
                "tag": "markdown",
                "content": f"**{tr.get('title') or '查询结果'}**\n"
                + "\n".join(f"- {line}" for line in lines),
            }
        )

    elements.append({"tag": "hr"})
    elements.append(
        {
            "tag": "action",
            "actions": [
                {
                    "tag": "button",
                    "text": {"tag": "plain_text", "content": "在门户中打开"},
                    "type": "primary",
                    "url": f"{PORTAL_PUBLIC_BASE}/search?q={quote(question)}",
                }
            ],
        }
    )
    elements.append(
        {
            "tag": "note",
            "elements": [
                {
                    "tag": "plain_text",
                    "content": f"{label} · 回复由 AI 生成，数据以门户为准",
                }
            ],
        }
    )

    return {
        "config": {"wide_screen_mode": True, "update_multi": True},
        "header": _card_header("✨ AI 智能问答", "blue"),
        "elements": elements,
    }


_actor_name_cache: dict[str, tuple[float, str]] = {}
_actor_name_cache_lock = threading.Lock()


def _extract_feishu_name(user: dict) -> str:
    i18n = user.get("i18n_name") or {}
    return str(
        (i18n.get("zh_cn") if isinstance(i18n, dict) else "")
        or user.get("name")
        or ""
    ).strip()


def _resolve_feishu_actor_name(open_id: str, chat_id: str = "") -> str:
    if not open_id:
        return ""
    try:
        employee = identity_service.store.get_employee(open_id) or {}
        name = str(employee.get("employee_name") or "").strip()
        if name:
            return name
    except Exception:
        log.exception("读取飞书身份库姓名失败，继续尝试通讯录")

    now = time.time()
    with _actor_name_cache_lock:
        cached = _actor_name_cache.get(open_id)
        if cached and cached[0] > now:
            return cached[1]

    name = ""
    config = identity_service.config
    try:
        users = lookup_users(
            [open_id],
            identity_service.provider,
            config.api_base,
            config.request_timeout,
        )
        name = _extract_feishu_name(users.get(open_id) or {})
    except Exception as exc:
        log.warning(
            "飞书通讯录姓名解析失败 open_id=%s…: %s",
            open_id[:10],
            exc,
        )
    if not name and chat_id:
        try:
            member = lookup_group_member(
                chat_id,
                open_id,
                identity_service.provider,
                config.api_base,
                config.request_timeout,
            )
            name = str(member.get("name") or "").strip()
        except Exception as exc:
            log.warning(
                "飞书群成员姓名解析失败 open_id=%s…: %s",
                open_id[:10],
                exc,
            )

    ttl = 6 * 60 * 60 if name else 5 * 60
    with _actor_name_cache_lock:
        _actor_name_cache[open_id] = (now + ttl, name)
    return name


def _usage_client_context(
    chat_id: str,
    sender_id: str,
    message_id: str,
) -> dict:
    return {
        "source": "feishu",
        "actor_open_id": sender_id,
        "actor_name": _resolve_feishu_actor_name(sender_id, chat_id),
        "chat_id": chat_id,
        "bot_name": str(BOT_NAME or ""),
        "bot_app_id": APP_ID,
        "message_id": message_id,
    }


def _reply(chat_id: str, sender_id: str, question: str, message_id: str) -> None:
    key = _session_key(chat_id, sender_id)
    history = _history(key)
    log.info("ask chat=%s sender=%s q=%r history=%d", chat_id, sender_id[:12], question[:60], len(history))

    # 先发"思考中"卡片，拿到 message_id 后原地更新
    thinking_id = ""
    try:
        thinking_id = feishu.send_card(chat_id, _thinking_card(question))
    except Exception:
        log.exception("send thinking card failed")

    try:
        client_context = _usage_client_context(chat_id, sender_id, message_id)
        result = (
            portal.ask_agent(question, history, client_context=client_context)
            if PORTAL_AGENT_ENABLED
            else portal.ask(question, history)
        )
    except Exception as e:
        log.exception("portal ask failed")
        card = _error_card(str(e))
        if not (thinking_id and feishu.update_card(thinking_id, card)):
            try:
                feishu.send_card(chat_id, card)
            except Exception:
                log.exception("send error card failed")
                try:
                    feishu.send_text(chat_id, f"小汇暂时不可用：{e}")
                except Exception:
                    log.exception("send error text failed")
        return

    card = _answer_card(result, question)
    if not (thinking_id and feishu.update_card(thinking_id, card)):
        try:
            feishu.send_card(chat_id, card)
        except Exception:
            log.exception("send answer card failed, fallback to text")
            try:
                feishu.send_text(chat_id, _format_reply(result))
            except Exception:
                log.exception("send answer text failed")
                return

    if result.get("answer"):
        _push_turn(key, question, result["answer"])


def _help_reply(chat_id: str, question: str) -> None:
    try:
        data = portal.capabilities(_help_category(question))
    except Exception as e:
        log.exception("capabilities failed")
        try:
            feishu.send_text(chat_id, f"能力清单暂时取不到：{e}")
        except Exception:
            log.exception("send help error failed")
        return
    try:
        feishu.send_card(chat_id, _help_card(data, question))
    except Exception:
        log.exception("send help card failed")


def on_message(data: P2ImMessageReceiveV1) -> None:
    """飞书事件回调：必须尽快返回，重活丢线程。"""
    try:
        event = data.event
        if not event or not event.message:
            return
        msg = event.message
        if (msg.message_type or "") != "text":
            return
        sender = event.sender
        if sender and (sender.sender_type or "") == "app":
            return  # 忽略机器人自己发的消息

        chat_id = msg.chat_id or ""
        if not chat_id or (ALLOWED_CHAT_IDS and chat_id not in ALLOWED_CHAT_IDS):
            return
        if not _mark_seen(msg.message_id or ""):
            return

        is_group = (msg.chat_type or "") != "p2p"
        if is_group and REQUIRE_MENTION and not _is_bot_mentioned(msg, BOT_OPEN_ID):
            log.info(
                "ignore group message without matched bot mention "
                "chat=%s msg=%s",
                chat_id,
                msg.message_id or "",
            )
            return

        question = _extract_text(msg)
        if not question:
            return

        sender_id = sender.sender_id.open_id if sender and sender.sender_id else ""
        key = _session_key(chat_id, sender_id)

        if _handle_superadmin_auth_approval(question, chat_id, sender_id):
            return

        if _handle_identity_command(
            question,
            chat_id,
            sender_id,
            msg.chat_type or "",
        ):
            return

        if _is_help(question):
            threading.Thread(
                target=_help_reply, args=(chat_id, question), daemon=True
            ).start()
            return

        if question in ("新对话", "清空对话", "/reset"):
            _clear_session(key)
            feishu.add_reaction(msg.message_id or "")
            feishu.send_text(chat_id, "已开始新的对话，之前的上下文已清空。")
            return

        threading.Thread(
            target=_reply,
            args=(chat_id, sender_id, question, msg.message_id or ""),
            daemon=True,
        ).start()
    except Exception:
        log.exception("handle message failed")


def on_message_read(data: P2ImMessageMessageReadV1) -> None:
    """飞书订阅了"消息已读"事件；这里只是吞掉它，避免 SDK 打出 processor not found。"""
    return None


def on_message_recalled(data: P2ImMessageRecalledV1) -> None:
    """飞书消息撤回事件无需业务处理，但必须注册以免 SDK 报 processor not found。"""
    return None


def on_reaction_created(data: P2ImMessageReactionCreatedV1) -> None:
    return None


def on_reaction_deleted(data: P2ImMessageReactionDeletedV1) -> None:
    return None


feishu = Feishu(APP_ID, APP_SECRET)
portal = Portal(
    PORTAL_API_BASE,
    PORTAL_USERNAME,
    PORTAL_PASSWORD,
    tenant_id=PORTAL_TENANT_ID,
    tenant_code=PORTAL_TENANT_CODE,
)
BOT_OPEN_ID = ""
BOT_NAME = ""
identity_service = IdentityService(IdentityConfig.from_env())
on_card_action = build_card_action_handler(identity_service)


def _build_event_handler(include_messages: bool):
    builder = EventDispatcherHandler.builder("", "")
    if include_messages:
        builder.register_p2_im_message_receive_v1(on_message)
        builder.register_p2_im_message_message_read_v1(on_message_read)
        builder.register_p2_im_message_recalled_v1(on_message_recalled)
    builder.register_p2_im_message_reaction_created_v1(on_reaction_created)
    builder.register_p2_im_message_reaction_deleted_v1(on_reaction_deleted)
    builder.register_p2_card_action_trigger(on_card_action)
    return builder.build()


def _start_extra_bot_listener(bot) -> bool:
    if not bot:
        return False
    result = identity_service.start_bot_listener(bot.name)
    log.info(
        "identity bot listener: bot=%s app_id=%s status=%s pid=%s",
        bot.name,
        bot.app_id,
        result["status"],
        result.get("pid", ""),
    )
    return bool(result["started"])


def main() -> None:
    global BOT_OPEN_ID, BOT_NAME
    if not APP_ID or not APP_SECRET:
        raise SystemExit("缺少 FEISHU_APP_ID / FEISHU_APP_SECRET")
    if not PORTAL_PASSWORD:
        raise SystemExit("缺少 PORTAL_PASSWORD（门户服务账号密码）")

    info = feishu.bot_info()
    BOT_OPEN_ID = info.get("open_id") or ""
    BOT_NAME = info.get("app_name") or ""
    if BOT_NAME and all(
        _normalize_mention_value(item) != _normalize_mention_value(BOT_NAME)
        for item in MENTION_NAMES
    ):
        MENTION_NAMES.append(BOT_NAME)
    log.info("bot=%s open_id=%s portal=%s user=%s", BOT_NAME, BOT_OPEN_ID, PORTAL_API_BASE, PORTAL_USERNAME)

    # 启动时先验证门户服务账号可用，避免上线后才发现密码错
    portal.token()
    log.info("portal login ok")

    active_names = identity_service.config.active_bot_names
    if active_names:
        bots = identity_service.registry.refresh(force=True)
        matched = 0
        for name in active_names:
            bot = identity_service.registry.get(name=name)
            if bot is None:
                log.warning("active identity bot not found: %s", name)
                continue
            if _start_extra_bot_listener(bot):
                matched += 1
        log.info(
            "active identity card listeners requested=%s started=%s",
            len(active_names),
            matched,
        )

    handler = _build_event_handler(include_messages=True)
    cli = WSClient(APP_ID, APP_SECRET, event_handler=handler, log_level=LogLevel.INFO)
    log.info("starting feishu websocket long connection ...")
    cli.start()


if __name__ == "__main__":
    main()
