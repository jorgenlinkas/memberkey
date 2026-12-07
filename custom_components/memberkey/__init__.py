"""MemberKey Home Assistant integration — signed webhook bridge for lock.* entities."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from .const import (
    CONF_ALLOWED_ENTITY_IDS,
    CONF_BRIDGE_ID,
    CONF_ORG_SLUG,
    CONF_WEBHOOK_ID,
    CONF_WEBHOOK_SECRET,
    DOMAIN,
)

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Set up the MemberKey integration (config entry only)."""
    hass.data.setdefault(DOMAIN, {})
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up MemberKey from a config entry."""
    from .webhook import async_register_webhook

    webhook_id: str = entry.data[CONF_WEBHOOK_ID]
    hass.data.setdefault(DOMAIN, {})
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
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    _LOGGER.info(
        "MemberKey bridge ready for org=%s locks=%s",
        entry.data.get(CONF_ORG_SLUG),
        len(hass.data[DOMAIN][webhook_id][CONF_ALLOWED_ENTITY_IDS]),
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    from .webhook import async_unregister_webhook

    webhook_id: str = entry.data[CONF_WEBHOOK_ID]
    async_unregister_webhook(hass, webhook_id)
    hass.data.get(DOMAIN, {}).pop(webhook_id, None)
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Handle options updates by refreshing in-memory allowlist."""
    webhook_id: str = entry.data[CONF_WEBHOOK_ID]
    if webhook_id not in hass.data.get(DOMAIN, {}):
        return
    hass.data[DOMAIN][webhook_id][CONF_ALLOWED_ENTITY_IDS] = entry.options.get(
        CONF_ALLOWED_ENTITY_IDS,
        entry.data.get(CONF_ALLOWED_ENTITY_IDS, []),
    )
