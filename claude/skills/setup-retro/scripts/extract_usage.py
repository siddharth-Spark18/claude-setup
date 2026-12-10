#!/usr/bin/env python3
"""Cheap-pass usage extractor for /setup-retro. Python 3 stdlib only, read-only over transcripts.

Usage: python3 -I extract_usage.py --since ISO --until ISO --specialists a,b,c --out FILE
Scans ~/.claude/projects/*/*.jsonl (top-level session files only; */subagents/ are sidechains).
Writes compact JSON with REDACTED prompt snippets. The output must never be committed.

Transcript fields relied on (observed in real files, Claude Code transcripts are undocumented):
  every record: type, timestamp (ISO, Z), sessionId, entrypoint ("cli" = interactive terminal;
    others seen: claude-vscode, sdk-ts, sdk-cli, claude-desktop), isSidechain, cwd
  type=assistant: message.content[] blocks of type tool_use {name, input}; name "Agent" (older: "Task")
    has input.subagent_type; name "Skill" has input.skill. Text blocks may hold <agentwatch-run-id>.
  type=user: message.content is str or list of blocks.
    Human prompt = no toolUseResult, not isMeta, no origin.kind other than "human",
      text not starting with <task-notification>, <local-command-*>, <command-name>, <system-reminder>, <bash-*>.
    Tool result = block type tool_result, with is_error true on failure; the record carries
      toolUseResult and, when blocked, toolDenialKind (permission-rule | user-rejected | interrupted | automode-*).
    Interruption = text "[Request interrupted by user...]" or toolDenialKind == "interrupted".
    Slash commands appear as text "<command-name>/foo</command-name>".
  type=system, subtype=compact_boundary: a compaction event.
Unknown record types / malformed lines are skipped and counted.
"""
import argparse, glob, json, os, re, sys
from datetime import datetime, timedelta, timezone

INTERACTIVE_ENTRYPOINTS = {"cli"}
NON_PROMPT_PREFIXES = ("<task-notification", "<local-command", "<command-name>", "<command-message>",
                       "<system-reminder", "<bash-", "<tools-", "Caveat:")
CORRECTION_RE = re.compile(
    r"\b(no[, .!]|not what|wrong|incorrect|that'?s not|didn'?t (ask|want)|don'?t|do not|stop|instead|"
    r"actually|revert|undo|redo|you (missed|forgot|should have|shouldn'?t)|why did you|too (much|many)|"
    r"fix (this|that|it)|still (broken|failing|wrong))\b", re.I)

REDACTIONS = [
    (re.compile(r"(?i)\b(authorization|proxy-authorization)\s*[:=]\s*\S+(\s+\S+)?"), "[REDACTED]"),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{8,}"), "[REDACTED]"),
    (re.compile(r"\b[a-zA-Z][a-zA-Z0-9+.-]*://[^\s:@/]+:[^\s@/]+@\S+"), "[REDACTED]"),
    (re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*(KEY|TOKEN|SECRET|PASSWORD|PASSWD|PWD|CREDENTIAL)[A-Za-z0-9_]*\s*=\s*\S+", re.I), "[REDACTED]"),
    (re.compile(r"\b[A-Z][A-Z0-9_]{2,}=\S+"), "[REDACTED]"),
    (re.compile(r"\b(sk-[A-Za-z0-9_-]{8,}|ghp_[A-Za-z0-9]{8,}|gh[ousr]_[A-Za-z0-9]{8,}|AKIA[A-Z0-9]{8,}|xox[baprs]-[A-Za-z0-9-]{8,})"), "[REDACTED]"),
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "[REDACTED]"),
    (re.compile(r"\b[A-Fa-f0-9]{32,}\b"), "[REDACTED]"),
    (re.compile(r"[A-Za-z0-9+/_-]{32,}={0,2}"), "[REDACTED]"),
]


def redact(s):
    for rx, rep in REDACTIONS:
        s = rx.sub(rep, s)
    return s


def parse_ts(s):
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)
    except Exception:
        return None


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def block_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content
                         if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str))
    return ""


def analyse(path, stats):
    """Stream one transcript. Returns a session dict (with 'exclude' reason or None) or None if empty."""
    s = {"session_id": os.path.splitext(os.path.basename(path))[0],
         "project": os.path.basename(os.path.dirname(path)),
         "start": None, "end": None, "entrypoint": None, "user_prompts": 0,
         "agent_invocations": {}, "skill_invocations": {}, "tool_counts": {}, "tool_errors": 0,
         "permission_denials": 0, "interruptions": 0, "compactions": 0,
         "specialist_invocation_followups": [], "prompts": []}
    pending = []          # invocations awaiting the next human prompt
    tool_uses = 0
    automated = retro = False
    first_prompt_seen = False
    any_record = False
    for line in open(path, errors="replace"):
        stats["lines"] += 1
        try:
            r = json.loads(line)
            if not isinstance(r, dict):
                raise ValueError
        except Exception:
            stats["skipped_lines"] += 1
            continue
        t = r.get("type")
        if r.get("isSidechain") is True:
            stats["sidechain_records_skipped"] += 1
            continue
        ts = parse_ts(r.get("timestamp") or "")
        if ts:
            any_record = True
            s["start"] = s["start"] or ts
            s["end"] = ts
        if s["entrypoint"] is None and r.get("entrypoint"):
            s["entrypoint"] = r["entrypoint"]
        msg = r.get("message") if isinstance(r.get("message"), dict) else {}
        content = msg.get("content")
        if t == "assistant":
            if not isinstance(content, list):
                continue
            for b in content:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "text" and "<agentwatch-run-id>" in (b.get("text") or ""):
                    automated = True
                elif b.get("type") == "tool_use":
                    name = b.get("name") or "?"
                    inp = b.get("input") if isinstance(b.get("input"), dict) else {}
                    tool_uses += 1
                    s["tool_counts"][name] = s["tool_counts"].get(name, 0) + 1
                    if name in ("Agent", "Task"):
                        k = str(inp.get("subagent_type") or "general-purpose")
                        s["agent_invocations"][k] = s["agent_invocations"].get(k, 0) + 1
                        pending.append(("agent:" + k))
                    elif name == "Skill":
                        k = str(inp.get("skill") or "?")
                        s["skill_invocations"][k] = s["skill_invocations"].get(k, 0) + 1
                        pending.append(("skill:" + k))
                        if k.split(":")[-1] == "setup-retro":
                            retro = True
        elif t == "user":
            if r.get("toolDenialKind"):
                s["permission_denials"] += 1
                if r.get("toolDenialKind") == "interrupted":
                    s["interruptions"] += 1
            if "toolUseResult" in r or r.get("sourceToolAssistantUUID"):
                if isinstance(content, list):
                    for b in content:
                        if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("is_error"):
                            s["tool_errors"] += 1
                continue
            text = block_text(content)
            if "<command-name>/setup-retro" in text:
                retro = True
            if text.lstrip().startswith("[Request interrupted"):
                s["interruptions"] += 1
                continue
            origin = r.get("origin")
            human_origin = (not isinstance(origin, dict)) or origin.get("kind") == "human"
            if r.get("isMeta") or not human_origin or r.get("turnOrigin") not in (None, "human"):
                continue
            if not text.strip() or text.lstrip().startswith(NON_PROMPT_PREFIXES):
                continue
            s["user_prompts"] += 1
            if not first_prompt_seen:
                first_prompt_seen = True
                if text.lstrip().startswith("/setup-retro"):
                    retro = True
            if pending:
                looks = bool(CORRECTION_RE.search(text[:300]))
                for p in pending:
                    s["specialist_invocation_followups"].append({"invoked": p, "next_prompt_looks_like_correction": looks})
                pending = []
            s["prompts"].append(redact(" ".join(text.split())[:200]))
        elif t == "system" and r.get("subtype") == "compact_boundary":
            s["compactions"] += 1
        elif t not in ("attachment", "api-request", "last-prompt", "queue-operation", "mode", "permission-mode",
                       "ai-title", "custom-title", "file-history-snapshot", "file-history-delta", "system",
                       "api-request-blob", "api-request-shape", "session-owner", "pr-link", "cost-state",
                       "tools-used", "frame-link", "atis-latch", "isolation-latch", "summary"):
            stats["unknown_record_types"][str(t)] = stats["unknown_record_types"].get(str(t), 0) + 1
    if not any_record:
        return None
    if automated or s["entrypoint"] not in INTERACTIVE_ENTRYPOINTS:
        s["exclude"] = "automated_or_non_interactive"
    elif retro:
        s["exclude"] = "previous_retro"
    elif s["user_prompts"] <= 1 and tool_uses == 0:
        s["exclude"] = "tiny"
    else:
        s["exclude"] = None
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", required=True)
    ap.add_argument("--until", required=True)
    ap.add_argument("--specialists", default="")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    since, until = parse_ts(a.since), parse_ts(a.until)
    if not since or not until:
        sys.exit("bad --since/--until (need ISO 8601)")
    specialists = [x.strip() for x in a.specialists.split(",") if x.strip()]
    root = os.path.expanduser("~/.claude/projects")
    stats = {"files_found": 0, "files_read": 0, "files_failed": 0, "lines": 0, "skipped_lines": 0,
             "sidechain_records_skipped": 0, "unknown_record_types": {}}
    excluded = {"subagent_sidechain": 0, "automated_or_non_interactive": 0, "tiny": 0, "previous_retro": 0}
    excluded["subagent_sidechain"] = len(glob.glob(os.path.join(root, "*", "*", "subagents", "*.jsonl")))
    sessions = []
    # Cheap prefilter: a file not modified since `since` cannot hold records in the window.
    for path in sorted(glob.glob(os.path.join(root, "*", "*.jsonl"))):
        stats["files_found"] += 1
        try:
            if datetime.fromtimestamp(os.path.getmtime(path), timezone.utc) < since:
                continue
            sess = analyse(path, stats)
            stats["files_read"] += 1
        except Exception:
            stats["files_failed"] += 1
            continue
        if sess is None or not (since <= sess["start"] < until):
            continue
        if sess["exclude"]:
            excluded[sess["exclude"]] += 1
            continue
        sess["start"], sess["end"] = iso(sess["start"]), iso(sess["end"])
        del sess["exclude"]
        sessions.append(sess)
    counts = {n: 0 for n in specialists}
    for s in sessions:
        for k, n in list(s["agent_invocations"].items()) + list(s["skill_invocations"].items()):
            counts[k] = counts.get(k, 0) + n
    if stats["files_found"] and stats["files_read"] == 0 and stats["files_failed"]:
        sys.exit("could not read any transcript")
    out = {"window": {"since": iso(since), "until": iso(until)},
           "aggregate": {"eligible_sessions": len(sessions), "excluded": excluded,
                         "specialist_invocations": dict(sorted(counts.items())), "parse_stats": stats},
           "sessions": sessions}
    with open(a.out, "w") as f:
        json.dump(out, f, indent=1)
    print(json.dumps({"eligible_sessions": len(sessions), "excluded": excluded, "parse_stats": stats, "out": a.out}))


if __name__ == "__main__":
    main()
