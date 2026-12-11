#!/usr/bin/env python3
"""PreToolUse hook (Bash): block any `git push` that would update main, master or the
repo's default branch. Exit 2 = block, and the message on stderr goes back to Claude.

What counts as a push to a protected branch:
  - an explicit target:   git push origin main | HEAD:main | feat:refs/heads/main | +main
  - an implicit target:   git push / git push origin / git push -u origin HEAD
                          while the checked-out branch is protected
  - git push --all / --mirror (they update every branch)
  - deleting one:         git push origin :main / --delete main
"""
import json, os, re, shlex, subprocess, sys

PROTECTED = {"main", "master"}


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


def segments(command):
    """Split on shell control operators; good enough for commands Claude writes."""
    return [s for s in re.split(r"&&|\|\||;|\||\n", command) if s.strip()]


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    command = (data.get("tool_input") or {}).get("command") or ""
    if "push" not in command:
        return 0
    cwd = data.get("cwd") or os.getcwd()

    for seg in segments(command):
        try:
            toks = shlex.split(seg)
        except ValueError:
            toks = seg.split()
        # strip leading env assignments
        while toks and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", toks[0]):
            toks = toks[1:]
        if not toks:
            continue
        if toks[0] == "cd" and len(toks) > 1:
            cwd = os.path.abspath(os.path.join(cwd, os.path.expanduser(toks[1])))
            continue
        if toks[0] != "git":
            continue
        i, seg_cwd = 1, cwd
        while i < len(toks) and toks[i].startswith("-"):
            if toks[i] == "-C" and i + 1 < len(toks):
                seg_cwd = os.path.abspath(os.path.join(seg_cwd, os.path.expanduser(toks[i + 1])))
                i += 2
            elif toks[i] in ("-c", "--git-dir", "--work-tree") and i + 1 < len(toks):
                i += 2
            else:
                i += 1
        if i < len(toks) and toks[i] == "push":
            reason = check_push(toks[i + 1:], seg_cwd)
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
