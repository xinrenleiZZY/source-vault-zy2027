"""飞书身份采集模块离线测试。"""
from __future__ import annotations

import tempfile
import hashlib
from pathlib import Path

from feishu_identity.api_server import IdentityApi
from feishu_identity.bot_registry import BotCredential, BotRegistry
from feishu_identity.card_builder import (
    build_admin_auth_card,
    build_group_management_card,
    build_identity_card,
    build_identity_auth_card,
    build_identity_management_card,
    build_robot_management_card,
    build_group_member_collection_card,
)
from feishu_identity.callback_router import build_card_action_handler
from feishu_identity.config import IdentityConfig
from feishu_identity.event_parser import extract_card_action, mask_open_id
from feishu_identity.identity_auth import IdentityAuthStore, expires_at
from feishu_identity.identity_service import IdentityService
from feishu_identity.group_member_store import (
    GroupMemberStore,
    build_group_member_export,
)
from feishu_identity.json_identity_store import JsonIdentityStore
from feishu_identity.report import build_identity_export, build_identity_txt
from feishu_identity.token_auth import TokenAuthStore, verify_password
from feishu_identity.user_directory import (
    list_group_members,
    lookup_group_member,
    lookup_users,
)


def _walk_card_elements(elements):
    for item in elements or []:
        yield item
        if item.get("tag") == "column_set":
            for column in item.get("columns") or []:
                yield from _walk_card_elements(column.get("elements") or [])
        elif item.get("tag") in ("form", "action"):
            yield from _walk_card_elements(
                item.get("elements") or item.get("actions") or []
            )


def test_card_contains_callback_behavior():
    card = build_identity_card("campaign_1")
    action = next(item for item in card["elements"] if item["tag"] == "action")
    button = action["actions"][0]
    behavior = button["behaviors"][0]
    assert behavior["type"] == "callback"
    assert behavior["value"]["action"] == "bind_employee_identity"
    assert behavior["value"]["campaign_id"] == "campaign_1"


def test_event_parser_supports_sdk_shape():
    event = {
        "header": {"event_id": "evt_1"},
        "event": {
            "operator": {"open_id": "ou_test_123456"},
            "action": {
                "value": {
                    "action": "bind_employee_identity",
                    "campaign_id": "campaign_1",
                }
            },
            "context": {
                "open_chat_id": "oc_1",
                "open_message_id": "om_1",
            },
        },
    }
    parsed = extract_card_action(event)
    assert parsed["event_id"] == "evt_1"
    assert parsed["open_id"] == "ou_test_123456"
    assert parsed["chat_id"] == "oc_1"
    assert parsed["action"] == "bind_employee_identity"


def test_json_store_is_idempotent_and_rejects_conflict():
    with tempfile.TemporaryDirectory() as tmp:
        store = JsonIdentityStore(str(Path(tmp) / "identities.json"))
        row = {
            "app_id": "cli_test",
            "open_id": "ou_test",
            "employee_name": "张三",
            "employee_id": "",
            "source_event_id": "evt_1",
            "status": "VERIFIED",
        }
        saved, status = store.bind(row)
        assert status == "VERIFIED" and saved["employee_name"] == "张三"
        saved, status = store.bind(row)
        assert status == "ALREADY_VERIFIED"
        assert len(store.identities()) == 1
        changed_event = {**row, "source_event_id": "evt_2"}
        saved, status = store.bind(changed_event)
        assert status == "ALREADY_VERIFIED"
        assert saved["source_event_id"] == "evt_1"
        conflict = {**row, "employee_name": "李四", "source_event_id": "evt_2"}
        try:
            store.bind(conflict)
            assert False, "同一 open_id 不应绑定不同员工"
        except RuntimeError as exc:
            assert "已绑定其他员工" in str(exc)


def test_mask_open_id():
    assert mask_open_id("ou_1234567890abc") == "ou_123***0abc"
    assert mask_open_id("") == "—"


def test_callback_returns_plain_json_dict():
    class Service:
        def bind_from_card(self, event):
            return {"status": "VERIFIED", "employee_name": "张三", "open_id": "ou_x"}

    response = build_card_action_handler(Service())({})
    assert response["toast"]["type"] == "success"
    assert "张三" in response["toast"]["content"]


def test_identity_management_card_is_separate():
    card = build_identity_management_card("campaign_1")
    nodes = list(_walk_card_elements(card["elements"]))
    inputs = [item for item in nodes if item["tag"] == "input"]
    selects = [item for item in nodes if item["tag"] == "select_static"]
    buttons = [item for item in nodes if item["tag"] == "button"]
    assert {item["name"] for item in inputs + selects} >= {
        "bot_name",
        "chat_id",
        "token",
        "campaign_id",
        "export_format",
    }
    assert any(item["name"] == "token" and item["input_type"] == "password" for item in inputs)
    assert {item["name"] for item in selects} >= {
        "bot_name",
        "chat_id",
        "export_format",
    }
    assert any(item["tag"] == "column_set" for item in nodes)
    assert {item["value"]["action"] for item in buttons} == {
        "identity_manage_start",
        "identity_manage_export",
    }
    assert all(item["action_type"] == "form_submit" for item in buttons)


def test_group_management_card_is_separate():
    card = build_group_management_card()
    nodes = list(_walk_card_elements(card["elements"]))
    inputs = [item for item in nodes if item["tag"] == "input"]
    selects = [item for item in nodes if item["tag"] == "select_static"]
    buttons = [item for item in nodes if item["tag"] == "button"]
    assert {item["name"] for item in inputs + selects} == {
        "chat_id",
        "new_chat_id",
        "token",
        "group_label",
    }
    assert {item["value"]["action"] for item in buttons} == {
        "identity_manage_group_save",
        "identity_manage_group_remove",
        "identity_manage_group_list",
    }


def test_robot_management_card_is_separate():
    card = build_robot_management_card()
    nodes = list(_walk_card_elements(card["elements"]))
    inputs = [item for item in nodes if item["tag"] == "input"]
    selects = [item for item in nodes if item["tag"] == "select_static"]
    buttons = [item for item in nodes if item["tag"] == "button"]
    assert {item["name"] for item in inputs + selects} == {"token", "bot_name"}
    assert selects[0]["name"] == "bot_name"
    assert {item["value"]["action"] for item in buttons} == {
        "identity_manage_robot_list",
        "identity_manage_robot_enable",
    }


def test_card_bot_dropdown_accepts_credential_objects():
    card = build_robot_management_card([
        BotCredential(
            name="大虾（新）",
            app_id="cli_test",
            app_secret="secret",
        )
    ])
    nodes = list(_walk_card_elements(card["elements"]))
    select = next(
        item for item in nodes
        if item["tag"] == "select_static" and item["name"] == "bot_name"
    )
    assert [item["value"] for item in select["options"]] == ["", "大虾（新）"]


def test_identity_auth_card_is_separate():
    auth_card = build_identity_auth_card()
    auth_nodes = list(_walk_card_elements(auth_card["elements"]))
    auth_inputs = {
        item["name"] for item in auth_nodes
        if item["tag"] == "input"
    }
    auth_selects = {
        item["name"] for item in auth_nodes
        if item["tag"] == "select_static"
    }
    assert auth_inputs | auth_selects == {
        "token",
        "validity",
        "user_identity",
    }
    auth_button = next(
        item for item in auth_nodes if item["tag"] == "button"
    )
    assert auth_button["value"]["action"] == "identity_auth_submit"


def test_admin_auth_card_has_no_bot_selector_and_uses_all_bots():
    card = build_admin_auth_card()
    nodes = list(_walk_card_elements(card["elements"]))
    names = {
        item["name"] for item in nodes
        if item["tag"] in ("input", "select_static")
    }
    assert names == {"token", "management_password", "validity"}
    button = next(item for item in nodes if item["tag"] == "button")
    assert button["value"]["action"] == "identity_admin_all_bots"


def test_group_member_collection_card_fields():
    card = build_group_member_collection_card()
    nodes = list(_walk_card_elements(card["elements"]))
    names = {
        item["name"] for item in nodes
        if item["tag"] in ("input", "select_static")
    }
    assert names == {"bot_name", "chat_id", "token", "export_format"}
    button = next(item for item in nodes if item["tag"] == "button")
    assert button["value"]["action"] == "group_member_collect"


def test_group_member_store_and_export_are_separate():
    with tempfile.TemporaryDirectory() as tmp:
        store = GroupMemberStore(str(Path(tmp) / "members.json"))
        record = store.append({
            "app_id": "cli_test",
            "bot_name": "大虾（新）",
            "chat_id": "oc_test",
            "total": 2,
            "members": [
                {"open_id": "ou_1", "name": "张三", "tenant_key": "t1"},
                {"open_id": "ou_2", "name": "李四", "tenant_key": "t1"},
            ],
        })
        assert len(store.collections()) == 1
        filename, content, content_type = build_group_member_export(
            record,
            "csv",
        )
        assert filename.endswith(".csv")
        assert content_type.startswith("text/csv")
        assert "ou_1" in content and "张三" in content


def test_group_member_list_paginates():
    calls = []

    class Provider:
        def get(self, force=False):
            return "token"

    class Resp:
        status_code = 200

        def __init__(self, data):
            self.data = data

        def json(self):
            return self.data

    pages = [
        {
            "code": 0,
            "data": {
                "items": [{"member_id": "ou_1", "name": "张三"}],
                "has_more": True,
                "page_token": "next",
            },
        },
        {
            "code": 0,
            "data": {
                "items": [{"member_id": "ou_2", "name": "李四"}],
                "has_more": False,
            },
        },
    ]

    def fake_get(*args, **kwargs):
        calls.append(kwargs.get("params") or {})
        return Resp(pages[len(calls) - 1])

    original = __import__("requests").get
    __import__("requests").get = fake_get
    try:
        members = list_group_members(
            "oc_test",
            Provider(),
            "https://example.invalid",
        )
    finally:
        __import__("requests").get = original
    assert [item["open_id"] for item in members] == ["ou_1", "ou_2"]
    assert calls[1]["page_token"] == "next"


def test_identity_auth_store_request_and_approval():
    with tempfile.TemporaryDirectory() as tmp:
        store = IdentityAuthStore(str(Path(tmp) / "auth.json"))
        request = store.create_request({
            "app_id": "cli_test",
            "bot_name": "测试机器人",
            "open_id": "ou_target",
            "union_id": "on_union_target",
            "user_identity": "张三",
            "employee_name": "张三",
            "validity": "1w",
            "requested_by_open_id": "ou_target",
        })
        assert store.list_requests("PENDING")[0]["id"] == request["id"]
        approved = store.approve(
            request["id"],
            "ou_reviewer",
            expires_at("1w"),
        )
        assert approved["status"] == "APPROVED"
        bindings = store.list_bindings(active_only=True)
        assert len(bindings) == 1
        assert bindings[0]["open_id"] == "ou_target"
        assert bindings[0]["approved_by_open_id"] == "ou_reviewer"
        assert store.get_active_binding("cli_test", "ou_target") is not None
        assert bindings[0]["scope"] == "all_bots"
        assert store.get_active_binding(
            "cli_other",
            "ou_other_app",
            "on_union_target",
        ) is not None


def test_auto_identity_grant_migrates_to_card_sender_app():
    with tempfile.TemporaryDirectory() as tmp:
        store = IdentityAuthStore(str(Path(tmp) / "auth.json"))
        store.direct_register({
            "app_id": "cli_selected",
            "bot_name": "误选机器人",
            "open_id": "ou_target",
            "user_identity": "ou_target",
            "employee_name": "ou_target",
            "validity": "1m",
            "expires_at": expires_at("1m"),
            "approved_by_open_id": "ou_admin",
        })
        changed = store.relocate_auto_grants("cli_sender", "发送机器人")
        assert changed == 2
        binding = store.get_active_binding("cli_sender", "ou_target")
        assert binding is not None
        assert binding["bot_name"] == "全部机器人"
        assert binding["scope"] == "all_bots"


def test_management_card_blank_token_requires_authorization():
    with tempfile.TemporaryDirectory() as tmp:
        config = IdentityConfig(
            app_id="cli_test",
            app_secret="secret",
            store_path=str(Path(tmp) / "identities.json"),
            api_token="api-token",
        )
        service = IdentityService(config)
        event = {
            "header": {"app_id": "cli_test"},
            "event": {
                "operator": {"open_id": "ou_unauthorized"},
                "action": {
                    "value": {"action": "identity_manage_robot_list"},
                    "form_value": {"token": ""},
                },
                "context": {"open_chat_id": "oc_test"},
            },
        }
        response = service.handle_management_action(event)
        assert response["toast"]["content"] == "无权使用，请使用[身份认证卡片]申请"


def test_admin_direct_registration_bootstraps_unique_superadmin():
    with tempfile.TemporaryDirectory() as tmp:
        store = IdentityAuthStore(str(Path(tmp) / "auth.json"))
        row = store.direct_register({
            "app_id": "cli_test",
            "bot_name": "小汇助手",
            "open_id": "ou_super",
            "user_identity": "超级管理员",
            "employee_name": "超级管理员",
            "validity": "1m",
            "expires_at": expires_at("1m"),
            "approved_by_open_id": "ou_super",
        })
        superadmin = store.get_superadmin()
        assert superadmin["open_id"] == "ou_super"
        assert superadmin["permanent"] is True
        assert store.is_superadmin("cli_test", "ou_super")
        assert store.is_superadmin_identity("cli_test", "ou_super")
        binding = store.list_bindings(active_only=True)[0]
        assert binding["validity"] == "permanent"
        assert binding["expires_at"] is None
        assert row["status"] == "APPROVED"
        store.set_admin_scope(
            "cli_test",
            "ou_super",
            "1d",
            "2000-01-01T00:00:00+08:00",
        )
        assert store.is_superadmin_identity("cli_test", "ou_super")
        assert not store.is_superadmin("cli_test", "ou_super")
        store.set_admin_scope(
            "cli_test",
            "ou_super",
            "1d",
            expires_at("1d"),
        )
        assert store.is_superadmin("cli_test", "ou_super")


def test_callback_routes_management_form():
    called = []

    class Service:
        def handle_management_action(self, event):
            called.append(True)
            return {"toast": {"type": "success", "content": "表单已处理"}}

    event = {
        "event": {
            "action": {
                "value": {"action": "identity_manage_start"},
                "form_value": {"token": "token"},
            }
        }
    }
    response = build_card_action_handler(Service())(event)
    assert called == [True]
    assert response["toast"]["content"] == "表单已处理"


def test_callback_routes_auth_form():
    called = []

    class Service:
        def handle_management_action(self, event):
            called.append(True)
            return {"toast": {"type": "success", "content": "认证已处理"}}

    event = {
        "event": {
            "action": {
                "value": {"action": "identity_auth_submit"},
                "form_value": {"token": "token"},
            }
        }
    }
    response = build_card_action_handler(Service())(event)
    assert called == [True]
    assert response["toast"]["content"] == "认证已处理"


def test_callback_routes_admin_all_bots_form():
    called = []

    class Service:
        def handle_management_action(self, event):
            called.append(True)
            return {
                "toast": {
                    "type": "success",
                    "content": "管理员认证已处理",
                }
            }

    event = {
        "event": {
            "operator": {"open_id": "ou_admin"},
            "action": {
                "value": {"action": "identity_admin_all_bots"},
                "form_value": {
                    "token": "token",
                    "management_password": "password",
                },
            },
            "context": {"open_chat_id": "oc_test"},
        }
    }
    response = build_card_action_handler(Service())(event)
    assert called == [True]
    assert response["toast"]["content"] == "管理员认证已处理"


def test_main_registers_recalled_message_handler():
    source = open(
        Path(__file__).with_name("main.py"),
        encoding="utf-8",
    ).read()
    assert "P2ImMessageRecalledV1" in source
    assert "register_p2_im_message_recalled_v1(on_message_recalled)" in source


def test_main_normalizes_bot_mention_names():
    source = open(
        Path(__file__).with_name("main.py"),
        encoding="utf-8",
    ).read()
    assert "def _normalize_mention_value" in source
    assert "unicodedata.normalize(\"NFKC\"" in source
    assert "if BOT_NAME and all(" in source
    assert "ignore group message without matched bot mention" in source
    assert "re.sub(r\"\\s+\", \" \", text).strip()" in source


def test_group_member_name_fallback(monkeypatch=None):
    class Provider:
        def get(self, force=False):
            return "token"

    class Resp:
        status_code = 200

        def json(self):
            return {
                "code": 0,
                "data": {
                    "items": [
                        {"member_id": "ou_other", "name": "李四"},
                        {"member_id": "ou_target", "name": "张三"},
                    ],
                    "has_more": False,
                },
            }

    original = __import__("requests").get
    __import__("requests").get = lambda *args, **kwargs: Resp()
    try:
        user = lookup_group_member(
            "oc_test",
            "ou_target",
            Provider(),
            "https://example.invalid",
        )
    finally:
        __import__("requests").get = original
    assert user == {"open_id": "ou_target", "name": "张三"}


def test_api_lists_filters_and_masks_identities():
    with tempfile.TemporaryDirectory() as tmp:
        config = IdentityConfig(
            app_id="cli_test",
            app_secret="secret",
            store_path=str(Path(tmp) / "identities.json"),
            allowed_chat_ids={"oc_test"},
            api_token="api-token",
        )
        api = IdentityApi(config)
        api.service.store.bind({
            "app_id": "cli_test",
            "open_id": "ou_1234567890abc",
            "employee_name": "张三",
            "employee_id": "",
            "chat_id": "oc_test",
            "campaign_id": "campaign_1",
            "source_event_id": "evt_1",
            "status": "VERIFIED",
        })
        result = api.list_employees({
            "chat_id": ["oc_test"],
            "mask_open_id": ["1"],
        })
        assert result["total"] == 1
        assert result["identities"][0]["open_id"] == "ou_123***0abc"
        assert api.get_employee("ou_1234567890abc")["employee_name"] == "张三"


def test_api_send_card_checks_whitelist():
    with tempfile.TemporaryDirectory() as tmp:
        config = IdentityConfig(
            app_id="cli_test",
            app_secret="secret",
            store_path=str(Path(tmp) / "identities.json"),
            allowed_chat_ids={"oc_allowed"},
            api_token="api-token",
        )
        api = IdentityApi(config)

        class Sender:
            def send_card(self, chat_id, card):
                assert chat_id == "oc_allowed"
                assert any(item["tag"] == "action" for item in card["elements"])
                return "om_test"

        api.service._sender_for = lambda bot: Sender()
        result = api.send_card({
            "chat_id": "oc_allowed",
            "campaign_id": "campaign_1",
        })
        assert result["message_id"] == "om_test"
        try:
            api.send_card({"chat_id": "oc_denied"})
            assert False, "非白名单群必须拒绝"
        except ValueError as exc:
            assert "白名单" in str(exc)


def test_identity_txt_contains_full_open_id():
    filename, content = build_identity_txt([{
        "open_id": "ou_full_value_123456",
        "employee_name": "张三",
        "employee_id": "",
        "status": "VERIFIED",
        "chat_id": "oc_test",
        "campaign_id": "campaign_1",
        "verified_at": "2026-11-27T17:00:00+08:00",
        "name_lookup_source": "chat_member",
        "source_event_id": "evt_1",
    }], "oc_test")
    assert filename.startswith("feishu_identities_oc_test_")
    assert "ou_full_value_123456" in content
    assert "张三" in content
    assert "记录数量：1" in content


def test_identity_json_contains_full_open_id():
    filename, content, content_type = build_identity_export([{
        "open_id": "ou_json_full_123456",
        "employee_name": "李四",
        "employee_id": "",
        "status": "VERIFIED",
        "chat_id": "oc_test",
        "campaign_id": "campaign_1",
        "verified_at": "2026-11-27T17:00:00+08:00",
        "name_lookup_source": "chat_member",
        "source_event_id": "evt_2",
    }], "oc_test", "json")
    assert filename.endswith(".json")
    assert content_type.startswith("application/json")
    data = __import__("json").loads(content)
    assert data["count"] == 1
    assert data["identities"][0]["open_id"] == "ou_json_full_123456"


def test_basic_batch_uses_open_id_type_and_maps_user_id_response():
    captured = {}

    class Provider:
        def get(self, force=False):
            return "token"

    class Resp:
        status_code = 200

        def json(self):
            return {
                "code": 0,
                "data": {
                    "users": [{
                        "user_id": "ou_target",
                        "i18n_name": {
                            "zh_cn": "卢治锨-开发部B班-桓荣",
                        },
                        "name": "开发B班-卢治锨",
                    }]
                },
            }

    original = __import__("requests").post
    __import__("requests").post = lambda *args, **kwargs: (
        captured.update({"args": args, "kwargs": kwargs}) or Resp()
    )
    try:
        users = lookup_users(
            ["ou_target"],
            Provider(),
            "https://example.invalid",
        )
    finally:
        __import__("requests").post = original
    assert captured["kwargs"]["params"]["user_id_type"] == "open_id"
    assert captured["kwargs"]["json"]["user_ids"] == ["ou_target"]
    assert users["ou_target"]["i18n_name"]["zh_cn"] == "卢治锨-开发部B班-桓荣"


def test_basic_batch_splits_into_ten_user_chunks():
    chunks = []

    class Provider:
        def get(self, force=False):
            return "token"

    class Resp:
        status_code = 200

        def json(self):
            return {"code": 0, "data": {"users": []}}

    original_post = __import__("requests").post
    original_sleep = __import__("time").sleep
    __import__("requests").post = lambda *args, **kwargs: (
        chunks.append(kwargs["json"]["user_ids"]) or Resp()
    )
    __import__("time").sleep = lambda seconds: None
    try:
        lookup_users(
            [f"ou_{index}" for index in range(12)],
            Provider(),
            "https://example.invalid",
        )
    finally:
        __import__("requests").post = original_post
        __import__("time").sleep = original_sleep
    assert [len(chunk) for chunk in chunks] == [10, 2]


def test_import_and_resolve_names_with_open_ids():
    with tempfile.TemporaryDirectory() as tmp:
        config = IdentityConfig(
            app_id="cli_test",
            app_secret="secret",
            store_path=str(Path(tmp) / "identities.json"),
            api_token="api-token",
        )
        service = IdentityService(config)
        result = service.import_open_ids([
            "ou_target",
            "on_union_id_must_be_rejected",
        ])
        assert result["added"] == 1
        assert result["invalid"] == ["on_union_id_must_be_rejected"]

        module = __import__(
            "feishu_identity.identity_service",
            fromlist=["lookup_users"],
        )
        original = module.lookup_users
        module.lookup_users = lambda *args, **kwargs: {
            "ou_target": {
                "user_id": "ou_target",
                "i18n_name": {"zh_cn": "卢治锨-开发部B班-桓荣"},
                "name": "开发B班-卢治锨",
            }
        }
        try:
            resolved = service.resolve_names(["ou_target"])
        finally:
            module.lookup_users = original
        assert resolved["resolved"] == 1
        assert (
            resolved["users"][0]["template_name_text"]
            == "卢治锨-开发部B班-桓荣"
        )
        saved = service.store.get_employee("ou_target")
        assert saved["status"] == "VERIFIED"


def test_runtime_chat_whitelist_add_list_remove():
    with tempfile.TemporaryDirectory() as tmp:
        config = IdentityConfig(
            app_id="cli_test",
            app_secret="secret",
            store_path=str(Path(tmp) / "identities.json"),
            allowed_chat_ids={"oc_env"},
            api_token="api-token",
        )
        service = IdentityService(config)
        assert service.is_chat_allowed("oc_env")
        added = service.add_chat_whitelist(
            ["oc_runtime", "bad_id"],
            "测试群",
        )
        assert added["added"] == 1
        assert added["invalid"] == ["bad_id"]
        assert service.is_chat_allowed("oc_runtime")
        updated = service.add_chat_whitelist(
            ["oc_runtime"],
            "开发群",
        )
        assert updated["updated"] == 1
        entries = service.list_chat_whitelist()["entries"]
        assert {entry["source"] for entry in entries} == {
            "environment",
            "runtime",
        }
        runtime = next(
            entry for entry in entries if entry["chat_id"] == "oc_runtime"
        )
        assert runtime["label"] == "开发群"
        service.add_chat_whitelist(["oc_env"], "系统测试群")
        env = next(
            entry
            for entry in service.list_chat_whitelist()["entries"]
            if entry["chat_id"] == "oc_env"
        )
        assert env["label"] == "系统测试群"
        assert env["removable"] is False
        try:
            service.remove_chat_whitelist(["oc_env"])
            assert False, "环境变量白名单不能在线删除"
        except ValueError as exc:
            assert "环境变量" in str(exc)
        removed = service.remove_chat_whitelist(["oc_runtime"])
        assert removed["removed"] == 1
        assert not service.is_chat_allowed("oc_runtime")


def _password_hash(password: str) -> str:
    salt = bytes.fromhex("00112233445566778899aabbccddeeff")
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        1000,
    )
    return f"pbkdf2_sha256$1000${salt.hex()}${digest.hex()}"


def test_password_hash_and_temporary_token_ttl():
    encoded = _password_hash("test-password")
    assert verify_password("test-password", encoded)
    assert not verify_password("wrong-password", encoded)
    assert not verify_password("test-password", "not-a-hash")
    with tempfile.TemporaryDirectory() as tmp:
        auth = TokenAuthStore(
            str(Path(tmp) / "tokens.json"),
            "perm-initial",
            encoded,
        )
        issued = auth.issue_temporary("perm-initial", "1h")
        assert issued["token"].startswith("fid_tmp_")
        assert auth.authenticate(issued["token"]) == "temporary"
        assert auth.authenticate(issued["token"], True) is None
        try:
            auth.issue_temporary("perm-initial", "2h")
            assert False, "非法时长必须拒绝"
        except ValueError as exc:
            assert "1h、4h、1d、7d" in str(exc)


def test_permanent_token_change_requires_confirmation_context():
    password = "test-password"
    with tempfile.TemporaryDirectory() as tmp:
        auth = TokenAuthStore(
            str(Path(tmp) / "tokens.json"),
            "perm-initial",
            _password_hash(password),
        )
        temporary = auth.issue_temporary("perm-initial", "4h")["token"]
        pending = auth.prepare_change(
            "perm-initial",
            password,
            "oc_private",
            "ou_user",
        )
        assert pending["confirmation_required"]
        try:
            auth.confirm_change(
                password,
                "oc_other",
                "ou_user",
            )
            assert False, "不同会话不能确认"
        except PermissionError:
            pass
        changed = auth.confirm_change(
            password,
            "oc_private",
            "ou_user",
        )
        assert changed["token"].startswith("fid_perm_")
        assert auth.authenticate("perm-initial") is None
        assert auth.authenticate(temporary) is None
        assert auth.authenticate(changed["token"], True) == "permanent"


def test_bot_registry_merges_credentials_and_default():
    class Resp:
        status_code = 200

        def json(self):
            return {
                "items": [{
                    "name": "虾掌柜(新)",
                    "app_id": "cli_remote",
                    "app_secret": "remote-secret",
                    "open_id": "",
                }]
            }

    original = __import__("requests").get
    __import__("requests").get = lambda *args, **kwargs: Resp()
    try:
        registry = BotRegistry(
            "https://example.invalid/credentials",
            "credential-token",
            "小汇助手(新)",
            "cli_default",
            "default-secret",
        )
        bots = registry.refresh(force=True)
    finally:
        __import__("requests").get = original
    assert len(bots) == 2
    assert registry.get(name="虾掌柜").app_id == "cli_remote"
    assert registry.get(app_id="cli_unknown") is None
    assert registry.get().app_id == "cli_default"


def test_import_open_ids_uses_selected_bot_app_id():
    class Resp:
        status_code = 200

        def json(self):
            return {
                "items": [{
                    "name": "虾掌柜(新)",
                    "app_id": "cli_remote",
                    "app_secret": "remote-secret",
                }]
            }

    original = __import__("requests").get
    __import__("requests").get = lambda *args, **kwargs: Resp()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            config = IdentityConfig(
                app_id="cli_default",
                app_secret="default-secret",
                store_path=str(Path(tmp) / "identities.json"),
                credentials_api_url="https://example.invalid/credentials",
                credentials_api_token="credential-token",
                default_bot_name="小汇助手(新)",
                api_token="api-token",
            )
            service = IdentityService(config)
            result = service.import_open_ids(
                ["ou_remote_user"],
                bot_name="虾掌柜(新)",
            )
            row = service.store.get_employee("ou_remote_user")
    finally:
        __import__("requests").get = original
    assert result["app_id"] == "cli_remote"
    assert row["app_id"] == "cli_remote"
    assert row["bot_name"] == "虾掌柜(新)"


if __name__ == "__main__":
    import sys
    import traceback

    failed = 0
    tests = [
        value
        for name, value in sorted(globals().items())
        if name.startswith("test_") and callable(value)
    ]
    for test in tests:
        try:
            test()
            print(f"[PASS] {test.__name__}")
        except Exception:
            failed += 1
            print(f"[FAIL] {test.__name__}")
            traceback.print_exc()
    print(f"\n{len(tests) - failed}/{len(tests)} 通过")
    sys.exit(1 if failed else 0)
