"""Shared helpers for the appsec hooks (push gate, verdict recorder, stack detector).
Stdlib only. State lives in ~/.claude/appsec/ (override with $APPSEC_HOME), local and never committed.

  markers.json     {"<repo>#<branch>": {head, covers_from, verdict, request_id, ts}}
  pending.json     {"<request_id>": {repo, branch, head, review_base, covers_from, files, status, ts}}
  gate-log.jsonl   one line per gate decision

Writes to markers.json / pending.json go through update_json(): fcntl lock, read-modify-write,
temp file + atomic rename. gate-log.jsonl lines are appended with a single write call.
"""
import contextlib
import fcntl
import json
import os
import re
import subprocess
import time

EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
HOOKS_DIR = os.path.dirname(os.path.abspath(__file__))
PENDING_TTL = 7 * 24 * 3600
GIT_TIMEOUT = 5


class GitError(Exception):
    pass


# ---------------------------------------------------------------- state files
def state_dir():
    d = os.environ.get("APPSEC_HOME") or os.path.expanduser("~/.claude/appsec")
    os.makedirs(d, exist_ok=True)
    return d


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


@contextlib.contextmanager
def _lock():
    with open(os.path.join(state_dir(), ".lock"), "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def _read(name):
    try:
        with open(os.path.join(state_dir(), name)) as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except (FileNotFoundError, ValueError):
        return {}


def update_json(name, fn):
    """Locked read-modify-write. fn(data) mutates the dict in place; its return value is passed back."""
    with _lock():
        data = _read(name)
        result = fn(data)
        path = os.path.join(state_dir(), name)
        tmp = "%s.%d.tmp" % (path, os.getpid())
        with open(tmp, "w") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, path)
        return result


def read_json(name):
    with _lock():
        return _read(name)


def marker_key(repo, branch):
    return "%s#%s" % (repo, branch)


def get_marker(repo, branch):
    return read_json("markers.json").get(marker_key(repo, branch))


def set_marker(key, head, covers_from, verdict, request_id):
    def fn(d):
        d[key] = {"head": head, "covers_from": covers_from, "verdict": verdict,
                  "request_id": request_id, "ts": now()}
    update_json("markers.json", fn)


def prune_pending(d):
    cutoff = time.time() - PENDING_TTL
    for k in [k for k, v in d.items() if _ts(v.get("ts")) < cutoff]:
        del d[k]


def _ts(s):
    try:
        return time.mktime(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S"))
    except Exception:
        return 0


def log_decision(decision, repo="", rng="", sensitive=0, **extra):
    line = {"ts": now(), "repo": repo, "range": rng, "sensitive": sensitive, "decision": decision}
    line.update(extra)
    data = (json.dumps(line) + "\n").encode()
    fd = os.open(os.path.join(state_dir(), "gate-log.jsonl"), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        os.write(fd, data)
    finally:
        os.close(fd)


# ---------------------------------------------------------------- git helpers
def git(args, cwd, ok=(0,)):
    """Run git with a timeout. Returns stdout (stripped). Raises GitError on timeout or a bad exit code."""
    try:
        r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=GIT_TIMEOUT)
    except Exception as e:
        raise GitError("git %s: %s" % (" ".join(args[:3]), e))
    if r.returncode not in ok:
        raise GitError("git %s exited %d: %s" % (" ".join(args[:3]), r.returncode, r.stderr.strip()[:200]))
    return r.stdout.strip()


def top_level(cwd):
    return os.path.realpath(git(["rev-parse", "--show-toplevel"], cwd))


def rev(repo, ref):
    return git(["rev-parse", "--verify", "--quiet", ref + "^{commit}"], repo)


def is_ancestor(a, b, repo):
    """True if commit a is an ancestor of (or equal to) b."""
    r = subprocess.run(["git", "merge-base", "--is-ancestor", a, b], cwd=repo, capture_output=True,
                       text=True, timeout=GIT_TIMEOUT)
    if r.returncode == 0:
        return True
    if r.returncode == 1:
        return False
    raise GitError("merge-base --is-ancestor failed: %s" % r.stderr.strip()[:200])


def has_remote(repo):
    return bool(git(["remote"], repo))


def branch_name(repo, src, head):
    """Marker/pending branch component: the branch name, or the short sha when detached / not a branch."""
    name = src[len("refs/heads/"):] if src.startswith("refs/heads/") else src
    if name == "HEAD":
        cur = git(["symbolic-ref", "--short", "-q", "HEAD"], repo, ok=(0, 1))
        return cur or head[:12]
    r = subprocess.run(["git", "show-ref", "--verify", "--quiet", "refs/heads/" + name], cwd=repo,
                       capture_output=True, timeout=GIT_TIMEOUT)
    return name if r.returncode == 0 else head[:12]


def resolve_base(repo, src, head):
    """Return the base of the range being pushed for source ref `src` at `head`:
    a sha, "ROOT" (nothing of this history is on any remote), or None (nothing new to push)."""
    up = None
    if not re.match(r"^[0-9a-f]{7,40}$", src):
        up = git(["rev-parse", "--verify", "--quiet", src + "@{u}"], repo, ok=(0, 1))
    if up:
        up = git(["rev-parse", up + "^{commit}"], repo)
        if up == head:
            return None
        if not is_ancestor(up, head, repo):  # diverged: use the common ancestor
            mb = git(["merge-base", up, head], repo, ok=(0, 1))
            return mb or "ROOT"
        return up
    new = git(["rev-list", head, "--not", "--remotes"], repo).split()
    if not new:
        return None
    parent = git(["rev-parse", "--verify", "--quiet", new[-1] + "^"], repo, ok=(0, 1))
    return parent or "ROOT"


def _diff_base(base):
    return EMPTY_TREE if base == "ROOT" else base


def changed_files(repo, base, head):
    out = git(["diff", "--name-only", "-z", "--no-renames", "--no-ext-diff", _diff_base(base), head], repo)
    return [f for f in out.split("\0") if f]


def added_lines_by_file(repo, base, head):
    out = git(["diff", "-U0", "--no-color", "--no-renames", "--no-ext-diff", _diff_base(base), head], repo)
    files, cur = {}, None
    for line in out.split("\n"):
        if line.startswith("+++ "):
            p = line[4:].split("\t")[0]
            cur = p[2:] if p.startswith("b/") else None
            if cur:
                files.setdefault(cur, [])
        elif line.startswith("+") and cur:
            files[cur].append(line[1:])
    return files


# ---------------------------------------------------------------- pattern files
def load_patterns(filename):
    pats = []
    with open(os.path.join(HOOKS_DIR, filename)) as f:
        for line in f:
            line = line.rstrip("\n")
            if line.strip() and not line.lstrip().startswith("#"):
                pats.append(re.compile(line))
    return pats


def ignored_repo(repo):
    return any(p.search(repo) for p in load_patterns("appsec-ignore-repos.txt"))


MANIFEST = re.compile(r"(^|/)(package\.json|requirements[^/]*\.txt|pyproject\.toml)$", re.I)
# package.json dependency entry: a `"name": "value"` line whose value looks like a version spec, tag, URL
# or workspace/file/npm reference. Script commands ("build": "next build") do not match. Keys that are
# package metadata, not dependencies, are skipped.
_PKG_ENTRY = re.compile(r'^\s*"([^"]+)"\s*:\s*"([^"]*)"\s*,?\s*$')
_PKG_VALUE = re.compile(r"^(\s*[\^~<>=v]*\s*\d|\*$|latest$|next$|workspace:|npm:|file:|link:|git\+|git:|github:|https?:)")
_PKG_SKIP_KEYS = {"version", "name", "description", "scripts", "node", "npm", "pnpm", "yarn"}
_TOML_SKIP = re.compile(r"^\s*(version|name|description)\s*=", re.I)


def manifest_changed(path, lines):
    """True when the added lines of a dependency manifest look like a dependency was added or changed."""
    base = os.path.basename(path).lower()
    for line in lines:
        if not line.strip():
            continue
        if base == "package.json":
            m = _PKG_ENTRY.match(line)
            if m and m.group(1) not in _PKG_SKIP_KEYS and _PKG_VALUE.match(m.group(2)):
                return True
        elif not line.lstrip().startswith("#") and not (base == "pyproject.toml" and _TOML_SKIP.match(line)):
            return True
    return False


def sensitive_files(repo, base, head):
    """Files in base..head matching a sensitive path, or whose added lines match a sensitive content regex.
    Dependency manifests count only when an added line looks like a dependency entry."""
    files = changed_files(repo, base, head)
    paths = load_patterns("appsec-sensitive-paths.txt")
    manifests = [f for f in files if MANIFEST.search(f)]
    others = [f for f in files if f not in set(manifests)]
    hits = [f for f in others if any(p.search(f) for p in paths)]
    rest = [f for f in others if f not in set(hits)]
    added = None
    if manifests or rest:
        added = added_lines_by_file(repo, base, head)
    for f in manifests:
        if manifest_changed(f, added.get(f, [])):
            hits.append(f)
    if rest:
        content = load_patterns("appsec-sensitive-content.txt")
        for f in rest:
            if any(p.search(line) for line in added.get(f, []) for p in content):
                hits.append(f)
    return sorted(hits)
