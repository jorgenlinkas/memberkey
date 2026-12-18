"""Config flow for MemberKey — pairing code + lock allowlist (outbound poll)."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import (
    MemberKeyApiError,
    normalize_memberkey_url,
    pair_error_reason,
    pair_with_memberkey,
)
from .const import (
    CONF_ALLOWED_ENTITY_IDS,
    CONF_BRIDGE_ID,
    CONF_BRIDGE_TOKEN,
    CONF_DEFAULT_ENTITY_ID,
    CONF_MEMBERKEY_URL,
    CONF_ORG_SLUG,
    CONF_PAIRING_CODE,
    CONF_TRANSPORT,
    DEFAULT_MEMBERKEY_URL,
    DOMAIN,
    TRANSPORT_OUTBOUND,
)
from .security import is_lock_entity

_LOGGER = logging.getLogger(__name__)


def _translation_url_placeholders() -> dict[str, str]:
    """URLs belong in description_placeholders, not translation strings (HAfest)."""
    return {
        "memberkey_url": DEFAULT_MEMBERKEY_URL,
        "example_url": DEFAULT_MEMBERKEY_URL,
    }


def _locks_payload(entity_ids: list[str], hass) -> list[dict[str, str]]:
    locks: list[dict[str, str]] = []
    for entity_id in entity_ids:
        if not is_lock_entity(entity_id):
            continue
        state = hass.states.get(entity_id)
        name = None
        if state is not None:
            name = state.attributes.get("friendly_name") or entity_id
        locks.append({"entityId": entity_id, "name": name or entity_id})
    return locks


class MemberKeyConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for MemberKey."""

    VERSION = 2

    def __init__(self) -> None:
        self._memberkey_url = DEFAULT_MEMBERKEY_URL
        self._org_slug = ""
        self._pairing_code = ""
        self._entity_ids: list[str] = []

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Collect MemberKey cloud URL, org slug and pairing code."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                self._memberkey_url = normalize_memberkey_url(
                    user_input[CONF_MEMBERKEY_URL]
                )
            except MemberKeyApiError:
                errors["base"] = "invalid_url"
            else:
                self._org_slug = str(user_input[CONF_ORG_SLUG]).strip().lower()
                self._pairing_code = str(user_input[CONF_PAIRING_CODE]).strip()
                if not self._org_slug or not self._pairing_code:
                    errors["base"] = "missing_fields"
                else:
                    await self.async_set_unique_id(f"memberkey:{self._org_slug}")
                    self._abort_if_unique_id_configured()
                    return await self.async_step_locks()

        schema = vol.Schema(
            {
                vol.Required(CONF_MEMBERKEY_URL, default=self._memberkey_url): str,
                vol.Required(CONF_ORG_SLUG, default=self._org_slug): str,
                # Pairing code redeems for a bridge token that can unlock doors —
                # keep it masked on screen (HACS review / Frenck).
                vol.Required(CONF_PAIRING_CODE): selector.TextSelector(
                    selector.TextSelectorConfig(
                        type=selector.TextSelectorType.PASSWORD
                    )
                ),
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
            description_placeholders=_translation_url_placeholders(),
        )

    async def async_step_locks(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Select which lock.* entities MemberKey may control."""
        errors: dict[str, str] = {}
        if user_input is not None:
            entity_ids = user_input.get(CONF_ALLOWED_ENTITY_IDS) or []
            if isinstance(entity_ids, str):
                entity_ids = [entity_ids]
            entity_ids = [eid for eid in entity_ids if is_lock_entity(str(eid))]
            if not entity_ids:
                errors["base"] = "no_locks"
            else:
                self._entity_ids = entity_ids
                return await self._async_finish_pairing()

        schema = vol.Schema(
            {
                vol.Required(CONF_ALLOWED_ENTITY_IDS): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="lock", multiple=True)
                )
            }
        )
        return self.async_show_form(step_id="locks", data_schema=schema, errors=errors)

    async def _async_finish_pairing(self) -> FlowResult:
        """Redeem pairing code for outbound bridge (no public HA URL)."""
        session = async_get_clientsession(self.hass)
        locks = _locks_payload(self._entity_ids, self.hass)

        try:
            result = await pair_with_memberkey(
                session,
                memberkey_url=self._memberkey_url,
                org_slug=self._org_slug,
                code=self._pairing_code,
                locks=locks,
                ha_instance_name=self.hass.config.location_name,
                mode=TRANSPORT_OUTBOUND,
            )
        except MemberKeyApiError as err:
            reason = pair_error_reason(err)
            _LOGGER.warning(
                "Pairing aborted for org=%s reason=%s status=%s",
                self._org_slug,
                reason,
                err.status,
            )
            placeholders = {"detail": str(err)[:240], **_translation_url_placeholders()}
            return self.async_abort(reason=reason, description_placeholders=placeholders)

        bridge_id = result.get("bridgeId") if isinstance(result.get("bridgeId"), str) else None
        bridge_token = result.get("bridgeToken")
        if not isinstance(bridge_token, str) or not bridge_token:
            return self.async_abort(
                reason="pairing_rejected",
                description_placeholders={"detail": "Missing bridgeToken from MemberKey"},
            )

        return self.async_create_entry(
            title=f"MemberKey ({self._org_slug})",
            data={
                CONF_MEMBERKEY_URL: self._memberkey_url,
                CONF_ORG_SLUG: self._org_slug,
                CONF_TRANSPORT: TRANSPORT_OUTBOUND,
                CONF_BRIDGE_ID: bridge_id,
                CONF_BRIDGE_TOKEN: bridge_token,
                CONF_ALLOWED_ENTITY_IDS: self._entity_ids,
                CONF_DEFAULT_ENTITY_ID: self._entity_ids[0],
            },
            options={CONF_ALLOWED_ENTITY_IDS: self._entity_ids},
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        return MemberKeyOptionsFlow()


class MemberKeyOptionsFlow(config_entries.OptionsFlow):
    """Options flow to update the lock allowlist."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Manage allowed lock entities."""
        errors: dict[str, str] = {}
        current = self.config_entry.options.get(
            CONF_ALLOWED_ENTITY_IDS,
            self.config_entry.data.get(CONF_ALLOWED_ENTITY_IDS, []),
        )
        if user_input is not None:
            entity_ids = user_input.get(CONF_ALLOWED_ENTITY_IDS) or []
            if isinstance(entity_ids, str):
                entity_ids = [entity_ids]
            entity_ids = [eid for eid in entity_ids if is_lock_entity(str(eid))]
            if not entity_ids:
                errors["base"] = "no_locks"
            else:
                return self.async_create_entry(
                    title="",
                    data={CONF_ALLOWED_ENTITY_IDS: entity_ids},
                )

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_ALLOWED_ENTITY_IDS,
                    default=current,
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="lock", multiple=True)
                )
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
