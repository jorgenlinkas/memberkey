# MemberKey for Home Assistant

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg?style=for-the-badge)](https://github.com/hacs/integration)
[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=jorgenlinkas&repository=memberkey&category=integration)

Custom integration that securely exposes selected Home Assistant `lock.*` entities to [MemberKey](https://www.memberkey.no) membership unlocks.

Members unlock in the MemberKey app → MemberKey cloud sends an **HMAC-signed** webhook → this integration calls `lock.unlock` / `lock.lock` for allowlisted entities only.

Marketplace / HACS blurb: see [HACS_MARKETPLACE.md](./HACS_MARKETPLACE.md).

## Auth model

1. In **MemberKey Admin → Dørlås**, choose Home Assistant and create a **short-lived pairing code** (128-bit, 10 minutes, shown once).
2. In Home Assistant, add the **MemberKey** integration and enter:
   - MemberKey URL (`https://www.memberkey.no`)
   - Organization slug
   - Pairing code
3. Select which `lock.*` entities MemberKey may control.
4. The integration creates a local webhook + secret and calls `POST /api/ha/pair` on MemberKey.
5. Later unlocks use HMAC-SHA256 over `timestamp.nonce.body` (`X-MemberKey-Signature`, `X-MemberKey-Timestamp`, `X-MemberKey-Nonce`).
6. Replays are rejected: timestamp must be within ±2 minutes **and** each nonce is consumed once.

Webhook URLs registered in MemberKey must be **`https://…/api/webhook/<id>`** on a public host (no localhost / private IPs).

**Secrets are never written to logs.** Long-lived Home Assistant tokens are **not** required for the recommended path.

## Requirements

- Home Assistant 2024.8+
- Home Assistant reachable from the internet over **HTTPS** (Nabu Casa, Cloudflare Tunnel, …)
- At least one `lock.*` entity
- MemberKey cloud with the secure pairing API (`POST /api/ha/pair`) deployed

## Install with HACS

**One click (opens your Home Assistant / HACS):**

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=jorgenlinkas&repository=memberkey&category=integration)

Or manually:

1. HACS → Integrations → ⋮ → **Custom repositories**
2. Repository URL: `https://github.com/jorgenlinkas/memberkey`
3. Category: **Integration**
4. Download **MemberKey**, then restart Home Assistant
5. Settings → Devices & services → Add integration → **MemberKey**

## Manual install

1. Copy `custom_components/memberkey` into your HA `config/custom_components/` folder
2. Restart Home Assistant
3. Add the **MemberKey** integration from the UI

## Pairing with MemberKey Admin

1. MemberKey Admin → **Dørlås** → provider **Home Assistant** → **Lag paringskode**
2. Copy the code (Norwegian Admin UI)
3. Complete the Home Assistant config flow (English core strings; Norwegian translations included)
4. In MemberKey, confirm the door entity and run **Test åpning** / **Test låsing**

## Permissions / scope

- Only selected `lock.*` entities can be controlled
- Invalid signatures and replayed nonces are rejected (`401`)
- Non-allowlisted entities are rejected (`403`)
- Pairing endpoint is rate-limited; codes are high-entropy and hashed at rest

## Troubleshooting

### «Kunne ikke nå MemberKey-skyen» / Could not reach MemberKey cloud

This abort means Home Assistant could not complete the HTTP call to MemberKey (DNS/TLS/timeout/egress), **or** older plugin versions (≤1.0.1) also showed it for any non-401/403 response — including when MemberKey rejected a non-public HA webhook URL with HTTP 400.

**What to enter in the config flow**

| Field | Value |
| --- | --- |
| MemberKey URL | `https://www.memberkey.no` (default) |
| Organization slug | Venue slug from the MemberKey URL path (e.g. `linkas-lab`) |
| Pairing code | Fresh code from Admin → Dørlås (10 min TTL) |

**Checklist**

1. Confirm pairing API is live: `POST https://www.memberkey.no/api/ha/pair` should not 404 (401/400 with JSON `error` is fine).
2. Home Assistant **Internet** URL must be public **HTTPS** (Nabu Casa / tunnel). Local `http://…`, `*.local`, and private IPs are rejected — MemberKey must call back into HA.
3. Create a **new** pairing code if the previous one expired or was used.
4. Upgrade this integration to **1.0.2+** so webhook/local-URL failures show as *invalid webhook URL* instead of “could not reach cloud”.

CORS does not apply: pairing is server-side from the HA host.

## Development

```bash
PYTHONPATH=. python3 -m unittest discover -s tests -v
```

## License

MIT
