from __future__ import annotations

import unittest
from types import SimpleNamespace

from app.iam.data_scope import (
    _combine_scope_rows,
    _materialize_rows,
    _object_decisions,
    _overridden_rows,
    _summarize_scope_type,
)
from app.iam.service import write_audit


def scope(
    scope_type: str,
    *,
    resource_code: str = "*",
    org_ids: list[int] | None = None,
    include_self: bool = False,
) -> SimpleNamespace:
    return SimpleNamespace(
        resource_code=resource_code,
        scope_type=scope_type,
        org_ids=org_ids or [],
        include_self=include_self,
        field_mask={},
    )


class DataScopeRuleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.paths = {
            1: "/1/",
            2: "/1/2/",
            3: "/1/3/",
            10: "/10/",
        }
        self.all_org_ids = set(self.paths)

    def test_exact_resource_rule_overrides_default(self) -> None:
        rows = [
            scope("tenant"),
            scope("self", resource_code="task_center:task"),
        ]
        effective = _overridden_rows(rows, "task_center:task")
        self.assertEqual([row.scope_type for row in effective], ["self"])

    def test_department_tree_includes_descendants_only(self) -> None:
        include_self, org_ids, _, _ = _materialize_rows(
            [scope("department_tree")],
            1,
            self.paths,
            self.all_org_ids,
        )
        self.assertFalse(include_self)
        self.assertEqual(org_ids, {1, 2, 3})

    def test_role_and_user_allow_union_then_user_deny_wins(self) -> None:
        role = scope("department_tree")
        allow = scope("custom", org_ids=[10], include_self=True)
        deny = scope("custom", org_ids=[2])
        include_self, org_ids, _, _ = _combine_scope_rows(
            [role],
            [allow],
            [deny],
            1,
            self.paths,
            self.all_org_ids,
        )
        self.assertTrue(include_self)
        self.assertEqual(org_ids, {1, 3, 10})

    def test_deny_self_removes_only_self_access(self) -> None:
        role = scope("self")
        deny = scope("self")
        include_self, org_ids, _, _ = _combine_scope_rows(
            [role],
            [],
            [deny],
            1,
            self.paths,
            self.all_org_ids,
        )
        self.assertFalse(include_self)
        self.assertEqual(org_ids, set())
        self.assertEqual(
            _summarize_scope_type(
                include_self,
                org_ids,
                self.all_org_ids,
                {"self"},
                1,
            ),
            "none",
        )

    def test_full_tenant_scope_is_summarized_as_tenant(self) -> None:
        include_self, org_ids, types, _ = _combine_scope_rows(
            [scope("tenant")],
            [],
            [],
            1,
            self.paths,
            self.all_org_ids,
        )
        self.assertFalse(include_self)
        self.assertEqual(
            _summarize_scope_type(
                include_self,
                org_ids,
                self.all_org_ids,
                types,
                1,
            ),
            "tenant",
        )

    def test_object_deny_overrides_allow(self) -> None:
        grants = [
            SimpleNamespace(
                object_id="T-1", action_code="view", effect="allow"
            ),
            SimpleNamespace(
                object_id="T-1", action_code="view", effect="deny"
            ),
            SimpleNamespace(
                object_id="T-2", action_code="view", effect="allow"
            ),
        ]
        self.assertEqual(
            _object_decisions(grants),
            {
                ("T-1", "view"): "deny",
                ("T-2", "view"): "allow",
            },
        )


class AuditCompatibilityTests(unittest.IsolatedAsyncioTestCase):
    async def test_write_audit_accepts_legacy_user(self) -> None:
        class FakeDb:
            def __init__(self) -> None:
                self.rows = []

            def add(self, row) -> None:
                self.rows.append(row)

        db = FakeDb()
        await write_audit(
            db,
            SimpleNamespace(
                iam_tenant_id=7,
                iam_user_id=42,
                username="legacy-admin",
            ),
            "iam",
            "user_create",
            "iam_user",
            "99",
        )
        self.assertEqual(db.rows[0].tenant_id, 7)
        self.assertEqual(db.rows[0].user_id, 42)
        self.assertEqual(db.rows[0].username, "legacy-admin")


if __name__ == "__main__":
    unittest.main()
