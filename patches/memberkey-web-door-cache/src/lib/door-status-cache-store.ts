import "server-only";

import {
  invalidateDoorStatusCache as invalidateCached,
  invalidateDoorStatusCacheForSlug as invalidateSlugCached,
  peekDoorStatusCache as peekCached,
  putDoorStatusCache as putCached,
  type DoorStatusCache,
} from "@/lib/door-status-cache";

const globalForDoor = globalThis as typeof globalThis & {
  memberkeyDoorStatusCache?: DoorStatusCache;
};

function doorStatusCache() {
  return (globalForDoor.memberkeyDoorStatusCache ??= new Map());
}

export function resetDoorStatusCacheForTests() {
  doorStatusCache().clear();
}

export function peekDoorStatus(token: string, slug: string, now = Date.now()) {
  return peekCached(doorStatusCache(), token, slug, now);
}

export function putDoorStatus(
  token: string,
  slug: string,
  result: { status: number; body: Record<string, unknown> },
  now = Date.now(),
) {
  putCached(doorStatusCache(), token, slug, result, now);
}

export function invalidateDoorStatus(token: string, slug: string) {
  invalidateCached(doorStatusCache(), token, slug);
}

export function invalidateDoorStatusForSlug(slug: string) {
  invalidateSlugCached(doorStatusCache(), slug);
}