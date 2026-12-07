"""MemberKey cloud API client for secure pairing and outbound bridge."""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urlparse

from aiohttp import ClientError, ClientSession, ClientTimeout

from .const import DEFAULT_MEMBERKEY_URL, TRANSPORT_OUTBOUND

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
    # Canonical production host is apex (www also serves the API).
    parsed = urlparse(value)
    host = (parsed.hostname or "").lower()
    if host == "www.memberkey.no":
        value = f"https://memberkey.no{(parsed.path or '').rstrip('/')}"
    return value.rstrip("/")


def pair_error_reason(err: MemberKeyApiError) -> str:
    """Map an API error to a config-flow abort/error key."""
    if err.status in {401, 403}:
        return "invalid_code"
    if err.status == 429:
        return "rate_limited"
    if err.status == 400:
        return "pairing_rejected"
    if err.status is None:
        return "cannot_connect"
    return "pairing_rejected"


async def pair_with_memberkey(
    session: ClientSession,
    *,
    memberkey_url: str,
    org_slug: str,
    code: str,
    locks: list[dict[str, str]],
    ha_instance_name: str | None = None,
    mode: str = TRANSPORT_OUTBOUND,
) -> dict[str, Any]:
    """Redeem a pairing code. Default mode is outbound (no public HA URL)."""
    base = normalize_memberkey_url(memberkey_url)
    url = f"{base}/api/ha/pair"
    payload = {
        "orgSlug": org_slug.strip().lower(),
        "code": code.strip(),
        "mode": mode,
        "locks": locks,
        "haInstanceName": ha_instance_name or "Home Assistant",
    }
    try:
        async with session.post(url, json=payload, timeout=_TIMEOUT) as response:
            try:
                data = await response.json(content_type=None)
            except (ClientError, ValueError, TypeError):
                data = None
            if response.status >= 400:
                message = "Pairing failed"
                if isinstance(data, dict) and isinstance(data.get("error"), str):
                    message = data["error"]
                elif response.status == 404:
                    message = (
                        "MemberKey pairing API not found. Check the MemberKey URL "
                        "(https://memberkey.no) and that the venue is on a "
                        "deployed version with /api/ha/pair."
                    )
                # Never log secrets or the pairing code.
                _LOGGER.warning(
                    "MemberKey pairing failed for org=%s status=%s",
                    org_slug,
                    response.status,
                )
                raise MemberKeyApiError(message, status=response.status)
            if not isinstance(data, dict) or not data.get("ok"):
                raise MemberKeyApiError("Unexpected pairing response", status=response.status)
            return data
    except MemberKeyApiError:
        raise
    except (ClientError, TimeoutError) as err:
        _LOGGER.warning("Could not reach MemberKey at %s (%s)", base, type(err).__name__)
        raise MemberKeyApiError(
            "Could not reach MemberKey cloud. Check the URL "
            "(https://memberkey.no) and that Home Assistant can access the internet.",
            status=None,
        ) from err
