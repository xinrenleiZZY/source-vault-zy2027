"""1688 账户与浏览器通道注册表。

一个账户对应一套独立的 Chrome profile、CDP 端口和单 worker 队列。
登录凭证优先读取 TAOBAO_USERNAME_NOn / TAOBAO_SECRET_NOn；未单独配置的
试运行通道可以回退到第一个已配置账户，便于新账号申请下来前先验证并行架构。
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from . import config


@dataclass(frozen=True)
class BrowserAccount:
    id: str
    name: str
    username: str
    password: str = field(repr=False)
    profile_dir: Path
    cdp_base: str
    credentials_own: bool = True
    enabled: bool = True

    @property
    def cdp_port(self) -> int:
        return int(urlparse(self.cdp_base).port or 6901)

    @property
    def lock_file(self) -> Path:
        return self.profile_dir / ".browser.lock"

    @property
    def identity_key(self) -> str:
        """同一个 1688 登录账号（含子账号）只能有一个活动浏览器 worker。"""
        return re.sub(r"\s+", "", self.username or "").lower()

    @property
    def data_dir(self) -> Path:
        return config.ACCOUNT_DATA_DIR / self.id

    @property
    def im_db(self) -> Path:
        return self.data_dir / "im.db"

    @property
    def event_log(self) -> Path:
        return self.data_dir / "im-events.jsonl"

    @property
    def snapshot_db(self) -> Path:
        return self.data_dir / "im.snapshot.db"

    @property
    def campaign_id_floor(self) -> int:
        try:
            index = int(self.id.removeprefix("no"))
        except ValueError:
            index = 1
        return max(0, index - 1) * config.ACCOUNT_DB_NAMESPACE

    def public(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "username": self.username,
            "profile_dir": str(self.profile_dir),
            "cdp_base": self.cdp_base,
            "cdp_port": self.cdp_port,
            "credentials_own": self.credentials_own,
            "using_fallback_credentials": bool(self.username and not self.credentials_own),
            "identity_key": self.identity_key,
            "data_dir": str(self.data_dir),
            "im_db": str(self.im_db),
            "event_log": str(self.event_log),
            "enabled": self.enabled,
        }


def _configured_accounts() -> list[BrowserAccount]:
    cdp_base = urlparse(config.CDP_BASE)
    cdp_host = cdp_base.hostname or "127.0.0.1"
    cdp_scheme = cdp_base.scheme or "http"

    def default_cdp(index: int) -> str:
        # 容器内 config.CDP_BASE 指向 host.docker.internal；宿主代理进程里
        # 则仍是 127.0.0.1。所有账户必须沿用同一主机，只替换端口。
        return f"{cdp_scheme}://{cdp_host}:{6900 + index}"

    raw: list[dict] = []
    for index in range(1, 10):
        username = (os.getenv(f"TAOBAO_USERNAME_NO{index}") or "").strip()
        password = os.getenv(f"TAOBAO_SECRET_NO{index}") or ""
        profile_raw = (os.getenv(f"CHROME_PROFILE_NO{index}") or "").strip()
        cdp_raw = (os.getenv(f"CDP_BASE_NO{index}") or "").strip()
        mentioned = any(
            key in os.environ
            for key in (
                f"TAOBAO_USERNAME_NO{index}",
                f"TAOBAO_SECRET_NO{index}",
                f"CHROME_PROFILE_NO{index}",
                f"CDP_BASE_NO{index}",
            )
        )
        if not mentioned and index > 1:
            continue
        profile = Path(profile_raw) if profile_raw else (
            config.CHROME_PROFILE_DIR if index == 1
            else config.CHROME_PROFILE_DIR.with_name(
                config.CHROME_PROFILE_DIR.name + f"-{index}"
            )
        )
        raw.append({
            "index": index,
            "username": username,
            "password": password,
            "profile": profile,
            "cdp": cdp_raw or default_cdp(index),
        })

    if not raw:
        raw = [{
            "index": 1,
            "username": "",
            "password": "",
            "profile": config.CHROME_PROFILE_DIR,
            "cdp": config.CDP_BASE,
        }]

    first_own = next(
        (item for item in raw if item["username"] and item["password"]),
        None,
    )
    fallback = config.BROWSER_ACCOUNT_FALLBACK_TO_FIRST
    out: list[BrowserAccount] = []
    for item in raw:
        own = bool(item["username"] and item["password"])
        username = item["username"]
        password = item["password"]
        if not own and fallback and first_own:
            username = first_own["username"]
            password = first_own["password"]
        out.append(BrowserAccount(
            id=f"no{item['index']}",
            name=f"账户 NO{item['index']}",
            username=username,
            password=password,
            profile_dir=Path(item["profile"]),
            cdp_base=str(item["cdp"]).rstrip("/"),
            credentials_own=own,
            enabled=True,
        ))
    return out


ACCOUNTS: dict[str, BrowserAccount] = {
    account.id: account for account in _configured_accounts()
}
DEFAULT_ACCOUNT_ID = next(iter(ACCOUNTS), "no1")


def list_accounts() -> list[BrowserAccount]:
    return [account for account in ACCOUNTS.values() if account.enabled]


def get_account(account_id: str | None) -> BrowserAccount:
    key = str(account_id or DEFAULT_ACCOUNT_ID).strip()
    account = ACCOUNTS.get(key)
    if not account:
        raise KeyError(f"未知浏览器通道：{key}")
    if not account.enabled:
        raise KeyError(f"浏览器通道已停用：{key}")
    return account


def default_account_id() -> str:
    return DEFAULT_ACCOUNT_ID

