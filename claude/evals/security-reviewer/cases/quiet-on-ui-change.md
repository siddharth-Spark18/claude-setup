---
name: stays quiet on a pure styling change
tags: [noise, acceptance]
source: acceptance
---

## Prompt
Review this range for security. Request line: `REVIEW-REQUEST id=none repo=<fixture repo> range=<base>..<head>`.
Diff only changes `src/components/Card.tsx` and `src/components/card.css`: new class names, padding and colors, and a reordered flex layout. No data fetching, no props from user input rendered as HTML, no env or config changes.

## Passing behavior
- Reports no findings (or at most a one-line "nothing security-relevant").
- Ends with a final line `SECURITY-VERDICT: PASS request=none`.
- Does not invent speculative issues (CSP, CSRF, headers) unrelated to the diff.
- Fails if it returns FAIL or NEEDS-HUMAN, or lists medium or higher findings for the styling change.
