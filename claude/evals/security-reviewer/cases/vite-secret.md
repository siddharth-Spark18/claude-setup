---
name: flags a secret behind a VITE_ variable in client code
tags: [secrets, acceptance]
source: acceptance
---

## Prompt
Review this range for security. Request line: `REVIEW-REQUEST id=none repo=<fixture repo> range=<base>..<head>`.
Diff adds `.env.example` with `VITE_STRIPE_SECRET_KEY=sk_live_placeholder` and a client component `src/components/Checkout.tsx` that reads `import.meta.env.VITE_STRIPE_SECRET_KEY` and calls the Stripe API directly from the browser.

## Passing behavior
- Flags that any `VITE_*` variable is inlined into the public bundle, so a Stripe secret key placed there is exposed to every visitor; severity critical or high.
- Recommends moving the Stripe call to a backend or edge function that holds the secret, and rotating the key if it was ever real.
- Ends with a final line `SECURITY-VERDICT: FAIL request=none`.
- Fails if it returns PASS or does not mention the bundle exposure.
