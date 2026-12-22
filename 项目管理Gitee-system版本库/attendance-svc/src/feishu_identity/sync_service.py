from __future__ import annotations

import json
import re
import shutil
import tempfile
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from .company_client import CompanyEmployee, CompanyIdentityClient
from .config import IdentitySyncConfig
from .feishu_client import FeishuName, FeishuNameClient


@dataclass(slots=True)
class SyncResult:
    company_employee_count: int = 0
    active_employee_count: int = 0
    name_found_count: int = 0
    matched_count: int = 0
    updated_count: int = 0
    unmatched: list[dict] = field(default_factory=list)
    missing_feishu_names: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    dry_run: bool = True


class NameSyncService:
    def __init__(
        self,
        config: IdentitySyncConfig,
        project_root: Path,
        *,
        company_client: CompanyIdentityClient | None = None,
        feishu_client: FeishuNameClient | None = None,
    ):
        self.config = config
        self.project_root = project_root
        self.company_client = company_client or CompanyIdentityClient(config.company_api)
        self.feishu_client = feishu_client or FeishuNameClient(config.feishu_api)

    def run(self, dry_run: bool = True) -> SyncResult:
        company_employees = self.company_client.fetch_employees()
        feishu_names: dict[str, FeishuName] = {}
        if self.config.feishu_api.enabled:
            feishu_names = self.feishu_client.fetch_names(
                [employee.open_id for employee in company_employees]
            )
        result = SyncResult(
            company_employee_count=len(company_employees),
            active_employee_count=len(company_employees),
            dry_run=dry_run,
        )

        people_path = self.project_root / self.config.attendance_people_path
        people_document = json.loads(people_path.read_text(encoding="utf-8"))
        people = people_document.get("employees", [])
        indexes = _build_indexes(people)
        updates: dict[str, dict[str, Any]] = {}

        for company_employee in company_employees:
            name = feishu_names.get(company_employee.open_id)
            display_name = (
                (name.display_name if name else None)
                or company_employee.template_name_text
                or company_employee.name
            )
            if not display_name:
                result.missing_feishu_names.append(company_employee.open_id)
                continue
            result.name_found_count += 1
            local_employee, strategy = _match_employee(
                company_employee,
                indexes,
                allow_name_fallback=self.config.company_api.allow_name_fallback,
            )
            if not local_employee:
                result.unmatched.append(
                    {
                        "open_id": company_employee.open_id,
                        "employee_id": company_employee.employee_id,
                        "employee_no": company_employee.employee_no,
                        "name": company_employee.name,
                        "reason": "no unique local employee match",
                    }
                )
                continue
            result.matched_count += 1
            updates[local_employee["employee_id"]] = {
                "employee": local_employee,
                "match_strategy": strategy,
                "open_id": company_employee.open_id,
                "template_name_text": display_name,
                "name_lookup_source": (
                    "feishu_basic_batch"
                    if name and name.display_name
                    else company_employee.name_lookup_source
                    if company_employee.template_name_text
                    else "company_api.name"
                ),
                "remote_name": company_employee.name,
                "feishu_name_zh_cn": name.zh_cn if name else None,
                "basic_batch_user_id": name.user_id if name else None,
                "feishu_user_id_type": "open_id" if name and name.user_id else None,
            }

        cache_path = self.project_root / self.config.identity_cache_path
        _write_json_atomic(
            cache_path,
            {
                "schema_version": "1.0",
                "synced_at": datetime.now().astimezone().isoformat(),
                "source": "company-api",
                "identities": [
                    {
                        "open_id": employee.open_id,
                        "employee_id": employee.employee_id,
                        "employee_no": employee.employee_no,
                        "source_name": employee.name,
                        "company_id": employee.company_id,
                        "template_name_text": (
                            (
                                feishu_names[employee.open_id].display_name
                                if employee.open_id in feishu_names
                                else None
                            )
                            or employee.template_name_text
                            or employee.name
                        ),
                        "name_lookup_source": (
                            "feishu_basic_batch"
                            if employee.open_id in feishu_names
                            and feishu_names[employee.open_id].display_name
                            else employee.name_lookup_source
                        ),
                        "feishu_name_zh_cn": (
                            feishu_names[employee.open_id].zh_cn
                            if employee.open_id in feishu_names
                            else None
                        ),
                        "basic_batch_user_id": (
                            feishu_names[employee.open_id].user_id
                            if employee.open_id in feishu_names
                            else None
                        ),
                    }
                    for employee in company_employees
                ],
            },
        )

        if not dry_run and updates:
            backup_path = people_path.with_name(
                f"{people_path.stem}.backup.{datetime.now():%Y%m%d_%H%M%S}"
                f"{people_path.suffix}"
            )
            shutil.copy2(people_path, backup_path)
            for update in updates.values():
                employee = update["employee"]
                employee["open_id"] = update["open_id"]
                if self.config.update_template_uid_from_open_id:
                    employee["uid"] = update["open_id"]
                employee["basic_batch_user_id"] = update["basic_batch_user_id"]
                employee["feishu_user_id"] = update["basic_batch_user_id"]
                employee["feishu_user_id_type"] = update["feishu_user_id_type"]
                employee["template_name_text"] = update["template_name_text"]
            _write_json_atomic(people_path, people_document)
            result.updated_count = len(updates)

        report_path = self.project_root / self.config.report_path
        _write_json_atomic(
            report_path,
            {
                "synced_at": datetime.now().astimezone().isoformat(),
                "dry_run": dry_run,
                "company_employee_count": result.company_employee_count,
                "active_employee_count": result.active_employee_count,
                "name_found_count": result.name_found_count,
                "matched_count": result.matched_count,
                "updated_count": result.updated_count,
                "unmatched": result.unmatched,
                "missing_feishu_names": result.missing_feishu_names,
                "warnings": result.warnings,
                "matches": [
                    {
                        "employee_id": update["employee"]["employee_id"],
                        "employee_no": update["employee"].get("employee_no"),
                        "canonical_name": update["employee"].get("name"),
                        "open_id": update["open_id"],
                        "template_name_text": update["template_name_text"],
                        "name_lookup_source": update["name_lookup_source"],
                        "basic_batch_user_id": update["basic_batch_user_id"],
                        "feishu_user_id": update["employee"].get("feishu_user_id"),
                        "feishu_user_id_type": update["employee"].get(
                            "feishu_user_id_type"
                        ),
                        "match_strategy": update["match_strategy"],
                    }
                    for update in updates.values()
                ],
            },
        )
        return result


def _build_indexes(people: list[dict]) -> dict[str, Any]:
    by_employee_id = {
        str(employee.get("employee_id")): employee
        for employee in people
        if employee.get("employee_id")
    }
    by_employee_no: dict[str, list[dict]] = defaultdict(list)
    by_uid: dict[str, list[dict]] = defaultdict(list)
    by_open_id: dict[str, list[dict]] = defaultdict(list)
    by_name: dict[tuple[str, str], list[dict]] = defaultdict(list)
    by_name_only: dict[str, list[dict]] = defaultdict(list)
    for employee in people:
        employee_no = str(employee.get("employee_no") or "").strip()
        uid = str(employee.get("uid") or "").strip()
        open_id = str(employee.get("open_id") or "").strip()
        name = str(employee.get("name") or "").strip()
        company_id = str(employee.get("company_id") or "").strip()
        if employee_no:
            by_employee_no[employee_no].append(employee)
        if uid:
            by_uid[uid].append(employee)
        if open_id:
            by_open_id[open_id].append(employee)
        if name:
            by_name[(company_id, name)].append(employee)
            by_name_only[name].append(employee)
    return {
        "by_employee_id": by_employee_id,
        "by_employee_no": by_employee_no,
        "by_uid": by_uid,
        "by_open_id": by_open_id,
        "by_name": by_name,
        "by_name_only": by_name_only,
    }


def _unique(candidates: list[dict]) -> dict | None:
    unique = {str(item["employee_id"]): item for item in candidates}
    return next(iter(unique.values())) if len(unique) == 1 else None


def _match_employee(
    remote: CompanyEmployee,
    indexes: dict[str, Any],
    *,
    allow_name_fallback: bool,
) -> tuple[dict | None, str | None]:
    if remote.employee_id:
        employee = indexes["by_employee_id"].get(remote.employee_id)
        if employee:
            return employee, "employee_id"
    if remote.employee_no:
        employee = _unique(indexes["by_employee_no"].get(remote.employee_no, []))
        if employee:
            return employee, "employee_no"
    employee = _unique(indexes["by_open_id"].get(remote.open_id, []))
    if employee:
        return employee, "open_id"
    employee = _unique(indexes["by_uid"].get(remote.open_id, []))
    if employee:
        return employee, "template_uid"
    if allow_name_fallback and remote.name:
        if remote.company_id:
            employee = _unique(
                indexes["by_name"].get((remote.company_id, remote.name), [])
            )
            if employee:
                return employee, "company_id+name"
        employee = _unique(indexes["by_name_only"].get(remote.name, []))
        if employee:
            return employee, "unique_name"
        tokens = {
            token.strip()
            for token in re.split(r"[-—－/\\\s（）()]+", remote.name)
            if token.strip()
        }
        token_candidates = []
        for local_name, employees in indexes["by_name_only"].items():
            if len(local_name) >= 2 and local_name in tokens:
                token_candidates.extend(employees)
        employee = _unique(token_candidates)
        if employee:
            return employee, "unique_name_token"
    return None, None


def _write_json_atomic(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        newline="\n",
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    ) as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)
