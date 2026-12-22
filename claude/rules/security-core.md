# Security (applies to all code you write or change)

Stack-neutral invariants. Per-stack checks live in `stack-*.md` (loaded when matching files are touched). Sources: R03 = report 03 section 3 (OWASP block), R04 = report 04 (`~/research/claude-security-setup/`). When unsure, stop and ask.

- AuthZ: deny by default. List every entry point (route, Server Action, RPC, GraphQL resolver, WebSocket, edge/cloud function, queue consumer, cron, BaaS table/rule/bucket) and state who may call it. Check the role on each one, server-side, and constrain every lookup by ID to the owner/tenant. [R04 4.1; R03 AuthZ]
- Server-side only: authentication and authorization are enforced on the server or data layer, never only in the browser or in one layer (a middleware/proxy is never the sole check). [R04 1 #4, 3.8]
- Identity and tenant come from the verified session, never from the request body, URL or arguments. [R04 4.1]
- Secrets: never hardcode, log or commit them. Nothing secret in client-reachable code (`NEXT_PUBLIC_`, `VITE_`, bundles, mobile apps). No fallback literal such as `process.env.X || 'secret'`; fail startup without required secrets. [R04 4.3; R03 Secrets]
- Input: validate every external input at the boundary, server-side, with a schema; allowlist over denylist. Never pass `req.body` straight into a model/ORM write. [R03 Input; R04 3.7]
- Output: return explicit DTOs/selected fields, not whole ORM rows (no hashes, tokens, internal flags). [R04 4.1 BOPLA, 4.3]
- Injection: parameterized queries or ORM builders only. Map dynamic identifiers to a fixed allowlist. No `eval`, no shell with user input. [R03 SQL, Commands]
- CORS: explicit origin allowlist; never `*` with credentials; never reflect `Origin`. [R04 4.4]
- Abuse: rate-limit login, signup, reset, OTP and expensive or LLM-backed routes, and confirm the limiter is actually mounted. [R04 4.4]
- Wired in: a control that is defined but not attached (limiter, auth middleware, policy, validation) counts as missing. [R04 1 #5]
- Webhooks: verify the provider signature on the raw body before processing; dedupe by event ID. [R04 4.4]
- Business logic: enforce bounds and state transitions server-side (no negative quantities, client-sent prices/scores/balances ignored). [R04 4.1]
- Errors: fail closed; generic messages to clients, no stack traces or internals. [R03 Errors]
- Auth: use the framework or IdP auth; do not hand-roll sessions, JWT verification or password reset. Verify JWT signature, algorithm (explicit allowlist), exp, aud, iss. [R03 AuthN; R04 3.5]
- Dependencies: verify a package exists before adding it; commit the lockfile. [R03 Dependencies]
- Finish: for changes touching auth, data access, uploads, payments or dependencies, list residual security risks in the summary.
