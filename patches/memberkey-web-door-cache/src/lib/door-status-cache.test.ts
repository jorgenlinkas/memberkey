import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  DOOR_STATUS_CACHE_TTL_MS,
  invalidateDoorStatusCache,
  invalidateDoorStatusCacheForSlug,
  peekDoorStatusCache,
  putDoorStatusCache,
  type DoorStatusCache,
} from "./door-status-cache";

describe("door status cache", () => {
  it("serves a fresh 200 and expires after the TTL", () => {
    const cache: DoorStatusCache = new Map();
    const now = 1_000_000;
    putDoorStatusCache(
      cache,
      "tok",
      "venue",
      { status: 200, body: { locked: true, memberName: "Ada" } },
      now,
    );
    const hit = peekDoorStatusCache(cache, "tok", "venue", now + 1_000);
    assert.equal(hit?.status, 200);
    assert.equal(hit?.body.locked, true);
    assert.equal(peekDoorStatusCache(cache, "tok", "venue", now + DOOR_STATUS_CACHE_TTL_MS + 1), null);
  });

  it("never caches error responses and can be invalidated after unlock", () => {
    const cache: DoorStatusCache = new Map();
    const now = 2_000_000;
    putDoorStatusCache(cache, "tok", "venue", { status: 403, body: { error: "nei" } }, now);
    assert.equal(peekDoorStatusCache(cache, "tok", "venue", now + 1), null);

    putDoorStatusCache(cache, "tok", "venue", { status: 200, body: { locked: false } }, now);
    invalidateDoorStatusCache(cache, "tok", "venue");
    assert.equal(peekDoorStatusCache(cache, "tok", "venue", now + 1), null);
  });

  it("invalidates every session cache entry for a slug", () => {
    const cache: DoorStatusCache = new Map();
    const now = 3_000_000;
    putDoorStatusCache(cache, "tok-a", "venue", { status: 200, body: { locked: true } }, now);
    putDoorStatusCache(cache, "tok-b", "venue", { status: 200, body: { locked: true } }, now);
    putDoorStatusCache(cache, "tok-c", "other", { status: 200, body: { locked: false } }, now);

    invalidateDoorStatusCacheForSlug(cache, "venue");

    assert.equal(peekDoorStatusCache(cache, "tok-a", "venue", now + 1), null);
    assert.equal(peekDoorStatusCache(cache, "tok-b", "venue", now + 1), null);
    assert.equal(peekDoorStatusCache(cache, "tok-c", "other", now + 1)?.status, 200);
  });
});