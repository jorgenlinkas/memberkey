"""Webhook handler that accepts signed MemberKey lock commands."""

from __future__ import annotations

import json
import logging

from aiohttp.web import Request, Response
from homeassistant.components import webhook
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant

from .const import (
    CONF_ALLOWED_ENTITY_IDS,
    CONF_WEBHOOK_SECRET,
    DOMAIN,
    HEADER_NONCE,
    HEADER_SIGNATURE,
    HEADER_TIMESTAMP,
)
from .security import consume_nonce, parse_lock_command, verify_signature

_LOGGER = logging.getLogger(__name__)

USED_NONCES_KEY = "used_nonces"


def _header(request: Request, name: str) -> str | None:
    return request.headers.get(name) or request.headers.get(name.lower())


async def handle_webhook(
    hass: HomeAssistant,
    webhook_id: str,
    request: Request,
) -> Response:
    """Handle an incoming MemberKey unlock/lock webhook."""
    entry_data = hass.data.get(DOMAIN, {}).get(webhook_id)
    if not entry_data:
        _LOGGER.warning("MemberKey webhook called with unknown id")
        return Response(status=404, text="unknown webhook")

    secret: str = entry_data[CONF_WEBHOOK_SECRET]
    allowed: list[str] = list(entry_data.get(CONF_ALLOWED_ENTITY_IDS) or [])
    used_nonces: dict[str, float] = entry_data.setdefault(USED_NONCES_KEY, {})

    body_bytes = await request.read()
    body_text = body_bytes.decode("utf-8", errors="replace")
    signature = _header(request, HEADER_SIGNATURE)
    timestamp = _header(request, HEADER_TIMESTAMP)
    nonce = _header(request, HEADER_NONCE)

    if not verify_signature(
        secret=secret,
        body=body_text,
        signature=signature,
        timestamp=timestamp,
        nonce=nonce,
    ):
        _LOGGER.warning("Rejected MemberKey webhook: bad signature or timestamp")
        return Response(status=401, text="unauthorized")

    assert timestamp is not None and nonce is not None  # verified above
    if not consume_nonce(used_nonces, timestamp=timestamp, nonce=nonce):
        _LOGGER.warning("Rejected MemberKey webhook: replayed nonce")
        return Response(status=401, text="replay")

    try:
        payload = json.loads(body_text)
    except ValueError:
        return Response(status=400, text="invalid json")

    if not isinstance(payload, dict):
        return Response(status=400, text="invalid payload")

    parsed = parse_lock_command(payload)
    if parsed is None:
        return Response(status=400, text="unsupported event")

    action, entity_id = parsed
    if entity_id not in allowed:
        _LOGGER.warning("Rejected MemberKey command for non-allowlisted entity %s", entity_id)
        return Response(status=403, text="entity not allowed")

    service = "unlock" if action == "unlock" else "lock"
    try:
        await hass.services.async_call(
            "lock",
            service,
            {ATTR_ENTITY_ID: entity_id},
            blocking=True,
        )
    except Exception:  # noqa: BLE001 — surface as 500 without secret details
        _LOGGER.exception("Failed to %s %s for MemberKey", service, entity_id)
        return Response(status=500, text="lock service failed")

    _LOGGER.info("MemberKey %s accepted for %s", service, entity_id)
    return Response(status=200, text="ok")


def async_register_webhook(hass: HomeAssistant, webhook_id: str) -> None:
    """Register the MemberKey webhook handler."""
    webhook.async_register(
        hass,
        DOMAIN,
        "MemberKey",
        webhook_id,
        handle_webhook,
        local_only=False,
    )


def async_unregister_webhook(hass: HomeAssistant, webhook_id: str) -> None:
    """Unregister the MemberKey webhook handler."""
    webhook.async_unregister(hass, webhook_id)
