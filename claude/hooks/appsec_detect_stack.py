#!/usr/bin/env python3
"""SessionStart / SubagentStart hook: print one factual line naming the detected stacks and the
matching ~/.claude/rules/stack-*.md files. Facts only, no instructions. Silent outside a git repo or
when nothing is detected. Never blocks: any error -> no output, exit 0. Stdlib only.

Reads package.json / pyproject.toml / requirements*.txt at the repo root and in tracked packages up to
depth 2 (via git ls-files), plus marker files (supabase/, firebase.json, *.rules, middleware/proxy,
prisma/schema.prisma). Inspects the hook's cwd only.
"""
import json
import os
import re
import subprocess
import sys

# npm package -> (stack label, rules file)
NPM = {
    "next": ("Next.js", "nextjs"), "next-auth": ("Auth.js", "nextjs"), "@auth/core": ("Auth.js", "nextjs"),
    "@prisma/client": ("Prisma", "nextjs"), "prisma": ("Prisma", "nextjs"),
    "express": ("Express", "express"), "jsonwebtoken": ("jsonwebtoken", "express"),
    "sequelize": ("Sequelize", "express"),
    "react": ("React", "spa"), "vite": ("Vite", "spa"), "vue": ("Vue", "spa"),
    "@supabase/supabase-js": ("Supabase", "supabase"),
    "firebase": ("Firebase", "firebase"), "firebase-admin": ("Firebase", "firebase"),
    "firebase-functions": ("Firebase", "firebase"),
    "aws-sdk": ("AWS S3", "aws-s3"), "@aws-sdk/client-s3": ("AWS S3", "aws-s3"),
    "openai": ("LLM", "llm"), "@anthropic-ai/sdk": ("LLM", "llm"), "langchain": ("LLM", "llm"),
}
# python package -> (label, rules file)
PY = {
    "fastapi": ("FastAPI", "fastapi"), "sqlalchemy": ("SQLAlchemy", "fastapi"),
    "pydantic": ("Pydantic", "fastapi"), "celery": ("Celery", "fastapi"),
    "boto3": ("AWS S3", "aws-s3"), "supabase": ("Supabase", "supabase"),
    "firebase-admin": ("Firebase", "firebase"),
    "openai": ("LLM", "llm"), "anthropic": ("LLM", "llm"), "langchain": ("LLM", "llm"),
}
PATHSPECS = [":(glob)%s%s" % (p, n) for p in ("", "*/", "*/*/")
             for n in ("package.json", "pyproject.toml", "requirements*.txt")]


def git(args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=5)


def main():
    data = json.load(sys.stdin)
    cwd = data.get("cwd") or os.getcwd()
    r = git(["rev-parse", "--show-toplevel"], cwd)
    if r.returncode != 0:
        return
    root = r.stdout.strip()
    tracked = git(["ls-files", "-z"], root).stdout.split("\0")
    found = {}  # label -> rules name (insertion ordered)

    def add(label, rule):
        found.setdefault(label, rule)

    manifests = [f for f in git(["ls-files", "-z", "--", *PATHSPECS], root).stdout.split("\0") if f]
    for rel in manifests:
        try:
            text = open(os.path.join(root, rel), errors="ignore").read()
        except OSError:
            continue
        base = os.path.basename(rel)
        if base == "package.json":
            try:
                j = json.loads(text)
            except ValueError:
                continue
            deps = {**(j.get("dependencies") or {}), **(j.get("devDependencies") or {})}
            for name in deps:
                if name in NPM:
                    add(*NPM[name])
                elif name.startswith("@langchain/"):
                    add("LLM", "llm")
        else:
            low = text.lower()
            for name, (label, rule) in PY.items():
                if re.search(r"(?<![\w.-])%s(?![\w-])" % re.escape(name), low):
                    add(label, rule)
    tset = set(tracked)
    if any(f.startswith("supabase/") for f in tracked):
        add("Supabase", "supabase")
    if "firebase.json" in tset or any(f.endswith(".rules") for f in tracked):
        add("Firebase", "firebase")
    for d in ("", "src/"):
        for n in ("middleware", "proxy"):
            if d + n + ".ts" in tset or d + n + ".js" in tset:
                add("Next.js", "nextjs")
    if "prisma/schema.prisma" in tset or any(f.endswith("/prisma/schema.prisma") for f in tracked):
        add("Prisma", "nextjs")
    if not found:
        return
    rules = sorted(set(found.values()))
    line = "Detected stacks: %s. Matching rule files: %s (path-scoped rules load when matching files are touched)." % (
        ", ".join(found), ", ".join("~/.claude/rules/stack-%s.md" % r for r in rules))
    event = data.get("hook_event_name") or "SessionStart"
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": line}}))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
