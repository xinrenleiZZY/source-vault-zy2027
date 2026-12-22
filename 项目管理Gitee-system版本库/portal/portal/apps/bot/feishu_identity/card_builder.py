"""飞书身份确认与管理交互卡片。"""
from __future__ import annotations


def _plain(content: str) -> dict:
    return {"tag": "plain_text", "content": content}


def _text_input(
    name: str,
    label: str,
    placeholder: str = "",
    *,
    password: bool = False,
    default: str = "",
) -> dict:
    control = {
        "tag": "input",
        "name": name,
        "placeholder": _plain(placeholder),
        "input_type": "password" if password else "text",
    }
    if default:
        control["default_value"] = default
    return _field(label, control)


def _select(
    name: str,
    label: str,
    options: list[tuple[str, str]],
    *,
    default: str = "",
) -> dict:
    deduped: list[tuple[str, str]] = []
    seen: set[str] = set()
    for text, value in options:
        if value in seen:
            continue
        seen.add(value)
        deduped.append((str(text), str(value)))
    control = {
        "tag": "select_static",
        "name": name,
        "placeholder": _plain("请选择"),
        "options": [
            {"text": _plain(text), "value": option_value}
            for text, option_value in deduped
        ],
    }
    if default and any(item[1] == default for item in deduped):
        control["initial_option"] = default
    return _field(label, control)


def _field(label: str, control: dict) -> dict:
    return {
        "tag": "column",
        "width": "weighted",
        "weight": 1,
        "vertical_align": "top",
        "elements": [
            {"tag": "markdown", "content": f"**{label}**"},
            control,
        ],
    }


def _row(fields: list[dict], weights: list[int] | None = None) -> dict:
    columns = []
    for field in fields:
        if field.get("tag") == "column":
            columns.append(field)
        else:
            columns.append({
                "tag": "column",
                "width": "weighted",
                "weight": 1,
                "vertical_align": "top",
                "elements": [field],
            })
    weights = weights or [1] * len(columns)
    return {
        "tag": "column_set",
        "flex_mode": "stretch",
        "horizontal_spacing": "8px",
        "columns": [
            {**column, "weight": weight}
            for column, weight in zip(columns, weights)
        ],
    }


def _button(
    name: str,
    text: str,
    action: str,
    *,
    kind: str = "default",
) -> dict:
    return {
        "tag": "button",
        "name": name,
        "text": _plain(text),
        "type": kind,
        "action_type": "form_submit",
        "value": {"action": action},
    }


def _bot_options(bots: list | None) -> list[tuple[str, str]]:
    options = [("默认机器人", "")]
    for bot in bots or []:
        name_value = (
            bot.get("name")
            if isinstance(bot, dict)
            else getattr(bot, "name", "")
        )
        name = str(name_value or "").strip()
        if name:
            options.append((name, name))
    return options


def _group_options(groups: list[dict] | None) -> list[tuple[str, str]]:
    options = [("全部/不选择", "")]
    for group in groups or []:
        chat_id = str(group.get("chat_id") or "").strip()
        if chat_id:
            label = str(group.get("label") or "").strip()
            options.append((f"{label} {chat_id}".strip(), chat_id))
    return options


def build_identity_card(
    campaign_id: str,
    *,
    confirmed_name: str = "",
    error: str = "",
) -> dict:
    elements: list[dict] = [
        {
            "tag": "note",
            "elements": [_plain(f"活动批次：{campaign_id}")],
        },
        {
            "tag": "markdown",
            "content": (
                "请点击下方按钮完成飞书身份确认。\n"
                "系统只会获取你的飞书 open_id 和中文姓名，用于人员排班匹配。"
            ),
        },
    ]
    if confirmed_name:
        elements.append({
            "tag": "markdown",
            "content": f"✅ 已完成身份确认：**{confirmed_name}**",
        })
    if error:
        elements.append(
            {"tag": "markdown", "content": f"⚠️ {error[:500]}"}
        )
    if not confirmed_name:
        elements.append({
            "tag": "action",
            "actions": [{
                "tag": "button",
                "text": _plain("确认我的身份"),
                "type": "primary",
                "behaviors": [{
                    "type": "callback",
                    "value": {
                        "action": "bind_employee_identity",
                        "campaign_id": campaign_id,
                    },
                }],
            }],
        })
    elements.append({
        "tag": "note",
        "elements": [_plain(
            "身份以飞书回调中的实际点击人为准，不读取按钮传入的身份信息。"
        )],
    })
    return {
        "config": {"wide_screen_mode": True, "update_multi": True},
        "header": {
            "template": "blue",
            "title": _plain("员工飞书身份确认"),
        },
        "elements": elements,
    }


def build_identity_management_card(
    campaign_id: str,
    bots: list[dict] | None = None,
    groups: list[dict] | None = None,
) -> dict:
    return {
        "config": {"wide_screen_mode": True, "update_multi": True},
        "header": {"template": "turquoise", "title": _plain("身份管理卡片")},
        "elements": [
            {
                "tag": "note",
                "elements": [_plain(
                    "令牌可留空；空令牌将自动核验当前飞书身份的认证有效期。"
                )],
            },
            {
                "tag": "form",
                "name": "identity_management_form",
                "elements": [
                    _row([
                        _select("bot_name", "机器人名称", _bot_options(bots)),
                        _select("chat_id", "群聊", _group_options(groups)),
                        _select(
                            "export_format",
                            "导出格式",
                            [("TXT", "txt"), ("JSON", "json")],
                            default="txt",
                        ),
                    ]),
                    _row([
                        _text_input(
                            "token",
                            "身份令牌（可留空）",
                            "为空时自动核验身份使用权",
                            password=True,
                        ),
                        _text_input(
                            "campaign_id",
                            "批次 ID",
                            f"默认：{campaign_id}",
                            default=campaign_id,
                        ),
                    ]),
                    _row([
                        _button(
                            "start_collection",
                            "启动身份采集",
                            "identity_manage_start",
                            kind="primary",
                        ),
                        _button(
                            "export_identities",
                            "查看身份名单",
                            "identity_manage_export",
                        ),
                    ]),
                ],
            },
        ],
    }


def build_group_management_card(
    groups: list[dict] | None = None,
) -> dict:
    return {
        "config": {"wide_screen_mode": True, "update_multi": True},
        "header": {"template": "orange", "title": _plain("群聊管理卡片")},
        "elements": [
            {
                "tag": "note",
                "elements": [_plain(
                    "选择已有群或填写新群 ID；令牌为空时自动核验超管身份。"
                )],
            },
            {
                "tag": "form",
                "name": "group_management_form",
                "elements": [
                    _row([
                        _select("chat_id", "已有群", _group_options(groups)),
                        _text_input(
                            "new_chat_id",
                            "新群 ID",
                            "新增群时填写 oc_xxx",
                        ),
                    ]),
                    _row([
                        _text_input(
                            "token",
                            "身份令牌（可留空）",
                            "为空时自动核验",
                            password=True,
                        ),
                        _text_input(
                            "group_label",
                            "群名称",
                            "例如：开发群",
                        ),
                    ]),
                    _row([
                        _button(
                            "save_group",
                            "添加/修改群",
                            "identity_manage_group_save",
                            kind="primary",
                        ),
                        _button(
                            "remove_group",
                            "移除群白名单",
                            "identity_manage_group_remove",
                            kind="danger",
                        ),
                        _button(
                            "list_groups",
                            "查看群白名单",
                            "identity_manage_group_list",
                        ),
                    ]),
                ],
            },
        ],
    }


def build_robot_management_card(
    bots: list[dict] | None = None,
) -> dict:
    return {
        "config": {"wide_screen_mode": True, "update_multi": True},
        "header": {"template": "purple", "title": _plain("机器人管理卡片")},
        "elements": [
            {
                "tag": "note",
                "elements": [_plain(
                    "查看机器人状态或启用卡片监听；不会启动聊天问答。"
                )],
            },
            {
                "tag": "form",
                "name": "robot_management_form",
                "elements": [
                    _row([
                        _text_input(
                            "token",
                            "身份令牌（可留空）",
                            "为空时自动核验超管身份",
                            password=True,
                        ),
                        _select(
                            "bot_name",
                            "机器人",
                            _bot_options(bots),
                        ),
                    ]),
                    _row([
                        _button(
                            "list_robots",
                            "查看机器人列表",
                            "identity_manage_robot_list",
                            kind="primary",
                        ),
                        _button(
                            "enable_robot",
                            "启用机器人监听",
                            "identity_manage_robot_enable",
                        ),
                    ]),
                ],
            },
        ],
    }


def build_identity_auth_card(
    bots: list[dict] | None = None,
) -> dict:
    return {
        "config": {"wide_screen_mode": True, "update_multi": True},
        "header": {"template": "green", "title": _plain("身份认证卡片")},
        "elements": [
            {
                "tag": "note",
                "elements": [_plain(
                    "用户身份默认自动使用当前发送卡片机器人的 open_id，无需选择机器人。"
                )],
            },
            {
                "tag": "form",
                "name": "identity_auth_form",
                "elements": [
                    _row([
                        _text_input(
                            "token",
                            "身份令牌（可留空）",
                            "用于提交认证申请",
                            password=True,
                        ),
                        _text_input(
                            "user_identity",
                            "用户身份",
                            "可留空自动获取；也可填 open_id 或姓名",
                        ),
                        _select(
                            "validity",
                            "有效时间",
                            [("1天", "1d"), ("一周", "1w"),
                             ("一个月", "1m"), ("一年", "1y")],
                            default="1m",
                        ),
                    ]),
                    _button(
                        "submit_auth",
                        "提交身份认证申请",
                        "identity_auth_submit",
                        kind="primary",
                    ),
                ],
            },
        ],
    }


def build_admin_auth_card() -> dict:
    return {
        "config": {"wide_screen_mode": True, "update_multi": True},
        "header": {"template": "grey", "title": _plain("管理员认证卡片")},
        "elements": [
            {
                "tag": "note",
                "elements": [_plain(
                    "唯一超管认证一次覆盖全部机器人；机器人选择已移除。"
                )],
            },
            {
                "tag": "form",
                "name": "admin_auth_form",
                "elements": [
                    _row([
                        _text_input(
                            "token",
                            "永久令牌",
                            "请输入永久身份令牌",
                            password=True,
                        ),
                        _text_input(
                            "management_password",
                            "管理密码",
                            "请输入管理密码",
                            password=True,
                        ),
                        _select(
                            "validity",
                            "有效时间",
                            [("1天", "1d"), ("一周", "1w"),
                             ("一个月", "1m"), ("一年", "1y")],
                            default="1m",
                        ),
                    ]),
                    _button(
                        "authorize_all_bots",
                        "认证全部机器人",
                        "identity_admin_all_bots",
                        kind="primary",
                    ),
                ],
            },
        ],
    }


def build_group_member_collection_card(
    bots: list[dict] | None = None,
    groups: list[dict] | None = None,
) -> dict:
    return {
        "config": {"wide_screen_mode": True, "update_multi": True},
        "header": {"template": "blue", "title": _plain("群成员收集卡片")},
        "elements": [
            {
                "tag": "note",
                "elements": [_plain(
                    "采集所选机器人在目标群中的全部成员，独立保存，不写入员工身份表。"
                )],
            },
            {
                "tag": "form",
                "name": "group_member_collection_form",
                "elements": [
                    _row([
                        _select("bot_name", "机器人", _bot_options(bots)),
                        _select("chat_id", "群聊", _group_options(groups)),
                    ]),
                    _row([
                        _text_input(
                            "token",
                            "身份令牌（可留空）",
                            "为空时自动核验身份使用权",
                            password=True,
                        ),
                        _select(
                            "export_format",
                            "导出格式",
                            [("TXT", "txt"), ("JSON", "json"), ("CSV", "csv")],
                            default="json",
                        ),
                    ]),
                    _button(
                        "collect_members",
                        "采集群成员",
                        "group_member_collect",
                        kind="primary",
                    ),
                ],
            },
        ],
    }
