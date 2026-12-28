import json
import pytest

from pathlib import Path

from feishu_api.app_registry import load_app_registry
from feishu_api.attendance import AttendanceApi
from hr_attendance_service.feishu_sync import FeishuSyncService


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, method, path, *, query=None, body=None, authenticated=True):
        self.calls.append(
            {
                "method": method,
                "path": path,
                "query": query,
                "body": body,
            }
        )
        return self.responses.pop(0)


def test_app_registry_contains_company_and_support_bots_without_secrets():
    registry = load_app_registry(Path("config/feishu_apps.json"))
    by_key = {app.app_key: app for app in registry.apps}
    assert set(by_key) == {
        "scheduler",
        "identity",
        "hr_leave_contract_reminder",
        "jiusheng_attendance",
        "xuyu_attendance",
        "jiuhui_attendance",
        "senxuda_attendance",
    }
    assert by_key["hr_leave_contract_reminder"].name == "人事年假合同提醒"
    assert by_key["hr_leave_contract_reminder"].status == "ACTIVE"
    assert "attendance" in by_key["hr_leave_contract_reminder"].capabilities
    assert by_key["identity"].app_id == "cli_aa7fc5a848791d0d"
    assert by_key["scheduler"].app_id == "cli_aa63224f03381d0f"
    assert by_key["jiusheng_attendance"].app_id == "cli_aa7107f0e5385d3f"
    assert by_key["xuyu_attendance"].app_id == "cli_aa7104336f381c0d"
    assert by_key["jiuhui_attendance"].app_id == "cli_aa710b1a97785c04"
    assert by_key["senxuda_attendance"].app_id == "cli_aa7107792ef89cf5"
    assert all("secret" not in app.model_dump() for app in registry.apps)


def test_company_connectors_use_distinct_production_apps():
    registry = load_app_registry(Path("config/feishu_apps.json"))
    config = json.loads(
        Path("config/feishu_connectors.json").read_text(encoding="utf-8")
    )
    connectors = config["connectors"]
    assert len(connectors) == 5
    assert len({item["company_id"] for item in connectors}) == 5
    assert len({item["connector_id"] for item in connectors}) == 5
    assert {item["app_key"] for item in connectors} == {
        "hr_leave_contract_reminder",
        "jiusheng_attendance",
        "xuyu_attendance",
        "jiuhui_attendance",
        "senxuda_attendance",
    }
    assert all(item["app_key"] != "scheduler" for item in connectors)
    huanrong = next(
        item for item in connectors if item["company_id"] == "C_HUANRONG"
    )
    assert registry.get(huanrong["app_key"]).app_id == "cli_aa7831f43a381cf5"


def test_attendance_api_follows_page_tokens():
    client = FakeClient(
        [
            {
                "code": 0,
                "data": {
                    "group_list": [{"group_id": "1", "group_name": "A"}],
                    "has_more": True,
                    "page_token": "next",
                },
            },
            {
                "code": 0,
                "data": {
                    "group_list": [{"group_id": "2", "group_name": "B"}],
                    "has_more": False,
                },
            },
        ]
    )
    groups = AttendanceApi(client).list_groups()
    assert [group["group_id"] for group in groups] == ["1", "2"]


def test_attendance_business_api_exposes_only_schedule_write():
    api = AttendanceApi(FakeClient([]))

    assert api.WRITE_OPERATIONS == frozenset({"add_schedule"})
    for forbidden in (
        "create_shift",
        "update_shift",
        "delete_shift",
        "create_group",
        "update_group",
        "delete_group",
    ):
        assert not hasattr(api, forbidden)


def test_add_schedule_requires_operator_and_chunks_at_fifty():
    responses = [
        {"code": 0, "msg": "success", "data": {}},
        {"code": 0, "msg": "success", "data": {}},
    ]
    client = FakeClient(responses)
    api = AttendanceApi(client)
    daily_shifts = [
        {
            "group_id": "g1",
            "shift_id": "s1",
            "month": 202612,
            "user_id": "u1",
            "day_no": index,
        }
        for index in range(51)
    ]

    results = api.add_schedule(
        group_id="g1",
        daily_shifts=daily_shifts,
        operator_id="operator",
    )

    assert results == [{}, {}]
    assert len(client.calls) == 2
    assert len(client.calls[0]["body"]["user_daily_shifts"]) == 50
    assert len(client.calls[1]["body"]["user_daily_shifts"]) == 1
    assert all(call["body"]["operator_id"] == "operator" for call in client.calls)


def test_add_schedule_rejects_missing_operator():
    api = AttendanceApi(FakeClient([]))

    with pytest.raises(ValueError, match="operator_id"):
        api.add_schedule(
            group_id="g1",
            daily_shifts=[
                {
                    "group_id": "g1",
                    "shift_id": "s1",
                    "month": 202612,
                    "user_id": "u1",
                    "day_no": 1,
                }
            ],
            operator_id=" ",
        )


def test_department_names_are_resolved_from_batch_contact_api():
    class DepartmentClient(FakeClient):
        def __init__(self):
            super().__init__(
                [
                    {
                        "code": 0,
                        "msg": "success",
                        "data": {
                            "items": [
                                {
                                    "open_department_id": "od-one",
                                    "name": "运营部",
                                    "i18n_name": {"zh_cn": ""},
                                }
                            ]
                        },
                    }
                ]
            )

    service = object.__new__(FeishuSyncService)
    service.client = DepartmentClient()
    names = service._department_names_for_ids({"od-one"})
    assert names == {"od-one": "运营部"}
    assert service.client.calls[0]["query"] == {
        "department_ids": ["od-one"],
        "department_id_type": "open_department_id",
    }


def test_contact_attributes_collect_user_id_open_id_and_union_id():
    client = FakeClient(
        [
            {
                "data": {
                    "users": [
                        {
                            "user_id": "u1",
                            "name": "张三",
                            "i18n_name": {"zh_cn": "张三"},
                            "employee_no": "E001",
                        }
                    ]
                }
            },
            {
                "data": {
                    "items": [
                        {
                            "user_id": "u1",
                            "open_id": "ou_test",
                            "union_id": "on_test",
                        }
                    ]
                }
            },
        ]
    )
    service = object.__new__(FeishuSyncService)
    service.client = client

    names, numbers, open_ids, union_ids = service._contact_attributes_for_ids(
        ["u1"]
    )

    assert names == {"u1": "张三"}
    assert numbers == {"u1": "E001"}
    assert open_ids == {"u1": "ou_test"}
    assert union_ids == {"u1": "on_test"}
    assert [call["path"] for call in client.calls] == [
        "/open-apis/contact/v3/users/basic_batch",
        "/open-apis/contact/v3/users/batch",
    ]
