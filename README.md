# MemberKey for Home Assistant

Custom integration that securely exposes selected Home Assistant `lock.*` entities to [MemberKey](https://www.memberkey.no) unlock flows.

Members unlock in the MemberKey app → MemberKey cloud sends an **HMAC-signed** webhook → this integration calls `lock.unlock` / `lock.lock` for allowlisted entities only.

## Auth model

1. In **MemberKey Admin → Dørlås**, choose Home Assistant and create a **short-lived pairing code** (10 minutes, shown once).
2. In Home Assistant, add the **MemberKey** integration and enter:
   - MemberKey URL (`https://www.memberkey.no`)
   - Organization slug
   - Pairing code
3. Select which `lock.*` entities MemberKey may control.
4. The integration creates a local webhook + secret and calls `POST /api/ha/pair` on MemberKey.
5. Later unlocks use HMAC-SHA256 over `timestamp.nonce.body` (`X-MemberKey-Signature`, `X-MemberKey-Timestamp`, `X-MemberKey-Nonce`). Replays outside a 2-minute window are rejected.

**Secrets are never written to logs.** Long-lived Home Assistant tokens are **not** required for the recommended path (MemberKey still keeps a legacy REST/token reserved path for existing installs).

## Requirements

- Home Assistant 2024.8+
- Home Assistant reachable from the internet (Nabu Casa, Cloudflare Tunnel, …) so MemberKey can POST to `/api/webhook/…`
- At least one `lock.*` entity
- MemberKey cloud with the secure pairing API (`POST /api/ha/pair`) deployed

## Install with HACS

1. HACS → Integrations → ⋮ → **Custom repositories**
2. Repository URL: this GitHub/Origin repo URL (once published)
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
- Webhook requests without a valid signature are rejected (`401`)
- Non-allowlisted entities are rejected (`403`)
- No broad HA long-lived token is stored in MemberKey when using this plugin

## Development

Pure security helpers are tested without a full Home Assistant install:

```bash
python -m unittest discover -s tests -v
```

## License

MIT
