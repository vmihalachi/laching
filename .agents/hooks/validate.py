#!/usr/bin/env python3
"""Record what a session edits, check it before the session ends, and say where the session was after a compaction.

scaffold.sh installs this file as <repo>/.agents/hooks/validate.py and wires it twice:

  .codex/config.toml          Codex: PostToolUse on apply_patch -> record, Stop -> check
  .github/hooks/<repo>.json   Copilot: postToolUse -> record (every tool: record skips reads), agentStop -> check

  validate.py record   append the edited files that match `patterns` to this session's list
  validate.py check    when this session edited something since its last passing run: run `checks`, then `format`
                       with the edited files; a failure blocks the stop with the output's tail, or only warns when
                       the previous stop already blocked (stop_hook_active), so a problem the agent cannot fix
                       never loops
  validate.py resume   print where the session was: the files it edited, git status, recent commits

The repo specifics live in validate.json next to this file:

  {"patterns": ["^src/.*\\.cs$"],                 edited paths worth checking (relative to the root, forward slashes)
   "exclude": ["/(bin|obj)/"],                   optional: paths skipped even when they match
   "checks": [["scripts/verify.sh", "--fast"]],  commands run from the root, in order, stopping at the first failure
   "format": ["dotnet", "format", "X.sln", "--verify-no-changes", "--include"],  optional: the edited files follow
   "format_patterns": ["\\.cs$"]}                optional: which edited files `format` gets (default: all of them)

While validate.json cannot be read, or is not this shape (no `patterns`, a string where a list goes, a regular
expression that does not compile), record keeps every edit and check says at each stop that nothing was checked.

An edit in another work tree of this repository that lies inside the root (`git worktree add
.worktrees/<name>`), which a session reaches with the root's hooks, is kept when its path relative to the root
or its path as that work tree sees it (`src/a.cs`) is wanted. check passes it to the checks and to format as before,
from the root: a check that walks the whole tree or takes the edited files sees it, one that names a file reads the
root's copy. So check adds a note naming that work tree to what it says, and says the note alone when the checks
pass, once for each state of the files; resume lists those files apart.

State lives in <git-dir>/agent-validate/<session>.files and .passed, so parallel sessions in one checkout only
check their own edits and a worktree keeps its own. Standard library only, runs with python3 -I, on Windows too,
where a check that is a shell script runs through Git for Windows' bash.
Anything unexpected exits 0 without output: a hook must never break the session.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]  # <root>/.agents/hooks/validate.py
READERS = {"read", "view"}  # as in guard.py: Read, Copilot's view
EDITORS = {"str_replace_editor", "edit"}  # Copilot's str_replace_editor (`Edit` under PascalCase) reads with command "view"
PATCHED = re.compile(r"^\*\*\* (?:Add File|Update File|Move to): (.+?)\s*$", re.M)
TAIL = 40
KEEP_DAYS = 7


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, errors="replace")


def strings(value):
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def load_config():
    """validate.json, or {"error": ...} when it is missing, is not JSON or is not the shape the docstring gives: each
    of those would otherwise match no edit, or raise, and so check nothing without a word."""
    try:
        cfg = json.loads((HERE / "validate.json").read_text(encoding="utf-8"))
        if not isinstance(cfg, dict) or "patterns" not in cfg:
            raise ValueError("it must be an object with `patterns`")
        for key in ("patterns", "exclude", "format_patterns", "format"):
            if not strings(cfg.get(key, [])) and not (key.startswith("format") and cfg[key] is None):  # null there is none
                raise ValueError(f"`{key}` must be a list of strings")
        if not isinstance(cfg.get("checks", []), list) or not all(strings(line) and line for line in cfg.get("checks", [])):
            raise ValueError("`checks` must be a list of commands, each a list of strings")
        for key in ("patterns", "exclude", "format_patterns"):
            for pattern in cfg.get(key) or []:
                try:
                    re.compile(pattern)
                except re.error as error:
                    raise ValueError(f"`{key}` has a regular expression that does not compile, {pattern!r}: {error}") from None
        return cfg
    except (OSError, ValueError) as error:
        return {"error": f"validate.json could not be read ({error}), so nothing was checked."}


def state_dir():
    out = git("rev-parse", "--absolute-git-dir")
    if out.returncode:
        return None
    folder = Path(out.stdout.strip()) / "agent-validate"
    folder.mkdir(parents=True, exist_ok=True)
    cutoff = time.time() - KEEP_DAYS * 86400
    for old in folder.iterdir():
        try:
            if old.stat().st_mtime < cutoff:
                old.unlink()
        except OSError:
            pass
    return folder


def session_of(event):
    raw = str(event.get("session_id") or event.get("sessionId") or "")
    return re.sub(r"[^A-Za-z0-9_-]", "", raw) or "default"


def edited_paths(event):
    """The files the tool touched, relative to the root with forward slashes. Codex's apply_patch edits several
    files in one call, with paths relative to its cwd; Copilot sends tool_input as a JSON string and calls the
    file `path`. A read (Copilot's view, or str_replace_editor with command view) touched nothing."""
    tool = event.get("tool_name") or event.get("toolName") or ""
    args = event.get("tool_input", event.get("toolArgs")) or {}
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            args = {"command": args}
    if not isinstance(args, dict):
        return []
    name = str(tool).lower()
    if name in READERS or (name in EDITORS and args.get("command") == "view"):
        return []  # Copilot's postToolUse has no matcher, so it fires on reads too
    if tool == "apply_patch":
        patch = args.get("command") or args.get("input") or ""
        if isinstance(patch, list):
            patch = "\n".join(map(str, patch))
        base = Path(event.get("cwd") or ROOT)
        raw = [base / p for p in PATCHED.findall(str(patch))]
    else:
        raw = [Path(str(args[key])) for key in ("file_path", "path", "notebook_path") if args.get(key)]
    out = []
    for path in raw:
        if not path.is_absolute():
            path = ROOT / path
        try:
            out.append(path.resolve().relative_to(ROOT.resolve()).as_posix())
        except ValueError:
            continue  # outside this repository
    return out


def other_trees():
    """The other work trees of this repository that lie inside the root, as paths relative to it that end in a
    slash, the deepest first. A submodule is not one: it is its own repository and is checked from the root."""
    root = ROOT.resolve()
    trees = []
    for line in git("worktree", "list", "--porcelain").stdout.splitlines():
        if line.startswith("worktree "):
            try:
                tree = Path(line[len("worktree "):]).resolve().relative_to(root).as_posix()
            except ValueError:
                continue  # beside the root or above it: edited_paths skips its files
            if tree != ".":
                trees.append(tree + "/")
    return sorted(trees, key=len, reverse=True)


def placed(path, trees):
    """(the other work tree `path` is in, "" for the root; the path as its own work tree sees it)."""
    for tree in trees:
        if path.startswith(tree):
            return tree[:-1], path[len(tree):]
    return "", path


def listed(state, session):
    listing = state / f"{session}.files"
    if not listing.exists():
        return []
    files = []
    for line in listing.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and line not in files:
            files.append(line)
    return files


def matches(path, patterns):
    return any(re.search(p, path) for p in patterns)


def wanted(path, cfg):
    """True for a path the checks are about. Every path is while validate.json cannot be read: `record` then keeps
    each edit, so `check` has something to say that about instead of finding an empty list and saying nothing."""
    if cfg.get("error"):
        return True
    return matches(path, cfg.get("patterns", [])) and not matches(path, cfg.get("exclude", []))


def kept(path, trees, cfg):
    """True for an edit the checks are about: its path relative to the root is wanted, or, in another work tree, the
    path as that work tree sees it is (so `^src/` reaches it). Either keeps it: neither drops what the other keeps."""
    return wanted(path, cfg) or wanted(placed(path, trees)[1], cfg)


def record(event, cfg, state, session):
    trees = other_trees()
    hits = [p for p in edited_paths(event) if kept(p, trees, cfg)]
    if hits:
        with (state / f"{session}.files").open("a", encoding="utf-8") as f:
            f.writelines(p + "\n" for p in hits)


def split(state, session, cfg):
    """This session's edits the checks are about: (the root's, {another work tree: its files}), both as paths
    relative to the root. Filtered again: the list may hold edits kept while validate.json could not be read."""
    trees = other_trees()
    mine, others = [], {}
    for path in listed(state, session):
        if kept(path, trees, cfg):
            tree = placed(path, trees)[0]
            (others.setdefault(tree, []) if tree else mine).append(path)
    return mine, others


def report(event, message, block):
    message = f"Stop hook ({ROOT.name}/.agents/hooks/validate.py): {message}"
    if block and not event.get("stop_hook_active"):
        print(json.dumps({"decision": "block", "reason": message}))
    else:
        print(json.dumps({"systemMessage": message}))


def executable(name):
    if "/" in name or os.sep in name:
        path = ROOT / name
        return str(path) if path.exists() else None
    return shutil.which(name)


def git_bash():
    """Git for Windows' bash: `bash` on PATH unless it's System32's (WSL's, which runs the script in Linux instead),
    else Git\\bin\\bash.exe beside git.exe (Git\\cmd\\git.exe). None when there's none."""
    found = shutil.which("bash")
    if found and "system32" not in found.lower():
        return found
    git_exe = shutil.which("git")
    for folder in Path(git_exe).resolve().parents if git_exe else []:
        if (folder / "bin" / "bash.exe").is_file():
            return str(folder / "bin" / "bash.exe")
    return None


def shell_script(path):
    """A `.sh` file or one that starts with #!, which Windows can't start as a program."""
    if Path(path).suffix.lower() == ".sh":
        return True
    try:
        with open(path, "rb") as f:
            return f.read(2) == b"#!"
    except OSError:
        return False


def command(exe, args, windows=os.name == "nt"):
    """The command line that starts `exe` with `args`: as it is, except a shell script on Windows, which goes through
    Git for Windows' bash (with forward slashes, for the script's `dirname "$0"`). None when that bash is missing."""
    if not (windows and shell_script(exe)):
        return [exe, *args]
    bash = git_bash()
    return [bash, Path(exe).as_posix(), *args] if bash else None


def check(event, cfg, state, session):
    files, others = split(state, session, cfg)
    others = {tree: [f for f in paths if (ROOT / f).is_file()] for tree, paths in others.items()}
    others = {tree: paths for tree, paths in others.items() if paths}
    # The other work trees' edits go to the checks and to `format` as they always did, under their paths relative
    # to the root; the note only adds what the root's checks may have missed.
    files = [f for f in files if (ROOT / f).is_file()] + [f for paths in others.values() for f in paths]
    if not files:
        return
    hashed = git("hash-object", "--", *files).stdout
    fingerprint = hashlib.sha1(hashed.encode()).hexdigest()
    passed = state / f"{session}.passed"
    if passed.exists() and passed.read_text(encoding="utf-8").strip() == fingerprint:
        return
    note = ""
    if others:
        note = ("This session also edited files in another work tree of this repository: "
                + ", ".join(f"{tree} ({len(paths)} file{'s' * (len(paths) > 1)})" for tree, paths in others.items())
                + f". The checks ran in {ROOT}: one that walks the whole tree or takes the edited files saw those"
                " edits, but one that names a file (`src/a.py`) read the root's copy. Run the checks in that work tree"
                " too.")

    def say(message, block):
        report(event, f"{message}\n{note}" if note else message, block)

    if cfg.get("error"):
        say(cfg["error"], block=False)
        return
    commands = [(" ".join(c), list(c)) for c in cfg.get("checks", [])]
    if cfg.get("format"):
        trees = other_trees()
        targets = [f for f in files
                   if any(matches(p, cfg.get("format_patterns") or [""]) for p in (f, placed(f, trees)[1]))]
        if targets:
            commands.append((" ".join(cfg["format"]) + f" ({len(targets)} edited files)", list(cfg["format"]) + targets))
    for label, argv in commands:
        exe = executable(argv[0])
        if exe is None:
            say(f"`{argv[0]}` is not available here, so {'`' + label + '`' if label != argv[0] else 'it'} did not run.", block=False)
            return
        line = command(exe, argv[1:])
        if line is None:
            say(f"`{label}` is a shell script and there's no Git for Windows bash here to run it, "
                "so it did not run.", block=False)
            return
        try:
            run = subprocess.run(line, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
        except OSError as error:
            say(f"`{label}` could not start: {error}", block=False)
            return
        if run.returncode:
            tail = "\n".join((run.stdout + run.stderr).splitlines()[-TAIL:])
            say(f"`{label}` failed:\n{tail}\nFix what this session changed. If the errors are in files this "
                "session did not edit, another session owns them: report that and do not change them.",
                block=True)
            return
    passed.write_text(fingerprint, encoding="utf-8")
    if note:
        report(event, note, block=False)


def resume(event, cfg, state, session):
    edited, others = split(state, session, cfg)
    elsewhere = [f for paths in others.values() for f in paths]
    status = git("status", "--short").stdout.splitlines()
    if not edited and not elsewhere and not status:
        return
    branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    lines = [f"Where this session was in {ROOT.name} (branch {branch}):"]
    if edited:
        lines.append("Files this session edited (the Stop hook checks them):" if not cfg.get("error")
                     else f"Files this session edited, which the Stop hook does not check: {cfg['error']}")
        lines += [f"  {p}" for p in edited[:20]]
        if len(edited) > 20:
            lines.append(f"  ... and {len(edited) - 20} more")
    if elsewhere:
        lines.append("Files this session edited in another work tree of this repository (the Stop hook checks them "
                     "from the root, not from that work tree):")
        lines += [f"  {p}" for p in elsewhere[:20]]
        if len(elsewhere) > 20:
            lines.append(f"  ... and {len(elsewhere) - 20} more")
    if status:
        lines.append("git status --short:")
        lines += [f"  {s}" for s in status[:30]]
        if len(status) > 30:
            lines.append(f"  ... and {len(status) - 30} more")
    log = git("log", "--oneline", "-5").stdout.splitlines()
    if log:
        lines.append("Recent commits:")
        lines += [f"  {entry}" for entry in log]
    print("\n".join(lines))


MODES = {"record": record, "check": check, "resume": resume}


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        event = json.load(sys.stdin)
    except ValueError:
        event = {}
    if not isinstance(event, dict):
        event = {}
    state = state_dir()
    if mode in MODES and state is not None:
        MODES[mode](event, load_config(), state, session_of(event))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # fail open: a hook must never break the session
        print(f"validate.py: {error}", file=sys.stderr)
    sys.exit(0)
