from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.routers.vms import (
    PENDING_TIMEOUT,
    _connection_start_payload,
    _pending_session_expired,
)


class VMSessionStateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)

    def test_fresh_ticket_is_pending_but_not_expired(self) -> None:
        session = SimpleNamespace(
            activated_at=None,
            last_heartbeat_at=self.now - PENDING_TIMEOUT + timedelta(seconds=1),
        )
        self.assertFalse(_pending_session_expired(session, self.now))

    def test_unconfirmed_ticket_expires(self) -> None:
        session = SimpleNamespace(
            activated_at=None,
            last_heartbeat_at=self.now - PENDING_TIMEOUT - timedelta(seconds=1),
        )
        self.assertTrue(_pending_session_expired(session, self.now))

    def test_activated_session_does_not_expire_as_pending(self) -> None:
        session = SimpleNamespace(
            activated_at=self.now - timedelta(minutes=10),
            last_heartbeat_at=self.now - PENDING_TIMEOUT - timedelta(seconds=1),
        )
        self.assertFalse(_pending_session_expired(session, self.now))

    def test_new_ticket_payload_is_marked_pending(self) -> None:
        session = SimpleNamespace(
            id=9,
            session_token="token",
            connected_at=self.now,
            activated_at=None,
        )
        payload = _connection_start_payload(session)
        self.assertTrue(payload["pending"])
        self.assertEqual(
            payload["pending_timeout_seconds"],
            int(PENDING_TIMEOUT.total_seconds()),
        )


if __name__ == "__main__":
    unittest.main()
