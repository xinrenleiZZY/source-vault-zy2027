"""独立进程运行的机器人卡片事件监听器。"""
from __future__ import annotations

import argparse
import logging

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
from lark_oapi.api.im.v1.model.p2_im_message_recalled_v1 import (
    P2ImMessageRecalledV1,
)
from lark_oapi.api.im.v1.model.p2_im_message_receive_v1 import (
    P2ImMessageReceiveV1,
)
from lark_oapi.ws import Client as WSClient

from .callback_router import build_card_action_handler
from .config import IdentityConfig
from .identity_service import IdentityService


def _ignore_message(_: P2ImMessageReceiveV1) -> None:
    return None


def _ignore_recalled(_: P2ImMessageRecalledV1) -> None:
    return None


def _ignore_read(_: P2ImMessageMessageReadV1) -> None:
    return None


def _ignore_reaction_created(_: P2ImMessageReactionCreatedV1) -> None:
    return None


def _ignore_reaction_deleted(_: P2ImMessageReactionDeletedV1) -> None:
    return None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-id", required=True)
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    log = logging.getLogger("identity-card-worker")
    config = IdentityConfig.from_env()
    service = IdentityService(config)
    bot = service.registry.get(app_id=args.app_id)
    if bot is None:
        raise SystemExit(f"机器人不存在或缺少凭据：{args.app_id}")

    handler = (
        EventDispatcherHandler.builder("", "")
        .register_p2_im_message_receive_v1(_ignore_message)
        .register_p2_im_message_recalled_v1(_ignore_recalled)
        .register_p2_im_message_message_read_v1(_ignore_read)
        .register_p2_im_message_reaction_created_v1(_ignore_reaction_created)
        .register_p2_im_message_reaction_deleted_v1(_ignore_reaction_deleted)
        .register_p2_card_action_trigger(build_card_action_handler(service))
        .build()
    )
    log.info(
        "identity card worker starting: bot=%s app_id=%s",
        bot.name,
        bot.app_id,
    )
    WSClient(
        bot.app_id,
        bot.app_secret,
        event_handler=handler,
        log_level=LogLevel.INFO,
    ).start()


if __name__ == "__main__":
    main()
