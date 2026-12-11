# MemberKey cloud — door GET cache invalidation

Apply these files to the **MemberKey web** app repo (`sletten3/Memberkey` on Origin), not this HACS integration.

After `POST /api/ha/bridge` or ESP status updates `door_locked`, invalidate in-memory door status cache per venue slug so apps see the new lock state on the next poll (~4s) instead of waiting for the 20s TTL.

Copy paths under `src/` to the matching paths in the Next.js project root.
