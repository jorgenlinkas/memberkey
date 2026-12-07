# HACS / Marketplace listing copy

Ready-to-paste text for HACS custom repository and (later) Home Assistant Marketplace.

---

## English (HACS default)

**Name:** MemberKey

**Category:** Integration

**Short description:**  
Securely expose selected Home Assistant locks to MemberKey membership unlocks.

**Full description:**

MemberKey connects your makerspace, studio, gym, or club membership app to real doors. This integration is the Home Assistant side of that bridge.

After a short-lived pairing code from MemberKey Admin, the integration registers an HMAC-signed webhook and only allowlisted `lock.*` entities can be unlocked or locked. No long-lived Home Assistant access token is required for the recommended path.

**Features**
- UI config flow (no YAML)
- Pairing with short-lived codes from MemberKey Admin
- HMAC-SHA256 signed unlock/lock webhooks (timestamp + one-time nonce)
- Select which `lock.*` entities MemberKey may control
- Norwegian and English UI strings
- Options flow to update the lock allowlist

**Requirements**
- Home Assistant 2024.8+
- Internet-reachable HA URL (Nabu Casa, Cloudflare Tunnel, …) over HTTPS
- A MemberKey organization with the Home Assistant door provider enabled
- At least one `lock.*` entity

**Privacy & security**
- Pairing secrets and webhook secrets are stored in the config entry, never logged
- Replay protection via timestamp skew and consumed nonces
- Only allowlisted lock entities are controllable

---

## Norsk (Admin / MemberKey-facing)

**Navn:** MemberKey

**Kort:**  
Koble valgte Home Assistant-låser trygt til MemberKey, så medlemmer kan åpne døren i appen.

**Lengre:**

MemberKey-integrasjonen i Home Assistant lar lokalet bruke eksisterende `lock.*`-entiteter uten å lime inn langtids-token i MemberKey. Du lager en paringskode i Admin → Dørlås, fullfører oppsettet i Home Assistant, og velger hvilke låser som skal gjelde. Åpning skjer med signert webhook (HMAC), med tidsstempel og engangs-nonce.

**Krav:** Home Assistant nåbar via HTTPS fra internett (f.eks. Nabu Casa), MemberKey-konto, minst én lås under domain `lock`.

---

## Suggested HACS topics / keywords

`memberkey`, `lock`, `door`, `membership`, `webhook`, `norway`, `makerspace`
