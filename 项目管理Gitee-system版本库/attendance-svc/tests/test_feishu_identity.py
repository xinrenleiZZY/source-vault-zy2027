from __future__ import annotations

import json
from pathlib import Path

from feishu_identity.company_client import CompanyEmployee
from feishu_identity.config import (
    CompanyApiConfig,
    CompanyAuthConfig,
    CompanyResponseMapping,
    FeishuApiConfig,
    IdentitySyncConfig,
)
from feishu_identity.feishu_client import FeishuName
from feishu_identity.sync_service import NameSyncService


class FakeCompanyClient:
    def __init__(self, employees):
        self.employees = employees

    def fetch_employees(self):
        return self.employees


class FakeFeishuClient:
    def __init__(self, names):
        self.names = names

    def fetch_names(self, open_ids):
        return {
            open_id: self.names[open_id]
            for open_id in open_ids
            if open_id in self.names
        }


def make_config(
    tmp_path: Path,
    *,
    feishu_enabled: bool = False,
) -> IdentitySyncConfig:
    return IdentitySyncConfig(
        schema_version="1.0",
        company_api=CompanyApiConfig(
            base_url="http://127.0.0.1",
            employees_path="/employees",
            auth=CompanyAuthConfig(),
            response=CompanyResponseMapping(items_path="data.employees"),
            allow_name_fallback=True,
        ),
        feishu_api=FeishuApiConfig(enabled=feishu_enabled),
        attendance_people_path="data/people.json",
        identity_cache_path="data/cache.json",
        report_path="outputs/report.json",
    )


def test_sync_updates_uid_and_template_name_only(tmp_path):
    people_path = tmp_path / "data/people.json"
    people_path.parent.mkdir(parents=True)
    people_path.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "source_version": "test",
                "employees": [
                    {
                        "employee_id": "EMP_001",
                        "uid": "7700000000000000001",
                        "employee_no": "A001",
                        "name": "张三",
                        "company_id": "C_TEST",
                        "template_name_text": "旧名称",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    company_employee = CompanyEmployee(
        employee_id=None,
        employee_no="A001",
        open_id="ou_test_001",
        name="张三",
        template_name_text="开发部A班-张三",
        name_lookup_source="chat_member",
        company_id="C_TEST",
        status="ACTIVE",
    )
    service = NameSyncService(
        make_config(tmp_path, feishu_enabled=True),
        tmp_path,
        company_client=FakeCompanyClient([company_employee]),
        feishu_client=FakeFeishuClient(
            {
                "ou_test_001": FeishuName(
                    open_id="ou_test_001",
                    user_id="ou_test_001",
                    zh_cn="新鲜姓名-张三-测试公司",
                    fallback_name="张三",
                )
            }
        ),
    )
    result = service.run(dry_run=False)
    assert result.updated_count == 1
    updated = json.loads(people_path.read_text(encoding="utf-8"))["employees"][0]
    assert updated["uid"] == "7700000000000000001"
    assert updated["open_id"] == "ou_test_001"
    assert updated["basic_batch_user_id"] == "ou_test_001"
    assert updated["feishu_user_id"] == "ou_test_001"
    assert updated["feishu_user_id_type"] == "open_id"
    assert updated["name"] == "张三"
    assert updated["template_name_text"] == "新鲜姓名-张三-测试公司"
    assert list((tmp_path / "data").glob("people.backup.*.json"))


def test_sync_dry_run_does_not_modify_people(tmp_path):
    people_path = tmp_path / "data/people.json"
    people_path.parent.mkdir(parents=True)
    original = {
        "schema_version": "1.0",
        "source_version": "test",
        "employees": [
            {
                "employee_id": "EMP_001",
                "uid": None,
                "employee_no": None,
                "name": "张三",
                "company_id": "C_TEST",
                "template_name_text": "旧名称",
            }
        ],
    }
    people_path.write_text(json.dumps(original, ensure_ascii=False), encoding="utf-8")
    company_employee = CompanyEmployee(
        employee_id=None,
        employee_no=None,
        open_id="ou_test_001",
        name="张三",
        template_name_text="开发部A班-张三",
        name_lookup_source="chat_member",
        company_id="C_TEST",
        status="ACTIVE",
    )
    service = NameSyncService(
        make_config(tmp_path),
        tmp_path,
        company_client=FakeCompanyClient([company_employee]),
        feishu_client=FakeFeishuClient(
            {
                "ou_test_001": FeishuName(
                    open_id="ou_test_001",
                    user_id="ou_test_001",
                    zh_cn="张三-开发部A班-测试公司",
                    fallback_name=None,
                )
            }
        ),
    )
    result = service.run(dry_run=True)
    assert result.updated_count == 0
    assert json.loads(people_path.read_text(encoding="utf-8")) == original
