from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from app.services.hr_attendance import (
    EmployeeMatchError,
    _auth_headers,
    _normalize_employee,
    _select_exact_employee,
    normalize_real_name,
    resolve_company_id,
)


class EmployeeBindingRuleTests(unittest.TestCase):
    def test_portal_jwt_is_forwarded_via_hr_cookie_and_bearer(self) -> None:
        headers = _auth_headers("Bearer header.payload.signature")
        self.assertEqual(
            headers["Authorization"],
            "Bearer header.payload.signature",
        )
        self.assertEqual(
            headers["Cookie"],
            "attendance_portal_token=header.payload.signature",
        )

    def test_name_normalization_ignores_width_and_spacing(self) -> None:
        self.assertEqual(normalize_real_name(" 张　三 "), "张三")
        self.assertEqual(normalize_real_name("Ａlice  Li"), "aliceli")

    def test_exact_name_match_is_required(self) -> None:
        rows = [
            {
                "employee_id": "E-100",
                "employee_name": "张三丰",
                "company_id": "C_HUANRONG",
                "status": "ACTIVE",
            }
        ]
        with self.assertRaises(EmployeeMatchError) as raised:
            _select_exact_employee(rows, "张三", "C_HUANRONG")
        self.assertEqual(raised.exception.code, "not_found")

    def test_duplicate_names_are_not_auto_bound(self) -> None:
        rows = [
            {
                "employee_id": "E-100",
                "employee_name": "张三",
                "company_id": "C_HUANRONG",
                "status": "ACTIVE",
            },
            {
                "employee_id": "E-101",
                "employee_name": "张三",
                "company_id": "C_HUANRONG",
                "status": "ACTIVE",
            },
        ]
        with self.assertRaises(EmployeeMatchError) as raised:
            _select_exact_employee(rows, "张三", "C_HUANRONG")
        self.assertEqual(raised.exception.code, "ambiguous")

    def test_same_employee_returned_twice_is_not_ambiguous(self) -> None:
        rows = [
            {
                "employee_id": "E-100",
                "employee_name": "张三",
                "company_id": "C_HUANRONG",
                "status": "ACTIVE",
            },
            {
                "employee_id": "E-100",
                "employee_name": "张三",
                "company_id": "C_HUANRONG",
                "status": "ACTIVE",
            },
        ]
        selected = _select_exact_employee(rows, "张三", "C_HUANRONG")
        self.assertEqual(selected["employee_id"], "E-100")

    def test_employee_from_another_company_is_rejected(self) -> None:
        rows = [
            {
                "employee_id": "E-100",
                "employee_name": "张三",
                "company_id": "C_JIUSHENG",
                "status": "ACTIVE",
            }
        ]
        with self.assertRaises(EmployeeMatchError) as raised:
            _select_exact_employee(rows, "张三", "C_HUANRONG")
        self.assertEqual(raised.exception.code, "company_mismatch")

    def test_detail_snapshot_uses_an_allowlist(self) -> None:
        employee = _normalize_employee(
            {
                "employee_id": "E-100",
                "employee_name": "张三",
                "company_id": "C_HUANRONG",
                "department_name": "开发部",
                "job_title": "工程师",
                "status": "ACTIVE",
            },
            {
                "data": {
                    "employee_id": "E-100",
                    "employee_no": "HR-001",
                    "employee_name": "张三",
                    "company_id": "C_HUANRONG",
                    "gender": "male",
                    "open_id": "ou_employee",
                    "bank_account": "must-not-be-stored",
                }
            },
            company_id="C_HUANRONG",
            requested_name="张三",
        )
        self.assertEqual(employee.employee_no, "HR-001")
        self.assertEqual(employee.details["gender"], "male")
        self.assertEqual(employee.details["open_id"], "ou_employee")
        self.assertNotIn("bank_account", employee.details)

    def test_company_mapping_can_be_overridden_by_environment(self) -> None:
        with patch.dict(
            os.environ,
            {"HR_ATTENDANCE_COMPANY_MAP": '{"acme":"C_ACME"}'},
            clear=False,
        ):
            self.assertEqual(resolve_company_id("ACME"), "C_ACME")
            self.assertEqual(resolve_company_id("hzxjt"), "C_HUANRONG")

    def test_company_can_be_resolved_from_the_portal_tenant_name(self) -> None:
        self.assertEqual(
            resolve_company_id("unknown", "广州久昇电子商务科技有限公司"),
            "C_JIUSHENG",
        )
        self.assertIsNone(resolve_company_id("unknown", "未知公司"))


if __name__ == "__main__":
    unittest.main()
