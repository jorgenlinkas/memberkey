# HACS / Marketplace listing copy

Ready-to-paste text for HACS custom repository and Home Assistant Marketplace.

---

## English (HACS default)

**Name:** MemberKey

**Category:** Integration

**Short description:**  
Securely expose selected Home Assistant locks to MemberKey membership unlocks — no Nabu Casa required.

**Full description:**

MemberKey connects your makerspace, studio, gym, or club membership app to real doors. This integration is the Home Assistant side of that bridge.

After a short-lived pairing code from MemberKey Admin, the integration polls MemberKey outbound and only allowlisted `lock.*` entities can be unlocked or locked. No public Home Assistant URL and no long-lived Home Assistant access token are required.

**Features**
- UI config flow (no YAML)
- Pairing with short-lived codes from MemberKey Admin
- Outbound poll bridge (`GET /api/ha/bridge`) — works on LAN-only HA
- Select which `lock.*` entities MemberKey may control
- Norwegian and English UI strings
- Options flow to update the lock allowlist

**Requirements**
- Home Assistant 2026.3.0+
- Outbound internet from Home Assistant to MemberKey
- A MemberKey organization with the Home Assistant door provider enabled
- At least one `lock.*` entity

**Privacy & security**
- Bridge tokens are stored in the config entry, never logged
- Only allowlisted lock entities are controllable

---

## Norsk (kort)

**Kort beskrivelse:**  
Koble MemberKey-medlemskap til Home Assistant-låser uten Nabu Casa.

**Krav:** Home Assistant 2026.3.0+, utgående internett fra HA, paringskode fra MemberKey Admin → Dørlås.
