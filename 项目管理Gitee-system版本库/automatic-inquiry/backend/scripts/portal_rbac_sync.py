"""注册 40194 门户应用并导入本系统权限点。

用法：
    $env:PORTAL_ADMIN_TOKEN = "<门户管理员 JWT>"
    python scripts/portal_rbac_sync.py

默认先预检，再加 --apply 正式写入。令牌只从环境变量读取，不写入文件或日志。
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, rbac  # noqa: E402


def _base_url(value: str) -> str:
    return value.rstrip("/")


def _headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }


def _request(
    client: httpx.Client,
    method: str,
    url: str,
    *,
    token: str,
    json_body: dict | None = None,
) -> dict:
    response = client.request(
        method,
        url,
        headers=_headers(token),
        json=json_body,
    )
    try:
        payload = response.json()
    except ValueError:
        payload = {"detail": response.text[:500]}
    if response.is_error:
        raise RuntimeError(
            f"{method} {url} 返回 HTTP {response.status_code}："
            f"{json.dumps(payload, ensure_ascii=False)}"
        )
    return payload if isinstance(payload, dict) else {"items": payload}


def _app_items(payload: dict) -> list[dict]:
    items = payload.get("items") or payload.get("apps") or payload.get("data")
    if isinstance(items, dict):
        items = items.get("items") or items.get("apps")
    return [item for item in (items or []) if isinstance(item, dict)]


def _ensure_app(
    client: httpx.Client,
    portal: str,
    token: str,
    *,
    app_code: str,
    app_name: str,
    app_url: str,
) -> tuple[int, bool]:
    payload = _request(
        client, "GET", f"{portal}/api/apps/all", token=token,
    )
    existing = next(
        (
            item for item in _app_items(payload)
            if str(item.get("app_code") or "").strip().lower() == app_code
        ),
        None,
    )
    if existing:
        app_id = int(existing.get("id") or existing.get("app_id") or 0)
        if not app_id:
            raise RuntimeError("门户已存在该 app_code，但响应中没有应用 ID")
        print(f"应用已注册：{app_name} / {app_code} / id={app_id}")
        return app_id, False

    created = _request(
        client,
        "POST",
        f"{portal}/api/apps",
        token=token,
        json_body={
            "app_code": app_code,
            "name": app_name,
            "url": app_url,
            "icon": "询",
            "description": "自动询价、供应商比价与客户跟进系统",
            "category": "业务系统",
            "open_mode": "new_tab",
            "sort_order": 100,
            "enabled": True,
            "iam_role_ids": [],
        },
    )
    app = created.get("item") or created.get("app") or created.get("data") or created
    if isinstance(app, dict) and isinstance(app.get("item"), dict):
        app = app["item"]
    app_id = int(
        (app or {}).get("id")
        or (app or {}).get("app_id")
        or created.get("id")
        or 0
    )
    if not app_id:
        raise RuntimeError(
            "应用注册请求成功，但无法从响应中读取应用 ID；"
            f"响应：{json.dumps(created, ensure_ascii=False)}"
        )
    print(f"应用已注册：{app_name} / {app_code} / id={app_id}")
    return app_id, True


def _import_permissions(
    client: httpx.Client,
    portal: str,
    token: str,
    *,
    dry_run: bool,
) -> dict:
    content = json.dumps(rbac.manifest(), ensure_ascii=False, indent=2)
    payload = _request(
        client,
        "POST",
        f"{portal}/api/v1/iam/permissions/import",
        token=token,
        json_body={
            "content": content,
            "format": "auto",
            "dry_run": dry_run,
        },
    )
    mode = "预检" if dry_run else "正式导入"
    print(f"{mode}结果：{json.dumps(payload, ensure_ascii=False)}")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--portal",
        default=config.PORTAL_API_BASE_URL,
        help="门户 API 地址",
    )
    parser.add_argument("--app-code", default=config.PORTAL_APP_CODE)
    parser.add_argument("--app-name", default="自动询价系统")
    parser.add_argument(
        "--app-url",
        default="",
        help="门户打开本系统的地址；留空时取 SSO_CALLBACK_URL 的源站",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="预检通过后正式注册/导入；不加时只做预检，不新增应用",
    )
    args = parser.parse_args()

    token = str(os.getenv("PORTAL_ADMIN_TOKEN") or "").strip()
    if not token and sys.stdin.isatty():
        token = str(getpass.getpass("门户管理员 JWT（输入不回显）：")).strip()
    if not token:
        print("缺少 PORTAL_ADMIN_TOKEN；请使用门户管理员登录后的 JWT。", file=sys.stderr)
        return 2

    portal = _base_url(args.portal)
    app_code = str(args.app_code or "").strip().lower()
    callback = urlsplit(config.SSO_CALLBACK_URL)
    app_url = str(args.app_url or (
        f"{callback.scheme}://{callback.netloc}" if callback.scheme and callback.netloc else ""
    )).rstrip("/")
    if not app_url:
        print("缺少 --app-url，且 SSO_CALLBACK_URL 无法解析出应用地址。", file=sys.stderr)
        return 2

    with httpx.Client(timeout=20) as client:
        if not args.apply:
            apps = _request(client, "GET", f"{portal}/api/apps/all", token=token)
            exists = any(
                str(item.get("app_code") or "").strip().lower() == app_code
                for item in _app_items(apps)
            )
            if not exists:
                print(
                    f"门户尚未注册 app_code={app_code}。"
                    "加 --apply 可注册应用并导入权限点。"
                )
                return 0
            _import_permissions(client, portal, token, dry_run=True)
            print("预检完成。确认无误后加 --apply 正式导入权限点。")
            return 0
        _ensure_app(
            client,
            portal,
            token,
            app_code=app_code,
            app_name=args.app_name,
            app_url=app_url,
        )
        _import_permissions(client, portal, token, dry_run=True)
        _import_permissions(client, portal, token, dry_run=False)
    print(
        "完成。下一步请到门户“角色管理”给 admin、department_manager、gm、"
        "position_procurement 分配 ais:* 权限点；权限导入不会自动授权角色。"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
