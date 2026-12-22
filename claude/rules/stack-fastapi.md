---
paths:
  - "**/routers/**/*.py"
  - "**/api/**/*.py"
  - "**/main.py"
  - "**/models/**/*.py"
  - "**/schemas/**/*.py"
  - "**/celery*.py"
  - "**/tasks/**/*.py"
---
# FastAPI, SQLAlchemy, Pydantic, Celery

Format `[severity][verify] check -- source`. R04 = `~/research/claude-security-setup/04-app-security-checklist-by-stack.md` section 3.6 unless noted. "inference" = labeled as such in the report.

- [C][A] Authentication is a dependency at router or app level (`APIRouter(dependencies=[Depends(get_current_user)])`), not per-route opt-in; every route has it or is on an explicit public allowlist. Deny-by-default is the report's inference. -- R04 3.6
- [C][A] Per-object authorization in the handler or dependency: filter by `current_user.id`/tenant (`.where(Model.owner_id == user.id)`); return 404, not 403, for others' IDs. (inference) -- R04 3.6
- [H][A] Set `response_model=` (or a return type) on every route returning user data, with an output model that omits hashes and internal fields; never return ORM objects directly. -- R04 3.6
- [H][A] Input models list only writable fields (`extra='forbid'` is the report's own addition); no `Model(**request.dict())` onto ORM objects with privileged columns such as `is_admin`. -- R04 3.6
- [H][A/B] Disable `/docs`, `/redoc`, `/openapi.json` in production (`docs_url=None, redoc_url=None, openapi_url=None`) or put them behind auth; hiding is not a security measure. -- R04 3.6
- [H][A/B] CORS: explicit `allow_origins`; no wildcards with `allow_credentials=True`; no permissive `allow_origin_regex`. Semgrep `p/fastapi` is one rule (wildcard CORS). -- R04 3.6
- [C][A/B] SQLAlchemy: bound parameters (`text(...).bindparams`, ORM expressions); no f-strings in `text()`/`execute()`; dynamic order/column from an allowlist. -- R04 3.6
- [H][A/B] JWT (python-jose/PyJWT): explicit `algorithms=[...]`, verify `exp`, `aud`, `iss`; secret from env, long and random; no unverified decode. Semgrep `p/jwt`. -- R04 3.6
- [H][A] Passwords: argon2id or bcrypt via a maintained library. -- R04 3.6
- [H][A] Rate limit auth, reset, OTP and LLM-backed routes (slowapi or a gateway); enforce upload size limits at the proxy/ASGI level (inference). -- R04 3.6
- [C][A/B] Celery: `accept_content=['json']`, JSON serializer, never pickle with untrusted clients; broker not internet-exposed, with auth and TLS (`broker_use_ssl`); minimal worker privileges. -- R04 3.6
- [H][A] Celery tasks taking object IDs re-check authorization (or are enqueued only after it); do not trust user-supplied task names or arguments. (inference) -- R04 3.6
- [M][A] Pydantic bounds (max length, `ge`/`le`, regex) to block negative quantities and oversized payloads. -- R04 3.6
