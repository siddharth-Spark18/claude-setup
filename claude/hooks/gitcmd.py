"""Shared git-command parsing for the push hooks (block-push-to-default-branch.py and
appsec_push_gate.py). Stdlib only. Import it lazily, after a cheap substring check on the raw
command, so a bug here can only affect commands that mention `push`.

parse(command, cwd) -> (cmds, ambiguous)
  cmds       list of (subcommand, args, cwd) for every `git` invocation found, in order.
             cwd is the directory that invocation runs in, after `cd`, `pushd`, `-C` and subshells.
  ambiguous  True when the command has separate `git` and `push` words but no segment parsed as a
             `git push` (e.g. `sudo git push`, `xargs git push`). Callers that must fail closed block it.

Handled: heredoc bodies (stripped first), quotes, backslash escapes and line continuations,
`&&` `||` `;` `|` `&` and unquoted newlines as separators, `( ... )` subshells (cwd restored on `)`),
`$( ... )` and backtick substitutions, `cd`/`pushd`, `git -C`, env-var prefixes, a few wrappers
(`command`, `exec`, `nohup`, `time`, `env`, `!`, `{`, `if`, `then`, `do` ...), and the inner string of
`sh|bash|zsh|dash|ksh -c ...` (also `-lc`, `-ec`) and `eval`, parsed recursively.
"""
import os
import re

SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
SKIP_WORDS = {"{", "}", "!", "time", "command", "builtin", "exec", "nohup", "nice",
              "if", "then", "elif", "else", "while", "until", "do", "done"}
OPS = {"&&", "||", ";", ";;", "|", "|&", "&"}
MAX_DEPTH = 6
HEREDOC = re.compile(r"<<(?!<)-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")


def strip_heredocs(command):
    """Remove heredoc bodies (<<EOF ... EOF, <<'EOF', <<-EOF) and the `<<EOF` markers."""
    out, pending = [], []  # pending: list of (delimiter, allow_tabs)
    for line in command.split("\n"):
        if pending:
            delim, tabs = pending[0]
            check = line.lstrip("\t") if tabs else line
            if check == delim:
                pending.pop(0)
            continue
        for m in HEREDOC.finditer(line):
            pending.append((m.group(2), m.group(0).startswith("<<-")))
        out.append(HEREDOC.sub("", line))
    return "\n".join(out)


def _matching(s, i, open_c, close_c):
    """s[i] is just after an opener. Return index of the matching closer (or len(s))."""
    depth = 1
    while i < len(s):
        c = s[i]
        if c == "\\":
            i += 2
            continue
        if c == open_c:
            depth += 1
        elif c == close_c:
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return len(s)


def tokenize(command):
    """Return a list of tokens: ("w", text, subs) for words (quotes removed; subs = the strings
    inside $(...) / backticks) and ("op", text, None) for control operators."""
    s = command
    toks, cur, subs, has = [], [], [], False
    i, n = 0, len(s)

    def end_word():
        nonlocal cur, subs, has
        if has:
            toks.append(("w", "".join(cur), subs))
        cur, subs, has = [], [], False

    while i < n:
        c = s[i]
        if c == "\\":
            if i + 1 < n and s[i + 1] == "\n":
                i += 2
                continue
            if i + 1 < n:
                cur.append(s[i + 1]); has = True
            i += 2
            continue
        if c == "'":
            j = s.find("'", i + 1)
            j = n if j < 0 else j
            cur.append(s[i + 1:j]); has = True
            i = j + 1
            continue
        if c == '"':
            has = True
            i += 1
            while i < n and s[i] != '"':
                if s[i] == "\\" and i + 1 < n:
                    if s[i + 1] in '"\\$`':
                        cur.append(s[i + 1])
                    elif s[i + 1] != "\n":
                        cur.append(s[i:i + 2])
                    i += 2
                    continue
                if s[i] == "$" and s[i + 1:i + 2] == "(":
                    j = _matching(s, i + 2, "(", ")")
                    subs.append(s[i + 2:j]); cur.append("$(...)")
                    i = j + 1
                    continue
                if s[i] == "`":
                    j = s.find("`", i + 1)
                    j = n if j < 0 else j
                    subs.append(s[i + 1:j]); cur.append("`...`")
                    i = j + 1
                    continue
                cur.append(s[i]); i += 1
            i += 1
            continue
        if c == "$" and s[i + 1:i + 2] == "(":
            j = _matching(s, i + 2, "(", ")")
            subs.append(s[i + 2:j]); cur.append("$(...)"); has = True
            i = j + 1
            continue
        if c == "`":
            j = s.find("`", i + 1)
            j = n if j < 0 else j
            subs.append(s[i + 1:j]); cur.append("`...`"); has = True
            i = j + 1
            continue
        if c in " \t\r":
            end_word(); i += 1
            continue
        if c == "\n":
            end_word(); toks.append(("op", ";", None)); i += 1
            continue
        nxt = s[i + 1:i + 2]
        if c == ";":
            end_word(); toks.append(("op", ";;" if nxt == ";" else ";", None)); i += 2 if nxt == ";" else 1
            continue
        if c == "&":
            glued = bool(cur) and cur[-1][-1:] in "<>"
            if nxt == "&":
                end_word(); toks.append(("op", "&&", None)); i += 2
            elif glued or nxt == ">":   # 2>&1, >&2, &>file: part of a redirection word
                cur.append(c); has = True; i += 1
            else:
                end_word(); toks.append(("op", "&", None)); i += 1
            continue
        if c == "|":
            glued = bool(cur) and cur[-1][-1:] == ">"   # >| noclobber
            if glued:
                cur.append(c); has = True; i += 1
            elif nxt == "|":
                end_word(); toks.append(("op", "||", None)); i += 2
            elif nxt == "&":
                end_word(); toks.append(("op", "|&", None)); i += 2
            else:
                end_word(); toks.append(("op", "|", None)); i += 1
            continue
        if c in "()":
            end_word(); toks.append(("op", c, None)); i += 1
            continue
        cur.append(c); has = True; i += 1
    end_word()
    return toks


def _abspath(cwd, arg):
    return os.path.abspath(os.path.join(cwd, os.path.expanduser(arg)))


def _first_arg(words):
    for w in words:
        if not w.startswith("-"):
            return w
    return None


def _handle_segment(words, subs, cwd, acc, depth):
    """Process one simple command. Returns the cwd to use for the following commands."""
    acc["words"].extend(words)
    for sub in subs:  # $(...) and backticks run in the current cwd
        _parse(sub, cwd, acc, depth + 1)
    # leading keywords, wrappers and VAR=value prefixes
    i = 0
    while i < len(words):
        w = words[i]
        if w in SKIP_WORDS or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", w):
            i += 1
        elif w == "env":
            i += 1
            while i < len(words) and (words[i].startswith("-") or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[i])):
                i += 1
        else:
            break
    words = words[i:]
    if not words:
        return cwd
    name = os.path.basename(words[0])
    if name in ("cd", "pushd"):
        arg = _first_arg(words[1:])
        if arg is None:
            return os.path.expanduser("~")
        return _abspath(cwd, arg)
    if name in SHELLS:
        for j in range(1, len(words) - 1):
            w = words[j]
            if w.startswith("-") and not w.startswith("--") and "c" in w[1:]:
                _parse(words[j + 1], cwd, acc, depth + 1)
                break
        return cwd
    if name == "eval":
        _parse(" ".join(words[1:]), cwd, acc, depth + 1)
        return cwd
    if name == "git":
        j, gcwd = 1, cwd
        while j < len(words) and words[j].startswith("-"):
            w = words[j]
            if w == "-C" and j + 1 < len(words):
                gcwd = _abspath(gcwd, words[j + 1]); j += 2
            elif w in ("-c", "--git-dir", "--work-tree", "--namespace", "--exec-path") and j + 1 < len(words):
                j += 2
            else:
                j += 1
        if j < len(words):
            acc["cmds"].append((words[j], words[j + 1:], gcwd))
        return cwd
    return cwd


def _parse(command, cwd, acc, depth=0):
    if depth > MAX_DEPTH:
        acc["deep"] = True
        return
    toks = tokenize(strip_heredocs(command))
    stack, words, subs = [], [], []

    def flush():
        nonlocal words, subs, cwd
        if words or subs:
            cwd = _handle_segment(words, subs, cwd, acc, depth)
        words, subs = [], []

    for kind, text, sub in toks:
        if kind == "w":
            words.append(text)
            subs.extend(sub or [])
        elif text in OPS:
            flush()
        elif text == "(":
            flush(); stack.append(cwd)
        elif text == ")":
            flush()
            if stack:
                cwd = stack.pop()
    flush()


def parse(command, cwd):
    """See module docstring. Never raises on odd syntax; callers should still catch exceptions."""
    acc = {"cmds": [], "words": [], "deep": False}
    _parse(command or "", cwd, acc)
    words = {os.path.basename(w) if "/" in w else w for w in acc["words"]}
    pushed = any(sub == "push" for sub, _, _ in acc["cmds"])
    ambiguous = acc["deep"] or ("git" in words and "push" in words and not pushed)
    return acc["cmds"], ambiguous
