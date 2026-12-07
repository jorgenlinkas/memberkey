"""Unit tests for MemberKey pairing client helpers."""

from __future__ import annotations

import unittest

from custom_components.memberkey.api import (
    MemberKeyApiError,
    normalize_memberkey_url,
    pair_error_reason,
    validate_public_webhook_url,
)


class ApiHelperTests(unittest.TestCase):
    def test_normalize_url_defaults_and_https(self) -> None:
        self.assertEqual(
            normalize_memberkey_url(""),
            "https://www.memberkey.no",
        )
        self.assertEqual(
            normalize_memberkey_url("www.memberkey.no"),
            "https://www.memberkey.no",
        )
        with self.assertRaises(MemberKeyApiError):
            normalize_memberkey_url("http://memberkey.no")

    def test_validate_public_webhook_url(self) -> None:
        validate_public_webhook_url(
            "https://xyz.ui.nabu.casa/api/webhook/AbC_12-34"
        )
        with self.assertRaises(MemberKeyApiError) as http_case:
            validate_public_webhook_url(
                "http://home.example.com/api/webhook/abc"
            )
        self.assertEqual(http_case.exception.status, 400)

        with self.assertRaises(MemberKeyApiError) as local_case:
            validate_public_webhook_url(
                "https://homeassistant.local:8123/api/webhook/abc"
            )
        self.assertEqual(local_case.exception.status, 400)

        with self.assertRaises(MemberKeyApiError) as private_case:
            validate_public_webhook_url(
                "https://192.168.1.20:8123/api/webhook/abc"
            )
        self.assertEqual(private_case.exception.status, 400)

    def test_pair_error_reason_mapping(self) -> None:
        self.assertEqual(
            pair_error_reason(MemberKeyApiError("x", status=401)),
            "invalid_code",
        )
        self.assertEqual(
            pair_error_reason(MemberKeyApiError("x", status=400)),
            "invalid_webhook_url",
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
