"""MemberKey cloud API client for secure pairing."""

from __future__ import annotations

import logging
from typing import Any

from aiohttp import ClientError, ClientSession, ClientTimeout

from .const import DEFAULT_MEMBERKEY_URL

_LOGGER = logging.getLogger(__name__)
_TIMEOUT = ClientTimeout(total=20)


class MemberKeyApiError(Exception):
    """Raised when MemberKey cloud pairing fails."""

    def __init__(self, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


def normalize_memberkey_url(raw: str) -> str:
    """Normalize and validate the MemberKey cloud base URL."""
    value = raw.strip().rstrip("/")
    if not value:
        return DEFAULT_MEMBERKEY_URL
    if "://" not in value:
        value = f"https://{value}"
    if value.startswith("http://") and "localhost" not in value and "127.0.0.1" not in value:
        raise MemberKeyApiError("MemberKey URL must use https://")
    return value.rstrip("/")


async def pair_with_memberkey(
    session: ClientSession,
    *,
    memberkey_url: str,
    org_slug: str,
    code: str,
    webhook_url: str,
    webhook_secret: str,
    locks: list[dict[str, str]],
    ha_instance_name: str | None = None,
) -> dict[str, Any]:
    """Redeem a short-lived pairing code and register this HA webhook."""
    base = normalize_memberkey_url(memberkey_url)
    url = f"{base}/api/ha/pair"
    payload = {
        "orgSlug": org_slug.strip().lower(),
        "code": code.strip(),
        "webhookUrl": webhook_url,
        "webhookSecret": webhook_secret,
        "locks": locks,
        "haInstanceName": ha_instance_name or "Home Assistant",
    }
    try:
        async with session.post(url, json=payload, timeout=_TIMEOUT) as response:
            data = await response.json(content_type=None)
            if response.status >= 400:
                message = "Pairing failed"
                if isinstance(data, dict) and isinstance(data.get("error"), str):
                    message = data["error"]
                # Never log secrets or the pairing code.
                _LOGGER.warning(
                    "MemberKey pairing failed for org=%s status=%s",
                    org_slug,
                    response.status,
                )
                raise MemberKeyApiError(message, status=response.status)
            if not isinstance(data, dict) or not data.get("ok"):
                raise MemberKeyApiError("Unexpected pairing response")
            return data
    except (ClientError, TimeoutError) as err:
        _LOGGER.warning("Could not reach MemberKey at %s", base)
        raise MemberKeyApiError("Could not reach MemberKey cloud") from err
