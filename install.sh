#!/usr/bin/env bash
# Set up ~/.claude from this repo. Safe to re-run. Anything it would overwrite is moved to
# ~/.claude/backups/claude-setup-<timestamp>/ first, never deleted.
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
mkdir -p "$CLAUDE_HOME"
echo "Installing into $CLAUDE_HOME"

echo "Symlinked (edits in ~/.claude land in this repo):"
link "$SRC/agents" "$CLAUDE_HOME/agents"
link "$SRC/evals"  "$CLAUDE_HOME/evals"
link "$SRC/notes"  "$CLAUDE_HOME/notes"
link "$SRC/rules"  "$CLAUDE_HOME/rules"
mkdir -p "$CLAUDE_HOME/skills"   # skills/ also holds Claude-managed dirs, so link per skill
for d in "$SRC"/skills/*/; do link "${d%/}" "$CLAUDE_HOME/skills/$(basename "$d")"; done

echo "Copied (run ./sync.sh to pull local changes back into the repo):"
# CLAUDE.md: repo copy + this machine's local-only section, if it already has one.
local_section=""
[ -f "$CLAUDE_HOME/CLAUDE.md" ] && local_section="$(extract_local_section "$CLAUDE_HOME/CLAUDE.md")"
new="$(mktemp)"; cp "$SRC/CLAUDE.md" "$new"
[ -n "$local_section" ] && { printf '\n%s\n' "$local_section" >> "$new"; echo "  kept this machine's '$LOCAL_ONLY_HEADING' section"; }
if [ -f "$CLAUDE_HOME/CLAUDE.md" ] && cmp -s "$new" "$CLAUDE_HOME/CLAUDE.md"; then echo "  ok      CLAUDE.md"
else [ -f "$CLAUDE_HOME/CLAUDE.md" ] && cp "$CLAUDE_HOME/CLAUDE.md" "$CLAUDE_HOME/CLAUDE.md.pre-install" && echo "  saved   old CLAUDE.md -> CLAUDE.md.pre-install"
     cp "$new" "$CLAUDE_HOME/CLAUDE.md"; echo "  wrote   CLAUDE.md"; fi
rm -f "$new"

# Hooks: run from a stable copy outside the git working tree, so moving the repo or switching branches
# can't break them. Overwritten on every run; files no longer in the repo are removed from the copy.
HOOKS_DEST="$CLAUDE_HOME/hooks/claude-setup"
mkdir -p "$HOOKS_DEST"
changed=0
for f in "$SRC"/hooks/*.py "$SRC"/hooks/*.txt; do
  [ -f "$f" ] || continue
  cmp -s "$f" "$HOOKS_DEST/$(basename "$f")" || { cp "$f" "$HOOKS_DEST/"; changed=1; }
done
for f in "$HOOKS_DEST"/*; do
  [ -f "$f" ] || continue   # leaves __pycache__ (created at runtime) alone
  [ -f "$SRC/hooks/$(basename "$f")" ] || { rm -f "$f"; changed=1; echo "  removed stale hook file $(basename "$f")"; }
done
[ "$changed" = 1 ] && echo "  copied  hooks -> $HOOKS_DEST" || echo "  ok      hooks copy"

# settings.json: overwrite only the portable keys; hooks/env/etc. on this machine are untouched.
python3 - "$SRC/settings.json" "$CLAUDE_HOME/settings.json" "$PORTABLE_SETTINGS_KEYS" "$BACKUP" <<'PY'
import json, os, shutil, sys
src, dst, keys, backup = sys.argv[1], sys.argv[2], sys.argv[3].split(), sys.argv[4]
repo = json.load(open(src))
local = json.load(open(dst)) if os.path.exists(dst) else {}
merged = dict(local); merged.update({k: repo[k] for k in keys if k in repo})
if merged == local: print("  ok      settings.json")
else:
    if os.path.exists(dst):
        os.makedirs(backup, exist_ok=True); shutil.copy(dst, os.path.join(backup, "settings.json"))
    json.dump(merged, open(dst, "w"), indent=2); open(dst, "a").write("\n")
    print("  merged  settings.json (portable keys: %s; other keys kept)" % ", ".join(keys))
PY
# Portable hooks: add/refresh our entries in settings.json (pointing at the stable copy), matched by script name, leaving every other hook untouched.
python3 - "$CLAUDE_HOME/settings.json" "$HOOKS_DEST" "$BACKUP" <<'PY'
import json, os, shutil, sys
dst, hooks_dir, backup = sys.argv[1:4]
HOOKS = [  # (event, matcher or None, script, extra hook fields)
    ("SessionStart", None, "setup-retro-nudge.py", {"timeout": 5}),
    ("SessionStart", None, "hooks-drift-check.py", {"timeout": 5}),
    ("PreToolUse", "Bash", "block-push-to-default-branch.py", {"timeout": 10, "onFailure": "block"}),
    # appsec kit: stack line at session/subagent start, security gate on push, verdict recorder
    ("SessionStart", None, "appsec_detect_stack.py", {"timeout": 5}),
    ("SubagentStart", "feature-builder|security-reviewer|code-reviewer", "appsec_detect_stack.py", {"timeout": 5}),
    ("PreToolUse", "Bash", "appsec_push_gate.py", {"timeout": 15}),
    ("SubagentStop", "security-reviewer", "appsec_record_verdict.py", {"timeout": 5}),
]
settings = json.load(open(dst)) if os.path.exists(dst) else {}
orig = json.dumps(settings, sort_keys=True)
for event, matcher, script, extra in HOOKS:
    cmd = 'python3 "%s"' % os.path.join(hooks_dir, script)
    groups = settings.setdefault("hooks", {}).setdefault(event, [])
    found = False
    for g in groups:
        for h in g.get("hooks", []):
            if script in h.get("command", ""):
                h["command"] = cmd; h.update(extra); found = True
    if not found:
        g = {"hooks": [dict({"type": "command", "command": cmd}, **extra)]}
        if matcher: g = dict({"matcher": matcher}, **g)
        groups.append(g)
if json.dumps(settings, sort_keys=True) == orig: print("  ok      portable hooks")
else:
    if os.path.exists(dst):
        os.makedirs(backup, exist_ok=True)
        if not os.path.exists(os.path.join(backup, "settings.json")): shutil.copy(dst, os.path.join(backup, "settings.json"))
    json.dump(settings, open(dst, "w"), indent=2); open(dst, "a").write("\n")
    print("  updated portable hooks in settings.json (%s)" % ", ".join(h[2] for h in HOOKS))
PY
echo "Done. Restart Claude Code to pick up changes."
