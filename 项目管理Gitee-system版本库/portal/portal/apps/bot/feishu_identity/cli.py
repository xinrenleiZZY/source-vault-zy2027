"""身份采集模块测试命令。"""
from __future__ import annotations

import argparse
import json

from .card_builder import build_identity_card
from .config import IdentityConfig
from .event_parser import mask_open_id
from .identity_service import IdentityService
from .message_sender import IdentityCardSender


def _sender(config: IdentityConfig) -> tuple[IdentityService, IdentityCardSender]:
    service = IdentityService(config)
    return service, IdentityCardSender(service.provider, config.api_base)


def main() -> None:
    parser = argparse.ArgumentParser(prog="feishu-identity")
    sub = parser.add_subparsers(dest="command", required=True)

    send = sub.add_parser("send-card")
    send.add_argument("--chat-id", required=True)
    send.add_argument("--campaign-id", default="")

    sub.add_parser("health")
    sub.add_parser("list")

    args = parser.parse_args()
    config = IdentityConfig.from_env()
    service, sender = _sender(config)

    if args.command == "send-card":
        campaign = args.campaign_id or config.campaign_id
        message_id = sender.send_card(
            args.chat_id,
            build_identity_card(campaign),
        )
        print(json.dumps({
            "ok": True,
            "chat_id": args.chat_id,
            "campaign_id": campaign,
            "message_id": message_id,
        }, ensure_ascii=False))
        return

    rows = service.store.identities()
    if args.command == "list":
        print(json.dumps({
            "count": len(rows),
            "identities": [
                {
                    **row,
                    "open_id": mask_open_id(str(row.get("open_id") or "")),
                }
                for row in rows
            ],
        }, ensure_ascii=False, indent=2))
        return

    token_ok = False
    token_error = ""
    try:
        token_ok = bool(service.provider.get())
    except Exception as exc:
        token_error = str(exc)
    print(json.dumps({
        "ok": token_ok,
        "app_id_configured": bool(config.app_id),
        "app_secret_configured": bool(config.app_secret),
        "store_path": config.store_path,
        "store_exists": service.store.path.exists(),
        "identity_count": len(rows),
        "allowed_chat_count": len(config.allowed_chat_ids),
        "api_token_configured": bool(config.api_token),
        "token_ok": token_ok,
        "token_error": token_error,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
