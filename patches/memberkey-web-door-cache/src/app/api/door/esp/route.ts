import { eq } from "drizzle-orm";
import { getDb, schema } from "@/lib/db";
import { matchEspOrg, readBearerToken, resolveEspOrg } from "@/lib/gateway/yale-esp-auth";
import { getSharedEspMailbox } from "@/lib/gateway/yale-esp-mailbox";
import {
  claimEspCommand,
  createSeenThrottle,
  espPollIntervalMs,
  isEspCommandId,
  recordEspResult,
} from "@/lib/gateway/yale-esp-queue";
import { invalidateDoorStatusForSlug } from "@/lib/door-status-cache-store";

export const preferredRegion = ["arn1"];
export const maxDuration = 10;
export const dynamic = "force-dynamic";

/**
 * Flashed firmware polls again at once after a 200 and waits `pollMs` after 202.
 * An empty mailbox therefore answers 202 straight away, so the ESP never holds
 * a function open with long polling. `pollMs` is shorter while a command waits.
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
    .where(eq(schema.organizations.lockProvider, "yaleesp"));
  return matchEspOrg(rows, tokenHash);
}

async function authorizedOrg(request: Request) {
  const token = readBearerToken(request.headers.get("authorization"));
  if (!token) return null;
  return resolveEspOrg(getSharedEspMailbox(), token, findOrgId);
}

export async function GET(request: Request) {
  const orgId = await authorizedOrg(request);
  if (!orgId) return json({ error: "Ugyldig nøkkel." }, 401);
  const box = getSharedEspMailbox();
  const [, command] = await Promise.all([markSeen(box, orgId), claimEspCommand(box, orgId)]);
  if (!command) {
    const pollMs = await espPollIntervalMs(box, orgId);
    return json({ command: null, pollMs }, NO_COMMAND_STATUS);
  }
  return json({ command: command.action, id: command.id });
}

export async function POST(request: Request) {
  const orgId = await authorizedOrg(request);
  if (!orgId) return json({ error: "Ugyldig nøkkel." }, 401);
  const body = (await request.json().catch(() => null)) as
    | { id?: unknown; ok?: unknown; locked?: unknown }
    | null;
  if (typeof body?.locked !== "boolean" || typeof body.ok !== "boolean") {
    return json({ error: "Mangler status fra kontrolleren." }, 400);
  }
  const db = await getDb();
  const [org] = await db
    .select({ slug: schema.organizations.slug })
    .from(schema.organizations)
    .where(eq(schema.organizations.id, orgId))
    .limit(1);
  // Without an id this is a plain status report, e.g. after auto-lock or a local unlock.
  await Promise.all([
    isEspCommandId(body.id)
      ? recordEspResult(getSharedEspMailbox(), orgId, body.id, { ok: body.ok, locked: body.locked })
      : null,
    db.update(schema.organizations).set({ doorLocked: body.locked }).where(eq(schema.organizations.id, orgId)),
  ]);
  if (org?.slug) invalidateDoorStatusForSlug(org.slug);
  return json({ ok: true });
}