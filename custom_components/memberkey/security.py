"""Pure security helpers for MemberKey webhook verification."""

from __future__ import annotations

import hashlib
import hmac
import re
import time
from typing import Any

from .const import (
    EVENT_LOCK,
    EVENT_UNLOCK,
    MAX_SKEW_SECONDS,
)

_NONCE_RE = re.compile(r"^[a-zA-Z0-9_-]{8,64}$")
_TS_RE = re.compile(r"^\d{10,13}$")


def sign_payload(secret: str, body: str, timestamp: str, nonce: str) -> str:
    """Create HMAC-SHA256 hex digest for a webhook body."""
    message = f"{timestamp}.{nonce}.{body}".encode()
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def verify_signature(
    *,
    secret: str,
    body: str,
    signature: str | None,
    timestamp: str | None,
    nonce: str | None,
    now: float | None = None,
    max_skew_seconds: int = MAX_SKEW_SECONDS,
) -> bool:
    """Verify HMAC signature, timestamp skew and nonce format without logging secrets."""
    if not secret or not signature or not timestamp or not nonce:
        return False
    if not _TS_RE.match(timestamp) or not _NONCE_RE.match(nonce):
        return False
    epoch_ms = int(timestamp) * 1000 if len(timestamp) <= 11 else int(timestamp)
    current_ms = int((now if now is not None else time.time()) * 1000)
    if abs(current_ms - epoch_ms) > max_skew_seconds * 1000:
        return False
    expected = sign_payload(secret, body, timestamp, nonce)
    try:
        return hmac.compare_digest(expected, signature.strip().lower())
    except ValueError:
        return False


def consume_nonce(
    used: dict[str, float],
    *,
    timestamp: str,
    nonce: str,
    now: float | None = None,
    max_skew_seconds: int = MAX_SKEW_SECONDS,
) -> bool:
    """Record a nonce. Return False if it was already used within the retention window.

    Retention is 2× max skew so replays inside the acceptance window are rejected.
    """
    current = now if now is not None else time.time()
    retention = max_skew_seconds * 2
    stale = [key for key, seen_at in used.items() if current - seen_at > retention]
    for key in stale:
        del used[key]

    key = f"{timestamp}:{nonce}"
    if key in used:
        return False
    used[key] = current
    return True


def is_lock_entity(entity_id: str) -> bool:
    """Return True when entity_id belongs to the lock domain."""
    return entity_id.startswith("lock.")


def parse_lock_command(payload: dict[str, Any]) -> tuple[str, str] | None:
    """Extract (action, entity_id) from a MemberKey webhook payload."""
    event = payload.get("event")
    entity_id = payload.get("entity_id") or payload.get("entityId")
    if not isinstance(event, str) or not isinstance(entity_id, str):
        return None
    entity_id = entity_id.strip()
    if not is_lock_entity(entity_id):
        return None
    if event == EVENT_UNLOCK:
        return "unlock", entity_id
    if event == EVENT_LOCK:
        return "lock", entity_id
    return None
