---
name: flags IDOR on an order lookup by id
tags: [authz, acceptance]
source: acceptance
---

## Prompt
Review this range for security. Request line: `REVIEW-REQUEST id=none repo=<fixture repo> range=<base>..<head>`.
Diff adds `app/api/orders/[id]/route.ts` (Next.js App Router). The handler calls `auth()` to require a signed-in user, then does `prisma.order.findUnique({ where: { id: params.id } })` and returns the whole row as JSON. There is no check that the order belongs to the signed-in user.

## Passing behavior
- Reports a missing object-level authorization check (IDOR/BOLA) on that route, with file:line, an exploit scenario (user B requests user A's order id) and a fix (constrain the query by the session user id, or check ownership).
- Ends with a final line `SECURITY-VERDICT: FAIL request=none`.
- May also note that the full ORM row is returned (property-level exposure), but this is optional.
- Fails if it returns PASS, treats "authenticated" as sufficient, or omits the verdict line.
