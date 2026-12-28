from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from fastapi import HTTPException

from app.routers.apps import _reject_new_self_app_grants
from app.routers.vms import _vm_audit_snapshot
from app.services.resource_grants import can_manage_all_owned, can_read_all
from app.services.resource_sharing import _normalize_deadline


class ResourceSharingRuleTests(unittest.TestCase):
    def test_read_all_does_not_follow_resource_manage(self) -> None:
        manager = SimpleNamespace(
            iam_permissions=frozenset({"portal:app:manage"})
        )
        self.assertFalse(can_read_all(manager, "app"))
        self.assertTrue(can_manage_all_owned(manager, "app"))

    def test_read_all_is_explicit(self) -> None:
        reader = SimpleNamespace(
            iam_permissions=frozenset({"portal:vm:read:all"})
        )
        self.assertTrue(can_read_all(reader, "vm"))
        self.assertFalse(can_manage_all_owned(reader, "vm"))

    def test_app_manager_cannot_add_own_role_to_app(self) -> None:
        manager = SimpleNamespace(
            iam_role_ids=(87,),
            iam_permissions=frozenset(
                {"portal:app:read", "portal:app:manage"}
            ),
            iam_principal=None,
        )
        with self.assertRaises(HTTPException) as raised:
            _reject_new_self_app_grants(
                manager,
                [SimpleNamespace(id=87)],
            )
        self.assertEqual(raised.exception.status_code, 403)

    def test_unchanged_existing_self_grant_is_allowed(self) -> None:
        manager = SimpleNamespace(
            iam_role_ids=(87,),
            iam_permissions=frozenset(
                {"portal:app:read", "portal:app:manage"}
            ),
            iam_principal=None,
        )
        _reject_new_self_app_grants(
            manager,
            [SimpleNamespace(id=87)],
            before_role_ids={87},
        )

    def test_share_deadline_must_be_in_the_future(self) -> None:
        past = datetime.now(timezone.utc) - timedelta(minutes=1)
        with self.assertRaises(HTTPException) as raised:
            _normalize_deadline(past)
        self.assertEqual(raised.exception.status_code, 400)

    def test_share_deadline_is_normalized_to_utc(self) -> None:
        value = datetime.now(timezone.utc) + timedelta(hours=1)
        normalized = _normalize_deadline(value)
        self.assertIsNotNone(normalized)
        self.assertEqual(normalized.tzinfo, timezone.utc)

    def test_vm_audit_snapshot_never_contains_credentials(self) -> None:
        vm = SimpleNamespace(
            id=7,
            tenant_id=1,
            name="test-vm",
            ip="192.0.2.10",
            port=3389,
            username="administrator",
            password="plain-secret",
            password_cipher="encrypted-secret",
            description=None,
            sort_order=0,
            enabled=True,
        )
        snapshot = _vm_audit_snapshot(vm)
        self.assertTrue(snapshot["password_configured"])
        self.assertNotIn("password", snapshot)
        self.assertNotIn("password_cipher", snapshot)


if __name__ == "__main__":
    unittest.main()
