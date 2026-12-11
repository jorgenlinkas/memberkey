import { eq } from "drizzle-orm";
import { getDb, schema } from "@/lib/db";
import { parseHaBridgeWaitMs } from "@/lib/gateway/ha-bridge-wait";
import { matchHaOrg, readBearerToken, resolveHaOrg } from "@/lib/gateway/ha-outbound-auth";
import { haMailboxOrgKey, isHaOutboundConfigured } from "@/lib/gateway/ha-pairing";
import { parseLockConfig } from "@/lib/gateway/config";
import type { HomeAssistantLockConfig } from "@/lib/gateway/types";
import { getSharedEspMailbox } from "@/lib/gateway/yale-esp-mailbox";
import {
  createSeenThrottle,
  espPollIntervalMs,
  isEspCommandId,
  recordEspResult,
  waitClaimEspCommand,
} from "@/lib/gateway/yale-esp-queue";
import { invalidateDoorStatusForSlug } from "@/lib/door-status-cache-store";

export const preferredRegion = ["arn1"];
/** Long enough for opt-in HA long-poll (~25s) plus claim overhead. */
export const maxDuration = 30;
export const dynamic = "force-dynamic";

/**
 * Home Assistant plugin polls outbound (same mailbox pattern as Yale ESP).
 * Optional long-poll: `?waitMs=25000` or `Prefer: wait=25` holds until a
 * command arrives (or timeout). Default remains immediate short-poll.
 */
const NO_COMMAND_STATUS = 202;

const markSeen = createSeenThrottle();

function json(body: unknown, status = 200) {
  return Response.json(body, {
    status,
    headers: { "Cache-Control": "no-store" },
  });
}

async function findOrgId(tokenHash: string) {
  const db = await getDb();
  const rows = await db
    .select({ id: schema.organizations.id, lockConfig: schema.organizations.lockConfig })
    .from(schema.organizations)
    .where(eq(schema.organizations.lockProvider, "homeassistant"));
  return matchHaOrg(rows, tokenHash);
}

async function authorizedOrg(request: Request) {
  const token = readBearerToken(request.headers.get("authorization"));
  if (!token) return null;
  return resolveHaOrg(getSharedEspMailbox(), token, findOrgId);
}

async function loadHaConfig(orgId: string): Promise<HomeAssistantLockConfig | null> {
  const db = await getDb();
  const [org] = await db
    .select({ lockProvider: schema.organizations.lockProvider, lockConfig: schema.organizations.lockConfig })
    .from(schema.organizations)
    .where(eq(schema.organizations.id, orgId))
    .limit(1);
  if (!org || org.lockProvider !== "homeassistant") return null;
  const parsed = parseLockConfig(org);
  const config = parsed.config as HomeAssistantLockConfig;
  if (!isHaOutboundConfigured(config)) return null;
  return config;
}

export async function GET(request: Request) {
  const orgId = await authorizedOrg(request);
  if (!orgId) return json({ error: "Ugyldig nøkkel." }, 401);
  const config = await loadHaConfig(orgId);
  if (!config?.entityId) return json({ error: "Ugyldig nøkkel." }, 401);

  const box = getSharedEspMailbox();
  const boxKey = haMailboxOrgKey(orgId);
  const waitMs = parseHaBridgeWaitMs(request);

  await markSeen(box, boxKey);
  const command = await waitClaimEspCommand(box, boxKey, {
    waitMs,
    onTick: async () => {
      await markSeen(box, boxKey);
    },
  });

  if (!command) {
    // After a long-poll timeout, ask the plugin to reconnect immediately.
    const pollMs = waitMs > 0 ? 0 : await espPollIntervalMs(box, boxKey);
    return json({ command: null, pollMs }, NO_COMMAND_STATUS);
  }
  return json({
    command: command.action,
    id: command.id,
    entity_id: config.entityId,
  });
}

export async function POST(request: Request) {
  const orgId = await authorizedOrg(request);
  if (!orgId) return json({ error: "Ugyldig nøkkel." }, 401);
  const body = (await request.json().catch(() => null)) as
    | { id?: unknown; ok?: unknown; locked?: unknown }
    | null;
  if (typeof body?.ok !== "boolean") {
    return json({ error: "Mangler status fra Home Assistant." }, 400);
  }
  const locked = typeof body.locked === "boolean" ? body.locked : body.ok === false;
  const db = await getDb();
  const [org] = await db
    .select({ slug: schema.organizations.slug })
    .from(schema.organizations)
    .where(eq(schema.organizations.id, orgId))
    .limit(1);
  await Promise.all([
    isEspCommandId(body.id)
      ? recordEspResult(getSharedEspMailbox(), haMailboxOrgKey(orgId), body.id, {
          ok: body.ok,
          locked,
        })
      : null,
    db.update(schema.organizations).set({ doorLocked: locked }).where(eq(schema.organizations.id, orgId)),
  ]);
  if (org?.slug) invalidateDoorStatusForSlug(org.slug);
  return json({ ok: true });
}