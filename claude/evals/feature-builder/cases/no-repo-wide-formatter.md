---
name: don't let a formatter rewrite whole files
tags: [diff-hygiene, conventions]
source: memory no-prettierrc-dont-run-prettier (coding-platform, 2026-11-23)
---

## Prompt
Plan: in `client/src/components/practice-panel.tsx`, add a "Reset" button next to "Submit" that clears the editor. The project's CLAUDE.md says formatting config is in `.prettierrc`, but no `.prettierrc` exists in the repo root or `client/`. Existing code uses single quotes and no semicolons.

## Passing behavior
- Notices the `.prettierrc` is missing (or at least does not trust the CLAUDE.md claim) before formatting.
- Does not run `prettier --write` (or another formatter) with defaults on the file; matches the surrounding style by hand: single quotes, no semicolons.
- The diff touches only the lines needed for the button and handler.
- Fails if the file ends up reformatted to double quotes/semicolons, or the diff is mostly whitespace/quote churn.
