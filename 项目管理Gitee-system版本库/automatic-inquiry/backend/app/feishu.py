"""飞书推送：一段「比价表总结」+ 该任务的「比价表文件」。

沿用 feishu_api_tools 里的约定，不自造一套：
  - 应用机器人：FEISHU_APP_ID / FEISHU_APP_SECRET 换 tenant_access_token，
    用 im/v1/messages 发送；接收方优先 FEISHU_GROUP_WHITELIST（可多个群），
    否则用 FEISHU_CHAT_ID。
  - 自定义机器人：没配应用机器人时退回 FEISHU_WEBHOOK_URL（只能发文本卡片，
    发不了文件 —— 飞书 Webhook 本身不支持文件消息）。

比它多出来的能力（本次需求要用的）：
  - upload_file()：im/v1/files 上传，拿 file_key
  - send_file() ：msg_type=file 把文件发进群

未配置时所有方法都返回 False/None，不会抛异常打断作业。
"""

import json
import logging
import time
from pathlib import Path

import httpx

from . import config, store

logger = logging.getLogger(__name__)

OPEN_FEISHU_BASE = "https://open.feishu.cn/open-apis"

# 飞书不限类型的文件类型；xls/pdf 等会被飞书当成对应类型预览，CSV 用 stream 最稳
DEFAULT_FILE_TYPE = "stream"
MAX_FILE_BYTES = 30 * 1024 * 1024          # 飞书单文件上限


class FeishuNotifier:
    """比价表推送。用法见 send_price_report()。"""

    def __init__(self, chat_ids: list[str] | None = None) -> None:
        self.webhook_url = config.FEISHU_WEBHOOK_URL
        self.app_id = config.FEISHU_APP_ID
        self.app_secret = config.FEISHU_APP_SECRET
        self.chat_id = config.FEISHU_CHAT_ID
        self.receive_id_type = config.FEISHU_RECEIVE_ID_TYPE or "chat_id"
        if chat_ids is not None:
            self._chat_ids = [c.strip() for c in chat_ids if c and c.strip()]
        else:
            self._chat_ids = [c.strip() for c in (config.FEISHU_GROUP_WHITELIST or "").split(",") if c.strip()]
        self._token: str | None = None
        self._token_expire_at: float = 0.0
        self._tokens: dict[str, tuple[str, float]] = {}

    # ------------------------------------------------------------------
    # 配置状态
    # ------------------------------------------------------------------
    @property
    def app_mode(self) -> bool:
        """是否配了应用机器人（只有它能发文件）"""
        return bool(store.list_feishu_apps()) or bool(self.app_id and self.app_secret)

    @property
    def enabled(self) -> bool:
        return self.app_mode or bool(self.webhook_url)

    @property
    def chat_ids(self) -> list[str]:
        cfg = store.get_feishu_config()
        return self._chat_ids or list(cfg.get("group_whitelist") or []) or (
            [cfg["default_chat_id"]] if cfg.get("default_chat_id") else []
        ) or ([self.chat_id] if self.chat_id else [])

    def status(self) -> dict:
        return {
            "enabled": self.enabled,
            "app_mode": self.app_mode,
            "webhook_mode": bool(self.webhook_url) and not self.app_mode,
            "targets": self.chat_ids,
            "can_send_file": self.app_mode,
        }

    # ------------------------------------------------------------------
    # 底层：token / 请求
    # ------------------------------------------------------------------
    async def _credentials(self, app_id: str | None = None) -> tuple[str, str]:
        row = store.get_feishu_app_credentials(app_id or "")
        if row:
            return row["app_id"], row["app_secret"]
        return self.app_id, self.app_secret

    async def _get_tenant_access_token(self, app_id: str | None = None) -> str | None:
        now = time.time()
        resolved_id, secret = await self._credentials(app_id)
        cached = self._tokens.get(resolved_id)
        if cached and cached[1] > now + 60:
            return cached[0]
        if not resolved_id or not secret:
            return None
        url = f"{OPEN_FEISHU_BASE}/auth/v3/tenant_access_token/internal"
        payload = {"app_id": resolved_id, "app_secret": secret}
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, json=payload)
                resp.raise_for_status()
                result = resp.json()
        except Exception as exc:  # noqa: BLE001
            logger.error("获取飞书 tenant_access_token 失败: %s", exc)
            return None
        if result.get("code") != 0:
            logger.error("获取飞书 tenant_access_token 失败: %s", result)
            return None
        token = result.get("tenant_access_token")
        if token:
            self._tokens[resolved_id] = (token, now + int(result.get("expire", 7200)))
        return token

    async def _send_via_app(
        self, msg_type: str, content: dict,
        chat_id: str | None = None, app_id: str | None = None,
    ) -> bool:
        """应用机器人发消息（im/v1/messages）"""
        result = await self._send_via_app_detail(
            msg_type, content, chat_id=chat_id, app_id=app_id,
        )
        return bool(result.get("ok"))

    async def _send_via_app_detail(
        self, msg_type: str, content: dict,
        chat_id: str | None = None, app_id: str | None = None,
    ) -> dict:
        target = chat_id or self.chat_id
        if not target:
            logger.warning("飞书未配置接收群（FEISHU_CHAT_ID / FEISHU_GROUP_WHITELIST）")
            return {"ok": False, "error": "未配置飞书接收群", "retryable": False,
                    "provider_code": "missing_target"}
        token = await self._get_tenant_access_token(app_id)
        if not token:
            return {"ok": False, "error": "获取飞书访问凭证失败", "retryable": True,
                    "provider_code": "token_unavailable"}
        receive_type = store.get_feishu_config().get("receive_id_type") or self.receive_id_type
        url = f"{OPEN_FEISHU_BASE}/im/v1/messages?receive_id_type={receive_type}"
        payload = {
            "receive_id": target,
            "msg_type": msg_type,
            "content": json.dumps(content, ensure_ascii=False),
        }
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(url, headers={"Authorization": f"Bearer {token}"}, json=payload)
                try:
                    result = resp.json()
                except ValueError:
                    result = {}
        except Exception as exc:  # noqa: BLE001
            logger.error("飞书发送消息异常: %s", exc)
            return {"ok": False, "error": f"飞书网络异常：{exc}", "retryable": True,
                    "provider_code": "network_error"}
        if result.get("code") == 0:
            data = result.get("data") or {}
            return {"ok": True, "error": "", "retryable": False, "provider_code": "0",
                    "message_id": str(data.get("message_id") or "")}
        logger.error("飞书发送消息失败: %s", result)
        code = result.get("code") or resp.status_code or "send_failed"
        invalid_token = str(code) in {"99991661", "99991663", "99991664", "99991668"}
        if invalid_token:
            self._tokens.clear()
        retryable = invalid_token or resp.status_code == 429 or resp.status_code >= 500 \
            or str(code) in {"99991400", "11232"}
        return {"ok": False,
                "error": str(result.get("msg") or f"飞书返回异常（HTTP {resp.status_code}）"),
                "retryable": retryable, "provider_code": str(code)}

    async def _send_webhook(self, payload: dict) -> bool:
        result = await self._send_webhook_detail(payload)
        return bool(result.get("ok"))

    async def _send_webhook_detail(self, payload: dict) -> dict:
        if not self.webhook_url:
            return {"ok": False, "error": "飞书 Webhook 未配置", "retryable": False,
                    "provider_code": "missing_webhook"}
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(self.webhook_url, json=payload)
                try:
                    result = resp.json()
                except ValueError:
                    result = {}
        except Exception as exc:  # noqa: BLE001
            logger.error("飞书 Webhook 发送异常: %s", exc)
            return {"ok": False, "error": f"飞书网络异常：{exc}", "retryable": True,
                    "provider_code": "network_error"}
        if result.get("code") == 0:
            return {"ok": True, "error": "", "retryable": False, "provider_code": "0"}
        logger.error("飞书 Webhook 发送失败: %s", result)
        code = result.get("code") or resp.status_code or "webhook_failed"
        return {"ok": False,
                "error": str(result.get("msg") or f"飞书 Webhook 返回异常（HTTP {resp.status_code}）"),
                "retryable": resp.status_code == 429 or resp.status_code >= 500,
                "provider_code": str(code)}

    # ------------------------------------------------------------------
    # 对外：文本 / 卡片 / 文件
    # ------------------------------------------------------------------
    async def list_chats(self) -> list[dict]:
        """列出应用机器人所在的群（拿 chat_id 用）"""
        token = await self._get_tenant_access_token()
        if not token:
            return []
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(
                    f"{OPEN_FEISHU_BASE}/im/v1/chats?page_size=50",
                    headers={"Authorization": f"Bearer {token}"},
                )
                result = resp.json()
        except Exception as exc:  # noqa: BLE001
            logger.error("获取飞书群列表失败: %s", exc)
            return []
        if result.get("code") != 0:
            logger.error("获取飞书群列表失败: %s", result)
            return []
        return (result.get("data") or {}).get("items", [])

    async def send_text(
        self, text: str, chat_id: str | None = None, app_id: str | None = None,
    ) -> bool:
        """发一段纯文本（发到指定群或默认群）"""
        if not self.enabled:
            logger.warning("飞书未配置，跳过发送")
            return False
        if self.app_mode:
            targets = [chat_id] if chat_id else self.chat_ids
            if not targets:
                logger.warning("飞书未配置接收群（FEISHU_CHAT_ID / FEISHU_GROUP_WHITELIST）")
                return False
            ok = False
            for cid in targets:
                if await self._send_via_app(
                    "text", {"text": text}, chat_id=cid, app_id=app_id,
                ):
                    ok = True
            return ok
        return await self._send_webhook({"msg_type": "text", "content": {"text": text}})

    async def send_card(
        self, card: dict, chat_id: str | None = None, app_id: str | None = None,
    ) -> bool:
        """发交互卡片（比价表总结用这个）"""
        result = await self.send_card_detail(card, chat_id=chat_id, app_id=app_id)
        return bool(result.get("ok"))

    async def send_card_detail(
        self, card: dict, chat_id: str | None = None, app_id: str | None = None,
    ) -> dict:
        if not self.enabled:
            logger.warning("飞书未配置，跳过发送")
            return {"ok": False, "error": "飞书未配置", "retryable": False,
                    "provider_code": "not_configured", "results": []}
        if self.app_mode:
            targets = [chat_id] if chat_id else self.chat_ids
            if not targets:
                logger.warning("飞书未配置接收群（FEISHU_CHAT_ID / FEISHU_GROUP_WHITELIST）")
                return {"ok": False, "error": "未配置飞书接收群", "retryable": False,
                        "provider_code": "missing_target", "results": []}
            results = []
            for cid in targets:
                item = await self._send_via_app_detail(
                    "interactive", card, chat_id=cid, app_id=app_id,
                )
                results.append({"target": cid, **item})
            ok = any(item.get("ok") for item in results)
            failed = [item for item in results if not item.get("ok")]
            return {
                "ok": ok,
                "error": "；".join(dict.fromkeys(str(item.get("error") or "") for item in failed)),
                # 多个全局目标中部分成功时不再整批重发，避免向成功群重复推送。
                "retryable": bool(failed) and len(failed) == len(results)
                    and any(item.get("retryable") for item in failed),
                "provider_code": str((failed[0] if failed else results[0]).get("provider_code") or "0"),
                "results": results,
            }
        result = await self._send_webhook_detail({"msg_type": "interactive", "card": card})
        return {**result, "results": [{"target": "webhook", **result}]}

    async def upload_file(
        self, path: str | Path, file_type: str = DEFAULT_FILE_TYPE,
        app_id: str | None = None,
    ) -> str | None:
        """上传文件到飞书，返回 file_key（只有应用机器人能做）"""
        p = Path(path)
        if not self.app_mode:
            logger.warning("飞书发文件需应用机器人模式（FEISHU_APP_ID/FEISHU_APP_SECRET）")
            return None
        if not p.is_file():
            logger.error("飞书上传失败：文件不存在 %s", p)
            return None
        if p.stat().st_size > MAX_FILE_BYTES:
            logger.error("飞书上传失败：文件超过 30MB %s", p)
            return None
        token = await self._get_tenant_access_token(app_id)
        if not token:
            return None
        try:
            with p.open("rb") as fh:
                files = {"file": (p.name, fh.read(), "application/octet-stream")}
            async with httpx.AsyncClient(timeout=60.0) as client:
                resp = await client.post(
                    f"{OPEN_FEISHU_BASE}/im/v1/files",
                    headers={"Authorization": f"Bearer {token}"},
                    data={"file_type": file_type, "file_name": p.name},
                    files=files,
                )
                result = resp.json()
        except Exception as exc:  # noqa: BLE001
            logger.error("飞书上传文件异常: %s", exc)
            return None
        if result.get("code") == 0:
            return (result.get("data") or {}).get("file_key")
        logger.error("飞书上传文件失败: %s", result)
        return None

    async def send_file(self, path: str | Path, chat_id: str | None = None,
                        file_type: str = DEFAULT_FILE_TYPE,
                        app_id: str | None = None) -> bool:
        """把文件发到群（msg_type=file）。Webhook 模式发不了，返回 False。"""
        if not self.app_mode:
            logger.warning("飞书发文件需应用机器人模式（FEISHU_APP_ID/FEISHU_APP_SECRET）")
            return False
        file_key = await self.upload_file(
            path, file_type=file_type, app_id=app_id,
        )
        if not file_key:
            return False
        targets = [chat_id] if chat_id else self.chat_ids
        if not targets:
            logger.warning("飞书未配置接收群（FEISHU_CHAT_ID / FEISHU_GROUP_WHITELIST）")
            return False
        ok = False
        for cid in targets:
            if await self._send_via_app(
                "file", {"file_key": file_key}, chat_id=cid, app_id=app_id,
            ):
                ok = True
        return ok

    async def send_file_detail(
        self, path: str | Path, chat_id: str | None = None,
        file_type: str = DEFAULT_FILE_TYPE, app_id: str | None = None,
    ) -> dict:
        """发送文件并返回可持久化的错误分类。"""
        p = Path(path)
        if not self.app_mode:
            return {"ok": False, "error": "当前机器人不支持发送文件",
                    "retryable": False, "provider_code": "file_not_supported", "results": []}
        if not p.is_file():
            return {"ok": False, "error": f"比价表文件不存在：{p}",
                    "retryable": False, "provider_code": "file_missing", "results": []}
        if p.stat().st_size > MAX_FILE_BYTES:
            return {"ok": False, "error": "比价表文件超过飞书 30MB 上限",
                    "retryable": False, "provider_code": "file_too_large", "results": []}
        file_key = await self.upload_file(p, file_type=file_type, app_id=app_id)
        if not file_key:
            return {"ok": False, "error": "飞书文件上传失败，可稍后补发",
                    "retryable": True, "provider_code": "file_upload_failed", "results": []}
        targets = [chat_id] if chat_id else self.chat_ids
        if not targets:
            return {"ok": False, "error": "未配置飞书接收群", "retryable": False,
                    "provider_code": "missing_target", "results": []}
        results = []
        for cid in targets:
            item = await self._send_via_app_detail(
                "file", {"file_key": file_key}, chat_id=cid, app_id=app_id,
            )
            results.append({"target": cid, **item})
        ok = any(item.get("ok") for item in results)
        failed = [item for item in results if not item.get("ok")]
        return {
            "ok": ok,
            "error": "；".join(dict.fromkeys(str(item.get("error") or "") for item in failed)),
            "retryable": bool(failed) and len(failed) == len(results)
                and any(item.get("retryable") for item in failed),
            "provider_code": str((failed[0] if failed else results[0]).get("provider_code") or "0"),
            "results": results,
        }

    # ------------------------------------------------------------------
    # 对外：比价表 = 总结卡片 + 文件
    # ------------------------------------------------------------------
    async def send_price_report(
        self, card: dict, file_path: str | Path | None = None,
        chat_id: str | None = None, app_id: str | None = None,
        send_card: bool = True,
    ) -> dict:
        """先发总结卡片，再把比价表文件发出去。

        返回 {"ok","card_sent","file_sent","file_skipped","error","targets"}，
        便于作业结果里直接看到"发没发出去、发哪了"。
        """
        out: dict = {
            "ok": False, "card_sent": False, "file_sent": None,
            "card_skipped": not send_card,
            "file_skipped": False, "error": "",
            "targets": [chat_id] if chat_id else self.chat_ids,
            "retryable": False, "provider_code": "",
        }
        if not self.enabled:
            out["error"] = ("飞书未配置：请在 .env 里设置 FEISHU_APP_ID / FEISHU_APP_SECRET / "
                            "FEISHU_CHAT_ID（或 FEISHU_WEBHOOK_URL）")
            out["provider_code"] = "not_configured"
            return out

        card_detail = {"ok": True, "retryable": False, "provider_code": ""}
        if send_card:
            card_detail = await self.send_card_detail(
                card, chat_id=chat_id, app_id=app_id,
            )
            out["card_sent"] = bool(card_detail.get("ok"))

        if file_path is None:
            out["file_skipped"] = True
        elif not self.app_mode:
            out["file_skipped"] = True
            out["error"] = "当前是 Webhook 模式，飞书自定义机器人不支持文件消息，只发了总结"
            out["provider_code"] = "file_not_supported"
        else:
            file_detail = await self.send_file_detail(
                file_path, chat_id=chat_id, app_id=app_id,
            )
            out["file_sent"] = bool(file_detail.get("ok"))
            out["retryable"] = bool(file_detail.get("retryable"))
            if not out["file_sent"]:
                out["error"] = str(file_detail.get("error") or "比价表文件发送失败")
                out["provider_code"] = str(file_detail.get("provider_code") or "")

        if send_card and not out["card_sent"]:
            out["retryable"] = bool(out["retryable"]) or bool(card_detail.get("retryable"))
            out["error"] = str(card_detail.get("error") or "飞书总结卡片发送失败")
            out["provider_code"] = str(card_detail.get("provider_code") or "")
        out["ok"] = ((not send_card) or bool(out["card_sent"])) \
            and (out["file_sent"] is not False)
        return out


notifier = FeishuNotifier()
