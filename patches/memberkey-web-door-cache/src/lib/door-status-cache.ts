/*
 * Short in-process cache for door GET status.
 * Collapses rapid app/web polls so Neon can sleep; unlock still re-checks
 * membership on POST and is never served from this cache.
 */
export const DOOR_STATUS_CACHE_TTL_MS = 20_000;

export type DoorStatusCacheEntry = {
  expiresAt: number;
  status: number;
  body: Record<string, unknown>;
};

export type DoorStatusCache = Map<string, DoorStatusCacheEntry>;

export function doorStatusCacheKey(token: string, slug: string) {
  return `${token}:${slug}`;
}

/** Keys use `${token}:${slug}`. */
export function doorStatusCacheSlugSuffix(slug: string) {
  return `:${slug}`;
}

export function peekDoorStatusCache(
  cache: DoorStatusCache,
  token: string,
  slug: string,
  now = Date.now(),
): DoorStatusCacheEntry | null {
  const key = doorStatusCacheKey(token, slug);
  const entry = cache.get(key);
  if (!entry) return null;
  if (entry.expiresAt <= now) {
    cache.delete(key);
    return null;
  }
  return entry;
}

export function putDoorStatusCache(
  cache: DoorStatusCache,
  token: string,
  slug: string,
  result: { status: number; body: Record<string, unknown> },
  now = Date.now(),
  ttlMs = DOOR_STATUS_CACHE_TTL_MS,
) {
  // Only cache successful access payloads — errors/membership gaps must re-check.
  if (result.status !== 200) return;
  cache.set(doorStatusCacheKey(token, slug), {
    expiresAt: now + ttlMs,
    status: result.status,
    body: result.body,
  });
}

export function invalidateDoorStatusCache(cache: DoorStatusCache, token: string, slug: string) {
  cache.delete(doorStatusCacheKey(token, slug));
}

/** Drop cached GET /door status for every session at this venue (e.g. bridge/ESP sync). */
export function invalidateDoorStatusCacheForSlug(cache: DoorStatusCache, slug: string) {
  const suffix = doorStatusCacheSlugSuffix(slug);
  for (const key of cache.keys()) {
    if (key.endsWith(suffix)) cache.delete(key);
  }
}