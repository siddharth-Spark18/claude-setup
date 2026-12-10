---
name: setup-retro
description: Retrospective on how Claude was actually used since the last retro. Extracts redacted metadata from transcripts, deep-reads candidate patterns, and suggests changes to the global setup (new agents/skills, specialist updates, routing, retire/merge, settings) for approval. Use when asked to retro the setup, see how Claude is being used, or find what to improve. Arg `queue` resumes approved-but-not-started items.
allowed-tools: Read, Glob, Grep, Write, Edit, Bash, AskUserQuestion, Task, Skill
model: claude-opus-5-5
---

# Setup Retro

Turn real usage into concrete, approved suggestions for the global Claude setup. **You never edit agents, skills, CLAUDE.md or settings yourself, and never run git commit or push.** You only write: your own state files, the report, feedback memories (type 2 hand-offs), and the `MEMORY.md` pointer line.

Only the global setup is in scope, not per-project `.claude/` configs.

**Privacy:** reports, the ledger, state files and memories hold paraphrases, counts and session IDs only. Never quote prompt or tool content verbatim, never include secrets. Extractor output (which has redacted prompt snippets) stays in a temp/scratchpad file, never in the repo or the reports dir.

## Step 0: Paths

- Get `setupRetroDir` from `~/.claude/agent-output-config.json` using the Output Folder Protocol in `~/.claude/CLAUDE.md` (if absent, ask for an explicit path via AskUserQuestion, no default, then save it).
- Find the repo: realpath of `~/.claude/skills/setup-retro` -> the repo is three levels up (`<repo>/claude/skills/setup-retro`). State files: `<repo>/claude/state/setup-retro.json` and `<repo>/claude/state/setup-retro-ledger.json`.
- Read both. If either is malformed JSON, stop, say which file is broken, and do not overwrite it.
- If the arg is `queue`, skip to Step 8 using the ledger items with status `approved-queued` (list them, ask which to start).

## Step 1: Window

`since` = `last_run` from the state file; if null/missing (first run), now minus 30 days. `until` = now (UTC, ISO 8601).

## Step 2: Cheap pass

- Specialist list: the `name:` in the frontmatter of each `~/.claude/agents/*.md`, plus the `name:` of each `~/.claude/skills/*/SKILL.md`, skipping `skills/synced/`.
- Run: `python3 -I ~/.claude/skills/setup-retro/scripts/extract_usage.py --since <ISO> --until <ISO> --specialists <comma-separated names> --out <tmpfile>` (tmpfile in the scratchpad or system temp, never the repo).
- If it reports 0 eligible sessions: say so, set `last_run` = `until`, and stop. Do not invent suggestions.

## Step 3: Find candidate patterns

Read the extractor output, `~/.claude/CLAUDE.md`, and the frontmatter/description of every agent and skill. List candidate patterns. Each needs: a stable `pattern_key`, a type, a metric (e.g. "sessions where feature-builder was invoked and the next user message looked like a correction"), a count over eligible sessions, and its session IDs. Types:

1. New agent/skill
2. Update an existing specialist
3. Routing/workflow (CLAUDE.md)
4. Retire/merge
5. Settings (hooks, permissions, model/effort)

Check the ledger (one entry per `pattern_key`):
- **declined**: skip, unless the normalised count (per eligible session) is now at least 2x the normalised count recorded when declined (`count_at_decision` / `eligible_at_decision`).
- **deferred**: bring back.
- **approved-queued**: mention in the report, do not re-suggest.

**Always re-measure** every ledger pattern with status `approved-queued` or `started`, using its stored `metric`, even if it was not detected as a candidate this run. Record 0 if it no longer occurs. Re-measured patterns are not re-suggested; their counts feed Trends and `history`.

The correction flag in the extractor is a noisy keyword heuristic; treat it as a lead, not evidence.

## Step 4: Deep reads

For each candidate pattern, launch one subagent in parallel (Task, general-purpose, model sonnet). Give it the pattern description, the metric, and the transcript paths for its sessions (`~/.claude/projects/<project>/<session_id>.jsonl`). No fixed cap on transcripts read. Instruct it to: confirm, weaken, or refute the pattern; return a short summary; **paraphrase only, never quote prompt or tool content verbatim, never include secrets**. Drop refuted patterns. You only ever see the summaries.

If a subagent fails, mark that pattern "not verified" in the report and do not offer it for approval.

## Step 5: Report

Write `<setupRetroDir>/setup-retro-<YYYY-MM-DD>.md` with:
- The window; sessions analysed vs excluded (by reason); parse statistics from the extractor (early warning if the transcript format drifted).
- **Trends:** for every pattern with an approved ledger entry, count now vs at approval, normalised per 100 eligible sessions. First run or no approved entries: "no history yet".
- **Suggestions**, ranked by expected impact. Each: type, what to change, evidence (counts, session IDs, paraphrase), expected benefit, hand-off target.
- Approved-queued items still waiting.

If no patterns survive the deep reads, write a short report saying so, still update `last_run` and `history`, and tell the user plainly.

In chat give a 3-5 line summary and the path. Do not paste the report.

## Step 6: Decisions

AskUserQuestion, a few suggestions at a time. Options per suggestion: approve / decline / defer. A decline may carry an optional reason from the free-text field.

## Step 7: Persist

- Ledger: **exactly one entry per `pattern_key`, updated in place.** A new decision overwrites `status`, `reason`, `count_at_decision`, `eligible_at_decision` and `decided`; earlier decisions are not kept. Entry shape: `pattern_key`, `type`, `metric`, `summary` (paraphrase), `status` (`approved-queued | started | declined | deferred`), `reason`, `count_at_decision`, `eligible_at_decision`, `decided` (YYYY-MM-DD).
- State: append to `history` `{run, eligible_sessions, patterns: {<pattern_key>: count}}` including every re-measured approved/started pattern (0 if absent). Set `last_run` = `until`.

## Step 8: Hand off

If any items are approved (or in `queue` mode), ask which one to start now; the others get status `approved-queued`. For the item started now:
- **Types 1, 3, 4, 5:** invoke the `plan` skill (feature-planner). Brief = the suggestion text plus the paraphrased evidence.
- **Type 2 (update a specialist):**
  1. Write a feedback memory to `~/.claude/projects/-Users-siddharth/memory/<slug>.md` with `type: feedback` and `metadata.agent: <canonical name>`; body = paraphrased evidence plus session IDs.
  2. Add its pointer line to that folder's `MEMORY.md`.
  3. Invoke the `agent-retro` skill for that specialist.

Set the ledger status of the started item to `started`.

## Step 9: Close

Tell the user which repo files changed (`claude/state/*`) and to review and commit them. Never run git commit or push.
