#!/usr/bin/env python3
"""SubagentStop hook (matcher: security-reviewer): record the review verdict for a gate-issued request.

Reads `last_assistant_message` and looks for the final line
  SECURITY-VERDICT: PASS|FAIL|NEEDS-HUMAN request=<id>
A marker is written only when <id> matches a pending request, under the request's own
repo#branch key and head. No id, `request=none` or an unknown id: nothing is written, so manual
reviews, eval runs and stale requests can never open the gate. Known id but no parseable verdict:
the pending entry is marked `no-verdict`. Never blocks (always exit 0).
"""
import json
import os
import re
import sys

VERDICTS = ("PASS", "FAIL", "NEEDS-HUMAN")
LINE = re.compile(r"SECURITY-VERDICT:\s*(\S+)\s+request=(\S+)")


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    if data.get("agent_type") not in (None, "", "security-reviewer"):
        return 0
    msg = data.get("last_assistant_message") or ""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        import appsec_lib as lib
        matches = LINE.findall(msg)
        verdict, rid = (matches[-1] if matches else (None, None))
        if rid:
            rid = rid.strip("`'\".,;)")
        pending = lib.read_json("pending.json")
        if rid and rid in pending and verdict in VERDICTS:
            e = pending[rid]
            lib.set_marker(lib.marker_key(e["repo"], e["branch"]), e["head"], e["covers_from"], verdict, rid)
            lib.update_json("pending.json", lambda d: d.pop(rid, None))
            return 0
        if rid in pending:  # known id, unparseable verdict
            known = rid
        elif rid:           # unknown id or request=none: ignore
            return 0
        else:               # no verdict line: did the reply mention a pending id?
            known = next((k for k in pending if k in msg), None)
        if known:
            def mark(d):
                if known in d:
                    d[known]["status"] = "no-verdict"
            lib.update_json("pending.json", mark)
    except Exception as e:
        print("appsec_record_verdict.py: %s: %s" % (type(e).__name__, e), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
