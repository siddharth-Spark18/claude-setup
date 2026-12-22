#!/usr/bin/env python3
"""PreToolUse hook (Bash): advisory security review gate for `git push`. NEVER blocks: every path exits 0.

Flow (plan: appsec-kit-phase1.md, "Flow at push", steps 1-5 and 7):
  parse the command -> repo + source ref -> range -> marker check -> sensitive files?
  -> unreviewed sensitive files: write a pending request and print one JSON object on stdout
  (`systemMessage` for the user, `hookSpecificOutput.additionalContext` for Claude). The push goes ahead;
  Claude then asks the user whether to run security-reviewer. `permissionDecision` is never set.
Ambiguous commands are logged `skip-ambiguous` and ignored. Any exception is logged `error` and exits 0.
The verdict is recorded by appsec_record_verdict.py (SubagentStop). Commands without the substring
`push` exit before any import.
"""
import json
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
VALUE_OPTS = ("-o", "--push-option", "--repo", "--receive-pack", "--exec")


def emit(user_msg, context):
    print(json.dumps({"systemMessage": user_msg,
                      "hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": context}}))


def parse_push_args(args):
    """-> (positionals, delete, all_branches)"""
    pos, delete, allb, skip = [], False, False, False
    for a in args:
        if skip:
            skip = False
        elif a in ("-d", "--delete"):
            delete = True
        elif a in ("--all", "--mirror", "--branches"):
            allb = True
        elif a in VALUE_OPTS:
            skip = True
        elif not a.startswith("-"):
            pos.append(a)
    return pos, delete, allb


def sources_of(args):
    """Source refs named by a push, or ["HEAD"] when it names none. [] for deletes."""
    pos, delete, _ = parse_push_args(args)
    specs = pos[1:]
    if delete:
        return []
    if not specs:
        return ["HEAD"]
    out = []
    for spec in specs:
        src = spec.lstrip("+").split(":", 1)[0] if ":" in spec else spec.lstrip("+")
        if src:  # ":branch" is a delete
            out.append(src)
    return out


def covers(lib, repo, covers_from, base):
    if covers_from == "ROOT":
        return True
    if base == "ROOT":
        return False
    return covers_from == base or lib.is_ancestor(covers_from, base, repo)


def review_one(lib, repo, src, subagent):
    """Return None (silent) or a (user_message, context) note. Never blocks."""
    head = lib.rev(repo, src)
    if not head:
        raise lib.GitError("cannot resolve ref %r" % src)
    branch = lib.branch_name(repo, src, head)
    base = lib.resolve_base(repo, src, head)
    if base is None:
        lib.log_decision("allow-nothing-new", repo, "", 0)
        return None
    rng = "%s..%s" % (base, head)
    marker = lib.get_marker(repo, branch)
    review_base, covers_from = base, base
    if marker:
        v = marker.get("verdict")
        mh = marker.get("head")
        if v == "PASS":
            if mh == head and covers(lib, repo, marker.get("covers_from", ""), base):
                lib.log_decision("allow-marker", repo, rng, 0, verdict=v)
                return None
            if mh and mh != head and lib.is_ancestor(mh, head, repo) \
                    and covers(lib, repo, marker.get("covers_from", ""), base):
                review_base, covers_from = mh, marker["covers_from"]
        elif v in ("FAIL", "NEEDS-HUMAN") and mh == head:
            lib.log_decision("warn-reviewed-fail", repo, rng, 0, verdict=v)
            return None if subagent else (
                None, "security-reviewer already reviewed this range: %s. Findings were shown earlier." % v)
    review_range = "%s..%s" % (review_base, head)
    files = lib.sensitive_files(repo, review_base, head)
    if not files:
        lib.log_decision("allow-nonsensitive", repo, review_range, 0)
        return None

    note = ""

    def add(d):
        nonlocal note
        for rid, e in d.items():
            if (e.get("repo"), e.get("branch"), e.get("head"), e.get("review_base")) == \
                    (repo, branch, head, review_base):
                if e.get("status") == "no-verdict":
                    note = ("The last security review for this repo and head returned no "
                            "SECURITY-VERDICT line, so no marker was written. ")
                e.update(status="open", files=files, covers_from=covers_from, ts=lib.now())
                return rid
        rid = os.urandom(4).hex()
        lib.prune_pending(d)
        d[rid] = {"repo": repo, "branch": branch, "head": head, "review_base": review_base,
                  "covers_from": covers_from, "files": files, "status": "open", "ts": lib.now()}
        return rid

    rid = lib.update_json("pending.json", add)
    lib.log_decision("warn-subagent" if subagent else "warn-unreviewed", repo, review_range, len(files))
    listing = "\n".join("  - " + f for f in files)
    req = "REVIEW-REQUEST id=%s repo=%s range=%s" % (rid, repo, review_range)
    user_msg = "Security: this push includes %d unreviewed security-sensitive file(s)." % len(files)
    if subagent:
        return user_msg, (
            "%s%s\nSensitive files:\n%s\nTell the main agent in your final report that this push included "
            "unreviewed security-sensitive changes, and include the REVIEW-REQUEST line above. Subagents "
            "cannot run the reviewer or ask the user." % (note, req, listing))
    return user_msg, (
        "%s%s\nSensitive files:\n%s\nIf the push succeeded, ask the user with AskUserQuestion whether to "
        "run security-reviewer on this range now (Run security review / Skip). Only on the first option, "
        "run the security-reviewer subagent with the REVIEW-REQUEST line above and show the user its "
        "findings. If the push failed, ignore this note." % (note, req, listing))


def gate(data, command):
    import gitcmd
    import appsec_lib as lib
    session_cwd = data.get("cwd") or os.getcwd()
    subagent = bool(data.get("agent_id"))  # agent_id is only present on subagent calls
    cmds, ambiguous = gitcmd.parse(command, session_cwd)
    pushes = [c for c in cmds if c[0] == "push"]
    if not pushes:
        if ambiguous:
            try:
                repo = lib.top_level(session_cwd)
            except Exception:
                repo = ""
            lib.log_decision("skip-ambiguous", repo, "", 0)
        return 0
    users, contexts = [], []
    for _, args, cwd in pushes:
        try:
            repo = lib.top_level(cwd)
        except lib.GitError as e:
            lib.log_decision("error", "", "", 0, error="not a git repo: " + cwd)
            emit("Security: the push gate could not check this push.",
                 "appsec gate could not check this push: %s is not a git repository (%s)" % (cwd, e))
            return 0
        if lib.ignored_repo(repo):
            lib.log_decision("ignored-repo", repo, "", 0)
            continue
        if not lib.has_remote(repo):
            lib.log_decision("no-remote", repo, "", 0)
            continue
        for src in sources_of(args):
            r = review_one(lib, repo, src, subagent)
            if r:
                if r[0]:
                    users.append(r[0])
                contexts.append(r[1])
    if contexts:
        emit(users[0] if users else "Security: this range was already reviewed.", "\n\n".join(contexts))
    return 0


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    command = (data.get("tool_input") or {}).get("command") or ""
    if "push" not in command:
        return 0
    sys.path.insert(0, SCRIPT_DIR)
    try:
        return gate(data, command)
    except BaseException as e:  # never block
        try:
            import appsec_lib
            appsec_lib.log_decision("error", "", "", 0, error=str(e)[:300])
        except BaseException:
            pass
        try:
            emit("Security: the push gate hit an error.",
                 "appsec gate could not check this push: %s: %s" % (type(e).__name__, str(e)[:200]))
        except BaseException:
            pass
        return 0


if __name__ == "__main__":
    try:
        code = main()
    except BaseException:
        code = 0
    sys.exit(0)
