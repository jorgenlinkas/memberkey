"""MemberKey cloud API client for secure pairing."""

from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import urlparse

from aiohttp import ClientError, ClientSession, ClientTimeout

from .const import DEFAULT_MEMBERKEY_URL

_LOGGER = logging.getLogger(__name__)
_TIMEOUT = ClientTimeout(total=20)
_WEBHOOK_PATH_RE = re.compile(r"^/api/webhook/[A-Za-z0-9_-]+$")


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


def validate_public_webhook_url(webhook_url: str) -> None:
    """Ensure the HA webhook URL is something MemberKey cloud can call.

    Raises MemberKeyApiError with status=400 when the URL would be rejected
    by MemberKey (http, private host, wrong path).
    """
    try:
        url = urlparse(webhook_url.strip())
    except ValueError as err:
        raise MemberKeyApiError(
            "Home Assistant webhook URL is invalid. Set a public HTTPS address "
            "under Settings → System → Network.",
            status=400,
        ) from err

    if url.scheme != "https":
        raise MemberKeyApiError(
            "Home Assistant must have a public https:// URL "
            "(Nabu Casa or tunnel). Local http:// addresses cannot be reached "
            "by MemberKey cloud.",
            status=400,
        )

    path = (url.path or "").rstrip("/") or "/"
    if not _WEBHOOK_PATH_RE.match(path):
        raise MemberKeyApiError(
            "Home Assistant webhook path looks wrong. Expected /api/webhook/<id>.",
            status=400,
        )

    host = (url.hostname or "").lower()
    if not host or host in {"localhost", "127.0.0.1", "0.0.0.0"} or host.endswith(".local"):
        raise MemberKeyApiError(
            "Home Assistant external URL points at a local address. "
            "Set Settings → System → Network → Internet to your Nabu Casa "
            "or tunnel URL (https://…).",
            status=400,
        )
    if re.fullmatch(r"\d+\.\d+\.\d+\.\d+", host):
        # Same private ranges MemberKey rejects server-side.
        parts = [int(p) for p in host.split(".")]
        a, b = parts[0], parts[1]
        private = (
            a == 10
            or a == 127
            or (a == 192 and b == 168)
            or (a == 172 and 16 <= b <= 31)
            or (a == 169 and b == 254)
        )
        if private:
            raise MemberKeyApiError(
                "Home Assistant external URL is a private IP. MemberKey cannot "
                "reach it. Use Nabu Casa or a public HTTPS tunnel.",
                status=400,
            )


def pair_error_reason(err: MemberKeyApiError) -> str:
    """Map an API error to a config-flow abort/error key."""
    if err.status in {401, 403}:
        return "invalid_code"
    if err.status == 429:
        return "rate_limited"
    if err.status == 400:
        return "invalid_webhook_url"
    if err.status is None:
        return "cannot_connect"
    return "pairing_rejected"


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
    validate_public_webhook_url(webhook_url)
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
