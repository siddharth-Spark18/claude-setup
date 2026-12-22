---
name: appsec-core
description: Production app-security checklist (the 15 issues that actually reach production in AI-built apps). Use when building or reviewing code that touches auth, user data, endpoints, uploads, payments, webhooks, secrets or LLM calls. Preloaded into feature-builder and security-reviewer.
---

# App security must-check list

Weighted toward what ships broken: missing access control, exposed secrets, open data layers, controls defined but not wired in (report 04 of the security research, section 1). Each item: confirm it in code, with file:line, before calling work done.

1. **Entry-point inventory.** List every route, Server Action, RPC, resolver, WebSocket handler, edge/cloud function, queue consumer, cron job and BaaS table/rule/bucket. State who may call each (public / user / role / service). Deny by default.
2. **Object ownership (IDOR/BOLA).** Every read, update and delete by ID also constrains by owner or tenant in the query itself. Tenant and user IDs come from the session, never the request.
3. **Auth in every layer.** A middleware/proxy is never the only check. Each handler, Server Action and data function re-checks authn and authz. WebSockets too.
4. **Role checks on the server.** Admin or role-gated functions check the role server-side per function, not by hiding UI or trusting a client flag.
5. **Open data layers.** Supabase: RLS on for every exposed table, policies scoped to `auth.uid()`, no `user_metadata` in authz. Firebase: no `if true`, no `auth != null`-only rules for user data.
6. **Secrets placement.** Nothing secret in `NEXT_PUBLIC_`/`VITE_` vars, bundles or `service_role`/admin SDK in client code. No fallback literals (`|| 'secret'`); fail startup if a secret is missing.
7. **Sessions and tokens.** JWT verified with an explicit algorithm list plus `exp`/`aud`/`iss`; httpOnly+Secure+SameSite cookies over `localStorage`; OAuth state/PKCE on; no auto-linking of unverified accounts.
8. **Mass assignment and over-exposure.** Writes take an explicit field allowlist (never `req.body` into an ORM call); responses return DTOs or selected columns, not whole rows.
9. **Injection.** Parameterized queries only: no `$queryRawUnsafe`, f-strings in `text()`, templated Sequelize `query`; dynamic identifiers from an allowlist; no `eval` or shell with user input.
10. **XSS and untrusted output.** No `dangerouslySetInnerHTML`/`v-html`/`innerHTML` with untrusted data, including model output; validate URL schemes in `href`/`src`.
11. **Abuse controls wired in.** Rate limits on login, signup, reset, OTP, uploads, email/SMS and LLM routes, and the limiter is actually mounted on those routes.
12. **Webhooks.** Verify the provider signature on the raw body before processing; dedupe by event ID.
13. **Uploads and storage.** Private buckets by default; server-generated object keys; authorize before issuing a presigned URL; short expiry; size and type limits; authz on download.
14. **Business logic server-side.** Enforce bounds and state transitions (no negative quantities, client-sent prices, scores or balances ignored).
15. **LLM features.** Provider keys server-side only; per-user cost and rate limits; tool calls re-check the end user's authorization in code; treat model output and retrieved content as untrusted.

## Then

- Apply the matching `~/.claude/rules/stack-*.md` for each stack in the repo (nextjs, express, fastapi, supabase, firebase, spa, aws-s3, llm). The always-on `security-core.md` covers the stack-neutral basics.
- A control that is defined but not attached counts as missing: trace it from definition to the route that should use it.
- If the plan has a **Security** section, implement every item in it.
- Note anything you could not confirm from code (deployed config, running-app behavior) as a residual risk in your summary.
