"""MemberKey Home Assistant integration — outbound poll bridge (and legacy webhook)."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_state_change_event

from .const import (
    CONF_ALLOWED_ENTITY_IDS,
    CONF_BRIDGE_ID,
    CONF_BRIDGE_TOKEN,
    CONF_DEFAULT_ENTITY_ID,
    CONF_ORG_SLUG,
    CONF_TRANSPORT,
    CONF_WEBHOOK_ID,
    CONF_WEBHOOK_SECRET,
    DOMAIN,
    TRANSPORT_OUTBOUND,
)

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import Event, HomeAssistant

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Set up the MemberKey integration (config entry only)."""
    hass.data.setdefault(DOMAIN, {})
    return True


def _allowlisted_entities(entry: ConfigEntry) -> list[str]:
    allowed = entry.options.get(
        CONF_ALLOWED_ENTITY_IDS,
        entry.data.get(CONF_ALLOWED_ENTITY_IDS, []),
    )
    return allowed if isinstance(allowed, list) else []


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up MemberKey from a config entry."""
    hass.data.setdefault(DOMAIN, {})
    transport = entry.data.get(CONF_TRANSPORT)
    bridge_token = entry.data.get(CONF_BRIDGE_TOKEN)

    if transport == TRANSPORT_OUTBOUND or (isinstance(bridge_token, str) and bridge_token):
        from .bridge import async_on_lock_state_changed, async_poll_loop

        # Tied to entry lifetime — Home Assistant cancels on unload.
        entry.async_create_background_task(
            hass,
            async_poll_loop(hass, entry.entry_id),
            name=f"memberkey_poll_{entry.entry_id}",
        )
        # Runtime cache for lock-state sync (see bridge._sync_cache).
        hass.data[DOMAIN][entry.entry_id] = {}

        allowed = _allowlisted_entities(entry)
        if allowed:

            async def _handle_lock_state(event: Event) -> None:
                await async_on_lock_state_changed(
                    hass,
                    entry.entry_id,
                    event.data.get("entity_id"),
                )

            unsub = async_track_state_change_event(hass, allowed, _handle_lock_state)
            entry.async_on_unload(unsub)

            default_entity = entry.data.get(CONF_DEFAULT_ENTITY_ID)
            if isinstance(default_entity, str) and default_entity in allowed:
                entry.async_create_background_task(
                    hass,
                    async_on_lock_state_changed(hass, entry.entry_id, default_entity),
                    name=f"memberkey_initial_sync_{entry.entry_id}",
                )

        entry.async_on_unload(entry.add_update_listener(_async_update_listener))
        _LOGGER.info(
            "MemberKey outbound bridge ready for org=%s locks=%s",
            entry.data.get(CONF_ORG_SLUG),
            len(allowed),
        )
        return True

    # Legacy webhook path (plugin ≤1.0.x)
    from .webhook import async_register_webhook

    webhook_id: str = entry.data[CONF_WEBHOOK_ID]
    hass.data[DOMAIN][webhook_id] = {
        CONF_WEBHOOK_SECRET: entry.data[CONF_WEBHOOK_SECRET],
        CONF_ALLOWED_ENTITY_IDS: entry.options.get(
            CONF_ALLOWED_ENTITY_IDS,
            entry.data.get(CONF_ALLOWED_ENTITY_IDS, []),
        ),
        CONF_BRIDGE_ID: entry.data.get(CONF_BRIDGE_ID),
        CONF_ORG_SLUG: entry.data.get(CONF_ORG_SLUG),
    }
    async_register_webhook(hass, webhook_id)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener_legacy))
    _LOGGER.info(
        "MemberKey webhook bridge ready for org=%s locks=%s",
        entry.data.get(CONF_ORG_SLUG),
        len(hass.data[DOMAIN][webhook_id][CONF_ALLOWED_ENTITY_IDS]),
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    data = hass.data.get(DOMAIN, {})
    if entry.entry_id in data:
        data.pop(entry.entry_id, None)
        # Poll/sync background tasks were started with
        # entry.async_create_background_task and are cancelled by Home Assistant.
        return True

    if CONF_WEBHOOK_ID in entry.data:
        from .webhook import async_unregister_webhook

        webhook_id: str = entry.data[CONF_WEBHOOK_ID]
        async_unregister_webhook(hass, webhook_id)
        data.pop(webhook_id, None)
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Options updates are read on the next poll cycle."""
    _LOGGER.debug("MemberKey options updated for %s", entry.entry_id)


async def _async_update_listener_legacy(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Handle options updates by refreshing in-memory allowlist (webhook path)."""
    webhook_id: str = entry.data[CONF_WEBHOOK_ID]
    if webhook_id not in hass.data.get(DOMAIN, {}):
        return
    hass.data[DOMAIN][webhook_id][CONF_ALLOWED_ENTITY_IDS] = entry.options.get(
        CONF_ALLOWED_ENTITY_IDS,
        entry.data.get(CONF_ALLOWED_ENTITY_IDS, []),
    )
