from __future__ import annotations

import pytest

from feishu_api.attendance_endpoints import (
    AttendanceEndpoints,
    AttendanceRequest,
    _schedule_not_effective,
)


def test_batch_create_schedule_builds_request():
    ep = AttendanceEndpoints()
    req = ep.batch_create_schedule(
        group_id="g1",
        user_daily_shifts=[
            {"group_id": "g1", "shift_id": "s1", "month": 202612, "user_id": "u1", "day_no": 1}
        ],
        operator_id="op1",
    )
    assert isinstance(req, AttendanceRequest)
    assert req.method == "POST"
    assert req.path == "/open-apis/attendance/v1/user_daily_shifts/batch_create"
    assert req.query == {"employee_type": "employee_id"}
    assert req.body["operator_id"] == "op1"
    assert req.body["user_daily_shifts"][0]["shift_id"] == "s1"


def test_batch_create_schedule_without_operator_id():
    ep = AttendanceEndpoints()
    req = ep.batch_create_schedule(group_id="g1", user_daily_shifts=[])
    assert "operator_id" not in req.body


def test_list_groups_query():
    ep = AttendanceEndpoints()
    req = ep.list_groups(page_size=20, page_token="tok")
    assert req.method == "GET"
    assert req.path == "/open-apis/attendance/v1/groups"
    assert req.query == {"page_size": 20, "page_token": "tok"}


def test_list_group_users_required_query_fields():
    ep = AttendanceEndpoints()
    req = ep.list_group_users("g1")
    assert req.method == "GET"
    assert req.path == "/open-apis/attendance/v1/groups/g1/list_user"
    assert req.query["employee_type"] == "employee_id"
    assert req.query["dept_type"] == "open_id"
    assert req.query["member_clock_type"] == 0
    assert req.query["page_size"] == 50


def test_create_shift_default_employee_type():
    ep = AttendanceEndpoints()
    req = ep.create_shift({"shift_name": "A班"})
    assert req.method == "POST"
    assert req.path == "/open-apis/attendance/v1/shifts"
    assert req.query == {"employee_type": "employee_id"}
    assert req.body == {"shift_name": "A班"}


def test_delete_group_path():
    ep = AttendanceEndpoints()
    req = ep.delete_group("g9")
    assert req.method == "DELETE"
    assert req.path == "/open-apis/attendance/v1/groups/g9"
    assert req.query == {}


def test_none_query_values_are_dropped():
    ep = AttendanceEndpoints()
    req = ep.list_shifts(page_size=50, page_token=None)
    assert req.query == {"page_size": 50}


class _FakeClient:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []

    def request(self, method, path, *, query=None, body=None):
        self.calls.append({"method": method, "path": path, "query": query, "body": body})
        return self.payload


def test_pitfall_code_zero_but_not_effective_raises():
    client = _FakeClient({"code": 0, "msg": "{张三:[20261201]}", "data": {}})
    ep = AttendanceEndpoints(client=client)
    with pytest.raises(RuntimeError, match="not effective"):
        ep.batch_create_schedule(group_id="g1", user_daily_shifts=[])


def test_execute_returns_data_on_success():
    client = _FakeClient({"code": 0, "msg": "success", "data": {"ok": True}})
    ep = AttendanceEndpoints(client=client)
    data = ep.batch_create_schedule(group_id="g1", user_daily_shifts=[])
    assert data == {"ok": True}
    assert client.calls[0]["path"].endswith("/user_daily_shifts/batch_create")


def test_execute_raises_on_nonzero_code():
    client = _FakeClient({"code": 1220001, "msg": "param invalid"})
    ep = AttendanceEndpoints(client=client)
    with pytest.raises(RuntimeError, match="1220001"):
        ep.list_groups()


def test_schedule_not_effective_detector():
    assert _schedule_not_effective("{张三:[20261201]}") is True
    assert _schedule_not_effective("success") is False
    assert _schedule_not_effective(None) is False
