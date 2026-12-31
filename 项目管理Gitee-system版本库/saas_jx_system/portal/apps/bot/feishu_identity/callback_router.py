"""把飞书卡片回调分发给身份服务。"""
from __future__ import annotations

import logging

from .identity_service import IdentityService

log = logging.getLogger("xiaohui-identity")


def build_card_action_handler(service: IdentityService):
    def handler(event) -> dict:
        try:
            from .event_parser import extract_card_action

            parsed = extract_card_action(event)
            action = str(parsed.get("action") or "")
            if action.startswith(
                (
                    "identity_manage_",
                    "identity_auth_",
                    "identity_admin_",
                    "group_member_",
                )
            ):
                return service.handle_management_action(event)
            result = service.bind_from_card(event)
            status = result.get("status") or ""
            name = result.get("employee_name") or ""
            if status == "ALREADY_VERIFIED":
                text = f"身份已确认：{name}"
            elif status == "PENDING_REVIEW":
                text = f"已采集 {name}，该员工存在多个飞书账号，待人工审核"
            else:
                text = f"身份确认成功：{name}"
            toast_type = "success" if status != "PENDING_REVIEW" else "warning"
        except Exception as exc:
            log.exception("card identity bind failed")
            text = f"身份确认失败：{exc}"
            toast_type = "error"
        # WebSocket SDK 会直接把 dict 序列化返回；避免不同 SDK 版本间的
        # CallBackToast 类身份不一致导致类型校验失败。
        return {"toast": {"type": toast_type, "content": text[:300]}}

    return handler
