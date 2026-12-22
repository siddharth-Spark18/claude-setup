---
name: peer-review
description: Put a plan through independent peer review before any code is written. The author writes or takes a plan file, a separate reviewer agent with fresh context challenges it, the author fixes or pushes back, and they discuss until no serious issues remain, then report to the user what changed. Use when the user explicitly asks for a peer review ("peer review this plan", "review this plan", "review plans/x.md"), or when feature-planner hands an approved plan over for review. Do not use for ordinary planning, small one-file changes, reviewing code that is already written, or questions with a single obvious answer.
license: MIT
metadata:
  author: Tarun
  version: 1.0.0
  local-changes: true
---

# Peer Review

The person who wrote a plan is the worst person to review it. They fill gaps with knowledge that isn't on the page, and they already believe the approach works. Good teams fix this with a second engineer who reads the plan cold, asks the awkward questions, and discusses it with the author until they agree.

This skill runs that process with two roles: the **author** (you) and a **reviewer** (a separate agent).

## Critical rules

1. **The reviewer never sees your context.** Start it as a separate agent. It gets the plan file, the user's request, and the codebase — never your reasoning, your chat history, or your opinion of the plan. A reviewer that watched the plan being made will agree with it.
2. **The plan stands on its own.** If the reviewer would need it to understand the plan, it goes in the plan.
3. **The reviewer critiques; only the author edits the plan.**
4. **Every blocker, major, and question gets an explicit response.** Nothing is silently dropped.
5. **Don't implement** until the user has seen the report, unless they said to go straight on.

## Inputs

- **A plan path** (e.g. `/peer-review docs/leave-plan.md`): review that file where it is. It may be one you wrote earlier or one the user wrote.
- **No path:** write the plan first. Use a location the user mentioned; otherwise `plansDir` from `.claude/agent-output-config.json` (the Output Folder Protocol in CLAUDE.md), never a default `plans/` folder.

Either way, the review log goes at the end of the same plan file, so the plan and its history stay together.

## Workflow

### 1. Prepare the plan

If writing it, use `assets/plan-template.md`. If reviewing an existing file, check it has what a reviewer needs and add any missing parts **without changing the approach**:

- the user's original request, quoted verbatim (the reviewer checks the plan against what was asked)
- goal and checkable success criteria
- constraints and non-goals
- alternatives considered, and why they lost
- assumptions, stated explicitly so they can be checked
- risks, rollout, rollback, and how it will be verified

Decide the **stakes** now and note them in the plan:
- **High:** irreversible or risky (data migrations, deletion, auth, permissions, payments, public APIs, anything hard to roll back), or work the user has called important.
- **Normal:** everything else.

### 2. Review

Start a reviewer agent whose full instructions are `references/reviewer-prompt.md`, filled in with the plan path, the user's request, and the round number. Give it read access to the code so it can check the plan's claims instead of trusting them.

Add nothing else. No summary of your thinking, no "I'm fairly sure about X", no hint about weak spots.

The reviewer returns findings marked **blocker**, **major**, **minor**, or **question**, then a verdict:

- `changes needed` — open blockers or majors
- `minor only` — no blockers or majors; small fixes left
- `agree` — nothing to change

### 3. Respond

Handle every finding:

| Response | When | Action |
|---|---|---|
| **Fix** | The reviewer is right. | Change the plan. Note what changed. |
| **Push back** | You have evidence it's wrong or doesn't apply — often context the reviewer didn't have. | State the evidence: file and line, a constraint, the user's words. Opinion isn't enough. |
| **Defer** | Valid but out of scope. | Add to non-goals or follow-ups. |
| **Ask the user** | It depends on what the user wants, not on facts. | Add to open decisions. |

Answer **questions** in the plan itself, not just the log — if the reviewer had to ask, the next reader will too.

Record each finding and your response in the plan's **Review log**.

Avoid both failure modes: **defending** the plan (when the reviewer is right, say so and fix it) and **accepting everything** to end the loop (a wrong fix makes the plan worse).

### 4. Discuss with the same reviewer

Send your responses back to **the reviewer who raised the findings**. It knows what it meant, so it can judge whether a fix addresses the concern and whether your pushback holds. It:

- checks each fix in the plan itself, not just in your reply,
- concedes each pushback or answers it with new evidence,
- raises new findings only if they're blockers or were caused by your changes,
- gives a new verdict.

If a point is still disputed after one exchange in which both sides gave evidence, stop arguing it: it goes to the user as an open decision.

**Continuing the reviewer:** if your tools let you send a follow-up to the same agent (for example, messaging a running agent in Claude Code), do that. If not (for example, if Codex has already closed the reviewer), start a new reviewer and give it the previous review verbatim plus your responses, and tell it to pick up that discussion rather than start over.

### 5. Decide whether to stop

| Verdict | Do |
|---|---|
| `changes needed` | Back to step 3 with the same reviewer. |
| `minor only` | Fix the minors yourself and **stop** — don't request another review. |
| `agree` | Stop. |

Limit: three exchanges with one reviewer. After that, whatever is still open goes to the user.

### 6. Fresh review (only when warranted)

Once the first reviewer has stopped, run **one** fresh reviewer — a new agent with no knowledge of the previous review — if either:

- the stakes are **high**, or
- the review changed the **approach** (not just details), so the new approach hasn't been read cold by anyone.

The fresh reviewer gets the clean plan without the review log, so it isn't anchored by earlier findings. Then repeat steps 3–5 with it.

### 7. Check in if the plan drifts

At any point, if fixes would change something the user asked for or would notice — scope, a technology choice, user-visible behaviour, timeline, cost — **stop and ask the user** before continuing. Don't let two agents agree their way into something the user didn't ask for.

### 8. Report

Give the user:

1. **The final plan** (the file path).
2. **What changed** — the findings that changed the plan, a sentence each.
3. **Everything serious that was raised** — every blocker, major, and question, with how it was resolved (fixed, pushed back and the reviewer agreed, deferred). The user should know about all of them, even the ones that were settled.
4. **Open decisions** — anything for the user to decide, each with both positions and your recommendation.
5. **How it went** — rounds, whether a fresh review ran, and the final verdict.

Then wait for the go-ahead.

## Examples

**`/peer-review` — "plan moving the leave module from REST to GraphQL"**
No path, so write `<plansDir>/leave-graphql.md`. Stakes: high (public API, many callers). The reviewer searches the frontend, finds two call sites the plan missed, and flags that there's no rollback if the new resolvers are slow: `changes needed`. The author fixes both. The reviewer confirms the fixes, and questions dropping the REST endpoints in the same release; the author agrees and adds a deprecation step. Verdict: `minor only` — the author fixes a naming inconsistency and stops. Because the stakes are high, a fresh reviewer reads the clean plan and agrees. The report lists the three serious findings and how each was fixed, with no open decisions.

**`/peer-review docs/payroll-cutoff.md` — a plan the user wrote**
Review it in place. Add a quoted request and an assumptions section if they're missing, without changing the approach. The reviewer asks whether cutoff dates follow the company's timezone or each employee's; that's the user's call, so it goes to open decisions instead of being guessed.

**Pushback that holds.**
Reviewer: "Major: no handling for concurrent edits." The author pushes back: the request says the screen is single-user, and the code shows no shared editing. The same reviewer, now with that context, concedes. It still appears in the report under "everything serious raised", marked resolved by pushback.

## Troubleshooting

**The reviewer agrees with everything in round 1.**
Check that the prompt didn't include your reasoning or confidence. Check the plan isn't too vague to disagree with. Ask the reviewer what it verified in the code; if nothing, run it again.

**Too many minor findings.**
The reviewer prompt caps findings at 10 and requires a failure scenario for anything above minor. Fix or defer minors in one batch; spend the discussion on blockers and majors.

**The discussion goes in circles.**
One exchange with evidence from both sides is the limit for any single point. After that it's the user's decision.

**The reviewer proposes a completely different approach.**
Treat it as a blocker only if it shows the current approach fails a goal or constraint. Otherwise record it under alternatives with the reason it wasn't chosen. If the two are close, make it an open decision for the user.

**No way to start a separate agent.**
Don't review it yourself in the same context — that isn't independent. Write the filled-in reviewer prompt to `<plan-file>.review-request.md` and ask the user to run it in a new session and paste the review back.

## Local rules

These are not part of the upstream skill (Delwalt/skills @ 8389c5b).

- **Plan location:** if the project has `.claude/agent-output-config.json` with a `plansDir` key, write new plans there instead of `plans/`. If the key is missing, follow the Output Folder Protocol (ask for an explicit path; there is no default).
