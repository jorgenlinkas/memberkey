"""Unit tests for MemberKey security helpers (no Home Assistant required)."""

from __future__ import annotations

import unittest

from ha_stubs import install_homeassistant_stubs

install_homeassistant_stubs()

from custom_components.memberkey.security import (
    consume_nonce,
    is_lock_entity,
    parse_lock_command,
    sign_payload,
    verify_signature,
)


class SecurityTests(unittest.TestCase):
    def test_sign_and_verify(self) -> None:
        secret = "a" * 64
        body = '{"event":"memberkey.unlock","entity_id":"lock.front"}'
        timestamp = "1733590800"
        nonce = "nonce-abc-12345"
        signature = sign_payload(secret, body, timestamp, nonce)
        self.assertTrue(
            verify_signature(
                secret=secret,
                body=body,
                signature=signature,
                timestamp=timestamp,
                nonce=nonce,
                now=float(timestamp),
            )
        )

    def test_reject_tamper_and_skew(self) -> None:
        secret = "b" * 64
        body = "{}"
        timestamp = "1733590800"
        nonce = "nonce-xyz-98765"
        signature = sign_payload(secret, body, timestamp, nonce)
        self.assertFalse(
            verify_signature(
                secret=secret,
                body='{"x":1}',
                signature=signature,
                timestamp=timestamp,
                nonce=nonce,
                now=float(timestamp),
            )
        )
        self.assertFalse(
            verify_signature(
                secret=secret,
                body=body,
                signature=signature,
                timestamp=timestamp,
                nonce=nonce,
                now=float(timestamp) + 10 * 60,
            )
        )

    def test_nonce_replay_rejected(self) -> None:
        used: dict[str, float] = {}
        now = 1733590800.0
        self.assertTrue(
            consume_nonce(
                used,
                timestamp="1733590800",
                nonce="once-only-nonce",
                now=now,
            )
        )
        self.assertFalse(
            consume_nonce(
                used,
                timestamp="1733590800",
                nonce="once-only-nonce",
                now=now + 30,
            )
        )

    def test_parse_lock_command(self) -> None:
        self.assertEqual(
            parse_lock_command(
                {"event": "memberkey.unlock", "entity_id": "lock.front"}
            ),
            ("unlock", "lock.front"),
        )
        self.assertIsNone(
            parse_lock_command({"event": "memberkey.unlock", "entity_id": "light.x"})
        )
        self.assertTrue(is_lock_entity("lock.door"))
        self.assertFalse(is_lock_entity("switch.door"))


if __name__ == "__main__":
    unittest.main()
