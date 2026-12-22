#!/usr/bin/env python3
"""SessionStart hook: nudge to run /setup-retro when the last retro is >= 7 days old (or never).
Stdlib only. Never blocks or breaks a session: any error -> print nothing, exit 0."""
import json, os, sys
from datetime import datetime, timezone

try:
    if json.load(sys.stdin).get("source") != "startup":
        sys.exit(0)
    # The hook runs from an installed copy (~/.claude/hooks/claude-setup/), so find the repo through
    # the skill symlink (<repo>/claude/skills/setup-retro); fall back to this file's own location.
    skill = os.path.realpath(os.path.expanduser("~/.claude/skills/setup-retro"))
    repo = os.path.dirname(os.path.dirname(os.path.dirname(skill)))
    if not os.path.isdir(os.path.join(repo, "claude", "state")):
        repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
    last = None
    try:
        with open(os.path.join(repo, "claude", "state", "setup-retro.json")) as f:
            last = json.load(f).get("last_run")
    except FileNotFoundError:
        pass
    now = datetime.now(timezone.utc)
    if last:
        age = now - datetime.fromisoformat(last.replace("Z", "+00:00"))
        if age.days < 7:
            sys.exit(0)
    today = datetime.now().strftime("%Y-%m-%d")
    d = os.path.expanduser("~/.claude/setup-retros")
    throttle = os.path.join(d, ".last-nudge")
    try:
        if open(throttle).read().strip() == today:
            sys.exit(0)
    except FileNotFoundError:
        pass
    os.makedirs(d, exist_ok=True)
    msg = "Setup retro is due (last run: %s). Run /setup-retro when convenient." % (last[:10] if last else "never")
    with open(throttle, "w") as f:
        f.write(today)
    print(json.dumps({"systemMessage": msg}))
except SystemExit:
    raise
except BaseException:
    pass
sys.exit(0)
