# MemberKey for Home Assistant

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg?style=for-the-badge)](https://github.com/hacs/integration)
[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=jorgenlinkas&repository=memberkey&category=integration)

Custom integration that securely exposes selected Home Assistant `lock.*` entities to [MemberKey](https://memberkey.no) membership unlocks.

Members unlock in the MemberKey app → MemberKey queues a command → **this integration long-polls outbound** (`GET /api/ha/bridge?waitMs=25000`) and calls `lock.unlock` / `lock.lock` for allowlisted entities only. Typical unlock latency is well under a second once the cloud is deployed with long-poll support.

**No Nabu Casa, tunnel, or public Home Assistant URL is required.** HA only needs outbound internet to `memberkey.no`.

Marketplace / HACS blurb: see [HACS_MARKETPLACE.md](./HACS_MARKETPLACE.md).

## Auth model (v1.1+)

1. In **MemberKey Admin → Dørlås**, choose Home Assistant and create a **short-lived pairing code** (128-bit, 10 minutes, shown once).
2. In Home Assistant, add the **MemberKey** integration and enter:
   - MemberKey URL (`https://memberkey.no`)
   - Organization slug
   - Pairing code
3. Select which `lock.*` entities MemberKey may control.
4. The integration calls `POST /api/ha/pair` with `mode: "outbound"` and stores a **bridge token** (shown once from the cloud).
5. A background task **long-polls** `GET /api/ha/bridge?waitMs=25000` with `Authorization: Bearer <token>` and reports results via `POST` (v1.2+). Older short-poll plugins still work against the same API.

**Secrets are never written to logs.** Long-lived Home Assistant tokens are **not** required.

Legacy installs that paired with a public webhook (≤1.0.x) keep working until you re-pair.

## Requirements

- Home Assistant 2024.8+
- Outbound internet from Home Assistant to MemberKey (no inbound ports)
- At least one `lock.*` entity
- MemberKey cloud with outbound pairing (`POST /api/ha/pair` + `GET/POST /api/ha/bridge`)

## Install with HACS

1. HACS → Integrations → ⋮ → **Custom repositories**
2. Repository URL: `https://github.com/jorgenlinkas/memberkey`
3. Category: **Integration**
4. Download **MemberKey** (≥1.2.1), then restart Home Assistant
5. Settings → Devices & services → Add integration → **MemberKey**

## Pairing

1. MemberKey Admin → **Dørlås** → provider **Home Assistant** → **Lag paringskode**
2. Complete the Home Assistant config flow
3. In MemberKey, confirm the door entity and run **Test åpning** / **Test låsing**
4. Admin shows whether the plugin is online (last poll)

## Permissions / scope

- Only selected `lock.*` entities can be controlled
- Bridge bearer token is hashed at rest in MemberKey
- Pairing endpoint is rate-limited; codes are high-entropy and hashed at rest

## Troubleshooting

### Could not reach MemberKey cloud

Home Assistant could not complete the HTTP call to MemberKey (DNS/TLS/timeout/egress). Check that HA has internet and that the MemberKey URL is `https://memberkey.no`.

### Plugin not online / unlock says plugin is offline

The integration must be loaded and polling. Re-pair if the bridge token was rotated. Check HA logs for `MemberKey outbound poll`.

## License

MIT — see [LICENSE](./LICENSE).
