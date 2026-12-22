---
paths:
  - "**/prompts/**"
  - "**/agents/**"
  - "**/*llm*.{py,ts,js}"
  - "**/*openai*.{py,ts,js}"
  - "**/*anthropic*.{py,ts,js}"
  - "**/*langchain*.py"
  - "**/chains/**"
---
# LLM features (LangChain, OpenAI, Anthropic SDKs)

Format `[severity][verify] check -- source`. All items from R04 section 3.10 (`~/research/claude-security-setup/04-app-security-checklist-by-stack.md`). "inference" = labeled as such in the report.

- [C][A] Provider API keys only on the server (never `NEXT_PUBLIC_`/`VITE_`/mobile bundles); proxy calls through authenticated backend routes. -- R04 3.10
- [C][A] Cost and abuse controls: per-user and per-IP rate limits, daily token/spend quotas, max input length, `max_tokens`, timeouts, concurrency caps, provider-side spend limits, auth on the route (unbounded consumption / denial of wallet). -- R04 3.10
- [H][A] Treat model output as untrusted: encode when rendering (no `dangerouslySetInnerHTML`; watch markdown-image exfiltration), parameterize SQL, never `eval`/exec model-generated code or shell. -- R04 3.10
- [C][A] Each tool gets least privilege (read-only DB role, narrow scopes); the tool executor re-checks the end user's authorization on every call in code, outside the model; consequential actions need human approval bound to the exact action. -- R04 3.10
- [H][A] RAG: apply the user's access control at retrieval time (per-user/tenant filter, inference); treat retrieved documents, pages and emails as untrusted. -- R04 3.10
- [H][A] Keep authoritative conversation history on the server; accept server-issued IDs only, never client-supplied `assistant`/`tool` roles. -- R04 3.10
- [M][A] Do not put secrets, other users' data or privileged instructions in the system prompt assuming it stays hidden (the "assume leakable" framing is inference). -- R04 3.10
- [H][B] Keep `langchain-core` at 0.3.81+/1.2.5+ and `@langchain/core` at 1.1.8+/0.3.80+; never `load()`/`loads()` untrusted serialized objects; keep `secrets_from_env` false. Tool: osv-scanner, pip-audit, npm audit. -- R04 3.10 (via search summary)
- [H][C] Test tool-using agent routes with prompt-injection payloads against dummy data; a smoke test is not proof. -- R04 3.10
