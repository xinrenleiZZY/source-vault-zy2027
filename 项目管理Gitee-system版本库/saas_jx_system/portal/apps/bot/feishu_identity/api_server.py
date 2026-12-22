"""飞书身份采集管理 API。"""
from __future__ import annotations

import json
import logging
import os
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from .config import IdentityConfig
from .callback_router import build_card_action_handler
from .event_parser import mask_open_id
from .identity_service import IdentityService
from .message_sender import IdentityCardSender
from .token_auth import TokenAuthError

log = logging.getLogger("feishu-identity-api")


class IdentityApi:
    def __init__(self, config: IdentityConfig) -> None:
        self.config = config
        self.service = IdentityService(config)
        self.sender = IdentityCardSender(self.service.provider, config.api_base)
        self.card_action_handler = build_card_action_handler(self.service)

    def health(self) -> dict:
        token_ok = False
        token_error = ""
        try:
            token_ok = bool(self.service.provider.get())
        except Exception as exc:
            token_error = str(exc)
        return {
            "ok": token_ok,
            "service": "feishu-identity-api",
            "app_id_configured": bool(self.config.app_id),
            "app_secret_configured": bool(self.config.app_secret),
            "api_token_configured": bool(self.config.api_token),
            "store_exists": self.service.store.path.exists(),
            "identity_count": len(self.service.store.identities()),
            "allowed_chat_count": len(self.service.whitelist.chat_ids()),
            "bot_count": len(self.service.registry.refresh()),
            "bot_registry_error": self.service.registry.last_error,
            "feishu_token_ok": token_ok,
            "feishu_token_error": token_error,
        }

    def list_employees(self, query: dict[str, list[str]]) -> dict:
        rows = [
            {
                **row,
                "bot_name": row.get("bot_name")
                or self.service.registry.name_for_app_id(
                    str(row.get("app_id") or "")
                ),
            }
            for row in self.service.store.identities()
        ]
        chat_id = _first(query, "chat_id")
        campaign_id = _first(query, "campaign_id")
        status = _first(query, "status")
        bot_name = _first(query, "bot_name")
        if chat_id:
            rows = [row for row in rows if row.get("chat_id") == chat_id]
        if campaign_id:
            rows = [
                row for row in rows if row.get("campaign_id") == campaign_id
            ]
        if status:
            rows = [
                row
                for row in rows
                if str(row.get("status") or "").upper() == status.upper()
            ]
        if bot_name:
            normalized = bot_name.replace(" ", "").lower()
            rows = [
                row
                for row in rows
                if str(row.get("bot_name") or "").replace(
                    " ", ""
                ).lower() == normalized
            ]
        total = len(rows)
        try:
            offset = max(0, int(_first(query, "offset", "0")))
        except ValueError:
            offset = 0
        try:
            limit = min(500, max(1, int(_first(query, "limit", "100"))))
        except ValueError:
            limit = 100
        page = rows[offset:offset + limit]
        if _first(query, "mask_open_id").lower() in ("1", "true", "yes"):
            page = [
                {
                    **row,
                    "open_id": mask_open_id(str(row.get("open_id") or "")),
                    "open_id_masked": True,
                }
                for row in page
            ]
        return {
            "total": total,
            "offset": offset,
            "limit": limit,
            "identities": page,
        }

    def get_employee(self, open_id: str) -> dict | None:
        for row in self.service.store.identities():
            if row.get("open_id") == open_id:
                return {
                    **row,
                    "bot_name": row.get("bot_name")
                    or self.service.registry.name_for_app_id(
                        str(row.get("app_id") or "")
                    ),
                }
        return None

    def send_card(self, body: dict) -> dict:
        chat_id = str(body.get("chat_id") or "").strip()
        campaign_id = str(
            body.get("campaign_id") or self.config.campaign_id
        ).strip()
        bot_name = str(body.get("bot_name") or "").strip()
        if not chat_id:
            raise ValueError("缺少 chat_id")
        if not self.service.is_chat_allowed(chat_id):
            raise ValueError("该 chat_id 未加入身份采集群白名单")
        message_id = self.service.send_identity_card(
            chat_id,
            campaign_id,
            bot_name,
        )
        return {
            "bot_name": bot_name or self.config.default_bot_name,
            "chat_id": chat_id,
            "campaign_id": campaign_id,
            "message_id": message_id,
        }

    def import_employees(self, body: dict) -> dict:
        open_ids = _open_ids_from_body(body, required=True)
        return self.service.import_open_ids(
            open_ids,
            chat_id=str(body.get("chat_id") or "").strip(),
            campaign_id=str(body.get("campaign_id") or "").strip(),
            bot_name=str(body.get("bot_name") or "").strip(),
        )

    def resolve_names(self, body: dict) -> dict:
        open_ids = _open_ids_from_body(body, required=False)
        return self.service.resolve_names(
            open_ids,
            bot_name=str(body.get("bot_name") or "").strip(),
        )

    def list_bots(self) -> dict:
        return self.service.list_bots()

    def list_chat_whitelist(self) -> dict:
        return self.service.list_chat_whitelist()

    def add_chat_whitelist(self, body: dict) -> dict:
        return self.service.add_chat_whitelist(
            _chat_ids_from_body(body),
            label=str(body.get("label") or "").strip(),
        )

    def remove_chat_whitelist(self, body: dict) -> dict:
        return self.service.remove_chat_whitelist(_chat_ids_from_body(body))

    def authenticate_token(
        self,
        token: str,
        require_permanent: bool = False,
    ) -> str | None:
        return self.service.authenticate_token(token, require_permanent)

    def issue_temporary_token(self, token: str, body: dict) -> dict:
        return self.service.issue_temporary_token(
            token,
            str(body.get("ttl") or ""),
        )

    def prepare_permanent_token_change(self, token: str, body: dict) -> dict:
        password = str(body.get("password") or "")
        if not password:
            raise ValueError("缺少 password")
        return self.service.prepare_permanent_token_change(
            token,
            password,
        )

    def confirm_permanent_token_change(self, token: str, body: dict) -> dict:
        password = str(body.get("password") or "")
        if not password:
            raise ValueError("缺少 password")
        return self.service.confirm_permanent_token_change(
            password,
            permanent_token=token,
        )


def _first(query: dict[str, list[str]], key: str, default: str = "") -> str:
    values = query.get(key) or []
    return str(values[0]) if values else default


def _open_ids_from_body(body: dict, required: bool) -> list[str] | None:
    raw = body.get("open_ids")
    if raw is None:
        raw = body.get("user_ids")
    if isinstance(raw, str):
        values = [item.strip() for item in raw.split(",") if item.strip()]
    elif isinstance(raw, list):
        values = [str(item).strip() for item in raw if str(item).strip()]
    elif required:
        values = []
    else:
        return None
    if required and not values:
        raise ValueError("缺少 open_ids")
    return values


def _chat_ids_from_body(body: dict) -> list[str]:
    raw = body.get("chat_ids")
    if raw is None:
        raw = body.get("chat_id")
    if isinstance(raw, str):
        values = [item.strip() for item in raw.split(",") if item.strip()]
    elif isinstance(raw, list):
        values = [str(item).strip() for item in raw if str(item).strip()]
    else:
        values = []
    if not values:
        raise ValueError("缺少 chat_id/chat_ids")
    return values


def _handler(api: IdentityApi):
    class Handler(BaseHTTPRequestHandler):
        server_version = "FeishuIdentityAPI/1.0"
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args) -> None:
            log.info("%s - %s", self.address_string(), fmt % args)

        def _send(self, status: int, payload: dict) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            if status >= 400:
                self.send_header("Connection", "close")
                self.close_connection = True
            self.end_headers()
            self.wfile.write(raw)

        def _error(self, status: int, code: str, message: str) -> None:
            self._send(
                status,
                {"ok": False, "error": {"code": code, "message": message}},
            )

        def _request_token(self) -> str:
            provided = self.headers.get("X-API-Token") or ""
            auth = self.headers.get("Authorization") or ""
            if not provided and auth.lower().startswith("bearer "):
                provided = auth[7:].strip()
            return provided

        def _authorized(self, require_permanent: bool = False) -> bool:
            provided = self._request_token()
            auth_type = api.authenticate_token(provided, require_permanent)
            if auth_type is None:
                self._error(
                    HTTPStatus.UNAUTHORIZED,
                    "UNAUTHORIZED",
                    (
                        "需要有效的永久令牌"
                        if require_permanent
                        else "缺少、错误或已过期的 X-API-Token"
                    ),
                )
                return False
            self.auth_token_type = auth_type
            return True

        def _body(self) -> dict:
            try:
                length = min(int(self.headers.get("Content-Length") or 0), 1024 * 1024)
            except ValueError as exc:
                raise ValueError("Content-Length 无效") from exc
            raw = self.rfile.read(length) if length else b"{}"
            try:
                data = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError("请求体必须是 JSON") from exc
            if not isinstance(data, dict):
                raise ValueError("请求体必须是 JSON 对象")
            return data

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/api/feishu/identity/ping":
                self._send(HTTPStatus.OK, {"ok": True, "service": "feishu-identity-api"})
                return
            if not self._authorized():
                return
            query = parse_qs(parsed.query)
            try:
                if parsed.path == "/api/feishu/identity/health":
                    data = api.health()
                    self._send(HTTPStatus.OK if data["ok"] else 503, data)
                    return
                if parsed.path == "/api/feishu/identity/employees":
                    self._send(HTTPStatus.OK, {"ok": True, **api.list_employees(query)})
                    return
                if parsed.path == "/api/feishu/identity/bots":
                    self._send(HTTPStatus.OK, {"ok": True, **api.list_bots()})
                    return
                if parsed.path == "/api/feishu/identity/whitelist":
                    data = api.list_chat_whitelist()
                    self._send(HTTPStatus.OK, {"ok": True, **data})
                    return
                prefix = "/api/feishu/identity/employees/"
                if parsed.path.startswith(prefix):
                    open_id = unquote(parsed.path[len(prefix):])
                    row = api.get_employee(open_id)
                    if row is None:
                        self._error(HTTPStatus.NOT_FOUND, "NOT_FOUND", "员工不存在")
                    else:
                        self._send(HTTPStatus.OK, {"ok": True, "identity": row})
                    return
                self._error(HTTPStatus.NOT_FOUND, "NOT_FOUND", "接口不存在")
            except Exception as exc:
                log.exception("identity API GET failed")
                self._error(HTTPStatus.INTERNAL_SERVER_ERROR, "INTERNAL_ERROR", str(exc))

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            permanent_routes = {
                "/api/feishu/identity/tokens/temporary",
                "/api/feishu/identity/tokens/permanent/change",
                "/api/feishu/identity/tokens/permanent/confirm",
            }
            if not self._authorized(parsed.path in permanent_routes):
                return
            try:
                if parsed.path == "/api/feishu/identity/cards":
                    data = api.send_card(self._body())
                    self._send(HTTPStatus.OK, {"ok": True, **data})
                    return
                if parsed.path == "/api/feishu/identity/employees/import":
                    data = api.import_employees(self._body())
                    self._send(HTTPStatus.OK, {"ok": True, **data})
                    return
                if parsed.path == "/api/feishu/identity/employees/resolve-names":
                    data = api.resolve_names(self._body())
                    self._send(HTTPStatus.OK, {"ok": True, **data})
                    return
                if parsed.path == "/api/feishu/identity/whitelist/add":
                    data = api.add_chat_whitelist(self._body())
                    self._send(HTTPStatus.OK, {"ok": True, **data})
                    return
                if parsed.path == "/api/feishu/identity/whitelist/update":
                    data = api.add_chat_whitelist(self._body())
                    self._send(HTTPStatus.OK, {"ok": True, **data})
                    return
                if parsed.path == "/api/feishu/identity/whitelist/remove":
                    data = api.remove_chat_whitelist(self._body())
                    self._send(HTTPStatus.OK, {"ok": True, **data})
                    return
                if parsed.path == "/api/feishu/identity/tokens/temporary":
                    data = api.issue_temporary_token(
                        self._request_token(),
                        self._body(),
                    )
                    self._send(HTTPStatus.OK, {"ok": True, **data})
                    return
                if parsed.path == "/api/feishu/identity/tokens/permanent/change":
                    data = api.prepare_permanent_token_change(
                        self._request_token(),
                        self._body(),
                    )
                    self._send(HTTPStatus.OK, {"ok": True, **data})
                    return
                if parsed.path == "/api/feishu/identity/tokens/permanent/confirm":
                    data = api.confirm_permanent_token_change(
                        self._request_token(),
                        self._body(),
                    )
                    self._send(HTTPStatus.OK, {"ok": True, **data})
                    return
                if parsed.path == "/api/feishu/identity/events/card":
                    data = api.card_action_handler(self._body())
                    self._send(HTTPStatus.OK, data)
                    return
                self._error(HTTPStatus.NOT_FOUND, "NOT_FOUND", "接口不存在")
            except ValueError as exc:
                self._error(HTTPStatus.BAD_REQUEST, "BAD_REQUEST", str(exc))
            except PermissionError as exc:
                self._error(HTTPStatus.FORBIDDEN, "FORBIDDEN", str(exc))
            except TokenAuthError as exc:
                self._error(HTTPStatus.CONFLICT, "CONFLICT", str(exc))
            except RuntimeError as exc:
                message = str(exc)
                if "99991672" in message or "contact:user.basic_profile" in message:
                    self._error(
                        HTTPStatus.BAD_GATEWAY,
                        "FEISHU_PERMISSION_DENIED",
                        message,
                    )
                else:
                    self._error(
                        HTTPStatus.BAD_GATEWAY,
                        "FEISHU_API_ERROR",
                        message,
                    )
            except Exception as exc:
                log.exception("identity API POST failed")
                self._error(HTTPStatus.INTERNAL_SERVER_ERROR, "INTERNAL_ERROR", str(exc))

    return Handler


def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    config = IdentityConfig.from_env()
    if not config.api_token:
        raise SystemExit("缺少 FEISHU_IDENTITY_API_TOKEN")
    api = IdentityApi(config)
    server = ThreadingHTTPServer(
        (config.api_host, config.api_port),
        _handler(api),
    )
    log.info(
        "feishu identity API listening on %s:%s identities=%s",
        config.api_host,
        config.api_port,
        len(api.service.store.identities()),
    )
    server.serve_forever()


if __name__ == "__main__":
    main()
