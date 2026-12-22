---
paths:
  - "**/routes/**/*.{js,ts}"
  - "**/middleware/**/*.{js,ts}"
  - "**/server.{js,ts}"
  - "**/app.{js,ts}"
  - "**/models/**/*.{js,ts}"
---
# Express, jsonwebtoken, Sequelize

Format `[severity][verify] check -- source`. R04 = `~/research/claude-security-setup/04-app-security-checklist-by-stack.md` section 3.5 unless noted. "inference" = labeled as such in the report.

- [C][A/B] `jwt.verify(token, key, { algorithms: ['HS256'] })` with an explicit allowlist plus `audience`/`issuer`; never `jwt.decode` for auth. jsonwebtoken <9.0.0 accepted `none` when `algorithms` was omitted. Tool: Semgrep `p/jwt`, `p/expressjs`. -- R04 3.5
- [C][A/B] JWT secret is random, from env, >= 256 bits for HS256; no fallback literal like `process.env.JWT_SECRET || 'secret'`; app fails to start without it. A `||` fallback may need a custom Semgrep rule (unverified). -- R04 3.5, 1 #3
- [H][A] Short access-token `exp`; refresh rotation and a revocation path; logout and password change invalidate. -- R04 3.5
- [H][A] Prefer httpOnly+Secure+SameSite cookies over `localStorage`; non-default cookie name, correct `trust proxy`, a real session store (not MemoryStore) in production. -- R04 3.5
- [H][A] `helmet()` on, `x-powered-by` off; error handler registered last returning generic messages. -- R04 3.5
- [H][A] CORS: explicit origin allowlist; never `*` with credentials; never reflect `Origin`. (inference) -- R04 3.5
- [H][A] Auth middleware is applied at router level to every router, including WebSocket upgrade and Socket.IO handshake, with a deny-by-default catch; each handler checks ownership by `req.user.id`. -- R04 3.5
- [H][A/B] Login/signup/reset/OTP are rate limited per IP and per username, and the limiter is mounted (defined-but-never-attached was found in every DryRun codebase). -- R04 3.5
- [H][A] Set body size limits on `express.json()`/`urlencoded`/multer; validate redirect targets against an allowlist. (body limits: inference) -- R04 3.5
- [C][A/B] Sequelize raw queries use `replacements` or `bind`; never template user input into `sequelize.query`, `Op` or `literal`; identifiers from an allowlist. -- R04 3.5
- [H][A] No `req.body` straight into `Model.create/update`; use an explicit field allowlist. -- R04 3.5 (OWASP Mass Assignment CS, generic)
- [H][A] Keep Express on a maintained major; `npm audit` in CI. -- R04 3.5
- [M][C] TLS at the edge, HSTS. -- R04 3.5
