#!/usr/bin/env python3
"""PreToolUse hook (Bash): block any `git push` that would update main, master or the
repo's default branch. Exit 2 = block, and the message on stderr goes back to Claude.

What counts as a push to a protected branch:
  - an explicit target:   git push origin main | HEAD:main | feat:refs/heads/main | +main
  - an implicit target:   git push / git push origin / git push -u origin HEAD
                          while the checked-out branch is protected
  - git push --all / --mirror (they update every branch)
  - deleting one:         git push origin :main / --delete main
  - any force push, on any branch: -f, --force, --force-with-lease[=...], --force-if-includes,
    a short-flag cluster containing f (e.g. -uf), or a refspec starting with + (git push origin +feat)
  - a push the parser could not follow (e.g. `xargs git push origin main`) whose raw text contains a
    force flag, a +ref word or a protected branch name; other unparsed pushes are allowed
"""
import json, os, re, subprocess, sys

PROTECTED = {"main", "master"}
FORCE = "force push"
FORCE_LONG = ("--force", "--force-with-lease", "--force-if-includes")


def is_force_flag(a):
    if a.startswith("--"):
        return a.split("=", 1)[0] in FORCE_LONG
    if a.startswith("-") and len(a) > 1:
        for ch in a[1:]:
            if ch == "f":
                return True
            if ch == "o":  # -o takes a value: the rest of the cluster is that value
                return False
    return False


def git(args, cwd):
    try:
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True,
                              text=True, timeout=5).stdout.strip()
    except Exception:
        return ""


def protected_for(cwd):
    names = set(PROTECTED)
    head = git(["symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD"], cwd)
    if head.startswith("origin/"):
        names.add(head[len("origin/"):])
    return names


def branch_name(ref):
    ref = ref.lstrip("+")
    if ref.startswith("refs/heads/"):
        ref = ref[len("refs/heads/"):]
    return ref


def check_push(args, cwd):
    """args = tokens after `push`. Return a reason string if it must be blocked."""
    protected = protected_for(cwd)
    positional, delete = [], False
    skip_next = False
    for a in args:
        if skip_next:
            skip_next = False
            continue
        if is_force_flag(a):
            return FORCE
        if a in ("--all", "--mirror", "--branches"):
            return f"`git push {a}` updates every branch, including {sorted(protected)}"
        if a in ("-d", "--delete"):
            delete = True
            continue
        if a in ("-o", "--push-option", "--repo", "--receive-pack", "--exec"):
            skip_next = True
            continue
        if a.startswith("-"):
            continue
        positional.append(a)

    if any(s.startswith("+") for s in positional[1:]):
        return FORCE

    refspecs = positional[1:]  # positional[0] is the remote
    if not refspecs:
        current = git(["rev-parse", "--abbrev-ref", "HEAD"], cwd)
        if current in protected:
            return f"no branch given and the current branch is `{current}`"
        return None
    current = git(["rev-parse", "--abbrev-ref", "HEAD"], cwd)
    for spec in refspecs:
        dst = spec.split(":", 1)[1] if ":" in spec else spec
        if dst.lstrip("+") == "HEAD":
            dst = current
        name = branch_name(dst)
        if name in protected:
            what = "delete" if delete or spec.startswith(":") else "push to"
            return f"this would {what} `{name}`"
    return None


def looks_risky(command, cwd):
    """Raw-text check for a push gitcmd could not parse. True when some word looks like a force flag,
    a +ref, or a protected branch (`main`, `refs/heads/main`, `HEAD:main`, `+main`)."""
    protected = protected_for(cwd)
    for w in re.split(r"[\s;&|()\"'`]+", command):
        if not w:
            continue
        if is_force_flag(w) or (w.startswith("+") and len(w) > 1):
            return True
        dst = w.split(":", 1)[1] if ":" in w else w
        if branch_name(dst) in protected:
            return True
    return False


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    command = (data.get("tool_input") or {}).get("command") or ""
    if "push" not in command:
        return 0
    cwd = data.get("cwd") or os.getcwd()

    # Lazy import: a bug in gitcmd.py can then only affect commands that mention `push`.
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        import gitcmd
        cmds, ambiguous = gitcmd.parse(command, cwd)
    except Exception as e:
        print(f"BLOCKED by block-push-to-default-branch.py (claude-setup hook): could not parse the "
              f"command ({type(e).__name__}: {e}). Ask the user to run the push from their own terminal.",
              file=sys.stderr)
        return 2

    if ambiguous:
        try:
            risky = looks_risky(command, cwd)
        except Exception:
            risky = True
        if risky:
            print("BLOCKED by block-push-to-default-branch.py (claude-setup hook): Couldn't fully parse "
                  "this push, and it looks like a force or default-branch push. If the user really "
                  "wants it, they must run it themselves.", file=sys.stderr)
            return 2

    for sub, args, seg_cwd in cmds:
        if sub != "push":
            continue
        reason = check_push(args, seg_cwd)
        if reason == FORCE:
            print("BLOCKED by block-push-to-default-branch.py (claude-setup hook): Force pushes are not "
                  "allowed. If the user really wants this, they must run it themselves.", file=sys.stderr)
            return 2
        if reason:
            print(
                f"BLOCKED by block-push-to-default-branch.py (claude-setup hook): {reason}. "
                "Direct pushes to main/master/the default branch are not allowed. "
                "Push a feature branch and open a PR instead. If the user really wants this, "
                "they must run it themselves.",
                file=sys.stderr,
            )
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
