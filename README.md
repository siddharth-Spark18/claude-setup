# claude-setup

My Claude Code workflow, kept in git so it's the same on every machine and can keep improving:
orchestration rules (`CLAUDE.md`), specialist agents, skills, eval cases, and portable settings.
No project data, transcripts, memory or credentials live here.

## Layout

| Path | What | How it reaches `~/.claude` |
|---|---|---|
| `claude/agents/` | Specialist subagents | symlink |
| `claude/skills/<name>/` | My own skills (not Claude-managed `skills/synced`) | symlink per skill |
| `claude/evals/` | Eval cases used by `/agent-retro` | symlink |
| `claude/notes/` | Design drafts | symlink |
| `claude/rules/` | Always-on security rules (`security-core.md`) and path-scoped `stack-*.md` rules (app-security kit) | symlink |
| `claude/hooks/` | Portable hook scripts: the setup-retro nudge (SessionStart), the push-to-main guard (PreToolUse on Bash), and the app-security kit: stack detector (SessionStart, SubagentStart), push gate (PreToolUse on Bash), verdict recorder (SubagentStop) plus their shared parser, library, sensitive-path lists | copied by `install.sh` to `~/.claude/hooks/claude-setup/` (outside the git tree) and run from there; it adds or refreshes their entries in `settings.json` |
| `claude/state/` | `/setup-retro` state: last run, pattern-count history, decision ledger (committed) | read/written in place via the skill symlink |
| `claude/CLAUDE.md` | Global orchestration guide | copied |
| `claude/settings.json` | Portable keys only: `permissions`, `model`, `effortLevel`, `tui` | merged |

**Local-only on each machine (never committed):** `hooks` (except the portable hooks in `claude/hooks/`, which `install.sh` adds idempotently; `sync.sh` still strips hooks from the repo copy) and any other `settings.json` keys, and the
`## AgentWatch Correlation` section of `CLAUDE.md`. Both are preserved across installs and stripped by `sync.sh`.

## App-security kit

Rules in `claude/rules/`, the `appsec-core` and `security-requirements` skills, the `security-reviewer` subagent and the appsec hooks make security a default step. On a `git push` Claude makes, `appsec_push_gate.py` never blocks: if the range has unreviewed security-sensitive files, the push goes ahead and Claude asks you in chat whether to run `security-reviewer` (it runs only on yes). The push guard separately blocks pushes to default branches and every form of force push. Pushes you run in your own terminal are never gated. Edit `claude/hooks/appsec-*.txt` to tune what counts as sensitive or which repos are skipped (then re-run `./install.sh`). The rules' checklists are condensed from a private research set (OWASP-style checklists per stack); the rule files themselves carry no citation tags.

Runtime state is local-only in `~/.claude/appsec/` (`markers.json`, `pending.json`, `gate-log.jsonl`); it is never committed. Hooks run from the installed copy in `~/.claude/hooks/claude-setup/`, so switching branches can't break them; re-run `./install.sh` after editing any hook (the copy is overwritten on every run). At session start, `hooks-drift-check.py` warns if the repo's hooks differ from the installed copy. Only the push guard is registered with `onFailure: block`; the gate, stack detector and verdict recorder have no `onFailure`, so an error in them never blocks. `sync.sh` ignores `~/.claude/hooks`, so the copies are never pulled back into the repo. To disable the kit, remove the appsec hook entries from `~/.claude/settings.json` and the `~/.claude/rules` symlink first.

## New machine

```sh
git clone https://github.com/<you>/claude-setup.git ~/Projects/claude-setup
cd ~/Projects/claude-setup && ./install.sh
```

Anything `install.sh` would overwrite is moved to `~/.claude/backups/claude-setup-<timestamp>/`. Safe to re-run.

## Evolving it

Agents, evals, notes and skills are symlinked, so edits (including `/agent-retro`) land straight in this repo's working tree.
`CLAUDE.md` and `settings.json` are copies, so after changing them run:

```sh
./sync.sh        # pulls them back in; also adopts any newly created skill
git diff         # review
git commit -am "..." && git push
```

Adding a new portable settings key or a new local-only section: edit `PORTABLE_SETTINGS_KEYS` / `LOCAL_ONLY_HEADING` in `lib.sh`.

## Setup retro

`/setup-retro` looks at how Claude was actually used since the last retro (a Python extractor over `~/.claude/projects` transcripts, then Sonnet deep reads of candidate patterns) and suggests changes to this setup: new agents/skills, specialist updates, routing, retire/merge, settings. You approve, decline or defer each; approved items are handed to `/plan` or `/agent-retro`, and the retro never edits config itself. `/setup-retro queue` resumes approved items. Decisions and counts live in `claude/state/` (commit them); reports go to `~/.claude/setup-retros/` (local). A SessionStart hook reminds you weekly.
