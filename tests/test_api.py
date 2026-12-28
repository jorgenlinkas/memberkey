"""Unit tests for MemberKey pairing client helpers."""

from __future__ import annotations

import unittest

from ha_stubs import install_homeassistant_stubs

install_homeassistant_stubs()

from custom_components.memberkey.api import (
    MemberKeyApiError,
    normalize_memberkey_url,
    pair_error_reason,
)


class ApiHelperTests(unittest.TestCase):
    def test_normalize_url_defaults_and_https(self) -> None:
        self.assertEqual(
            normalize_memberkey_url(""),
            "https://memberkey.no",
        )
        self.assertEqual(
            normalize_memberkey_url("www.memberkey.no"),
            "https://memberkey.no",
        )
        with self.assertRaises(MemberKeyApiError):
            normalize_memberkey_url("http://memberkey.no")

    def test_pair_error_reason_mapping(self) -> None:
        self.assertEqual(
            pair_error_reason(MemberKeyApiError("x", status=401)),
            "invalid_code",
        )
        self.assertEqual(
            pair_error_reason(MemberKeyApiError("x", status=400)),
            "pairing_rejected",
        )
        self.assertEqual(
            pair_error_reason(MemberKeyApiError("x", status=429)),
            "rate_limited",
        )
        self.assertEqual(
            pair_error_reason(MemberKeyApiError("x", status=None)),
            "cannot_connect",
        )
        self.assertEqual(
            pair_error_reason(MemberKeyApiError("x", status=404)),
            "pairing_rejected",
        )


if __name__ == "__main__":
    unittest.main()
