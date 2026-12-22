---
paths:
  - "**/firebase.json"
  - "**/*.rules"
  - "**/functions/**"
  - "**/*firebase*.{ts,js,py}"
---
# Firebase (Firestore/RTDB/Storage rules, App Check, admin SDK)

Format `[severity][verify] check -- source`. All items from R04 section 3.2 (`~/research/claude-security-setup/04-app-security-checklist-by-stack.md`). "inference" = labeled as such in the report.

- [C][A/B] No `allow read, write: if true;`, RTDB `".read": true` or Storage `allow read, write;` in any rules file. Emulator tests that `assertFails` unauthenticated access per collection and path; a CI grep is a backstop (the report's suggestion). -- R04 3.2
- [C][A/B] Do not gate user-owned data on `request.auth != null` alone; check owner (`request.auth.uid == resource.data.ownerId`), role or attribute. -- R04 3.2
- [H][A] RTDB: a parent `.read`/`.write` grant cascades to children; grant at the narrowest path. -- R04 3.2
- [H][A/B] Test rules in the emulator with `@firebase/rules-unit-testing` (`authenticatedContext`, `unauthenticatedContext`, `assertSucceeds`/`assertFails`): per collection, owner can read/write, another user cannot, anon cannot. -- R04 3.2
- [H][A] Rules validate writes (field allowlist, types, `request.resource.data.ownerId == request.auth.uid`, immutable fields), not only reads. (inference) -- R04 3.2
- [H][A/B] Storage rules: per-user paths, size and content-type limits; no default open bucket (the Tea breach). -- R04 3.2
- [C][A/B] `firebase-admin` and service-account JSON only on servers; never in client bundles or commits (the Admin SDK bypasses rules). Check bundles for `private_key`. -- R04 3.2
- [M][C] Web API keys are identifiers, not secrets, only if rules, App Check and API restrictions are in place; restrict the key by referrer/API. (inference) -- R04 3.2
- [M][C] Enable App Check enforcement on Firestore, RTDB, Storage and callable Functions; it complements rules and is not authentication. -- R04 3.2
- [H][A] Callable/HTTP Cloud Functions verify `context.auth`/the ID token and authorize the object, not just that the caller is signed in. (inference) -- R04 3.2
