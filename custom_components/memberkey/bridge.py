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
    state = hass.states.get(entity_id)
    locked = None
    if state is not None:
        if state.state == "locked":
            locked = True
        elif state.state == "unlocked":
            locked = False
    return True, locked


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
    # Serialize local execution; cloud also rejects overlapping enqueue.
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
                finally:
                    command_busy = False
                # Claimed a command — open the next long-poll immediately.
                continue
        except asyncio.CancelledError:
            raise
        except RuntimeError as err:
            if str(err) == "invalid_token":
                _LOGGER.error(
                    "MemberKey bridge token rejected for org=%s — re-pair in Admin",
                    org,
                )
                poll_ms = _MAX_POLL_MS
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
