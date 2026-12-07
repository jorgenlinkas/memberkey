"""Constants for the MemberKey integration."""

from __future__ import annotations

DOMAIN = "memberkey"

CONF_MEMBERKEY_URL = "memberkey_url"
CONF_ORG_SLUG = "org_slug"
CONF_PAIRING_CODE = "pairing_code"
CONF_WEBHOOK_ID = "webhook_id"
CONF_WEBHOOK_SECRET = "webhook_secret"
CONF_BRIDGE_ID = "bridge_id"
CONF_BRIDGE_TOKEN = "bridge_token"
CONF_TRANSPORT = "transport"
CONF_ALLOWED_ENTITY_IDS = "allowed_entity_ids"
CONF_DEFAULT_ENTITY_ID = "default_entity_id"

TRANSPORT_OUTBOUND = "outbound"
TRANSPORT_WEBHOOK = "webhook"

DEFAULT_MEMBERKEY_URL = "https://memberkey.no"

ATTR_ENTITY_ID = "entity_id"
ATTR_EVENT = "event"

HEADER_SIGNATURE = "X-MemberKey-Signature"
HEADER_TIMESTAMP = "X-MemberKey-Timestamp"
HEADER_NONCE = "X-MemberKey-Nonce"
HEADER_EVENT = "X-MemberKey-Event"

EVENT_UNLOCK = "memberkey.unlock"
EVENT_LOCK = "memberkey.lock"

MAX_SKEW_SECONDS = 120
