"""Tests for MemberKey reauth flow and rejected-token handling."""

from __future__ import annotations

import asyncio
import unittest
from typing import Any
from unittest.mock import AsyncMock, patch

from ha_stubs import install_homeassistant_stubs

install_homeassistant_stubs()

from homeassistant.config_entries import ConfigEntry  # noqa: E402
from homeassistant.helpers.selector import TextSelector  # noqa: E402

from custom_components.memberkey.api import MemberKeyApiError  # noqa: E402
from custom_components.memberkey.bridge import async_poll_loop  # noqa: E402
from custom_components.memberkey.config_flow import (  # noqa: E402
    MemberKeyConfigFlow,
    _entry_lock_ids,
    _pairing_code_selector,
)
from custom_components.memberkey.const import (  # noqa: E402
    CONF_ALLOWED_ENTITY_IDS,
    CONF_BRIDGE_ID,
    CONF_BRIDGE_TOKEN,
    CONF_DEFAULT_ENTITY_ID,
    CONF_MEMBERKEY_URL,
    CONF_ORG_SLUG,
    CONF_PAIRING_CODE,
    CONF_TRANSPORT,
    TRANSPORT_OUTBOUND,
)


class ReauthFlowTests(unittest.IsolatedAsyncioTestCase):
    def _flow(self, entry: ConfigEntry) -> MemberKeyConfigFlow:
        flow = MemberKeyConfigFlow()
        flow.hass = type("Hass", (), {"config": type("Cfg", (), {"location_name": "Home"})()})()
        flow.hass.states = type("States", (), {"get": staticmethod(lambda _eid: None)})()
        flow._reauth_entry = entry
        return flow

    def _entry(self) -> ConfigEntry:
        return ConfigEntry(
            data={
                CONF_MEMBERKEY_URL: "https://memberkey.no",
                CONF_ORG_SLUG: "linkas-lab",
                CONF_TRANSPORT: TRANSPORT_OUTBOUND,
                CONF_BRIDGE_ID: "old-bridge",
                CONF_BRIDGE_TOKEN: "old-token",
                CONF_ALLOWED_ENTITY_IDS: ["lock.front", "lock.back"],
                CONF_DEFAULT_ENTITY_ID: "lock.front",
            },
            options={CONF_ALLOWED_ENTITY_IDS: ["lock.front"]},
            unique_id="memberkey:linkas-lab",
        )

    async def test_reauth_asks_for_masked_pairing_code(self) -> None:
        flow = self._flow(self._entry())
        result = await flow.async_step_reauth(flow._reauth_entry.data)
        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "reauth_confirm")
        selector = None
        for key, validator in result["data_schema"].schema.items():
            name = getattr(key, "schema", key)
            if name == CONF_PAIRING_CODE:
                selector = validator
        self.assertIsInstance(selector, TextSelector)
        self.assertEqual(selector.config.type, "password")
        self.assertEqual(flow._entity_ids, ["lock.front"])

    async def test_reauth_updates_existing_entry(self) -> None:
        entry = self._entry()
        flow = self._flow(entry)
        await flow.async_step_reauth(entry.data)

        async def fake_pair(*_args: Any, **kwargs: Any) -> dict[str, Any]:
            self.assertEqual(kwargs["org_slug"], "linkas-lab")
            self.assertEqual(kwargs["code"], "new-code")
            self.assertEqual(kwargs["mode"], TRANSPORT_OUTBOUND)
            self.assertEqual([lock["entityId"] for lock in kwargs["locks"]], ["lock.front"])
            return {
                "ok": True,
                "orgSlug": "linkas-lab",
                "bridgeId": "new-bridge",
                "bridgeToken": "new-token",
            }

        with patch(
            "custom_components.memberkey.config_flow.pair_with_memberkey",
            side_effect=fake_pair,
        ):
            result = await flow.async_step_reauth_confirm({CONF_PAIRING_CODE: " new-code "})

        self.assertEqual(result["type"], "abort")
        self.assertEqual(result["reason"], "reauth_successful")
        self.assertIs(result["entry"], entry)
        self.assertEqual(
            result["data_updates"],
            {
                CONF_BRIDGE_TOKEN: "new-token",
                CONF_TRANSPORT: TRANSPORT_OUTBOUND,
                CONF_BRIDGE_ID: "new-bridge",
            },
        )
        # Allowlist and default lock stay on the existing entry.
        self.assertEqual(entry.data[CONF_ALLOWED_ENTITY_IDS], ["lock.front", "lock.back"])
        self.assertEqual(entry.options[CONF_ALLOWED_ENTITY_IDS], ["lock.front"])
        self.assertEqual(entry.data[CONF_DEFAULT_ENTITY_ID], "lock.front")

    async def test_reauth_invalid_code_reshows_form(self) -> None:
        entry = self._entry()
        flow = self._flow(entry)
        await flow.async_step_reauth(entry.data)

        with patch(
            "custom_components.memberkey.config_flow.pair_with_memberkey",
            side_effect=MemberKeyApiError("nope", status=401),
        ):
            result = await flow.async_step_reauth_confirm({CONF_PAIRING_CODE: "bad"})

        self.assertEqual(result["type"], "form")
        self.assertEqual(result["errors"]["base"], "invalid_code")

    async def test_reauth_rejects_other_org(self) -> None:
        entry = self._entry()
        flow = self._flow(entry)
        await flow.async_step_reauth(entry.data)

        with patch(
            "custom_components.memberkey.config_flow.pair_with_memberkey",
            return_value={
                "ok": True,
                "orgSlug": "other-venue",
                "bridgeId": "x",
                "bridgeToken": "tok",
            },
        ):
            result = await flow.async_step_reauth_confirm({CONF_PAIRING_CODE: "code"})

        self.assertEqual(result["type"], "abort")
        self.assertEqual(result["reason"], "unique_id_mismatch")

    async def test_user_pairing_still_masks_code(self) -> None:
        flow = MemberKeyConfigFlow()
        flow.hass = type("Hass", (), {})()
        result = await flow.async_step_user()
        self.assertEqual(result["step_id"], "user")
        selector = None
        for key, validator in result["data_schema"].schema.items():
            name = getattr(key, "schema", key)
            if name == CONF_PAIRING_CODE:
                selector = validator
        self.assertIsInstance(selector, TextSelector)
        self.assertEqual(selector.config.type, "password")

    def test_entry_lock_ids_prefers_options(self) -> None:
        entry = self._entry()
        self.assertEqual(_entry_lock_ids(entry), ["lock.front"])
        selector = _pairing_code_selector()
        self.assertEqual(selector.config.type, "password")


class PollReauthTests(unittest.IsolatedAsyncioTestCase):
    async def test_rejected_token_starts_reauth_and_stops(self) -> None:
        entry = ConfigEntry(
            data={
                CONF_MEMBERKEY_URL: "https://memberkey.no",
                CONF_ORG_SLUG: "linkas-lab",
                CONF_BRIDGE_TOKEN: "dead-token",
                CONF_ALLOWED_ENTITY_IDS: ["lock.front"],
                CONF_DEFAULT_ENTITY_ID: "lock.front",
            },
            entry_id="entry-poll",
        )
        hass = type("Hass", (), {})()
        hass.config_entries = type(
            "CE",
            (),
            {"async_get_entry": staticmethod(lambda _eid: entry)},
        )()

        with (
            patch(
                "custom_components.memberkey.bridge.async_get_clientsession",
                return_value=object(),
            ),
            patch(
                "custom_components.memberkey.bridge._poll_once",
                new=AsyncMock(side_effect=RuntimeError("invalid_token")),
            ),
        ):
            await asyncio.wait_for(async_poll_loop(hass, "entry-poll"), timeout=1)

        self.assertEqual(entry.reauth_started, 1)

    async def test_transient_poll_error_keeps_looping(self) -> None:
        entry = ConfigEntry(
            data={
                CONF_MEMBERKEY_URL: "https://memberkey.no",
                CONF_ORG_SLUG: "linkas-lab",
                CONF_BRIDGE_TOKEN: "live-token",
                CONF_ALLOWED_ENTITY_IDS: ["lock.front"],
                CONF_DEFAULT_ENTITY_ID: "lock.front",
            },
            entry_id="entry-poll",
        )
        hass = type("Hass", (), {})()
        hass.config_entries = type(
            "CE",
            (),
            {"async_get_entry": staticmethod(lambda _eid: entry)},
        )()
        calls = {"n": 0}

        async def flaky_poll(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("poll_status_503")
            raise asyncio.CancelledError

        with (
            patch(
                "custom_components.memberkey.bridge.async_get_clientsession",
                return_value=object(),
            ),
            patch(
                "custom_components.memberkey.bridge._poll_once",
                side_effect=flaky_poll,
            ),
            patch(
                "custom_components.memberkey.bridge.asyncio.sleep",
                new=AsyncMock(),
            ),
        ):
            with self.assertRaises(asyncio.CancelledError):
                await async_poll_loop(hass, "entry-poll")

        self.assertEqual(entry.reauth_started, 0)
        self.assertEqual(calls["n"], 2)


if __name__ == "__main__":
    unittest.main()
