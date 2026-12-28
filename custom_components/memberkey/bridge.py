"""Outbound long-poll loop — Home Assistant pulls unlock/lock commands from MemberKey."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from aiohttp import ClientError, ClientSession, ClientTimeout
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import normalize_memberkey_url
from .const import (
    CONF_ALLOWED_ENTITY_IDS,
    CONF_BRIDGE_TOKEN,
    CONF_DEFAULT_ENTITY_ID,
    CONF_MEMBERKEY_URL,
    CONF_ORG_SLUG,
    DOMAIN,
)
from .security import is_lock_entity

_LOGGER = logging.getLogger(__name__)
# Server long-poll holds up to ~25s; client must outlive that.
_TIMEOUT = ClientTimeout(total=35, sock_connect=10, sock_read=32)
_LONG_POLL_WAIT_MS = 25_000
_DEFAULT_POLL_MS = 0
_MIN_POLL_MS = 0
_MAX_POLL_MS = 30_000
_ERROR_BACKOFF_MS = 5_000
_SYNC_CACHE_KEY = "sync_cache"


def locked_bool_from_state(state: str | None) -> bool | None:
    """Map HA lock state to MemberKey door_locked (ignore transient states)."""
    if state == "locked":
        return True
    if state == "unlocked":
        return False
    return None


def _sync_cache(hass: HomeAssistant, entry_id: str) -> dict[str, bool]:
    domain = hass.data.setdefault(DOMAIN, {})
    stored = domain.setdefault(entry_id, {})
    cache = stored.get(_SYNC_CACHE_KEY)
    if not isinstance(cache, dict):
        cache = {}
        stored[_SYNC_CACHE_KEY] = cache
    return cache


def _remember_sync(hass: HomeAssistant, entry_id: str, entity_id: str, locked: bool) -> None:
    _sync_cache(hass, entry_id)[entity_id] = locked


def _locked_from_hass(hass: HomeAssistant, entity_id: str) -> bool | None:
    state = hass.states.get(entity_id)
    if state is None:
        return None
    return locked_bool_from_state(state.state)


async def _poll_once(
    session: ClientSession,
    *,
    base_url: str,
    token: str,
) -> dict[str, Any]:
    url = f"{base_url}/api/ha/bridge?waitMs={_LONG_POLL_WAIT_MS}"
    async with session.get(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Prefer": f"wait={_LONG_POLL_WAIT_MS // 1000}",
        },
        timeout=_TIMEOUT,
    ) as response:
        try:
            data = await response.json(content_type=None)
        except (ClientError, ValueError, TypeError):
            data = None
        if response.status == 401:
            raise RuntimeError("invalid_token")
        if response.status not in {200, 202}:
            raise RuntimeError(f"poll_status_{response.status}")
        if not isinstance(data, dict):
            return {"command": None, "pollMs": _DEFAULT_POLL_MS}
        return data


async def _report(
    session: ClientSession,
    *,
    base_url: str,
    token: str,
    command_id: str,
    ok: bool,
    locked: bool | None,
) -> None:
    url = f"{base_url}/api/ha/bridge"
    payload: dict[str, Any] = {"id": command_id, "ok": ok}
    if locked is not None:
        payload["locked"] = locked
    async with session.post(
        url,
        json=payload,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        timeout=_TIMEOUT,
    ) as response:
        if response.status >= 400:
            _LOGGER.warning("MemberKey bridge report failed status=%s", response.status)


async def _post_door_locked(
    session: ClientSession,
    *,
    base_url: str,
    token: str,
    locked: bool,
) -> None:
    """Push physical lock state to MemberKey (no command id — updates door_locked in cloud)."""
    url = f"{base_url}/api/ha/bridge"
    async with session.post(
        url,
        json={"ok": True, "locked": locked},
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        timeout=_TIMEOUT,
    ) as response:
        if response.status >= 400:
            _LOGGER.warning("MemberKey door state sync failed status=%s", response.status)


async def _maybe_sync_lock_state(
    hass: HomeAssistant,
    session: ClientSession,
    *,
    entry_id: str,
    base_url: str,
    token: str,
    entity_id: str,
) -> None:
    locked = _locked_from_hass(hass, entity_id)
    if locked is None:
        return
    cache = _sync_cache(hass, entry_id)
    if cache.get(entity_id) == locked:
        return
    await _post_door_locked(session, base_url=base_url, token=token, locked=locked)
    cache[entity_id] = locked
    _LOGGER.debug("MemberKey synced door_locked=%s for %s", locked, entity_id)


async def async_on_lock_state_changed(
    hass: HomeAssistant,
    entry_id: str,
    entity_id: str | None,
) -> None:
    """Called when an allowlisted lock entity changes — keeps MemberKey app in sync."""
    if not entity_id or not is_lock_entity(entity_id):
        return
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None:
        return
    token = entry.data.get(CONF_BRIDGE_TOKEN)
    if not isinstance(token, str) or not token:
        return
    allowed = entry.options.get(
        CONF_ALLOWED_ENTITY_IDS,
        entry.data.get(CONF_ALLOWED_ENTITY_IDS, []),
    )
    if not isinstance(allowed, list) or entity_id not in allowed:
        return
    base = normalize_memberkey_url(str(entry.data.get(CONF_MEMBERKEY_URL) or ""))
    session = async_get_clientsession(hass)
    try:
        await _maybe_sync_lock_state(
            hass,
            session,
            entry_id=entry_id,
            base_url=base,
            token=token,
            entity_id=entity_id,
        )
    except (ClientError, TimeoutError, OSError) as err:
        _LOGGER.warning("MemberKey state sync error (%s)", type(err).__name__)


async def _run_command(hass: HomeAssistant, entity_id: str, action: str) -> tuple[bool, bool | None]:
    service = "lock" if action == "lock" else "unlock"
    try:
        await hass.services.async_call(
            "lock",
            service,
            {"entity_id": entity_id},
            blocking=True,
        )
    except Exception:  # noqa: BLE001 — report failure to MemberKey
        _LOGGER.exception("Failed to %s %s", service, entity_id)
        return False, None
    return True, _locked_from_hass(hass, entity_id)


async def async_poll_loop(hass: HomeAssistant, entry_id: str) -> None:
    """Background task: long-poll MemberKey and execute allowlisted lock commands."""
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None:
        return

    token = entry.data.get(CONF_BRIDGE_TOKEN)
    if not isinstance(token, str) or not token:
        _LOGGER.error("MemberKey outbound bridge missing token for entry %s", entry_id)
        return

    base = normalize_memberkey_url(str(entry.data.get(CONF_MEMBERKEY_URL) or ""))
    session = async_get_clientsession(hass)
    poll_ms = _DEFAULT_POLL_MS
    org = entry.data.get(CONF_ORG_SLUG)

    _LOGGER.info("MemberKey outbound long-poll started for org=%s", org)
    command_busy = False

    while True:
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is None:
            return
        token = entry.data.get(CONF_BRIDGE_TOKEN)
        if not isinstance(token, str) or not token:
            return
        base = normalize_memberkey_url(str(entry.data.get(CONF_MEMBERKEY_URL) or base))
        allowed = entry.options.get(
            CONF_ALLOWED_ENTITY_IDS,
            entry.data.get(CONF_ALLOWED_ENTITY_IDS, []),
        )
        if not isinstance(allowed, list):
            allowed = []
        default_entity = entry.data.get(CONF_DEFAULT_ENTITY_ID)

        try:
            data = await _poll_once(session, base_url=base, token=token)
            raw_poll = data.get("pollMs")
            if isinstance(raw_poll, (int, float)):
                poll_ms = max(_MIN_POLL_MS, min(_MAX_POLL_MS, int(raw_poll)))
            else:
                poll_ms = _DEFAULT_POLL_MS

            command = data.get("command")
            command_id = data.get("id")
            entity_id = data.get("entity_id") or default_entity
            if command in {"unlock", "lock"} and isinstance(command_id, str) and isinstance(entity_id, str):
                if command_busy:
                    _LOGGER.warning(
                        "Rejected overlapping MemberKey command org=%s id=%s",
                        org,
                        command_id,
                    )
                    await _report(
                        session,
                        base_url=base,
                        token=token,
                        command_id=command_id,
                        ok=False,
                        locked=None,
                    )
                    continue
                command_busy = True
                try:
                    if not is_lock_entity(entity_id) or entity_id not in allowed:
                        _LOGGER.warning(
                            "Rejected MemberKey command for non-allowlisted entity=%s org=%s",
                            entity_id,
                            org,
                        )
                        await _report(
                            session,
                            base_url=base,
                            token=token,
                            command_id=command_id,
                            ok=False,
                            locked=None,
                        )
                    else:
                        ok, locked = await _run_command(hass, entity_id, command)
                        await _report(
                            session,
                            base_url=base,
                            token=token,
                            command_id=command_id,
                            ok=ok,
                            locked=locked,
                        )
                        if ok and locked is not None:
                            _remember_sync(hass, entry_id, entity_id, locked)
                finally:
                    command_busy = False
                continue

            if isinstance(default_entity, str) and default_entity in allowed:
                await _maybe_sync_lock_state(
                    hass,
                    session,
                    entry_id=entry_id,
                    base_url=base,
                    token=token,
                    entity_id=default_entity,
                )
        except asyncio.CancelledError:
            raise
        except RuntimeError as err:
            if str(err) == "invalid_token":
                # Stop retrying a rejected token. Home Assistant shows Reconfigure
                # / Reauthenticate so the user can enter a new pairing code.
                _LOGGER.error(
                    "MemberKey bridge token rejected for org=%s — starting reauth",
                    org,
                )
                if entry is not None:
                    entry.async_start_reauth(hass)
                return
            else:
                _LOGGER.warning("MemberKey poll error org=%s: %s", org, err)
                poll_ms = _ERROR_BACKOFF_MS
        except (ClientError, TimeoutError, OSError) as err:
            _LOGGER.warning(
                "Could not reach MemberKey bridge org=%s (%s)",
                org,
                type(err).__name__,
            )
            poll_ms = _ERROR_BACKOFF_MS

        if poll_ms > 0:
            try:
                await asyncio.sleep(poll_ms / 1000)
            except asyncio.CancelledError:
                raise