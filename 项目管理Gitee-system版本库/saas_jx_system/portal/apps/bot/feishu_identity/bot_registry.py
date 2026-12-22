"""飞书机器人凭据注册表。"""
from __future__ import annotations

import logging
import threading
import time
import unicodedata
from dataclasses import dataclass

import requests

log = logging.getLogger("feishu-identity-bots")


@dataclass(frozen=True)
class BotCredential:
    name: str
    app_id: str
    app_secret: str
    open_id: str = ""
    source: str = "credentials_api"


def _normalize(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "")
    return "".join(value.split()).lower()


class BotRegistry:
    def __init__(
        self,
        credentials_url: str,
        credentials_token: str,
        default_name: str,
        default_app_id: str,
        default_app_secret: str,
        timeout: float = 10.0,
        cache_seconds: float = 300.0,
    ) -> None:
        self.credentials_url = credentials_url.rstrip("/")
        self.credentials_token = credentials_token
        self.default_name = default_name or "小汇助手"
        self.default_app_id = default_app_id
        self.default_app_secret = default_app_secret
        self.timeout = timeout
        self.cache_seconds = cache_seconds
        self._bots: list[BotCredential] = []
        self._loaded_at = 0.0
        self._last_error = ""
        self._lock = threading.RLock()

    def _default_bot(self) -> BotCredential:
        return BotCredential(
            name=self.default_name,
            app_id=self.default_app_id,
            app_secret=self.default_app_secret,
            source="environment",
        )

    def refresh(self, force: bool = False) -> list[BotCredential]:
        with self._lock:
            if (
                not force
                and self._bots
                and time.monotonic() - self._loaded_at < self.cache_seconds
            ):
                return list(self._bots)
            bots: list[BotCredential] = []
            if self.default_app_id and self.default_app_secret:
                bots.append(self._default_bot())
            if self.credentials_url and self.credentials_token:
                try:
                    resp = requests.get(
                        self.credentials_url,
                        params={"include_secret": "true"},
                        headers={"X-API-Token": self.credentials_token},
                        timeout=self.timeout,
                    )
                    data = resp.json()
                    if resp.status_code != 200:
                        raise RuntimeError(
                            f"机器人凭据接口 HTTP {resp.status_code}"
                        )
                    for item in data.get("items") or []:
                        name = str(
                            item.get("name")
                            or item.get("feishu_bot_name")
                            or ""
                        ).strip()
                        app_id = str(
                            item.get("app_id")
                            or item.get("feishu_app_id")
                            or ""
                        ).strip()
                        app_secret = str(item.get("app_secret") or "").strip()
                        if not name or not app_id or not app_secret:
                            continue
                        bots.append(BotCredential(
                            name=name,
                            app_id=app_id,
                            app_secret=app_secret,
                            open_id=str(item.get("open_id") or "").strip(),
                        ))
                    self._last_error = ""
                except Exception as exc:
                    self._last_error = str(exc)
                    log.warning("load bot credentials failed: %s", exc)

            by_app_id: dict[str, BotCredential] = {}
            for bot in bots:
                by_app_id[bot.app_id] = bot
            self._bots = sorted(
                by_app_id.values(),
                key=lambda item: _normalize(item.name),
            )
            self._loaded_at = time.monotonic()
            return list(self._bots)

    def get(
        self,
        name: str | None = None,
        app_id: str | None = None,
    ) -> BotCredential | None:
        bots = self.refresh()
        if app_id:
            for bot in bots:
                if bot.app_id == app_id:
                    return bot
            return None
        if name:
            normalized = _normalize(name)
            for bot in bots:
                if _normalize(bot.name) == normalized:
                    return bot
            for bot in bots:
                if normalized in _normalize(bot.name):
                    return bot
            return None
        if self.default_app_id:
            for bot in bots:
                if bot.app_id == self.default_app_id:
                    return bot
        return bots[0] if bots else None

    def name_for_app_id(self, app_id: str) -> str:
        bot = self.get(app_id=app_id)
        return bot.name if bot else ""

    def public_list(self) -> list[dict]:
        return [
            {
                "name": bot.name,
                "app_id": bot.app_id,
                "open_id_configured": bool(bot.open_id),
                "app_secret_configured": bool(bot.app_secret),
                "source": bot.source,
            }
            for bot in self.refresh()
        ]

    @property
    def last_error(self) -> str:
        return self._last_error
