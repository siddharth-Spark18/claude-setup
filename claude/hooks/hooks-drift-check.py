#!/usr/bin/env python3
"""SessionStart hook: warn when the hooks in the claude-setup repo differ from the installed copy
(~/.claude/hooks/claude-setup/), i.e. a hook was edited but ./install.sh wasn't re-run.
Stdlib only. Never blocks or breaks a session: any error -> print nothing, exit 0."""
import filecmp, glob, json, os, sys

try:
    if json.load(sys.stdin).get("source") != "startup":
        sys.exit(0)
    # Find the repo through the skill symlink (<repo>/claude/skills/setup-retro), as setup-retro-nudge does.
    skill = os.path.realpath(os.path.expanduser("~/.claude/skills/setup-retro"))
    repo_hooks = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(skill))), "claude", "hooks")
    installed = os.path.expanduser("~/.claude/hooks/claude-setup")
    if not os.path.isdir(repo_hooks) or not os.path.isdir(installed):
        sys.exit(0)
    names = lambda d: {os.path.basename(p) for ext in ("*.py", "*.txt") for p in glob.glob(os.path.join(d, ext))}
    src, dst = names(repo_hooks), names(installed)
    differ = sorted((src ^ dst) | {n for n in src & dst
                                   if not filecmp.cmp(os.path.join(repo_hooks, n), os.path.join(installed, n), shallow=False)})
    if differ:
        shown = ", ".join(differ[:5]) + (" ..." if len(differ) > 5 else "")
        print(json.dumps({"systemMessage": "claude-setup hooks in the repo differ from the installed copy "
                          "(%s). Run ./install.sh in claude-setup to update them." % shown}))
except SystemExit:
    raise
except Exception:
    pass
sys.exit(0)
