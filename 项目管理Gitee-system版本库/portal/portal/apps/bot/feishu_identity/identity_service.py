"""身份确认与幂等绑定。"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .chat_whitelist import ChatWhitelistStore
from .bot_registry import BotCredential, BotRegistry
from .config import IdentityConfig
from .event_parser import extract_card_action, extract_event_app_id, mask_open_id
from .identity_auth import (
    VALIDITY_DAYS,
    IdentityAuthStore,
    expires_at,
    validity_label,
)
from .group_member_store import GroupMemberStore, build_group_member_export
from .json_identity_store import JsonIdentityStore
from .message_sender import IdentityCardSender
from .token_auth import TokenAuthStore, verify_password
from .token_provider import TenantTokenProvider
from .user_directory import list_group_members, lookup_group_member, lookup_users

log = logging.getLogger("xiaohui-identity")
SHANGHAI = timezone(timedelta(hours=8))


class IdentityService:
    def __init__(self, config: IdentityConfig) -> None:
        self.config = config
        self.store = JsonIdentityStore(config.store_path)
        self.whitelist = ChatWhitelistStore(
            str(Path(config.store_path).with_name(
                "feishu_identity_chat_whitelist.json"
            )),
            config.allowed_chat_ids,
        )
        self.auth = TokenAuthStore(
            str(Path(config.store_path).with_name(
                "feishu_identity_tokens.json"
            )),
            config.api_token,
            config.admin_password_hash,
        )
        self.authorization = IdentityAuthStore(
            str(Path(config.store_path).with_name(
                "feishu_identity_auth.json"
            ))
        )
        self.group_members = GroupMemberStore(
            str(Path(config.store_path).with_name(
                "feishu_group_members.json"
            ))
        )
        self.authorization.relocate_auto_grants(
            config.app_id,
            config.default_bot_name,
        )
        self.registry = BotRegistry(
            config.credentials_api_url,
            config.credentials_api_token,
            config.default_bot_name,
            config.app_id,
            config.app_secret,
            config.request_timeout,
        )
        self.provider = TenantTokenProvider(
            config.app_id,
            config.app_secret,
            config.api_base,
            config.request_timeout,
        )
        self._providers: dict[str, TenantTokenProvider] = {
            config.app_id: self.provider
        }
        self._senders: dict[str, IdentityCardSender] = {}
        self._listener_processes: dict[str, subprocess.Popen] = {}
        self._listener_lock = threading.Lock()

    def bind_from_card(self, event) -> dict:
        parsed = extract_card_action(event)
        open_id = parsed["open_id"]
        event_id = parsed["event_id"]
        chat_id = parsed["chat_id"]
        campaign_id = parsed["campaign_id"] or self.config.campaign_id

        if parsed["action"] != "bind_employee_identity":
            raise RuntimeError("未知卡片操作")
        if not open_id:
            raise RuntimeError("飞书回调缺少 operator.open_id")
        event_app_id = extract_event_app_id(event)
        bot = (
            self.registry.get(app_id=event_app_id)
            if event_app_id
            else self.registry.get()
        )
        if bot is None:
            raise RuntimeError("无法识别卡片所属机器人")
        provider = self._provider_for(bot)
        if not self.is_chat_allowed(chat_id):
            raise RuntimeError("当前群未加入身份采集测试白名单")
        log.info(
            "identity click received: open_id=%s chat=%s event=%s",
            mask_open_id(open_id),
            chat_id,
            event_id,
        )

        previous = self.store.find_event(event_id)
        if previous:
            return {
                "status": "ALREADY_VERIFIED",
                "employee_name": previous.get("employee_name") or "",
                "open_id": open_id,
            }

        lookup_source = "contact_basic_batch"
        try:
            users = lookup_users(
                [open_id],
                provider,
                self.config.api_base,
                self.config.request_timeout,
            )
            user = users.get(open_id) or {}
        except RuntimeError as contact_error:
            log.warning(
                "contact lookup unavailable, fallback to chat member: %s",
                contact_error,
            )
            user = lookup_group_member(
                chat_id,
                open_id,
                provider,
                self.config.api_base,
                self.config.request_timeout,
            )
            lookup_source = "chat_member"
        i18n = user.get("i18n_name") or {}
        employee_name = str(
            (i18n.get("zh_cn") if isinstance(i18n, dict) else "")
            or user.get("name")
            or ""
        ).strip()
        if not employee_name:
            raise RuntimeError("飞书用户资料中没有可用姓名")

        identity = {
            "open_id": open_id,
            "employee_id": str(
                user.get("employee_no") or user.get("employee_id") or ""
            ),
            "employee_name": employee_name,
            "template_name_text": employee_name,
            "chat_id": chat_id,
            "campaign_id": campaign_id,
            "app_id": self.config.app_id,
            "bot_name": bot.name,
            "source_event_id": event_id,
            "name_lookup_source": lookup_source,
            "verified_at": datetime.now(SHANGHAI).isoformat(timespec="seconds"),
            "status": "VERIFIED",
        }
        saved, status = self.store.bind(identity)
        log.info(
            "identity bound: open_id=%s name=%s chat=%s status=%s event=%s",
            mask_open_id(open_id),
            employee_name,
            chat_id,
            status,
            event_id,
        )
        return {
            "status": status,
            "employee_name": saved.get("employee_name") or "",
            "open_id": open_id,
        }

    def send_management_card(self, chat_id: str) -> str:
        from .card_builder import build_identity_management_card

        bot = self.registry.get()
        if bot is None:
            raise RuntimeError("没有可用的飞书机器人凭据")
        return self._sender_for(bot).send_card(
            chat_id,
            build_identity_management_card(
                self.config.campaign_id,
                self.registry.refresh(),
                self.whitelist.list_entries(),
            ),
        )

    def send_group_management_card(self, chat_id: str) -> str:
        from .card_builder import build_group_management_card

        bot = self.registry.get()
        if bot is None:
            raise RuntimeError("没有可用的飞书机器人凭据")
        return self._sender_for(bot).send_card(
            chat_id,
            build_group_management_card(self.whitelist.list_entries()),
        )

    def send_robot_management_card(self, chat_id: str) -> str:
        from .card_builder import build_robot_management_card

        bot = self.registry.get()
        if bot is None:
            raise RuntimeError("没有可用的飞书机器人凭据")
        return self._sender_for(bot).send_card(
            chat_id,
            build_robot_management_card(self.registry.refresh()),
        )

    def send_identity_auth_card(self, chat_id: str) -> str:
        from .card_builder import build_identity_auth_card

        bot = self.registry.get()
        if bot is None:
            raise RuntimeError("没有可用的飞书机器人凭据")
        return self._sender_for(bot).send_card(
            chat_id,
            build_identity_auth_card(self.registry.refresh()),
        )

    def send_admin_auth_card(self, chat_id: str) -> str:
        from .card_builder import build_admin_auth_card

        bot = self.registry.get()
        if bot is None:
            raise RuntimeError("没有可用的飞书机器人凭据")
        return self._sender_for(bot).send_card(
            chat_id,
            build_admin_auth_card(),
        )

    def send_group_member_collection_card(self, chat_id: str) -> str:
        from .card_builder import build_group_member_collection_card

        bot = self.registry.get()
        if bot is None:
            raise RuntimeError("没有可用的飞书机器人凭据")
        return self._sender_for(bot).send_card(
            chat_id,
            build_group_member_collection_card(
                self.registry.refresh(),
                self.whitelist.list_entries(),
            ),
        )

    def handle_management_action(self, event) -> dict:
        from .report import build_identity_export

        parsed = extract_card_action(event)
        form = parsed.get("form_value") or {}
        action = parsed.get("action") or ""
        token = str(form.get("token") or "").strip()
        operator_open_id = parsed.get("open_id") or ""
        event_app_id = extract_event_app_id(event)
        protected_actions = {
            "identity_auth_approve",
            "identity_auth_review_list",
            "identity_auth_admin_register",
            "identity_manage_group_save",
            "identity_manage_group_remove",
            "identity_manage_group_list",
        }
        no_rights = {
            "toast": {
                "type": "warning",
                "content": "无权使用，请使用[身份认证卡片]申请",
            }
        }
        token_free_actions = {
            "identity_auth_submit",
            "identity_auth_approve",
            "identity_auth_review_list",
        }
        if action not in token_free_actions:
            if token:
                if self.authenticate_token(token) is None:
                    return {
                        "toast": {
                            "type": "error",
                            "content": "身份令牌无效",
                        }
                    }
            elif not self.has_active_authorization(
                operator_open_id,
                event_app_id,
                parsed.get("union_id") or "",
            ):
                return no_rights
        if action in protected_actions and not self.is_superadmin(
            operator_open_id,
            event_app_id,
        ):
            return {
                "toast": {
                    "type": "error",
                    "content": "仅唯一超管可以执行此操作",
                }
            }
        bot_name = str(form.get("bot_name") or "").strip()
        chat_id = str(form.get("chat_id") or "").strip()
        if action == "identity_manage_start":
            if not chat_id.startswith("oc_"):
                return {
                    "toast": {
                        "type": "error",
                        "content": "群 ID 必须以 oc_ 开头",
                    }
                }
            if not self.is_chat_allowed(chat_id):
                return {
                    "toast": {
                        "type": "error",
                        "content": "该群未加入身份采集白名单",
                    }
                }
            campaign_id = str(
                form.get("campaign_id") or self.config.campaign_id
            ).strip()
            message_id = self.send_identity_card(
                chat_id,
                campaign_id,
                bot_name,
            )
            return {
                "toast": {
                    "type": "success",
                    "content": (
                        f"身份卡已发送：{bot_name or self.config.default_bot_name}"
                        f" / {message_id}"
                    ),
                }
            }

        if action == "identity_manage_export":
            format_value = str(form.get("export_format") or "txt").strip().lower()
            if format_value not in ("txt", "json"):
                return {
                    "toast": {
                        "type": "error",
                        "content": "导出格式只支持 txt 或 json",
                    }
                }
            rows = self.identities_with_bot_names()
            if bot_name:
                normalized = "".join(bot_name.split()).lower()
                rows = [
                    row
                    for row in rows
                    if "".join(
                        str(row.get("bot_name") or "").split()
                    ).lower() == normalized
                ]
            if chat_id:
                rows = [
                    row for row in rows if row.get("chat_id") == chat_id
                ]
            if not rows:
                return {
                    "toast": {
                        "type": "warning",
                        "content": "没有匹配的身份记录",
                    }
                }
            filename, content, content_type = build_identity_export(
                rows,
                chat_id,
                format_value,
            )
            event_bot = self.registry.get(
                app_id=extract_event_app_id(event)
            ) or self.registry.get()
            if event_bot is None:
                return {
                    "toast": {
                        "type": "error",
                        "content": "无法识别当前机器人",
                    }
                }
            sender = self._sender_for(event_bot)
            reply_chat_id = parsed.get("chat_id") or chat_id
            if not reply_chat_id:
                return {
                    "toast": {
                        "type": "error",
                        "content": "无法识别回复会话",
                    }
                }
            file_key = sender.upload_file(filename, content, content_type)
            sender.send_file(reply_chat_id, file_key)
            return {
                "toast": {
                    "type": "success",
                    "content": f"身份名单已发送：{filename}",
                }
            }

        if action == "identity_manage_group_save":
            chat_id = str(
                form.get("new_chat_id") or chat_id
            ).strip()
            if not chat_id.startswith("oc_"):
                return {
                    "toast": {
                        "type": "error",
                        "content": "群 ID 必须以 oc_ 开头",
                    }
                }
            label = str(form.get("group_label") or "").strip()
            result = self.add_chat_whitelist([chat_id], label)
            return {
                "toast": {
                    "type": "success",
                    "content": (
                        f"群白名单已更新：{chat_id}；"
                        f"新增 {result['added']}，更新 {result['updated']}，"
                        f"未变化 {result['existing']}"
                    ),
                }
            }

        if action == "identity_manage_group_remove":
            chat_id = str(
                form.get("new_chat_id") or chat_id
            ).strip()
            if not chat_id.startswith("oc_"):
                return {
                    "toast": {
                        "type": "error",
                        "content": "群 ID 必须以 oc_ 开头",
                    }
                }
            result = self.remove_chat_whitelist([chat_id])
            return {
                "toast": {
                    "type": "success",
                    "content": (
                        f"群白名单已移除：{chat_id}；"
                        f"移除 {result['removed']}"
                    ),
                }
            }

        if action == "identity_manage_group_list":
            entries = self.list_chat_whitelist()["entries"]
            if not entries:
                return {
                    "toast": {
                        "type": "warning",
                        "content": "当前群白名单为空",
                    }
                }
            event_bot = self.registry.get(
                app_id=extract_event_app_id(event)
            ) or self.registry.get()
            reply_chat_id = parsed.get("chat_id")
            if event_bot is None or not reply_chat_id:
                return {
                    "toast": {
                        "type": "error",
                        "content": "无法识别回复机器人或会话",
                    }
                }
            lines = [f"当前身份采集群白名单共 {len(entries)} 项："]
            for entry in entries:
                source = (
                    "环境变量"
                    if entry.get("source") == "environment"
                    else "在线添加"
                )
                lines.append(
                    f"- {entry.get('chat_id')} | "
                    f"{entry.get('label') or '未命名'} | {source}"
                )
            self._sender_for(event_bot).send_text(
                reply_chat_id,
                "\n".join(lines),
            )
            return {
                "toast": {
                    "type": "success",
                    "content": "群白名单已发送",
                }
            }

        if action == "identity_manage_robot_list":
            data = self.list_bots()
            event_bot = self.registry.get(
                app_id=extract_event_app_id(event)
            ) or self.registry.get()
            reply_chat_id = parsed.get("chat_id")
            if event_bot is None or not reply_chat_id:
                return {
                    "toast": {
                        "type": "error",
                        "content": "无法识别回复机器人或会话",
                    }
                }
            lines = [f"可用机器人共 {data['count']} 个："]
            for item in data["bots"]:
                lines.append(
                    f"- {item['name']} | {item['app_id']} | "
                    f"Secret:{'已配置' if item['app_secret_configured'] else '缺失'} | "
                    f"OpenID:{'已配置' if item['open_id_configured'] else '未配置'} | "
                    f"监听:{'已启用' if item['active'] else '未启用'}"
                )
            self._sender_for(event_bot).send_text(
                reply_chat_id,
                "\n".join(lines),
            )
            return {
                "toast": {
                    "type": "success",
                    "content": "机器人列表已发送",
                }
            }

        if action == "identity_manage_robot_enable":
            if not bot_name:
                return {
                    "toast": {
                        "type": "error",
                        "content": "启用监听时机器人名称不能为空",
                    }
                }
            result = self.start_bot_listener(bot_name)
            return {
                "toast": {
                    "type": "success" if result["started"] else "warning",
                    "content": result["message"],
                }
            }

        if action == "identity_auth_submit":
            validity = str(form.get("validity") or "1m").strip()
            request = self.submit_identity_authorization(
                token,
                parsed.get("open_id") or "",
                validity,
                str(form.get("user_identity") or "").strip(),
                bot_name,
                parsed.get("union_id") or "",
            )
            return {
                "toast": {
                    "type": "success",
                    "content": (
                        f"认证申请已提交：{request['id']}；"
                        f"有效期 {validity_label(request['validity'])}"
                    ),
                }
            }

        if action == "identity_auth_review_list":
            password = str(form.get("management_password") or "")
            if not self.verify_admin_password(password):
                return {
                    "toast": {
                        "type": "error",
                        "content": "管理密码错误",
                    }
                }
            pending = self.authorization.list_requests("PENDING")
            event_bot = self.registry.get(
                app_id=extract_event_app_id(event)
            ) or self.registry.get()
            reply_chat_id = parsed.get("chat_id")
            if event_bot is None or not reply_chat_id:
                return {
                    "toast": {
                        "type": "error",
                        "content": "无法识别回复机器人或会话",
                    }
                }
            if not pending:
                return {
                    "toast": {
                        "type": "warning",
                        "content": "当前没有待审核的身份认证申请",
                    }
                }
            lines = [f"待审核身份认证共 {len(pending)} 条："]
            for row in pending:
                lines.append(
                    f"- {row['id']} | "
                    f"{row.get('employee_name') or row.get('user_identity') or '未命名'} | "
                    f"{row.get('bot_name') or ''} | "
                    f"{mask_open_id(str(row.get('open_id') or ''))} | "
                    f"{validity_label(str(row.get('validity') or ''))} | "
                    f"{row.get('requested_at') or ''}"
                )
            self._sender_for(event_bot).send_text(
                reply_chat_id,
                "\n".join(lines),
            )
            return {
                "toast": {
                    "type": "success",
                    "content": "待审核列表已发送",
                }
            }

        if action == "identity_auth_approve":
            request_id = str(form.get("request_id") or "").strip()
            password = str(form.get("management_password") or "")
            if not request_id:
                return {
                    "toast": {
                        "type": "error",
                        "content": "请填写申请 ID",
                    }
                }
            approved = self.approve_identity_authorization(
                request_id,
                password,
                parsed.get("open_id") or "",
            )
            return {
                "toast": {
                    "type": "success",
                    "content": (
                        f"身份认证已通过：{approved['id']}；"
                        f"到期时间 {approved['expires_at']}"
                    ),
                }
            }

        if action == "identity_auth_admin_register":
            password = str(form.get("management_password") or "")
            validity = str(form.get("validity") or "1m").strip()
            request = self.direct_authorize_identity(
                token,
                password,
                parsed.get("open_id") or "",
                validity,
                str(form.get("user_identity") or "").strip(),
                bot_name,
            )
            return {
                "toast": {
                    "type": "success",
                    "content": (
                        f"管理员认证成功：{request['id']}；"
                        f"到期时间 {request['expires_at']}"
                    ),
                }
            }

        if action == "identity_admin_all_bots":
            validity = str(form.get("validity") or "1m").strip()
            password = str(form.get("management_password") or "")
            result = self.authorize_admin_all_bots(
                token,
                password,
                parsed.get("open_id") or "",
                validity,
            )
            return {
                "toast": {
                    "type": "success",
                    "content": (
                        "管理员全部机器人认证成功；"
                        f"有效期 {validity_label(str(result['admin_scope_validity']))}；"
                        f"到期时间 {result['admin_scope_expires_at']}"
                    ),
                }
            }

        if action == "group_member_collect":
            if not chat_id.startswith("oc_"):
                return {
                    "toast": {
                        "type": "error",
                        "content": "请选择目标群聊",
                    }
                }
            if not self.is_chat_allowed(chat_id):
                return {
                    "toast": {
                        "type": "error",
                        "content": "该群未加入身份采集白名单",
                    }
                }
            selected_bot = (
                self.registry.get(name=bot_name)
                if bot_name
                else self.registry.get()
            )
            if selected_bot is None:
                return {
                    "toast": {
                        "type": "error",
                        "content": "机器人不存在或缺少凭据",
                    }
                }
            format_value = str(
                form.get("export_format") or "json"
            ).strip().lower()
            if format_value not in ("txt", "json", "csv"):
                return {
                    "toast": {
                        "type": "error",
                        "content": "导出格式只支持 txt、json、csv",
                    }
                }
            members = list_group_members(
                chat_id,
                self._provider_for(selected_bot),
                self.config.api_base,
                self.config.request_timeout,
            )
            record = self.group_members.append({
                "app_id": selected_bot.app_id,
                "bot_name": selected_bot.name,
                "chat_id": chat_id,
                "total": len(members),
                "members": members,
            })
            filename, content, content_type = build_group_member_export(
                record,
                format_value,
            )
            event_bot = self.registry.get(
                app_id=extract_event_app_id(event)
            ) or self.registry.get()
            reply_chat_id = parsed.get("chat_id")
            if event_bot is None or not reply_chat_id:
                return {
                    "toast": {
                        "type": "error",
                        "content": "无法识别回复机器人或会话",
                    }
                }
            sender = self._sender_for(event_bot)
            file_key = sender.upload_file(filename, content, content_type)
            sender.send_file(reply_chat_id, file_key)
            return {
                "toast": {
                    "type": "success",
                    "content": (
                        f"群成员采集完成：{len(members)} 人；"
                        f"文件 {filename}"
                    ),
                }
            }

        return {
            "toast": {
                "type": "error",
                "content": "未知身份管理操作",
            }
        }

    def import_open_ids(
        self,
        open_ids: list[str],
        chat_id: str = "",
        campaign_id: str = "",
        bot_name: str = "",
    ) -> dict:
        bot = (
            self.registry.get(name=bot_name)
            if bot_name
            else self.registry.get()
        )
        if bot is None:
            raise RuntimeError("没有可用的飞书机器人凭据")
        normalized = _normalize_open_ids(open_ids)
        result = self.store.import_open_ids(
            bot.app_id,
            normalized["valid"],
            chat_id,
            campaign_id or self.config.campaign_id,
            bot.name,
        )
        return {
            **result,
            "invalid": normalized["invalid"],
            "bot_name": bot.name,
            "app_id": bot.app_id,
        }

    def is_chat_allowed(self, chat_id: str) -> bool:
        return bool(chat_id) and chat_id in self.whitelist.chat_ids()

    def list_chat_whitelist(self) -> dict:
        entries = self.whitelist.list_entries()
        return {
            "count": len(entries),
            "entries": entries,
        }

    def add_chat_whitelist(
        self,
        chat_ids: list[str],
        label: str = "",
    ) -> dict:
        return self.whitelist.add(chat_ids, label)

    def remove_chat_whitelist(self, chat_ids: list[str]) -> dict:
        return self.whitelist.remove(chat_ids)

    def authenticate_token(
        self,
        token: str,
        require_permanent: bool = False,
    ) -> str | None:
        return self.auth.authenticate(token, require_permanent)

    def verify_admin_password(self, password: str) -> bool:
        return bool(
            self.config.admin_password_hash
            and verify_password(password, self.config.admin_password_hash)
        )

    def submit_identity_authorization(
        self,
        token: str,
        operator_open_id: str,
        validity: str,
        user_identity: str = "",
        bot_name: str = "",
        union_id: str = "",
    ) -> dict:
        if token and self.authenticate_token(token) is None:
            raise PermissionError("身份令牌无效")
        bot = self.registry.get()
        if bot is None:
            raise RuntimeError("机器人不存在或缺少凭据")
        open_id, identity_text = self._resolve_authorization_identity(
            bot,
            operator_open_id,
            user_identity,
        )
        validity = self._authorization_validity(validity)
        employee_name = self._authorization_name(bot, open_id, identity_text)
        request = self.authorization.create_request({
            "app_id": bot.app_id,
            "bot_name": "全部机器人",
            "source_app_id": bot.app_id,
            "source_bot_name": bot.name,
            "open_id": open_id,
            "union_id": union_id,
            "user_identity": identity_text,
            "employee_name": employee_name,
            "validity": validity,
            "requested_by_open_id": operator_open_id,
            "scope": "all_bots",
        })
        self._notify_superadmin(request)
        return request

    def direct_authorize_identity(
        self,
        token: str,
        password: str,
        operator_open_id: str,
        validity: str,
        user_identity: str = "",
        bot_name: str = "",
    ) -> dict:
        if self.authenticate_token(token, require_permanent=True) is None:
            raise PermissionError("必须使用有效永久令牌")
        if not self.verify_admin_password(password):
            raise PermissionError("管理密码错误")
        bot = (
            self.registry.get(name=bot_name)
            if bot_name
            else self.registry.get()
        )
        if bot is None:
            raise RuntimeError("机器人不存在或缺少凭据")
        current_superadmin = self.authorization.get_superadmin()
        if (
            current_superadmin
            and current_superadmin.get("open_id") != operator_open_id
        ):
            raise PermissionError("系统只允许唯一超管执行管理员直接认证")
        open_id, identity_text = self._resolve_authorization_identity(
            bot,
            operator_open_id,
            user_identity,
        )
        validity = self._authorization_validity(validity)
        employee_name = self._authorization_name(bot, open_id, identity_text)
        return self.authorization.direct_register({
            "app_id": bot.app_id,
            "bot_name": bot.name,
            "open_id": open_id,
            "user_identity": identity_text,
            "employee_name": employee_name,
            "validity": validity,
            "expires_at": expires_at(validity),
            "approved_by_open_id": operator_open_id,
            "scope": "all_bots",
        })

    def authorize_admin_all_bots(
        self,
        token: str,
        password: str,
        operator_open_id: str,
        validity: str,
    ) -> dict:
        if self.authenticate_token(token, require_permanent=True) is None:
            raise PermissionError("必须使用有效永久令牌")
        if not self.verify_admin_password(password):
            raise PermissionError("管理密码错误")
        if not self.authorization.is_superadmin_identity(
            self.config.app_id,
            operator_open_id,
        ):
            raise PermissionError("仅唯一超管可以认证全部机器人")
        normalized = self._authorization_validity(validity)
        return self.authorization.set_admin_scope(
            self.config.app_id,
            operator_open_id,
            normalized,
            expires_at(normalized),
        )

    def approve_identity_authorization(
        self,
        request_id: str,
        password: str,
        reviewer_open_id: str,
    ) -> dict:
        if not self.verify_admin_password(password):
            raise PermissionError("管理密码错误")
        request = next(
            (
                row for row in self.authorization.list_requests("PENDING")
                if row.get("id") == request_id
            ),
            None,
        )
        if request is None:
            raise RuntimeError("待审核身份认证申请不存在")
        return self.authorization.approve(
            request_id,
            reviewer_open_id,
            expires_at(str(request["validity"])),
        )

    def approve_identity_authorization_as_superadmin(
        self,
        request_id: str,
        superadmin_open_id: str,
    ) -> dict:
        request = next(
            (
                row for row in self.authorization.list_requests("PENDING")
                if row.get("id") == request_id
            ),
            None,
        )
        if request is None:
            raise RuntimeError("待审核身份认证申请不存在")
        return self.authorization.approve(
            request_id,
            superadmin_open_id,
            expires_at(str(request["validity"])),
        )

    def list_identity_authorizations(
        self,
        status: str = "",
    ) -> dict:
        requests = self.authorization.list_requests(status)
        bindings = self.authorization.list_bindings(active_only=True)
        return {
            "requests": requests,
            "bindings": bindings,
            "pending_count": sum(
                1 for row in self.authorization.list_requests()
                if row.get("status") == "PENDING"
            ),
        }

    def get_superadmin(self) -> dict | None:
        return self.authorization.get_superadmin()

    def is_superadmin(
        self,
        open_id: str,
        app_id: str = "",
    ) -> bool:
        return self.authorization.is_superadmin(
            app_id or self.config.app_id,
            open_id,
        )

    def has_active_authorization(
        self,
        open_id: str,
        app_id: str = "",
        union_id: str = "",
    ) -> bool:
        return bool(
            self.authorization.get_active_binding(
                app_id or self.config.app_id,
                open_id,
                union_id,
            )
        )

    def _notify_superadmin(self, request: dict) -> None:
        superadmin = self.authorization.get_superadmin()
        if not superadmin or not superadmin.get("open_id"):
            log.warning("identity auth request created without superadmin")
            return
        bot = self.registry.get(app_id=str(superadmin.get("app_id") or ""))
        if bot is None:
            log.warning("superadmin bot credentials not found")
            return
        text = (
            "新的身份认证申请\n"
            f"申请ID：{request['id']}\n"
            f"申请人身份：{request.get('employee_name') or request.get('user_identity') or '未命名'}\n"
            f"认证open_id：{request.get('open_id') or ''}\n"
            "授权范围：全部机器人\n"
            f"有效期：{validity_label(str(request.get('validity') or ''))}\n"
            f"申请时间：{request.get('requested_at') or ''}\n\n"
            f"回复：{request['id']} 审核通过"
        )
        try:
            self._sender_for(bot).send_text_to_open_id(
                str(superadmin["open_id"]),
                text,
            )
        except Exception:
            log.exception("notify superadmin failed: request=%s", request["id"])

    def _authorization_validity(self, value: str) -> str:
        aliases = {
            "1天": "1d",
            "一天": "1d",
            "一周": "1w",
            "7天": "1w",
            "一个月": "1m",
            "30天": "1m",
            "一年": "1y",
            "365天": "1y",
        }
        normalized = aliases.get(str(value or "").strip(), str(value or "").strip().lower())
        if normalized not in VALIDITY_DAYS:
            raise ValueError("有效期只支持 1d、1w、1m、1y")
        return normalized

    def _resolve_authorization_identity(
        self,
        bot: BotCredential,
        operator_open_id: str,
        user_identity: str,
    ) -> tuple[str, str]:
        value = str(user_identity or "").strip()
        if not value:
            if not operator_open_id.startswith("ou_"):
                raise ValueError("无法自动获取当前用户 open_id")
            return operator_open_id, operator_open_id
        if value.startswith("ou_"):
            return value, value
        if value.startswith("on_"):
            raise ValueError("不接受 union_id，请提供 open_id 或员工姓名")
        normalized = "".join(value.split()).lower()
        matches = [
            row
            for row in self.store.identities()
            if row.get("app_id") == bot.app_id
            and normalized in {
                "".join(str(row.get("employee_name") or "").split()).lower(),
                "".join(str(row.get("template_name_text") or "").split()).lower(),
            }
        ]
        unique = {
            str(row.get("open_id") or "") for row in matches
            if row.get("open_id")
        }
        if len(unique) != 1:
            raise ValueError("按姓名匹配身份失败，请直接提供 open_id")
        return unique.pop(), value

    def _authorization_name(
        self,
        bot: BotCredential,
        open_id: str,
        identity_text: str,
    ) -> str:
        for row in self.store.identities():
            if (
                row.get("app_id") == bot.app_id
                and row.get("open_id") == open_id
                and row.get("template_name_text")
            ):
                return str(row["template_name_text"])
        try:
            profiles = lookup_users(
                [open_id],
                self._provider_for(bot),
                self.config.api_base,
                self.config.request_timeout,
            )
            item = profiles.get(open_id) or {}
            i18n = item.get("i18n_name") or {}
            return str(
                (i18n.get("zh_cn") if isinstance(i18n, dict) else "")
                or item.get("name")
                or identity_text
            ).strip()
        except Exception:
            return identity_text

    def issue_temporary_token(self, permanent_token: str, ttl: str) -> dict:
        return self.auth.issue_temporary(permanent_token, ttl)

    def prepare_permanent_token_change(
        self,
        permanent_token: str,
        password: str,
        chat_id: str = "",
        user_id: str = "",
    ) -> dict:
        return self.auth.prepare_change(
            permanent_token,
            password,
            chat_id,
            user_id,
        )

    def confirm_permanent_token_change(
        self,
        password: str,
        chat_id: str = "",
        user_id: str = "",
        permanent_token: str = "",
    ) -> dict:
        return self.auth.confirm_change(
            password,
            chat_id,
            user_id,
            permanent_token,
        )

    def resolve_names(
        self,
        open_ids: list[str] | None = None,
        bot_name: str = "",
    ) -> dict:
        rows = self.store.identities()
        groups: dict[str, list[str]] = {}
        if open_ids is not None:
            bot = (
                self.registry.get(name=bot_name)
                if bot_name
                else self.registry.get()
            )
            if bot is None:
                raise RuntimeError("没有可用的飞书机器人凭据")
            groups[bot.app_id] = _normalize_open_ids(open_ids)["valid"]
        else:
            selected_bot = self.registry.get(name=bot_name) if bot_name else None
            for row in rows:
                if row.get("template_name_text"):
                    continue
                app_id = str(row.get("app_id") or "")
                if selected_bot and app_id != selected_bot.app_id:
                    continue
                groups.setdefault(app_id, []).append(
                    str(row.get("open_id") or "")
                )

        all_users: list[dict] = []
        all_missing: list[str] = []
        requested_count = 0
        for app_id, values in groups.items():
            requested = list(dict.fromkeys(item for item in values if item))
            if not requested:
                continue
            requested_count += len(requested)
            bot = self.registry.get(app_id=app_id)
            if bot is None:
                all_missing.extend(requested)
                continue
            provider = self._provider_for(bot)
            profiles = lookup_users(
                requested,
                provider,
                self.config.api_base,
                self.config.request_timeout,
            )
            for open_id in requested:
                profile = profiles.get(open_id) or {}
                i18n = profile.get("i18n_name") or {}
                name = str(
                    (i18n.get("zh_cn") if isinstance(i18n, dict) else "")
                    or profile.get("name")
                    or ""
                ).strip()
                if not name:
                    all_missing.append(open_id)
                    continue
                saved = self.store.update_name(
                    bot.app_id,
                    open_id,
                    name,
                    "contact_basic_batch",
                    profile,
                )
                if saved is None:
                    self.store.import_open_ids(
                        bot.app_id,
                        [open_id],
                        campaign_id=self.config.campaign_id,
                        bot_name=bot.name,
                    )
                    saved = self.store.update_name(
                        bot.app_id,
                        open_id,
                        name,
                        "contact_basic_batch",
                        profile,
                    )
                if saved is None:
                    all_missing.append(open_id)
                    continue
                all_users.append({
                    "bot_name": bot.name,
                    "app_id": bot.app_id,
                    "open_id": open_id,
                    "employee_name": name,
                    "template_name_text": name,
                    "status": saved.get("status") or "VERIFIED",
                })
        return {
            "requested": requested_count,
            "resolved": len(all_users),
            "missing": all_missing,
            "users": all_users,
        }

    def list_bots(self) -> dict:
        bots = self.registry.refresh()
        return {
            "count": len(bots),
            "bots": [
                {
                    "name": bot.name,
                    "app_id": bot.app_id,
                    "app_secret_configured": bool(bot.app_secret),
                    "open_id_configured": bool(bot.open_id),
                    "source": bot.source,
                    "active": (
                        bot.app_id == self.config.app_id
                        or bot.name in self.config.active_bot_names
                        or bot.app_id in self.config.external_listener_app_ids
                        or self.listener_running(bot.app_id)
                    ),
                }
                for bot in bots
            ],
            "credentials_api_error": self.registry.last_error,
        }

    def listener_running(self, app_id: str) -> bool:
        with self._listener_lock:
            process = self._listener_processes.get(app_id)
            if process is None:
                return False
            if process.poll() is not None:
                self._listener_processes.pop(app_id, None)
                return False
            return True

    def start_bot_listener(self, bot_name: str) -> dict:
        bot = self.registry.get(name=bot_name)
        if bot is None:
            raise RuntimeError(f"机器人不存在：{bot_name}")
        if bot.app_id == self.config.app_id:
            return {
                "started": False,
                "status": "main",
                "message": f"{bot.name} 是当前主机器人，监听已启用。",
            }
        if bot.app_id in self.config.external_listener_app_ids:
            return {
                "started": False,
                "status": "external",
                "message": (
                    f"{bot.name} 已由外部 feishu-listener 接收事件，"
                    "未创建重复长连接。"
                ),
            }
        with self._listener_lock:
            process = self._listener_processes.get(bot.app_id)
            if process is not None and process.poll() is None:
                return {
                    "started": False,
                    "status": "running",
                    "message": f"{bot.name} 监听已在运行。",
                }
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "feishu_identity.card_worker",
                    "--app-id",
                    bot.app_id,
                ],
                cwd=os.getcwd(),
                env=os.environ.copy(),
            )
            self._listener_processes[bot.app_id] = process
        return {
            "started": True,
            "status": "started",
            "message": f"{bot.name} 卡片监听已启动。",
            "pid": process.pid,
        }

    def identities_with_bot_names(self) -> list[dict]:
        rows = self.store.identities()
        return [
            {
                **row,
                "bot_name": row.get("bot_name")
                or self.registry.name_for_app_id(
                    str(row.get("app_id") or "")
                ),
            }
            for row in rows
        ]

    def send_identity_card(
        self,
        chat_id: str,
        campaign_id: str,
        bot_name: str = "",
    ):
        from .card_builder import build_identity_card

        bot = (
            self.registry.get(name=bot_name)
            if bot_name
            else self.registry.get()
        )
        if bot is None:
            raise RuntimeError("没有可用的飞书机器人凭据")
        sender = self._sender_for(bot)
        return sender.send_card(
            chat_id,
            build_identity_card(campaign_id or self.config.campaign_id),
        )

    def _provider_for(self, bot: BotCredential) -> TenantTokenProvider:
        provider = self._providers.get(bot.app_id)
        if provider is None:
            provider = TenantTokenProvider(
                bot.app_id,
                bot.app_secret,
                self.config.api_base,
                self.config.request_timeout,
            )
            self._providers[bot.app_id] = provider
        return provider

    def _sender_for(self, bot: BotCredential) -> IdentityCardSender:
        sender = self._senders.get(bot.app_id)
        if sender is None:
            sender = IdentityCardSender(
                self._provider_for(bot),
                self.config.api_base,
            )
            self._senders[bot.app_id] = sender
        return sender


def _normalize_open_ids(values: list[str]) -> dict[str, list[str]]:
    valid: list[str] = []
    invalid: list[str] = []
    for value in values:
        value = str(value or "").strip()
        if not value:
            continue
        if value.startswith("ou_"):
            if value not in valid:
                valid.append(value)
        else:
            invalid.append(value)
    return {"valid": valid, "invalid": invalid}
